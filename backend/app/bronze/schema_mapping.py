"""Schema mapping helpers between Phase 2 inferred metadata and Spark/Iceberg schemas."""

from typing import Any

from pyspark.sql.types import (
    BooleanType,
    DataType,
    DateType,
    DecimalType,
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

INFERRED_TO_SPARK_TYPE_NAME: dict[str, str] = {
    "String": "string",
    "Integer": "bigint",
    "Decimal": "decimal(38,10)",
    "Boolean": "boolean",
    "Date": "date",
    "DateTime": "timestamp",
    "Email": "string",
    "Phone": "string",
    "Null": "string",
    "JSON/Object": "string",
}


def map_inferred_type_to_spark_type(inferred_type: str) -> DataType:
    """Map Phase 2 schema detector type names to conservative Spark SQL DataTypes."""
    mapping: dict[str, DataType] = {
        "Integer": LongType(),
        "Decimal": DecimalType(38, 10),
        "Boolean": BooleanType(),
        "Date": DateType(),
        "DateTime": TimestampType(),
    }
    return mapping.get(inferred_type, StringType())


def build_spark_schema_from_metadata(schema_metadata: dict[str, Any]) -> StructType:
    """Build a reference Spark StructType from Phase 2 schema_metadata."""
    fields: list[StructField] = []
    for col in schema_metadata.get("columns", []):
        name = str(col.get("name", "col"))
        inferred = str(col.get("inferred_type", "String"))
        fields.append(
            StructField(
                name=name,
                dataType=map_inferred_type_to_spark_type(inferred),
                nullable=True,
            )
        )
    return StructType(fields)


def spark_schema_to_json(schema: StructType) -> dict[str, Any]:
    """Serialize a Spark StructType into JSON-storable Bronze table schema metadata."""
    return {
        "type": "struct",
        "fields": [
            {
                "name": field.name,
                "type": field.dataType.simpleString(),
                "nullable": field.nullable,
                "is_technical": field.name.startswith("_lhx_"),
            }
            for field in schema.fields
        ],
    }
