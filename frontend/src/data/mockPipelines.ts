export const AVAILABLE_STAGE_BLOCKS: Array<{
  type: "Extract" | "Validate" | "Transform" | "Load";
  title: string;
  description: string;
  defaultConfig: string;
}> = [
  {
    type: "Extract",
    title: "Extract Source",
    description: "Pull records from CSV, JSON, or REST API connectors.",
    defaultConfig: "Batch window: incremental watermark",
  },
  {
    type: "Validate",
    title: "Validate Quality",
    description: "Check schema contracts, null thresholds, and duplicates.",
    defaultConfig: "Fail threshold: > 2% invalid rows",
  },
  {
    type: "Transform",
    title: "Transform & Normalize",
    description: "Standardize types, deduplicate keys, and enrich columns.",
    defaultConfig: "Engine: PySpark partitioned job",
  },
  {
    type: "Load",
    title: "Load Medallion Target",
    description: "Commit validated output to Iceberg Bronze/Silver/Gold.",
    defaultConfig: "Write mode: MERGE INTO Iceberg table",
  },
];
