"""Safe, configurable PySpark + Iceberg Gold layer aggregation & mart builder."""

from dataclasses import dataclass
import logging
import re
from typing import Any, Optional
import uuid

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F

from app.bronze.iceberg_catalog import (
    ensure_namespace,
    format_full_table_name,
    get_table_snapshot_info,
)
from app.bronze.processing_utils import sanitize_identifier
from app.bronze.schema_mapping import spark_schema_to_json
from app.bronze.spark_session import SparkSessionManager, spark_session_manager
from app.core.config import Settings, get_settings
from app.core.exceptions import FileValidationError, SparkProcessingError

logger = logging.getLogger(__name__)

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ALLOWED_AGG_FUNCS = frozenset({"count", "sum", "avg", "min", "max", "count_distinct"})
_ALLOWED_DERIVED_OPS = frozenset({"add", "subtract", "multiply", "divide", "round"})
_ALLOWED_DATE_GRAINS = frozenset({"day", "week", "month", "quarter", "year", "month_str"})
_ALLOWED_FILTER_OPS = frozenset({"==", "!=", ">", ">=", "<", "<=", "is_null", "is_not_null", "in"})


def _validate_ident(name: str, label: str = "identifier") -> str:
    cleaned = (name or "").strip()
    if not _SAFE_IDENT_RE.match(cleaned):
        raise FileValidationError(
            f"Unsafe or invalid {label}: '{name}'. Only alphanumeric and underscore characters are allowed.",
            code="invalid_gold_identifier",
        )
    return cleaned


def _q(col_name: str) -> str:
    return f"`{col_name.replace('`', '``')}`"


def build_gold_namespace(workspace_id: uuid.UUID) -> str:
    """Return isolated Iceberg namespace for Gold analytical tables."""
    return f"gold_ws_{workspace_id.hex}"


def build_gold_table_name(raw_name: str) -> str:
    """Return deterministic, SQL-safe Gold table identifier."""
    base = sanitize_identifier(raw_name, max_length=90)
    return f"gold_{base}" if not base.startswith("gold_") else base


def _compile_condition(cond: dict[str, Any]) -> Column:
    """Compile a structured JSON filter predicate into a Spark Column safely."""
    col_name = _validate_ident(str(cond.get("column", "")), "filter column")
    op = str(cond.get("operator", "")).strip().lower()
    if op not in _ALLOWED_FILTER_OPS:
        raise FileValidationError(
            f"Unsupported filter operator '{op}'.",
            code="invalid_gold_operator",
        )
    c = F.col(_q(col_name))
    val = cond.get("value")
    if op == "is_null":
        return c.isNull()
    if op == "is_not_null":
        return c.isNotNull()
    if op == "in":
        vals = val if isinstance(val, list) else [val]
        return c.isin(*vals)
    if op == "==":
        return c == F.lit(val)
    if op == "!=":
        return c != F.lit(val)
    if op == ">":
        return c > F.lit(val)
    if op == ">=":
        return c >= F.lit(val)
    if op == "<":
        return c < F.lit(val)
    return c <= F.lit(val)


def _compile_aggregation(agg_spec: dict[str, Any]) -> Column:
    """Compile an allowlisted aggregation spec (with optional condition) to a Spark Column."""
    func = str(agg_spec.get("function", "")).strip().lower()
    if func not in _ALLOWED_AGG_FUNCS:
        raise FileValidationError(
            f"Unsupported Gold aggregation function '{func}'.",
            code="invalid_gold_aggregation",
        )
    alias = _validate_ident(str(agg_spec.get("alias", "")), "aggregation alias")
    col_raw = agg_spec.get("column")
    condition = agg_spec.get("condition")

    if func == "count" and (col_raw is None or str(col_raw).strip() == "*"):
        target_expr: Column = F.lit(1)
    else:
        col_name = _validate_ident(str(col_raw or ""), "aggregation column")
        target_expr = F.col(_q(col_name))

    if condition and isinstance(condition, dict):
        cond_col = _compile_condition(condition)
        target_expr = F.when(cond_col, target_expr).otherwise(F.lit(None))

    if func == "count":
        return F.count(target_expr).alias(alias)
    if func == "sum":
        return F.sum(target_expr).alias(alias)
    if func == "avg":
        return F.avg(target_expr).alias(alias)
    if func == "min":
        return F.min(target_expr).alias(alias)
    if func == "max":
        return F.max(target_expr).alias(alias)
    return F.countDistinct(target_expr).alias(alias)


