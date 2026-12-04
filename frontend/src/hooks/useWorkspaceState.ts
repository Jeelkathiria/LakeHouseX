import { createContext, useContext } from "react";
import type {
  ActivityEvent,
  DataSourceItem,
  DatasetItem,
  IngestionJob,
  PipelineItem,
  PipelineRun,
  QualityCheckResult,
  WorkspaceSettingsState,
} from "@/types/platform";

export interface WorkspaceContextValue {
  sources: DataSourceItem[];
  ingestionJobs: IngestionJob[];
  datasets: DatasetItem[];
  pipelines: PipelineItem[];
  runs: PipelineRun[];
  qualityChecks: QualityCheckResult[];
  activities: ActivityEvent[];
  settings: WorkspaceSettingsState;
  addSource: (source: DataSourceItem) => void;
  addIngestionJob: (job: IngestionJob, source?: DataSourceItem) => void;
  addPipeline: (pipeline: PipelineItem) => void;
  updatePipeline: (pipeline: PipelineItem) => void;
  triggerPipelineRun: (pipelineId: string) => PipelineRun | undefined;
  updateSettings: (next: Partial<WorkspaceSettingsState>) => void;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function useWorkspaceState(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspaceState must be used within WorkspaceProvider");
  }
  return ctx;
}
