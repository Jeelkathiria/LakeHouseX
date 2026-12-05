"""Reusable PySpark DataFrame cleaning and validation operations for Phase 4."""

from typing import Any, Optional

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

from app.transformations.schema_enforcer import (
    EMAIL_REGEX,
    PHONE_REGEX,
    _quote_col,
    build_safe_date_expr,
    build_safe_timestamp_expr,
)


def _append_reject_reason(
    df: DataFrame,
    *,
    condition: Column,
    rule_name: str,
    column_name: Optional[str],
    reason: str,
) -> DataFrame:
    """Append a structured rejection entry to `_lhx_reject_reasons` when `condition` is true."""
    entry = F.struct(
        F.lit(rule_name).alias("rule"),
        F.lit(column_name or "").alias("column"),
        F.lit(reason).alias("reason"),
    )
    return df.withColumn(
        "_lhx_reject_reasons",
        F.when(condition, F.concat(F.col("_lhx_reject_reasons"), F.array(entry))).otherwise(
            F.col("_lhx_reject_reasons")
        ),
    )


def _apply_validation_outcome(
    df: DataFrame,
    *,
    invalid_cond: Column,
    rule_name: str,
    column_name: Optional[str],
    reason: str,
    on_error: str,
) -> DataFrame:
    """Record validation failure metric and either reject row or record a non-fatal warning."""
    df = df.withColumn(
        "_lhx_val_fail_count",
        F.col("_lhx_val_fail_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
    )
    if on_error.lower() == "warn":
        return df.withColumn(
            "_lhx_warn_count",
            F.col("_lhx_warn_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
        )
    return _append_reject_reason(
        df,
        condition=invalid_cond,
        rule_name=rule_name,
        column_name=column_name,
        reason=reason,
    )


def compute_null_and_empty_stats(
    df: DataFrame,
    business_cols: list[str],
) -> tuple[int, int, dict[str, int]]:
    """
    Compute actual Spark-aggregated null/empty cell counts per business column
    and total completely empty rows.
    """
    if not business_cols:
        return 0, 0, {}

    null_exprs: list[Column] = []
    empty_row_cond: Optional[Column] = None

    for idx, col_name in enumerate(business_cols):
        q = _quote_col(col_name)
        col_ref = F.col(q)
        is_null_or_blank = col_ref.isNull() | (F.trim(col_ref.cast("string")) == "")
        null_exprs.append(F.sum(F.when(is_null_or_blank, F.lit(1)).otherwise(F.lit(0))).alias(f"__null_{idx}"))
        empty_row_cond = is_null_or_blank if empty_row_cond is None else (empty_row_cond & is_null_or_blank)

    assert empty_row_cond is not None
    null_exprs.append(F.sum(F.when(empty_row_cond, F.lit(1)).otherwise(F.lit(0))).alias("__empty_rows"))

    agg_row = df.agg(*null_exprs).collect()[0]
    per_col: dict[str, int] = {}
    total_nulls = 0
    for idx, col_name in enumerate(business_cols):
        cnt = int(agg_row[f"__null_{idx}"] or 0)
        per_col[col_name] = cnt
        total_nulls += cnt
    empty_rows = int(agg_row["__empty_rows"] or 0)
    return total_nulls, empty_rows, per_col


def apply_trim(
    df: DataFrame,
    *,
    column_name: str,
    empty_to_null: bool = False,
) -> DataFrame:
    """Trim leading and trailing whitespace on string-convertible column while preserving NULL."""
    if column_name not in df.columns:
        return df
    c = F.col(_quote_col(column_name))
    trimmed = F.trim(c.cast("string"))
    if empty_to_null:
        updated = F.when(c.isNull() | (trimmed == ""), F.lit(None).cast("string")).otherwise(trimmed)
    else:
        updated = F.when(c.isNull(), F.lit(None).cast("string")).otherwise(trimmed)
    return df.withColumn(column_name, updated)


def apply_replace_null(
    df: DataFrame,
    *,
    column_name: str,
    default_value: Any,
    treat_empty_as_null: bool = True,
) -> DataFrame:
    """Replace NULL (and optionally blank strings) with configured default value."""
    if column_name not in df.columns:
        return df
    c = F.col(_quote_col(column_name))
    cond = c.isNull()
    if treat_empty_as_null:
        cond = cond | (F.trim(c.cast("string")) == "")
    return df.withColumn(column_name, F.when(cond, F.lit(default_value)).otherwise(c))


def apply_normalize_date(
    df: DataFrame,
    *,
    column_name: str,
    target_type: str = "date",
    formats: Optional[list[str]] = None,
    output_format: Optional[str] = None,
    rule_name: str = "normalize_date",
    on_error: str = "reject",
) -> DataFrame:
    """Normalize date/timestamp strings safely without crashing on invalid calendar dates."""
    if column_name not in df.columns:
        return df
    c = F.col(_quote_col(column_name))
    trimmed = F.trim(c.cast("string"))
    has_non_empty = c.isNotNull() & (trimmed != "")

    if target_type.lower() in {"timestamp", "datetime"}:
        parsed = build_safe_timestamp_expr(column_name)
    else:
        parsed = build_safe_date_expr(column_name, extra_formats=formats)

    invalid_cond = has_non_empty & parsed.isNull()
    df = df.withColumn(
        "_lhx_type_fail_count",
        F.col("_lhx_type_fail_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
    )

    formatted = F.date_format(parsed, output_format) if output_format else parsed
    if on_error.lower() == "warn":
        df = df.withColumn(
            "_lhx_warn_count",
            F.col("_lhx_warn_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
        )
        return df.withColumn(
            column_name,
            F.when(invalid_cond, c.cast("string")).otherwise(formatted.cast("string") if output_format else parsed),
        )

    if on_error.lower() == "preserve":
        df = df.withColumn(
            "_lhx_warn_count",
            F.col("_lhx_warn_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
        )
        return df.withColumn(
            column_name,
            F.when(invalid_cond, c.cast("string")).otherwise(formatted.cast("string")),
        )

    df = _append_reject_reason(
        df,
        condition=invalid_cond,
        rule_name=rule_name,
        column_name=column_name,
        reason=f"Invalid {target_type} format in column '{column_name}'",
    )
    return df.withColumn(column_name, formatted)


def apply_validate_email(
    df: DataFrame,
    *,
    column_name: str,
    normalize_lowercase: bool = True,
    allow_null: bool = True,
    rule_name: str = "validate_email",
    on_error: str = "reject",
) -> DataFrame:
    """Validate email format (optionally lowercase-trimming valid addresses)."""
    if column_name not in df.columns:
        return df
    c = F.col(_quote_col(column_name))
    trimmed = F.trim(c.cast("string"))
    is_blank = c.isNull() | (trimmed == "")
    candidate = F.lower(trimmed) if normalize_lowercase else trimmed

    invalid_format = (~is_blank) & (~candidate.rlike(EMAIL_REGEX))
    invalid_cond = invalid_format if allow_null else (is_blank | (~candidate.rlike(EMAIL_REGEX)))

    df = _apply_validation_outcome(
        df,
        invalid_cond=invalid_cond,
        rule_name=rule_name,
        column_name=column_name,
        reason=f"Invalid email address in column '{column_name}'",
        on_error=on_error,
    )
    if normalize_lowercase:
        df = df.withColumn(
            column_name,
            F.when(is_blank, F.lit(None).cast("string"))
            .when(~invalid_format, candidate)
            .otherwise(trimmed),
        )
    return df


def apply_validate_phone(
    df: DataFrame,
    *,
    column_name: str,
    normalize: bool = True,
    allow_null: bool = True,
    rule_name: str = "validate_phone",
    on_error: str = "reject",
) -> DataFrame:
    """Normalize and validate phone numbers (`^+?[0-9]{7,15}$`)."""
    if column_name not in df.columns:
        return df
    c = F.col(_quote_col(column_name))
    trimmed = F.trim(c.cast("string"))
    is_blank = c.isNull() | (trimmed == "")
    cleaned = F.regexp_replace(trimmed, r"[\s\-\(\)\.]+", "")

    invalid_format = (~is_blank) & (~cleaned.rlike(PHONE_REGEX))
    invalid_cond = invalid_format if allow_null else (is_blank | (~cleaned.rlike(PHONE_REGEX)))

    df = _apply_validation_outcome(
        df,
        invalid_cond=invalid_cond,
        rule_name=rule_name,
        column_name=column_name,
        reason=f"Invalid phone number in column '{column_name}'",
        on_error=on_error,
    )
    if normalize:
        df = df.withColumn(
            column_name,
            F.when(is_blank, F.lit(None).cast("string"))
            .when(~invalid_format, cleaned)
            .otherwise(trimmed),
        )
    return df


def apply_validate_range(
    df: DataFrame,
    *,
    column_name: str,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
    allow_null: bool = True,
    rule_name: str = "validate_range",
    on_error: str = "reject",
) -> DataFrame:
    """Validate numeric column bounds using ANSI-safe `try_cast(... as double)`."""
    if column_name not in df.columns:
        return df
    q = _quote_col(column_name)
    c = F.col(q)
    is_blank = c.isNull() | (F.trim(c.cast("string")) == "")
    num_val = F.expr(f"try_cast(trim(cast({q} as string)) as double)")

    out_of_bounds: Column = (~is_blank) & num_val.isNull()
    if min_value is not None:
        out_of_bounds = out_of_bounds | ((~is_blank) & (num_val < F.lit(float(min_value))))
    if max_value is not None:
        out_of_bounds = out_of_bounds | ((~is_blank) & (num_val > F.lit(float(max_value))))
    if not allow_null:
        out_of_bounds = is_blank | out_of_bounds

    return _apply_validation_outcome(
        df,
        invalid_cond=out_of_bounds,
        rule_name=rule_name,
        column_name=column_name,
        reason=f"Numeric range check failed for column '{column_name}' (min={min_value}, max={max_value})",
        on_error=on_error,
    )


def apply_validate_not_null(
    df: DataFrame,
    *,
    column_name: str,
    treat_empty_as_null: bool = True,
    rule_name: str = "validate_not_null",
    on_error: str = "reject",
) -> DataFrame:
    """Validate that required column is neither NULL nor empty whitespace."""
    if column_name not in df.columns:
        return df
    c = F.col(_quote_col(column_name))
    cond = c.isNull() | (F.trim(c.cast("string")) == "") if treat_empty_as_null else c.isNull()
    return _apply_validation_outcome(
        df,
        invalid_cond=cond,
        rule_name=rule_name,
        column_name=column_name,
        reason=f"Required column '{column_name}' is null or empty",
        on_error=on_error,
    )


def apply_drop_empty_rows(
    df: DataFrame,
    *,
    business_cols: list[str],
    rule_name: str = "drop_empty_rows",
    on_error: str = "reject",
) -> DataFrame:
    """Identify rows where all business columns are NULL/blank and reject or warn."""
    active_cols = [c for c in business_cols if c in df.columns]
    if not active_cols:
        return df

    empty_cond: Optional[Column] = None
    for c_name in active_cols:
        c = F.col(_quote_col(c_name))
        blank = c.isNull() | (F.trim(c.cast("string")) == "")
        empty_cond = blank if empty_cond is None else (empty_cond & blank)

    assert empty_cond is not None
    return _apply_validation_outcome(
        df,
        invalid_cond=empty_cond,
        rule_name=rule_name,
        column_name=None,
        reason="Row contains no non-empty business values",
        on_error=on_error,
    )


def apply_deduplicate(
    df: DataFrame,
    *,
    business_keys: list[str],
    mode: str = "retain",
    rule_name: str = "deduplicate",
) -> tuple[DataFrame, int, int]:
    """
    Detect duplicates by `business_keys` and handle them strictly per `mode`:
    - `retain`: count duplicates without dropping or rejecting any record.
    - `reject`: route duplicate copies (row_number > 1) into rejected records.
    - `remove`: remove duplicate copies (row_number > 1) cleanly from valid output.

    Returns `(df, duplicates_detected, duplicates_removed)`.
    """
    valid_keys = [k for k in business_keys if k in df.columns]
    if not valid_keys:
        return df, 0, 0

    partition_cols = [F.col(_quote_col(k)) for k in valid_keys]
    win = Window.partitionBy(*partition_cols).orderBy(
        F.col("_lhx_ingested_at").desc(),
        F.col("_lhx_record_id").asc(),
    )
    df_with_rn = df.withColumn("_lhx_dup_rn", F.row_number().over(win))
    dup_cond = F.col("_lhx_dup_rn") > 1
    dup_detected = int(df_with_rn.filter(dup_cond).count())

    normalized_mode = (mode or "retain").strip().lower()
    if normalized_mode == "remove":
        cleaned = df_with_rn.filter(~dup_cond).drop("_lhx_dup_rn")
        return cleaned, dup_detected, dup_detected

    if normalized_mode == "reject":
        rejected_marked = _apply_validation_outcome(
            df_with_rn,
            invalid_cond=dup_cond,
            rule_name=rule_name,
            column_name=",".join(valid_keys),
            reason=f"Duplicate business record on key(s): {', '.join(valid_keys)}",
            on_error="reject",
        )
        return rejected_marked.drop("_lhx_dup_rn"), dup_detected, 0

    return df_with_rn.drop("_lhx_dup_rn"), dup_detected, 0


def apply_rename_column(
    df: DataFrame,
    *,
    old_name: str,
    new_name: str,
) -> DataFrame:
    """Safely rename a business column without colliding with `_lhx_*` columns."""
    if not new_name or new_name.startswith("_lhx_"):
        raise ValueError(f"Invalid target column name '{new_name}'. Cannot overwrite `_lhx_*` metadata.")
    if old_name in df.columns and old_name != new_name:
        return df.withColumnRenamed(old_name, new_name)
    return df


def apply_drop_columns(
    df: DataFrame,
    *,
    columns: list[str],
) -> DataFrame:
    """Drop explicitly configured non-technical columns."""
    drop_targets = [c for c in columns if c in df.columns and not c.startswith("_lhx_")]
    if not drop_targets:
        return df
    return df.drop(*drop_targets)