def _compile_grouping_expr(group_spec: Any) -> Column:
    """Compile a grouping column string or date-bucket dict into a Spark Column."""
    if isinstance(group_spec, str):
        col_name = _validate_ident(group_spec, "grouping column")
        return F.col(_q(col_name))
    if isinstance(group_spec, dict):
        col_name = _validate_ident(str(group_spec.get("column", "")), "grouping column")
        grain = str(group_spec.get("grain", "")).strip().lower()
        alias = _validate_ident(str(group_spec.get("alias") or f"{col_name}_{grain}"), "grouping alias")
        if not grain:
            return F.col(_q(col_name)).alias(alias)
        if grain not in _ALLOWED_DATE_GRAINS:
            raise FileValidationError(
                f"Unsupported date grain '{grain}'. Allowed: {sorted(_ALLOWED_DATE_GRAINS)}",
                code="invalid_gold_grain",
            )
        if grain == "month_str":
            return F.date_format(F.col(_q(col_name)), "yyyy-MM").alias(alias)
        return F.date_trunc(grain, F.col(_q(col_name))).alias(alias)
    raise FileValidationError("Invalid grouping column specification.", code="invalid_gold_grouping")


@dataclass(slots=True)
class GoldExecutionOutcome:
    """Verified outcome of executing and persisting a Gold Apache Iceberg table."""

    catalog_name: str
    namespace: str
    table_name: str
    full_table_name: str
    current_snapshot_id: Optional[str]
    record_count: int
    schema_json: dict[str, Any]


