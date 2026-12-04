export const GITHUB_REPO_URL: string =
  import.meta.env.VITE_GITHUB_URL ?? "https://github.com";

export interface NavItem {
  label: string;
  href: string;
  isRoute?: boolean;
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Platform", href: "/app/dashboard", isRoute: true },
  { label: "Architecture", href: "/app/layers", isRoute: true },
  { label: "Capabilities", href: "#capabilities" },
  { label: "Technologies", href: "#technologies" },
];

export interface PipelineStage {
  id: "sources" | "ingestion" | "bronze" | "silver" | "gold" | "analytics";
  step: string;
  title: string;
  description: string;
  detail: string;
}

export const ARCHITECTURE_PIPELINE: PipelineStage[] = [
  {
    id: "sources",
    step: "01",
    title: "Sources",
    description: "CSV, JSON and REST APIs.",
    detail: "Operational feeds & raw files",
  },
  {
    id: "ingestion",
    step: "02",
    title: "Ingestion",
    description: "Capture and standardize incoming streams.",
    detail: "Unified landing connectors",
  },
  {
    id: "bronze",
    step: "03",
    title: "Bronze",
    description: "Raw data stored in its original form.",
    detail: "Immutable source history",
  },
  {
    id: "silver",
    step: "04",
    title: "Silver",
    description: "Cleaned, validated and transformed data.",
    detail: "Conformed schema & quality",
  },
  {
    id: "gold",
    step: "05",
    title: "Gold",
    description: "Curated, analytics-ready datasets.",
    detail: "Business-level aggregates",
  },
  {
    id: "analytics",
    step: "06",
    title: "Analytics",
    description: "Explore meaningful insights from processed data.",
    detail: "Reporting & SQL exploration",
  },
];

export interface CapabilityItem {
  id: string;
  title: string;
  description: string;
}

export const PLATFORM_CAPABILITIES: CapabilityItem[] = [
  {
    id: "ingestion",
    title: "Data Ingestion",
    description: "Bring data from multiple sources into one platform.",
  },
  {
    id: "processing",
    title: "Distributed Processing",
    description: "Process large datasets using distributed computing.",
  },
  {
    id: "quality",
    title: "Data Quality",
    description: "Detect missing values, duplicates and inconsistent records.",
  },
  {
    id: "orchestration",
    title: "Orchestration",
    description: "Coordinate and schedule data pipeline execution.",
  },
  {
    id: "storage",
    title: "Lakehouse Storage",
    description: "Organize data across structured processing layers.",
  },
  {
    id: "analytics",
    title: "Analytics",
    description: "Query refined datasets and explore insights.",
  },
];

export interface PlannedTech {
  name: string;
  category: string;
  purpose: string;
}

export const PLANNED_TECHNOLOGIES: PlannedTech[] = [
  {
    name: "Python",
    category: "Ingestion & Core",
    purpose: "Modular ingestion connectors, validation scripts, and backend services.",
  },
  {
    name: "FastAPI",
    category: "Control Plane API",
    purpose: "Typed REST interface for pipeline metadata, health, and orchestration triggers.",
  },
  {
    name: "Apache Spark / PySpark",
    category: "Distributed Compute",
    purpose: "Large-scale batch processing across Bronze, Silver, and Gold transformations.",
  },
  {
    name: "Apache Airflow",
    category: "Orchestration",
    purpose: "DAG scheduling, dependency management, retries, and workflow monitoring.",
  },
  {
    name: "Apache Iceberg",
    category: "Table Format",
    purpose: "Open lakehouse table format supporting schema evolution and ACID snapshots.",
  },
  {
    name: "MinIO",
    category: "Object Storage",
    purpose: "S3-compatible storage layer backing raw and curated lakehouse zones.",
  },
  {
    name: "PostgreSQL",
    category: "Metadata & Serving",
    purpose: "Relational persistence for operational metadata and curated analytical views.",
  },
  {
    name: "Docker",
    category: "Container Runtime",
    purpose: "Reproducible local and production-oriented multi-service environments.",
  },
];

/**
 * Mock data exclusively for the illustrative LakeHouseX product preview.
 */
export const MOCK_PIPELINE_OVERVIEW = [
  { label: "Active Pipelines", value: "14", detail: "Scheduled & incremental" },
  { label: "Ingestion Sources", value: "6", detail: "CSV · JSON · REST" },
  { label: "Managed Tables", value: "32", detail: "Across 3 medallion zones" },
  { label: "Quality Pass Rate", value: "99.4%", detail: "Sample rule checks" },
];

export const MOCK_INGESTION_STATUS = [
  { source: "orders_rest_api", cadence: "Every 15m", volume: "148,200 rows", state: "Synced" },
  { source: "clickstream_json_drop", cadence: "Hourly", volume: "892,410 events", state: "Synced" },
  { source: "inventory_csv_feed", cadence: "Daily", volume: "54,120 rows", state: "Queued" },
];

export const MOCK_LAYER_STATUS = [
  {
    layer: "Bronze",
    path: "s3://lakehousex-raw/",
    records: "1.09M raw records",
    format: "JSON / CSV / Parquet",
    status: "Landed",
  },
  {
    layer: "Silver",
    path: "iceberg.silver.*",
    records: "1.04M validated rows",
    format: "Apache Iceberg",
    status: "Normalized",
  },
  {
    layer: "Gold",
    path: "iceberg.gold.* · pg",
    records: "218K curated rows",
    format: "Analytics Marts",
    status: "Ready",
  },
];

export const MOCK_RECENT_EXECUTIONS = [
  {
    runId: "run_20261204_091",
    pipeline: "orders_bronze_to_gold",
    stage: "Gold Aggregation",
    duration: "01m 42s",
    status: "Completed",
  },
  {
    runId: "run_20261204_090",
    pipeline: "clickstream_silver_cleanse",
    stage: "Deduplication",
    duration: "02m 18s",
    status: "Completed",
  },
  {
    runId: "run_20261204_089",
    pipeline: "inventory_source_ingest",
    stage: "Bronze Landing",
    duration: "00m 34s",
    status: "Running",
  },
];

export const MOCK_DATASET_STATS = [
  { table: "gold.revenue_by_region", rows: "84,210", freshness: "12m ago" },
  { table: "silver.orders_cleaned", rows: "642,890", freshness: "14m ago" },
  { table: "bronze.events_raw", rows: "1,094,730", freshness: "5m ago" },
];

export const MOCK_QUALITY_SUMMARY = [
  { check: "Schema Conformance", score: 100 },
  { check: "Null Constraint Pass", score: 99.6 },
  { check: "Duplicate Exclusion", score: 98.9 },
];
