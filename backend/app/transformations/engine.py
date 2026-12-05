"""Main PySpark Phase 4 Transformation Engine executing Bronze -> Valid + Rejected outputs."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import time
from typing import Any, Optional
import uuid

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from app.bronze.bronze_reader import convert_spark_value
from app.bronze.iceberg_catalog import ensure_namespace, format_full_table_name
from app.bronze.schema_mapping import spark_schema_to_json
from app.bronze.spark_session import SparkSessionManager, spark_session_manager
from app.core.config import Settings, get_settings
from app.core.exceptions import SparkProcessingError
from app.transformations.bronze_reader import BronzeReadContext, read_bronze_table_for_transformation
from app.transformations.cleaning_ops import (
    apply_deduplicate,
    apply_drop_columns,
    apply_drop_empty_rows,
    apply_normalize_date,
    apply_rename_column,
    apply_replace_null,
    apply_trim,
    apply_validate_email,
    apply_validate_not_null,
    apply_validate_phone,
    apply_validate_range,
    compute_null_and_empty_stats,
)
from app.transformations.rule_types import SUPPORTED_RULE_TYPES, TransformationRuleSpec
from app.transformations.schema_enforcer import _quote_col, enforce_column_type

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RejectedRecordPayload:
    """Single rejected record metadata captured from Spark evaluation."""

    bronze_record_id: Optional[str]
    failed_column: Optional[str]
    failed_rule: str
    rejection_reason: str
    original_record: dict[str, Any]
    rejected_at: datetime


@dataclass(slots=True)
class TransformationExecutionResult:
    """Reconciled metrics, schema, staging table, and rejected payloads from Spark."""

    run_id: uuid.UUID
    source_snapshot_id: Optional[str]
    input_records: int
    processed_records: int
    rejected_records: int
    duplicates_detected: int
    duplicates_removed: int
    nulls_detected: int
    type_conversion_failures: int
    validation_failures: int
    warnings_count: int
    empty_rows_detected: int
    duration_ms: int
    column_metrics: dict[str, Any]
    output_schema_json: dict[str, Any]
    staged_valid_table: Optional[str]
    rejected_items: list[RejectedRecordPayload] = field(default_factory=list)


class TransformationEngine:
    """Executes configurable PySpark transformations against Bronze Apache Iceberg tables."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spark_manager: Optional[SparkSessionManager] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._spark_manager = spark_manager or spark_session_manager

    def execute_transformation(
        self,
        *,
        run_id: uuid.UUID,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        bronze_catalog: str,
        bronze_namespace: str,
        bronze_table_name: str,
        rules: list[TransformationRuleSpec],
        schema_targets: Optional[dict[str, Any]] = None,
        expected_columns: Optional[list[str]] = None,
        strict_columns: bool = False,
        duplicate_check_keys: Optional[list[str]] = None,
        persist_staging: bool = True,
        max_rejected_collect: int = 5000,
    ) -> tuple[TransformationExecutionResult, DataFrame, DataFrame]:
        """
        Read Bronze Iceberg table, apply ordered rules + schema enforcement, and return:
        `(TransformationExecutionResult, valid_df, rejected_df)`.
        """
        start_perf = time.perf_counter()
        spark = self._spark_manager.get_or_create()

        ctx: BronzeReadContext = read_bronze_table_for_transformation(
            spark=spark,
            catalog_name=bronze_catalog,
            namespace=bronze_namespace,
            table_name=bronze_table_name,
            expected_columns=expected_columns,
            strict_columns=strict_columns,
        )

        df = ctx.df
        business_cols = list(ctx.business_columns)

        # Preserve complete untouched original record JSON before transformations mutate columns
        if business_cols:
            raw_struct = F.struct(*[F.col(_quote_col(c)) for c in business_cols])
            df = df.withColumn("_lhx_raw_json", F.to_json(raw_struct))
        else:
            df = df.withColumn("_lhx_raw_json", F.lit("{}"))

        # Initialize structured Spark audit columns
        df = (
            df.withColumn(
                "_lhx_reject_reasons",
                F.expr("cast(array() as array<struct<rule:string,column:string,reason:string>>)"),
            )
            .withColumn("_lhx_warn_count", F.lit(0).cast("bigint"))
            .withColumn("_lhx_type_fail_count", F.lit(0).cast("bigint"))
            .withColumn("_lhx_val_fail_count", F.lit(0).cast("bigint"))
        )

        # Real Spark-aggregated baseline null and empty-row telemetry
        nulls_detected, empty_rows_detected, per_col_nulls = compute_null_and_empty_stats(
            df, business_cols
        )

        sorted_rules = sorted(
            [r for r in rules if r.enabled],
            key=lambda item: (item.execution_order, item.name),
        )

        duplicates_detected = 0
        duplicates_removed = 0
        explicitly_cast_cols: set[str] = set()
        current_business_cols = list(business_cols)
        column_warnings: list[str] = []

        if ctx.missing_columns:
            column_warnings.append(
                f"Missing expected columns backfilled as NULL: {', '.join(ctx.missing_columns)}"
            )
        if ctx.unexpected_columns:
            column_warnings.append(
                f"Unexpected extra source columns retained: {', '.join(ctx.unexpected_columns)}"
            )

        for rule in sorted_rules:
            rtype = rule.transformation_type.strip().lower()
            if rtype not in SUPPORTED_RULE_TYPES:
                raise SparkProcessingError(
                    f"Unsupported transformation rule type '{rule.transformation_type}'.",
                    code="unsupported_rule_type",
                    status_code=422,
                )

            cfg = rule.configuration or {}
            col = rule.column_name
            on_error = str(cfg.get("on_error", "reject"))

            if rtype == "trim" and col:
                df = apply_trim(
                    df,
                    column_name=col,
                    empty_to_null=bool(cfg.get("empty_to_null", False)),
                )
            elif rtype == "replace_null" and col:
                df = apply_replace_null(
                    df,
                    column_name=col,
                    default_value=cfg.get("default_value"),
                    treat_empty_as_null=bool(cfg.get("treat_empty_as_null", True)),
                )
            elif rtype == "cast_type" and col:
                target_type = str(cfg.get("target_type", "string"))
                df = enforce_column_type(
                    df,
                    column_name=col,
                    target_type=target_type,
                    rule_name=rule.name,
                    on_error=on_error,
                    date_formats=cfg.get("formats"),
                )
                explicitly_cast_cols.add(col)
            elif rtype == "normalize_date" and col:
                df = apply_normalize_date(
                    df,
                    column_name=col,
                    target_type=str(cfg.get("target_type", "date")),
                    formats=cfg.get("formats"),
                    output_format=cfg.get("output_format"),
                    rule_name=rule.name,
                    on_error=on_error,
                )
                explicitly_cast_cols.add(col)
            elif rtype == "validate_email" and col:
                df = apply_validate_email(
                    df,
                    column_name=col,
                    normalize_lowercase=bool(cfg.get("normalize_lowercase", True)),
                    allow_null=bool(cfg.get("allow_null", True)),
                    rule_name=rule.name,
                    on_error=on_error,
                )
            elif rtype == "validate_phone" and col:
                df = apply_validate_phone(
                    df,
                    column_name=col,
                    normalize=bool(cfg.get("normalize", True)),
                    allow_null=bool(cfg.get("allow_null", True)),
                    rule_name=rule.name,
                    on_error=on_error,
                )
            elif rtype == "validate_range" and col:
                df = apply_validate_range(
                    df,
                    column_name=col,
                    min_value=cfg.get("min_value"),
                    max_value=cfg.get("max_value"),
                    allow_null=bool(cfg.get("allow_null", True)),
                    rule_name=rule.name,
                    on_error=on_error,
                )
            elif rtype == "validate_not_null" and col:
                df = apply_validate_not_null(
                    df,
                    column_name=col,
                    treat_empty_as_null=bool(cfg.get("treat_empty_as_null", True)),
                    rule_name=rule.name,
                    on_error=on_error,
                )
            elif rtype == "validate_columns":
                req_cols = [str(c) for c in cfg.get("required_columns", [])]
                missing_req = [c for c in req_cols if c not in current_business_cols]
                if missing_req and bool(cfg.get("strict", False)):
                    raise SparkProcessingError(
                        f"Missing required column(s) for rule '{rule.name}': {', '.join(missing_req)}",
                        code="missing_required_columns",
                        status_code=422,
                    )
                if missing_req:
                    column_warnings.append(
                        f"Rule '{rule.name}' missing columns: {', '.join(missing_req)}"
                    )
            elif rtype == "drop_empty_rows":
                df = apply_drop_empty_rows(
                    df,
                    business_cols=current_business_cols,
                    rule_name=rule.name,
                    on_error=str(cfg.get("on_error", "reject")),
                )
            elif rtype == "rename_column" and col:
                new_name = str(cfg.get("new_name", "")).strip()
                df = apply_rename_column(df, old_name=col, new_name=new_name)
                if col in current_business_cols and new_name:
                    current_business_cols = [
                        new_name if c == col else c for c in current_business_cols
                    ]
            elif rtype == "drop_columns":
                cols_to_drop = [str(c) for c in cfg.get("columns", [])]
                if col:
                    cols_to_drop.append(col)
                df = apply_drop_columns(df, columns=cols_to_drop)
                current_business_cols = [
                    c for c in current_business_cols if c not in set(cols_to_drop)
                ]
            elif rtype == "deduplicate":
                keys = [str(k) for k in cfg.get("business_keys", [])]
                if not keys and col:
                    keys = [col]
                mode = str(cfg.get("mode", "remove"))
                df, d_det, d_rem = apply_deduplicate(
                    df,
                    business_keys=keys,
                    mode=mode,
                    rule_name=rule.name,
                )
                duplicates_detected += d_det
                duplicates_removed += d_rem

        # Apply schema_targets for columns not already cast by an explicit rule
        if schema_targets:
            for target_col, target_spec in schema_targets.items():
                if target_col in explicitly_cast_cols or target_col not in df.columns:
                    continue
                if isinstance(target_spec, dict):
                    t_type = str(target_spec.get("target_type", "string"))
                    t_err = str(target_spec.get("on_error", "reject"))
                    t_fmts = target_spec.get("formats")
                else:
                    t_type = str(target_spec)
                    t_err = "reject"
                    t_fmts = None
                df = enforce_column_type(
                    df,
                    column_name=target_col,
                    target_type=t_type,
                    rule_name=f"schema_enforce_{target_col}",
                    on_error=t_err,
                    date_formats=t_fmts,
                )

        # Detection-only duplicate check if keys provided without an explicit deduplicate rule
        if duplicate_check_keys and not any(
            r.transformation_type.strip().lower() == "deduplicate" for r in sorted_rules
        ):
            _, det_only, _ = apply_deduplicate(
                df,
                business_keys=duplicate_check_keys,
                mode="retain",
                rule_name="duplicate_detection",
            )
            duplicates_detected += det_only

        # Aggregate exact Spark transformation metrics
        agg_metrics = df.agg(
            F.count(F.lit(1)).alias("remaining_count"),
            F.sum(F.when(F.size("_lhx_reject_reasons") == 0, F.lit(1)).otherwise(F.lit(0))).alias("valid_count"),
            F.sum(F.when(F.size("_lhx_reject_reasons") > 0, F.lit(1)).otherwise(F.lit(0))).alias("rejected_count"),
            F.coalesce(F.sum("_lhx_type_fail_count"), F.lit(0)).alias("type_fails"),
            F.coalesce(F.sum("_lhx_val_fail_count"), F.lit(0)).alias("val_fails"),
            F.coalesce(F.sum("_lhx_warn_count"), F.lit(0)).alias("warn_cnt"),
        ).collect()[0]

        valid_count = int(agg_metrics["valid_count"] or 0)
        rejected_count = int(agg_metrics["rejected_count"] or 0)
        type_failures = int(agg_metrics["type_fails"] or 0)
        val_failures = int(agg_metrics["val_fails"] or 0)
        warnings_count = int(agg_metrics["warn_cnt"] or 0) + len(column_warnings)
        input_records = ctx.bronze_row_count

        helper_cols = [
            "_lhx_raw_json",
            "_lhx_reject_reasons",
            "_lhx_warn_count",
            "_lhx_type_fail_count",
            "_lhx_val_fail_count",
        ]
        now_ts = F.current_timestamp()

        valid_df = (
            df.filter(F.size("_lhx_reject_reasons") == 0)
            .drop(*helper_cols)
            .withColumn("_lhx_transformation_run_id", F.lit(str(run_id)))
            .withColumn("_lhx_processed_at", now_ts)
            .withColumn("_lhx_source_snapshot_id", F.lit(ctx.snapshot_id or ""))
        )

        rejected_df = df.filter(F.size("_lhx_reject_reasons") > 0).select(
            F.col("_lhx_record_id").alias("bronze_record_id"),
            F.col("_lhx_dataset_id").alias("dataset_id"),
            F.col("_lhx_workspace_id").alias("workspace_id"),
            F.lit(str(run_id)).alias("transformation_run_id"),
            F.col("_lhx_reject_reasons")[0]["column"].alias("failed_column"),
            F.col("_lhx_reject_reasons")[0]["rule"].alias("failed_rule"),
            F.concat_ws("; ", F.expr("transform(_lhx_reject_reasons, x -> x.reason)")).alias(
                "rejection_reason"
            ),
            F.col("_lhx_raw_json").alias("original_record_json"),
            now_ts.alias("rejected_at"),
        )

        staged_full_table: Optional[str] = None
        if persist_staging:
            staged_full_table = self._write_staging_table(
                spark=spark,
                catalog_name=bronze_catalog,
                run_id=run_id,
                valid_df=valid_df,
            )

        rejected_items: list[RejectedRecordPayload] = []
        if rejected_count > 0 and max_rejected_collect > 0:
            rows = rejected_df.limit(max_rejected_collect).collect()
            for r in rows:
                try:
                    raw_obj = json.loads(r["original_record_json"] or "{}")
                except json.JSONDecodeError:
                    raw_obj = {"raw": r["original_record_json"]}
                rejected_items.append(
                    RejectedRecordPayload(
                        bronze_record_id=r["bronze_record_id"],
                        failed_column=r["failed_column"] or None,
                        failed_rule=str(r["failed_rule"] or "validation"),
                        rejection_reason=str(r["rejection_reason"] or "Validation failed"),
                        original_record=raw_obj,
                        rejected_at=r["rejected_at"]
                        if isinstance(r["rejected_at"], datetime)
                        else datetime.now(timezone.utc),
                    )
                )

        duration_ms = max(0, int((time.perf_counter() - start_perf) * 1000))
        column_metrics: dict[str, Any] = {
            "nulls_per_column": per_col_nulls,
            "missing_columns": ctx.missing_columns,
            "unexpected_columns": ctx.unexpected_columns,
            "warnings": column_warnings,
            "reconciliation": {
                "input_records": input_records,
                "processed_records": valid_count,
                "rejected_records": rejected_count,
                "duplicates_removed": duplicates_removed,
                "balanced": input_records == (valid_count + rejected_count + duplicates_removed),
            },
        }

        result = TransformationExecutionResult(
            run_id=run_id,
            source_snapshot_id=ctx.snapshot_id,
            input_records=input_records,
            processed_records=valid_count,
            rejected_records=rejected_count,
            duplicates_detected=duplicates_detected,
            duplicates_removed=duplicates_removed,
            nulls_detected=nulls_detected,
            type_conversion_failures=type_failures,
            validation_failures=val_failures,
            warnings_count=warnings_count,
            empty_rows_detected=empty_rows_detected,
            duration_ms=duration_ms,
            column_metrics=column_metrics,
            output_schema_json=spark_schema_to_json(valid_df.schema),
            staged_valid_table=staged_full_table,
            rejected_items=rejected_items,
        )
        return result, valid_df, rejected_df

    def _write_staging_table(
        self,
        *,
        spark: SparkSession,
        catalog_name: str,
        run_id: uuid.UUID,
        valid_df: DataFrame,
    ) -> str:
        """Write transformed valid records to an Iceberg staging table for preview & Silver promotion."""
        ns = self._settings.transformation_staging_namespace
        tbl = f"stage_{run_id.hex}"
        full_name = format_full_table_name(catalog_name, ns, tbl)
        ensure_namespace(spark, catalog_name, ns)
        (
            valid_df.writeTo(full_name)
            .tableProperty("format-version", "2")
            .tableProperty("write.spark.accept-any-schema", "true")
            .createOrReplace()
        )
        return full_name

    def preview_transformed_table(
        self,
        *,
        staged_table_name: str,
        limit: int,
        offset: int = 0,
    ) -> tuple[list[str], list[dict[str, Any]], int]:
        """Read a bounded preview of transformed valid records from Spark/Iceberg staging."""
        spark = self._spark_manager.get_or_create()
        if not spark.catalog.tableExists(staged_table_name):
            raise SparkProcessingError(
                f"Transformed staging table '{staged_table_name}' does not exist.",
                code="transformation_output_missing",
                status_code=404,
            )
        df = spark.table(staged_table_name)
        total = df.count()
        cols = list(df.columns)
        ordered = df.orderBy(F.col("_lhx_record_id").asc())
        collected = ordered.limit(offset + limit).collect()[offset:]
        return cols, [convert_spark_value(r) for r in collected], total