class GoldSparkService:
    """Executes structured Gold analytical transformations and writes Iceberg v2 Gold tables."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spark_manager: Optional[SparkSessionManager] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._spark_manager = spark_manager or spark_session_manager

    def execute_gold_transformation(
        self,
        *,
        catalog_name: str,
        workspace_id: uuid.UUID,
        transformation_id: uuid.UUID,
        input_tables: list[dict[str, str]],
        join_config: dict[str, Any],
        selected_columns: list[str],
        grouping_columns: list[Any],
        aggregations: list[dict[str, Any]],
        derived_columns: list[dict[str, Any]],
        filter_conditions: list[dict[str, Any]],
        order_by: list[dict[str, Any]],
        result_limit: Optional[int],
        output_table_name: str,
        write_mode: str = "overwrite",
    ) -> GoldExecutionOutcome:
        """Read input Silver Iceberg table(s), evaluate safe Spark analytics, write Iceberg Gold."""
        if not input_tables:
            raise FileValidationError(
                "At least one input Silver table is required for Gold transformation.",
                code="gold_missing_inputs",
            )

        spark: SparkSession = self._spark_manager.get_or_create()
        loaded_dfs: dict[str, DataFrame] = {}
        ordered_dfs: list[DataFrame] = []

        for tbl_info in input_tables:
            full_name = tbl_info["full_table_name"]
            if not spark.catalog.tableExists(full_name):
                raise SparkProcessingError(
                    f"Input Silver Iceberg table '{full_name}' does not exist in catalog.",
                    code="silver_iceberg_missing",
                    status_code=404,
                )
            df = spark.table(full_name)
            loaded_dfs[tbl_info["table_id"]] = df
            ordered_dfs.append(df)

        # Combine multiple Silver tables via structured join config if provided
        if len(ordered_dfs) == 1:
            working_df = ordered_dfs[0]
        else:
            left_df = ordered_dfs[0]
            right_df = ordered_dfs[1]
            left_key = _validate_ident(str(join_config.get("left_key", "")), "left join key")
            right_key = _validate_ident(str(join_config.get("right_key", left_key)), "right join key")
            join_type = str(join_config.get("join_type", "inner")).strip().lower()
            if join_type not in {"inner", "left", "right", "full"}:
                raise FileValidationError(
                    f"Unsupported join_type '{join_type}'.",
                    code="invalid_gold_join",
                )
            # Drop right-side technical metadata and duplicate non-key columns before join
            right_drop = [
                c
                for c in right_df.columns
                if c.startswith("_lhx_") or (c != right_key and c in left_df.columns)
            ]
            if right_drop:
                right_df = right_df.drop(*right_drop)
            if left_key == right_key:
                working_df = left_df.join(right_df, on=left_key, how=join_type)
            else:
                working_df = left_df.join(
                    right_df,
                    F.col(_q(left_key)) == F.col(_q(right_key)),
                    how=join_type,
                )

        # Structured filters
        for f_cond in filter_conditions:
            working_df = working_df.filter(_compile_condition(f_cond))

        # Grouping + Aggregations
        group_exprs = [_compile_grouping_expr(g) for g in grouping_columns]
        agg_exprs = [_compile_aggregation(a) for a in aggregations]

        if group_exprs and agg_exprs:
            gold_df = working_df.groupBy(*group_exprs).agg(*agg_exprs)
        elif group_exprs:
            gold_df = working_df.select(*group_exprs).distinct()
        elif agg_exprs:
            gold_df = working_df.agg(*agg_exprs)
        elif selected_columns:
            safe_cols = [_validate_ident(c, "selected column") for c in selected_columns]
            gold_df = working_df.select(*[F.col(_q(c)) for c in safe_cols])
        else:
            business_only = [c for c in working_df.columns if not c.startswith("_lhx_")]
            gold_df = working_df.select(*[F.col(_q(c)) for c in business_only])

        # Derived columns over aggregated/selected DataFrame
        for drv in derived_columns:
            d_name = _validate_ident(str(drv.get("name", "")), "derived column")
            op = str(drv.get("op", "")).strip().lower()
            if op not in _ALLOWED_DERIVED_OPS:
                raise FileValidationError(
                    f"Unsupported derived column op '{op}'.",
                    code="invalid_gold_derived_op",
                )
            left_ref = _validate_ident(str(drv.get("left", drv.get("column", ""))), "left operand")
            left_col = F.col(_q(left_ref))
            if op == "round":
                scale = int(drv.get("scale", 2))
                expr = F.round(left_col, scale)
            else:
                right_val = drv.get("right")
                if isinstance(right_val, (int, float)):
                    right_col = F.lit(float(right_val))
                else:
                    right_ref = _validate_ident(str(right_val or ""), "right operand")
                    right_col = F.col(_q(right_ref))
                if op == "add":
                    expr = left_col + right_col
                elif op == "subtract":
                    expr = left_col - right_col
                elif op == "multiply":
                    expr = left_col * right_col
                else:
                    expr = F.when(right_col != 0, left_col / right_col).otherwise(F.lit(None))
            gold_df = gold_df.withColumn(d_name, expr)

        # Sorting & optional Top-N limit
        if order_by:
            sort_cols: list[Column] = []
            for o in order_by:
                o_col = _validate_ident(str(o.get("column", "")), "order_by column")
                direction = str(o.get("direction", "asc")).strip().lower()
                sort_cols.append(F.col(_q(o_col)).desc() if direction == "desc" else F.col(_q(o_col)).asc())
            gold_df = gold_df.orderBy(*sort_cols)

        if result_limit is not None and result_limit > 0:
            gold_df = gold_df.limit(result_limit)

        # Attach Gold technical metadata
        gold_df = (
            gold_df.withColumn("_lhx_workspace_id", F.lit(str(workspace_id)))
            .withColumn("_lhx_gold_transformation_id", F.lit(str(transformation_id)))
            .withColumn("_lhx_gold_computed_at", F.current_timestamp())
        )

        g_ns = build_gold_namespace(workspace_id)
        g_tbl = build_gold_table_name(output_table_name)
        g_full = format_full_table_name(catalog_name, g_ns, g_tbl)

        try:
            ensure_namespace(spark, catalog_name, g_ns)
            if write_mode.lower() == "append" and spark.catalog.tableExists(g_full):
                (
                    gold_df.writeTo(g_full)
                    .option("mergeSchema", "true")
                    .append()
                )
            else:
                (
                    gold_df.writeTo(g_full)
                    .tableProperty("format-version", "2")
                    .tableProperty("write.spark.accept-any-schema", "true")
                    .createOrReplace()
                )

            verified = spark.table(g_full)
            snap_id, total_rows = get_table_snapshot_info(spark, g_full)
            schema_json = spark_schema_to_json(verified.schema)
            logger.info("Committed Gold Iceberg '%s' (%s rows, snapshot=%s)", g_full, total_rows, snap_id)
            return GoldExecutionOutcome(
                catalog_name=catalog_name,
                namespace=g_ns,
                table_name=g_tbl,
                full_table_name=g_full,
                current_snapshot_id=snap_id,
                record_count=total_rows,
                schema_json=schema_json,
            )
        except SparkProcessingError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed writing Gold Iceberg '%s': %s", g_full, exc.__class__.__name__)
            raise SparkProcessingError(
                "Failed to write or verify Gold Apache Iceberg table.",
                code="gold_iceberg_write_error",
                status_code=500,
            ) from exc
