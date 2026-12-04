import * as React from "react";
import { useCallback, useState } from "react";
import { evaluateDatasetQuality } from "@/data/mockQuality";
import { WorkspaceContext } from "@/hooks/useWorkspaceState";
import type {
  ActivityEvent,
  DataSourceItem,
  DatasetColumn,
  DatasetItem,
  IngestionJob,
  PipelineItem,
  PipelineRun,
  QualityCheckResult,
  WorkspaceSettingsState,
} from "@/types/platform";

const DEFAULT_SETTINGS: WorkspaceSettingsState = {
  workspaceName: "Default Workspace",
  workspaceDescription: "",
  timezone: "UTC (Coordinated Universal Time)",
  profileName: "Workspace User",
  profileEmail: "",
  profileRole: "Data Engineer",
  notifyOnFailure: true,
  notifyOnQualityWarn: true,
  weeklyDigest: false,
  compactTables: false,
  showInlineRowCounts: true,
};

function inferColumnType(
  colName: string,
  rows: Array<Record<string, string | number | boolean | null>>,
): DatasetColumn {
  let nullCount = 0;
  let detectedType = "STRING";

  for (const r of rows) {
    const v = r[colName];
    if (v === null || v === undefined || v === "") {
      nullCount += 1;
    } else if (typeof v === "number") {
      detectedType = Number.isInteger(v) ? "BIGINT" : "DOUBLE";
    } else if (typeof v === "boolean") {
      detectedType = "BOOLEAN";
    }
  }

  const nullPct = rows.length > 0 ? Number(((nullCount / rows.length) * 100).toFixed(1)) : 0;

  return {
    name: colName,
    type: detectedType,
    nullable: nullCount > 0,
    nullPercentage: nullPct,
    description: `Detected column "${colName}"`,
  };
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [sources, setSources] = useState<DataSourceItem[]>([]);
  const [ingestionJobs, setIngestionJobs] = useState<IngestionJob[]>([]);
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [pipelines, setPipelines] = useState<PipelineItem[]>([]);
  const [runs, setRuns] = useState<PipelineRun[]>([]);
  const [qualityChecks, setQualityChecks] = useState<QualityCheckResult[]>([]);
  const [activities, setActivities] = useState<ActivityEvent[]>([]);
  const [settings, setSettings] = useState<WorkspaceSettingsState>(DEFAULT_SETTINGS);

  const addSource = useCallback((source: DataSourceItem) => {
    setSources((prev) => [source, ...prev]);
    setActivities((prev) => [
      {
        id: `act-${Date.now()}`,
        title: `Connected source "${source.name}"`,
        category: "Ingestion",
        timestamp: "Just now",
        detail: `${source.type} (${source.columns.length} columns)`,
        status: "Successful",
      },
      ...prev,
    ]);
  }, []);

  const addIngestionJob = useCallback(
    (job: IngestionJob, matchedSource?: DataSourceItem) => {
      const completedJob: IngestionJob = {
        ...job,
        status: "Successful",
        executionTime: "< 1s",
      };
      setIngestionJobs((prev) => [completedJob, ...prev]);

      const sourceObj =
        matchedSource ?? sources.find((s) => s.id === job.sourceId);
      const rows = sourceObj?.parsedRows ?? [];
      const columns = sourceObj?.columns ?? [];
      const schema: DatasetColumn[] = columns.map((col) =>
        inferColumnType(col, rows),
      );
      const sizeKb = sourceObj?.fileSizeBytes
        ? sourceObj.fileSizeBytes / 1024
        : Math.max(1, rows.length * 0.25);
      const sizeMb = Number((sizeKb / 1024).toFixed(3));

      const newDataset: DatasetItem = {
        id: `ds-${Date.now()}`,
        name: job.targetDataset,
        source: job.sourceName,
        format: job.fileFormat,
        layer: job.destinationLayer,
        recordCount: job.recordCount,
        sizeBytesLabel:
          sizeMb >= 1 ? `${sizeMb.toFixed(2)} MB` : `${sizeKb.toFixed(1)} KB`,
        sizeMb,
        lastUpdated: "Just now",
        description: `Ingested from ${job.sourceName} (${job.sourceType}) into ${job.destinationLayer}.`,
        schema,
        sampleRecords: rows,
        versions: [
          {
            version: "v1",
            updatedAt: new Date().toISOString().slice(0, 16).replace("T", " "),
            recordsDelta: `+${job.recordCount.toLocaleString()}`,
            note: "Initial session ingestion",
          },
        ],
        processingHistory: [
          {
            runId: job.id,
            pipelineName: `Ingestion: ${job.sourceName}`,
            timestamp: job.startedAt,
            status: "Successful",
            recordsAffected: job.recordCount,
          },
        ],
      };

      setDatasets((prev) => [newDataset, ...prev]);
      const checks = evaluateDatasetQuality(newDataset);
      if (checks.length > 0) {
        setQualityChecks((prev) => [...checks, ...prev]);
      }

      setActivities((prev) => [
        {
          id: `act-${Date.now()}`,
          title: `Ingested "${job.targetDataset}"`,
          category: "Ingestion",
          timestamp: "Just now",
          detail: `${job.sourceName} → ${job.destinationLayer} (${job.recordCount.toLocaleString()} rows)`,
          status: "Successful",
        },
        ...prev,
      ]);
    },
    [sources],
  );

  const addPipeline = useCallback((pipeline: PipelineItem) => {
    setPipelines((prev) => [pipeline, ...prev]);
    setActivities((prev) => [
      {
        id: `act-${Date.now()}`,
        title: `Created pipeline "${pipeline.name}"`,
        category: "Pipeline",
        timestamp: "Just now",
        detail: `${pipeline.stages.length} stages targeting ${pipeline.destination}`,
        status: "Successful",
      },
      ...prev,
    ]);
  }, []);

  const updatePipeline = useCallback((updated: PipelineItem) => {
    setPipelines((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
  }, []);

  const triggerPipelineRun = useCallback(
    (pipelineId: string): PipelineRun | undefined => {
      const target = pipelines.find((p) => p.id === pipelineId);
      if (!target) return undefined;

      const runId = `run-${Date.now().toString().slice(-5)}`;
      const nowStr = new Date().toISOString().slice(0, 19).replace("T", " ");
      const count = target.recordsPerRun;

      const newRun: PipelineRun = {
        id: runId,
        pipelineId: target.id,
        pipelineName: target.name,
        executionType: "Manual",
        startTime: nowStr,
        completedAt: nowStr,
        duration: "< 1s",
        recordsProcessed: count,
        status: "Successful",
        stages: target.stages.map((st) => ({
          name: st.type,
          status: "Successful",
          duration: "< 1s",
          recordsIn: count,
          recordsOut: count,
        })),
        logs: [
          `[${nowStr}] INFO  Manual execution ${runId} started for ${target.name}`,
          `[${nowStr}] INFO  Processed ${count.toLocaleString()} records across ${target.stages.length} stages`,
          `[${nowStr}] INFO  Completed target ${target.destination}`,
        ],
      };

      setRuns((prev) => [newRun, ...prev]);
      setPipelines((prev) =>
        prev.map((p) =>
          p.id === target.id
            ? { ...p, lastExecution: "Just now", status: "Active" }
            : p,
        ),
      );
      setActivities((prev) => [
        {
          id: `act-${Date.now()}`,
          title: `${target.name} completed (${runId})`,
          category: "Pipeline",
          timestamp: "Just now",
          detail: `Executed ${target.stages.length} configured stages`,
          status: "Successful",
        },
        ...prev,
      ]);

      return newRun;
    },
    [pipelines],
  );

  const updateSettings = useCallback((next: Partial<WorkspaceSettingsState>) => {
    setSettings((prev) => ({ ...prev, ...next }));
  }, []);

  return (
    <WorkspaceContext.Provider
      value={{
        sources,
        ingestionJobs,
        datasets,
        pipelines,
        runs,
        qualityChecks,
        activities,
        settings,
        addSource,
        addIngestionJob,
        addPipeline,
        updatePipeline,
        triggerPipelineRun,
        updateSettings,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}
