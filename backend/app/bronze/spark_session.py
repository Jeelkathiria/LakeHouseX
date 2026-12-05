"""Managed SparkSession lifecycle configured for Apache Iceberg and MinIO S3FileIO."""

import logging
import os
import threading
from typing import Optional

from pyspark.sql import SparkSession

from app.bronze.iceberg_catalog import build_iceberg_catalog_configs
from app.core.config import Settings, get_settings
from app.core.exceptions import SparkProcessingError

logger = logging.getLogger(__name__)

# JVM module opens needed for Java 17/21/22 compatibility with Spark 4.0 / Arrow / Iceberg
_JVM_OPENS = (
    "--add-opens=java.base/java.lang=ALL-UNNAMED "
    "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED "
    "--add-opens=java.base/java.lang.reflect=ALL-UNNAMED "
    "--add-opens=java.base/java.io=ALL-UNNAMED "
    "--add-opens=java.base/java.net=ALL-UNNAMED "
    "--add-opens=java.base/java.nio=ALL-UNNAMED "
    "--add-opens=java.base/java.util=ALL-UNNAMED "
    "--add-opens=java.base/java.util.concurrent=ALL-UNNAMED "
    "--add-opens=java.base/java.util.concurrent.atomic=ALL-UNNAMED "
    "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED "
    "--add-opens=java.base/sun.nio.cs=ALL-UNNAMED "
    "--add-opens=java.security.jgss/sun.security.krb5=ALL-UNNAMED"
)


def build_spark_conf(settings: Settings) -> dict[str, str]:
    """Build complete Spark configuration dictionary for Bronze Iceberg processing."""
    conf: dict[str, str] = {
        "spark.app.name": settings.spark_app_name,
        "spark.sql.session.timeZone": "UTC",
    }
    if not (settings.spark_connect_url and settings.spark_connect_url.strip()):
        conf.update(
            {
                "spark.master": settings.spark_master,
                "spark.driver.memory": settings.spark_driver_memory,
                "spark.jars.packages": settings.spark_jars_packages,
                "spark.driver.extraJavaOptions": _JVM_OPENS,
                "spark.executor.extraJavaOptions": _JVM_OPENS,
                "spark.ui.enabled": "false",
            }
        )
        conf.update(build_iceberg_catalog_configs(settings))
    return conf


class SparkSessionManager:
    """Thread-safe SparkSession lifecycle manager (Spark Connect or local Spark)."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()
        self._lock = threading.Lock()
        self._spark: Optional[SparkSession] = None

    @property
    def is_remote_mode(self) -> bool:
        """Return True when configured to use Spark Connect instead of local JVM."""
        return bool(self._settings.spark_connect_url and self._settings.spark_connect_url.strip())

    def _is_session_active(self, spark: SparkSession) -> bool:
        """Verify an existing local or Spark Connect session is still usable."""
        try:
            if self.is_remote_mode:
                spark.sql("SELECT 1").collect()
                return True
            return not spark.sparkContext._jsc.sc().isStopped()
        except Exception:  # noqa: BLE001
            return False

    def get_or_create(self) -> SparkSession:
        """Return an active SparkSession configured for Iceberg S3FileIO."""
        with self._lock:
            if self._spark is not None:
                if self._is_session_active(self._spark):
                    return self._spark
                self._spark = None

            if not self._settings.minio_access_key or not self._settings.minio_secret_key:
                raise SparkProcessingError(
                    "MinIO credentials are required to initialize Iceberg S3FileIO.",
                    code="storage_not_configured",
                    status_code=503,
                )

            try:
                if self.is_remote_mode:
                    connect_url = str(self._settings.spark_connect_url).strip()
                    self._spark = (
                        SparkSession.builder.remote(connect_url)
                        .config("spark.sql.session.timeZone", "UTC")
                        .getOrCreate()
                    )
                    logger.info(
                        "Connected to Spark Connect (%s) with Iceberg catalog '%s'",
                        self._spark.version,
                        self._settings.iceberg_catalog_name,
                    )
                    return self._spark

                # Local Spark mode: ensure AWS SDK v2 region env fallback is populated for S3FileIO
                os.environ.setdefault("AWS_REGION", self._settings.iceberg_s3_region)

                builder = SparkSession.builder
                for key, value in build_spark_conf(self._settings).items():
                    builder = builder.config(key, value)

                self._spark = builder.getOrCreate()
                self._spark.sparkContext.setLogLevel("WARN")
                logger.info(
                    "Initialized local SparkSession (%s) with Iceberg catalog '%s'",
                    self._spark.version,
                    self._settings.iceberg_catalog_name,
                )
                return self._spark
            except SparkProcessingError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed to initialize SparkSession: %s", exc.__class__.__name__)
                raise SparkProcessingError(
                    "Unable to initialize Apache Spark session for Bronze processing.",
                    status_code=503,
                ) from exc

    def stop(self) -> None:
        """Stop active SparkSession cleanly on shutdown."""
        with self._lock:
            if self._spark is not None:
                try:
                    self._spark.stop()
                    logger.info("Stopped SparkSession cleanly.")
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Error stopping SparkSession: %s", exc.__class__.__name__)
                finally:
                    self._spark = None


spark_session_manager = SparkSessionManager()
