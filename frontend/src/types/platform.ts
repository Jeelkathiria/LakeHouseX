export type LayerType = "Bronze" | "Silver" | "Gold";

export type SourceKind = "CSV" | "JSON" | "REST API";

export type ConnectionStatus = "Connected" | "Syncing" | "Attention";

export interface DataSourceItem {
  id: string;
  name: string;
  type: SourceKind;
  status: ConnectionStatus;
  lastSync: string;
  totalRecords: number;
  createdAt: string;
  endpointOrFile: string;
  columns: string[];
  configSummary: string;
  parsedRows?: Array<Record<string, string | number | boolean | null>>;
  fileSizeBytes?: number;
}

export type JobStatus = "Successful" | "Running" | "Pending" | "Failed";

export interface IngestionJob {
  id: string;
  sourceId: string;
  sourceName: string;
  sourceType: SourceKind;
  destinationLayer: LayerType;
  fileFormat: string;
  recordCount: number;
  status: JobStatus;
  executionTime: string;
  startedAt: string;
  targetDataset: string;
}

export interface DatasetColumn {
  name: string;
  type: string;
  nullable: boolean;
  nullPercentage: number;
  description: string;
}

export interface DatasetVersion {
  version: string;
  updatedAt: string;
  recordsDelta: string;
  note: string;
}

export interface DatasetProcessingEntry {
  runId: string;
  pipelineName: string;
  timestamp: string;
  status: JobStatus;
  recordsAffected: number;
}

export interface DatasetItem {
  id: string;
  name: string;
  source: string;
  format: string;
  layer: LayerType;
  recordCount: number;
  sizeBytesLabel: string;
  sizeMb: number;
  lastUpdated: string;
  description: string;
  schema: DatasetColumn[];
  sampleRecords: Record<string, string | number | boolean | null>[];
  versions: DatasetVersion[];
  processingHistory: DatasetProcessingEntry[];
}

export type PipelineStatus = "Active" | "Running" | "Failed" | "Paused";

export interface PipelineStageNode {
  id: string;
  type: "Extract" | "Validate" | "Transform" | "Load";
  label: string;
  configSummary: string;
  target: string;
}

export interface PipelineItem {
  id: string;
  name: string;
  description: string;
  source: string;
  destination: string;
  schedule: string;
  lastExecution: string;
  status: PipelineStatus;
  successRate: number;
  avgDuration: string;
  recordsPerRun: number;
  stages: PipelineStageNode[];
  errorLogs: Array<{ timestamp: string; level: "WARN" | "ERROR"; message: string }>;
}

export interface ExecutionStageLog {
  name: "Extract" | "Validate" | "Transform" | "Load";
  status: JobStatus;
  duration: string;
  recordsIn: number;
  recordsOut: number;
}

export interface PipelineRun {
  id: string;
  pipelineId: string;
  pipelineName: string;
  executionType: "Scheduled" | "Manual" | "Ingestion";
  startTime: string;
  completedAt: string;
  duration: string;
  recordsProcessed: number;
  status: JobStatus;
  stages: ExecutionStageLog[];
  logs: string[];
  errorMessage?: string;
}

export type QualityStatus = "Passed" | "Warning" | "Failed";

export type QualityRuleCategory =
  | "Null Value Detection"
  | "Duplicate Detection"
  | "Data Type Validation"
  | "Schema Consistency"
  | "Email Format Validation";

export interface InvalidRecordSample {
  rowNumber: number;
  identifier: string;
  fieldValue: string;
  reason: string;
}

export interface QualityCheckResult {
  id: string;
  datasetId: string;
  datasetName: string;
  layer: LayerType;
  rule: QualityRuleCategory;
  ruleDescription: string;
  totalRecords: number;
  failedRecords: number;
  status: QualityStatus;
  lastChecked: string;
  invalidSamples: InvalidRecordSample[];
}

export interface SqlHistoryItem {
  id: string;
  query: string;
  executedAt: string;
  durationMs: number;
  rowCount: number;
  status: "Success" | "Error";
}

export interface ActivityEvent {
  id: string;
  title: string;
  category: "Ingestion" | "Transformation" | "Pipeline" | "Quality";
  timestamp: string;
  detail: string;
  status: JobStatus;
}

export interface WorkspaceSettingsState {
  workspaceName: string;
  workspaceDescription: string;
  timezone: string;
  profileName: string;
  profileEmail: string;
  profileRole: string;
  notifyOnFailure: boolean;
  notifyOnQualityWarn: boolean;
  weeklyDigest: boolean;
  compactTables: boolean;
  showInlineRowCounts: boolean;
}
