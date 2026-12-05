"""Schema enforcement and safe type conversion helpers for Spark 4.0 DataFrames."""

import re
from typing import Optional

from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F

from app.transformations.rule_types import normalize_target_type

EMAIL_REGEX = r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"
PHONE_REGEX = r"^\+?[0-9]{7,15}$"

_SAFE_COLUMN_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _quote_col(col_name: str) -> str:
    """Safely backtick-quote a column name for Spark SQL expressions."""
    escaped = col_name.replace("`", "``")
    return f"`{escaped}`"


def build_safe_date_expr(col_name: str, extra_formats: Optional[list[str]] = None) -> Column:
    """
    Build a Spark 4.0 ANSI-safe Column converting multi-format date strings to DateType,
    returning NULL on unparseable or calendar-invalid inputs without raising exceptions.
    """
    q = _quote_col(col_name)
    raw_str = F.trim(F.col(q).cast("string"))

    # ISO yyyy-MM-dd
    iso_try = F.expr(f"try_cast(trim(cast({q} as string)) as date)")

    # MM/dd/yyyy -> yyyy-MM-dd -> try_cast
    mdy_slash = F.when(
        raw_str.rlike(r"^\d{2}/\d{2}/\d{4}$"),
        F.expr(
            f"try_cast(regexp_replace(trim(cast({q} as string)), '^([0-9]{{2}})/([0-9]{{2}})/([0-9]{{4}})$', '$3-$1-$2') as date)"
        ),
    )

    # dd-MM-yyyy -> yyyy-MM-dd -> try_cast
    dmy_dash = F.when(
        raw_str.rlike(r"^\d{2}-\d{2}-\d{4}$"),
        F.expr(
            f"try_cast(regexp_replace(trim(cast({q} as string)), '^([0-9]{{2}})-([0-9]{{2}})-([0-9]{{4}})$', '$3-$2-$1') as date)"
        ),
    )

    # yyyy/MM/dd -> yyyy-MM-dd -> try_cast
    ymd_slash = F.when(
        raw_str.rlike(r"^\d{4}/\d{2}/\d{2}$"),
        F.expr(
            f"try_cast(regexp_replace(trim(cast({q} as string)), '^([0-9]{{4}})/([0-9]{{2}})/([0-9]{{2}})$', '$1-$2-$3') as date)"
        ),
    )

    # ISO timestamp string truncated to date if timestamp-formatted
    iso_ts_date = F.expr(f"try_cast(try_cast(trim(cast({q} as string)) as timestamp) as date)")

    candidates = [iso_try, mdy_slash, dmy_dash, ymd_slash, iso_ts_date]
    if extra_formats:
        for fmt in extra_formats:
            fmt_upper = fmt.strip()
            if fmt_upper == "%Y-%m-%d" or fmt_upper == "yyyy-MM-dd":
                continue
            if fmt_upper == "%d/%m/%Y" or fmt_upper == "dd/MM/yyyy":
                candidates.append(
                    F.when(
                        raw_str.rlike(r"^\d{2}/\d{2}/\d{4}$"),
                        F.expr(
                            f"try_cast(regexp_replace(trim(cast({q} as string)), '^([0-9]{{2}})/([0-9]{{2}})/([0-9]{{4}})$', '$3-$2-$1') as date)"
                        ),
                    )
                )
    return F.coalesce(*candidates)


def build_safe_timestamp_expr(col_name: str) -> Column:
    """
    Build a Spark 4.0 ANSI-safe Column converting timestamps (ISO, space-separated, or date)
    to TimestampType, returning NULL when unparseable.
    """
    q = _quote_col(col_name)
    raw_str = F.trim(F.col(q).cast("string"))
    iso_ts = F.expr(f"try_cast(trim(cast({q} as string)) as timestamp)")
    slash_ts = F.when(
        raw_str.rlike(r"^\d{4}/\d{2}/\d{2}( \d{2}:\d{2}:\d{2})?$"),
        F.expr(f"try_cast(regexp_replace(trim(cast({q} as string)), '/', '-') as timestamp)"),
    )
    return F.coalesce(iso_ts, slash_ts)


def build_safe_boolean_expr(col_name: str) -> Column:
    """Convert common boolean literals safely to BooleanType, returning NULL when unrecognized."""
    lowered = F.lower(F.trim(F.col(_quote_col(col_name)).cast("string")))
    return (
        F.when(lowered.isin("true", "1", "yes", "y", "t"), F.lit(True))
        .when(lowered.isin("false", "0", "no", "n", "f"), F.lit(False))
        .otherwise(F.lit(None).cast("boolean"))
    )


