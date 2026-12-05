"""Tests verifying SQLAlchemy 2.x foundation models and relationships."""

from sqlalchemy.orm import Session

from app.models import (
    Base,
    DataSource,
    Dataset,
    IngestionJob,
    Pipeline,
    PipelineRun,
    QualityResult,
    User,
    Workspace,
    WorkspaceMember,
)


def test_all_expected_tables_registered() -> None:
    """All 9 Phase 1 metadata tables exist on Base.metadata."""
    expected_tables = {
        "users",
        "workspaces",
        "workspace_members",
        "data_sources",
        "datasets",
        "ingestion_jobs",
        "pipelines",
        "pipeline_runs",
        "quality_results",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_model_relationships_and_persistence(db_session: Session) -> None:
    """Verify foreign keys, UUID PKs, and JSONB metadata persistence in isolated test DB."""
    user = User(email="engineer@lakehousex.dev", full_name="Test Engineer")
    workspace = Workspace(name="Default Workspace", description="Isolated test workspace")
    db_session.add_all([user, workspace])
    db_session.flush()

    member = WorkspaceMember(user_id=user.id, workspace_id=workspace.id, role="owner")
    source = DataSource(
        workspace_id=workspace.id,
        name="Orders CSV",
        source_type="csv",
        connection_status="connected",
        configuration={"delimiter": ","},
    )
    db_session.add_all([member, source])
    db_session.flush()

    dataset = Dataset(
        workspace_id=workspace.id,
        source_id=source.id,
        name="orders_raw",
        original_filename="orders_raw.parquet",
        description="Raw orders table",
        file_format="parquet",
        file_size_bytes=2048,
        storage_layer="bronze",
        record_count=100,
        schema_metadata={"columns": [{"name": "order_id", "type": "string"}]},
        storage_bucket="lakehousex-raw",
        storage_object_key=f"workspaces/{workspace.id}/datasets/orders_raw/original/orders_raw.parquet",
        storage_location="s3://lakehousex-raw/orders_raw",
        content_checksum="a" * 64,
    )
    pipeline = Pipeline(
        workspace_id=workspace.id,
        name="Orders Pipeline",
        description="Sample metadata definition",
        configuration={"stages": ["extract", "validate", "transform", "load"]},
        schedule="0 * * * *",
        is_active=True,
    )
    db_session.add_all([dataset, pipeline])
    db_session.flush()

    job = IngestionJob(
        workspace_id=workspace.id,
        source_id=source.id,
        dataset_id=dataset.id,
        status="completed",
        records_processed=100,
    )
    run = PipelineRun(
        pipeline_id=pipeline.id,
        status="completed",
        records_processed=100,
    )
    quality = QualityResult(
        dataset_id=dataset.id,
        rule_name="null_check",
        total_records=100,
        failed_records=0,
        status="passed",
        details={"checked_columns": ["order_id"]},
    )
    db_session.add_all([job, run, quality])
    db_session.flush()

    assert user.id is not None
    assert len(workspace.datasets) == 1
    assert dataset.quality_results[0].rule_name == "null_check"
    assert pipeline.runs[0].status == "completed"