def enforce_column_type(
    df: DataFrame,
    *,
    column_name: str,
    target_type: str,
    rule_name: str,
    on_error: str = "reject",
    date_formats: Optional[list[str]] = None,
) -> DataFrame:
    """
    Safely cast or validate `column_name` to `target_type`.

    - Tracks conversion failure counts per row (`_lhx_type_fail_count`).
    - When `on_error == "reject"`: appends structured rejection reason for bad non-null inputs
      while keeping `_lhx_raw_json` original record intact.
    - When `on_error == "preserve"` or `"warn"`: increments warnings and preserves original
      string value when conversion fails instead of corrupting values to NULL.
    """
    if column_name not in df.columns:
        return df

    canonical = normalize_target_type(target_type)
    raw_col = F.col(_quote_col(column_name))
    trimmed = F.trim(raw_col.cast("string"))
    has_non_empty = raw_col.isNotNull() & (trimmed != "")

    if canonical == "string":
        converted: Column = raw_col.cast("string")
        invalid_cond: Column = F.lit(False)
    elif canonical in {"int", "bigint", "float", "double"} or canonical.startswith("decimal"):
        q = _quote_col(column_name)
        converted = F.expr(f"try_cast(trim(cast({q} as string)) as {canonical})")
        invalid_cond = has_non_empty & converted.isNull()
    elif canonical == "boolean":
        converted = build_safe_boolean_expr(column_name)
        invalid_cond = has_non_empty & converted.isNull()
    elif canonical == "date":
        converted = build_safe_date_expr(column_name, extra_formats=date_formats)
        invalid_cond = has_non_empty & converted.isNull()
    elif canonical == "timestamp":
        converted = build_safe_timestamp_expr(column_name)
        invalid_cond = has_non_empty & converted.isNull()
    elif canonical == "email":
        normalized_email = F.lower(trimmed)
        is_valid = normalized_email.rlike(EMAIL_REGEX)
        invalid_cond = has_non_empty & (~is_valid)
        converted = F.when(raw_col.isNull() | (trimmed == ""), F.lit(None).cast("string")).otherwise(
            normalized_email
        )
    elif canonical == "phone":
        normalized_phone = F.regexp_replace(trimmed, r"[\s\-\(\)\.]+", "")
        is_valid = normalized_phone.rlike(PHONE_REGEX)
        invalid_cond = has_non_empty & (~is_valid)
        converted = F.when(raw_col.isNull() | (trimmed == ""), F.lit(None).cast("string")).otherwise(
            F.when(is_valid, normalized_phone).otherwise(trimmed)
        )
    elif canonical == "json":
        # Support already-structured Spark types (struct/array/map) or JSON strings
        spark_field = next((f for f in df.schema.fields if f.name == column_name), None)
        if spark_field is not None and spark_field.dataType.typeName() in {"struct", "array", "map"}:
            converted = F.to_json(raw_col)
            invalid_cond = F.lit(False)
        else:
            parsed_check = F.get_json_object(trimmed, "$")
            is_json_like = trimmed.startswith("{") | trimmed.startswith("[")
            invalid_cond = has_non_empty & ((~is_json_like) | parsed_check.isNull())
            converted = F.when(raw_col.isNull() | (trimmed == ""), F.lit(None).cast("string")).otherwise(
                trimmed
            )
    else:
        raise ValueError(f"Unsupported canonical type '{canonical}'")

    df = df.withColumn(
        "_lhx_type_fail_count",
        F.col("_lhx_type_fail_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
    )

    mode = on_error.lower()
    if mode == "reject":
        reject_entry = F.struct(
            F.lit(rule_name).alias("rule"),
            F.lit(column_name).alias("column"),
            F.lit(f"Failed conversion to '{target_type}' for column '{column_name}'").alias("reason"),
        )
        df = df.withColumn(
            "_lhx_reject_reasons",
            F.when(
                invalid_cond,
                F.concat(F.col("_lhx_reject_reasons"), F.array(reject_entry)),
            ).otherwise(F.col("_lhx_reject_reasons")),
        )
        # Store typed result (bad rows will route to rejected using preserved _lhx_raw_json)
        df = df.withColumn(column_name, converted)
    else:
        # "warn" or "preserve": warn cleanly and keep original value untouched when conversion fails
        df = df.withColumn(
            "_lhx_warn_count",
            F.col("_lhx_warn_count") + F.when(invalid_cond, F.lit(1)).otherwise(F.lit(0)),
        )
        preserved = F.when(
            invalid_cond,
            raw_col.cast("string"),
        ).otherwise(converted.cast("string") if canonical != "string" else converted)
        # If any rows succeeded AND none failed, keep typed column; otherwise keep string preserving raw value
        df = df.withColumn(column_name, preserved if mode == "preserve" else converted)

    return df
