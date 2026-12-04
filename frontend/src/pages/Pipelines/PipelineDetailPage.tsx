import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Play,
  Plus,
  Save,
  Trash2,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, Input, Select } from "@/components/ui/input";
import { Tabs } from "@/components/ui/tabs";
import { AVAILABLE_STAGE_BLOCKS } from "@/data/mockPipelines";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { PipelineStageNode } from "@/types/platform";
import { cn } from "@/utils/cn";

export function PipelineDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { pipelines, runs, updatePipeline, triggerPipelineRun } = useWorkspaceState();
  const { showToast } = useToast();

  const pipeline = pipelines.find((p) => p.id === id) ?? pipelines[0];

  const [activeTab, setActiveTab] = useState<"builder" | "history" | "logs">("builder");
  const [stages, setStages] = useState<PipelineStageNode[]>(pipeline?.stages ?? []);
  const [selectedStageId, setSelectedStageId] = useState<string>(
    pipeline?.stages[0]?.id ?? "",
  );
  const [schedule, setSchedule] = useState(pipeline?.schedule ?? "Every 6 hours");

  useEffect(() => {
    if (pipeline) {
      setStages(pipeline.stages);
      setSelectedStageId(pipeline.stages[0]?.id ?? "");
      setSchedule(pipeline.schedule);
    }
  }, [pipeline]);

  if (!pipeline) {
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">Pipeline not found.</p>
        <Button asChild variant="outline" size="sm">
          <Link to="/app/pipelines">Back to Pipelines</Link>
        </Button>
      </div>
    );
  }

  const pipelineRuns = runs.filter((r) => r.pipelineId === pipeline.id);
  const selectedStage = stages.find((s) => s.id === selectedStageId) ?? stages[0];

  const handleAddBlock = (
    block: (typeof AVAILABLE_STAGE_BLOCKS)[number],
  ) => {
    const newNode: PipelineStageNode = {
      id: `st-${Date.now()}`,
      type: block.type,
      label: block.title,
      configSummary: block.defaultConfig,
      target: pipeline.destination,
    };
    setStages((prev) => [...prev, newNode]);
    setSelectedStageId(newNode.id);
  };

  const handleUpdateSelectedStage = (patch: Partial<PipelineStageNode>) => {
    if (!selectedStage) return;
    setStages((prev) =>
      prev.map((s) => (s.id === selectedStage.id ? { ...s, ...patch } : s)),
    );
  };

  const handleRemoveStage = (stageId: string) => {
    if (stages.length <= 1) {
      showToast({
        title: "Minimum 1 stage required",
        description: "A pipeline must contain at least one workflow stage.",
        tone: "warning",
      });
      return;
    }
    const next = stages.filter((s) => s.id !== stageId);
    setStages(next);
    if (selectedStageId === stageId) {
      setSelectedStageId(next[0]?.id ?? "");
    }
  };

  const handleSavePipeline = () => {
    updatePipeline({
      ...pipeline,
      stages,
      schedule,
    });
    showToast({
      title: `Saved "${pipeline.name}"`,
      description: `Updated ${stages.length} workflow stages and schedule (${schedule}).`,
      tone: "success",
    });
  };

  const handleRunNow = () => {
    const run = triggerPipelineRun(pipeline.id);
    if (run) {
      showToast({
        title: `Run ${run.id} completed`,
        description: `${pipeline.name} processed ${run.recordsProcessed.toLocaleString()} mock records.`,
        tone: "success",
      });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <Link
          to="/app/pipelines"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Pipelines</span>
        </Link>
      </div>

      <PageHeader
        title={pipeline.name}
        subtitle={pipeline.description}
        actions={
          <>
            <StatusBadge status={pipeline.status} />
            <Button variant="outline" size="sm" onClick={handleSavePipeline}>
              <Save className="h-3.5 w-3.5" />
              <span>Save Pipeline</span>
            </Button>
            <Button variant="primary" size="sm" onClick={handleRunNow}>
              <Play className="h-3.5 w-3.5" />
              <span>Run Pipeline</span>
            </Button>
          </>
        }
      />

      {/* Pipeline Overview Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-card p-4 text-xs">
          <p className="text-muted-foreground">Source</p>
          <p className="mt-1 font-semibold text-foreground">{pipeline.source}</p>
        </div>
        <div className="rounded-lg border border-border bg-card p-4 text-xs">
          <p className="text-muted-foreground">Destination</p>
          <p className="mt-1 truncate font-mono font-medium text-primary-deep">
            {pipeline.destination}
          </p>
        </div>
        <div className="rounded-lg border border-border bg-card p-4 text-xs">
          <p className="text-muted-foreground">Success Rate · Avg Duration</p>
          <p className="mt-1 font-mono font-semibold text-foreground">
            {pipeline.successRate}% · {pipeline.avgDuration}
          </p>
        </div>
        <div className="rounded-lg border border-border bg-card p-4 text-xs">
          <p className="text-muted-foreground">Records / Run</p>
          <p className="mt-1 font-mono font-semibold text-foreground">
            {pipeline.recordsPerRun.toLocaleString()}
          </p>
        </div>
      </div>

      {/* Visual Flow Banner: Extract -> Validate -> Transform -> Load */}
      <div className="rounded-lg border border-border bg-surface p-4">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Pipeline Execution Flow
          </span>
          <span className="font-mono text-[11px] text-primary-deep">
            Extract → Validate → Transform → Load
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {stages.map((st, idx) => (
            <div key={st.id} className="flex items-center gap-2">
              <div className="flex items-center gap-2 rounded-md border border-border bg-card px-3 py-1.5 text-xs">
                <CheckCircle2 className="h-3.5 w-3.5 text-primary-deep" />
                <span className="font-mono text-[11px] font-semibold text-primary-deep">
                  {st.type}
                </span>
                <span className="text-foreground">{st.label}</span>
              </div>
              {idx < stages.length - 1 && (
                <ArrowRight className="h-3.5 w-3.5 text-primary" />
              )}
            </div>
          ))}
        </div>
      </div>

      <Tabs
        activeTab={activeTab}
        onChange={setActiveTab}
        items={[
          { id: "builder", label: "Visual Pipeline Builder", count: stages.length },
          { id: "history", label: "Execution History", count: pipelineRuns.length },
          { id: "logs", label: "Error Logs & Schedule", count: pipeline.errorLogs.length },
        ]}
      />

      {activeTab === "builder" && (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Available Stage Blocks */}
          <div className="space-y-3 rounded-lg border border-border bg-card p-4 lg:col-span-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">
              Available Stage Blocks
            </h3>
            <p className="text-xs text-muted-foreground">
              Click a block to append it to the workflow canvas.
            </p>
            <div className="space-y-2.5 pt-1">
              {AVAILABLE_STAGE_BLOCKS.map((block) => (
                <button
                  key={block.type}
                  type="button"
                  onClick={() => handleAddBlock(block)}
                  className="flex w-full items-start justify-between gap-2 rounded-lg border border-border bg-background p-3 text-left transition-colors hover:border-[#FF8A35] hover:bg-secondary/50 cursor-pointer"
                >
                  <div>
                    <p className="font-mono text-[11px] font-semibold text-primary-deep">
                      {block.type}
                    </p>
                    <p className="mt-0.5 text-xs font-medium text-foreground">
                      {block.title}
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted-foreground">
                      {block.description}
                    </p>
                  </div>
                  <Plus className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary-deep" />
                </button>
              ))}
            </div>
          </div>

          {/* Visual Workflow Canvas */}
          <div className="rounded-lg border border-border bg-surface p-5 lg:col-span-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">
                Visual Workflow Area
              </h3>
              <Badge variant="cream" className="font-mono text-[10px]">
                Frontend Builder
              </Badge>
            </div>

            <div className="space-y-2">
              {stages.map((stage, idx) => {
                const isSelected = stage.id === selectedStage?.id;
                return (
                  <div key={stage.id} className="space-y-2">
                    <div
                      role="button"
                      tabIndex={0}
                      onClick={() => setSelectedStageId(stage.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelectedStageId(stage.id);
                        }
                      }}
                      className={cn(
                        "flex items-start justify-between gap-3 rounded-lg border p-3.5 transition-colors cursor-pointer",
                        isSelected
                          ? "border-primary-deep bg-card shadow-xs"
                          : "border-border bg-card/80 hover:border-border-strong",
                      )}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10px] text-muted-foreground">
                            0{idx + 1}
                          </span>
                          <Badge variant="orange" className="font-mono text-[10px]">
                            {stage.type}
                          </Badge>
                          <span className="truncate text-xs font-semibold text-foreground">
                            {stage.label}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs text-muted-foreground">
                          {stage.configSummary}
                        </p>
                        <p className="mt-1 font-mono text-[11px] text-primary-deep">
                          target: {stage.target}
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleRemoveStage(stage.id);
                        }}
                        aria-label={`Remove ${stage.label}`}
                        className="rounded p-1 text-muted-foreground hover:bg-[#FEF2F2] hover:text-[#B91C1C] cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    {idx < stages.length - 1 && (
                      <div className="flex justify-center" aria-hidden="true">
                        <div className="h-4 w-[1.5px] bg-[#FF8A35]" />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Configuration Panel */}
          <div className="space-y-4 rounded-lg border border-border bg-card p-5 lg:col-span-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">
              Stage &amp; Schedule Configuration
            </h3>

            {selectedStage && (
              <div className="space-y-3 border-b border-border pb-4">
                <div>
                  <FieldLabel htmlFor="stage-type">Stage Type</FieldLabel>
                  <Select
                    id="stage-type"
                    value={selectedStage.type}
                    onChange={(e) =>
                      handleUpdateSelectedStage({
                        type: e.target.value as PipelineStageNode["type"],
                      })
                    }
                  >
                    <option value="Extract">Extract</option>
                    <option value="Validate">Validate</option>
                    <option value="Transform">Transform</option>
                    <option value="Load">Load</option>
                  </Select>
                </div>

                <div>
                  <FieldLabel htmlFor="stage-label">Stage Label</FieldLabel>
                  <Input
                    id="stage-label"
                    value={selectedStage.label}
                    onChange={(e) => handleUpdateSelectedStage({ label: e.target.value })}
                  />
                </div>

                <div>
                  <FieldLabel htmlFor="stage-target">Target Table / Gate</FieldLabel>
                  <Input
                    id="stage-target"
                    value={selectedStage.target}
                    onChange={(e) => handleUpdateSelectedStage({ target: e.target.value })}
                    className="font-mono text-xs"
                  />
                </div>

                <div>
                  <FieldLabel htmlFor="stage-summary">Operation Notes</FieldLabel>
                  <Input
                    id="stage-summary"
                    value={selectedStage.configSummary}
                    onChange={(e) =>
                      handleUpdateSelectedStage({ configSummary: e.target.value })
                    }
                  />
                </div>
              </div>
            )}

            <div>
              <FieldLabel htmlFor="pipeline-schedule">Schedule Configuration</FieldLabel>
              <Select
                id="pipeline-schedule"
                value={schedule}
                onChange={(e) => setSchedule(e.target.value)}
              >
                <option value="Every 15 minutes">Every 15 minutes</option>
                <option value="Hourly">Hourly</option>
                <option value="Every 6 hours">Every 6 hours</option>
                <option value="Every 12 hours">Every 12 hours</option>
                <option value="Daily at 20:00 UTC">Daily at 20:00 UTC</option>
              </Select>
            </div>

            <Button
              type="button"
              variant="primary"
              className="w-full"
              onClick={handleSavePipeline}
            >
              <Save className="h-3.5 w-3.5" />
              <span>Save Pipeline</span>
            </Button>
          </div>
        </div>
      )}

      {activeTab === "history" && (
        <div className="overflow-hidden rounded-lg border border-border bg-card">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-surface text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">Run ID</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Started At</th>
                <th className="px-4 py-3 font-medium">Duration</th>
                <th className="px-4 py-3 font-medium text-right">Records</th>
                <th className="px-4 py-3 font-medium text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/80">
              {pipelineRuns.map((run) => (
                <tr key={run.id} className="hover:bg-surface/60">
                  <td className="px-4 py-3 font-mono font-medium text-foreground">{run.id}</td>
                  <td className="px-4 py-3 text-muted-foreground">{run.executionType}</td>
                  <td className="px-4 py-3 font-mono text-muted-foreground">{run.startTime}</td>
                  <td className="px-4 py-3 font-mono text-muted-foreground">{run.duration}</td>
                  <td className="px-4 py-3 text-right font-mono text-foreground">
                    {run.recordsProcessed.toLocaleString()}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <StatusBadge status={run.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "logs" && (
        <div className="space-y-4">
          <div className="rounded-lg border border-border bg-card p-5">
            <h3 className="text-sm font-semibold text-foreground">Error &amp; Warning Logs</h3>
            {pipeline.errorLogs.length === 0 ? (
              <p className="mt-2 text-xs text-muted-foreground">
                No warnings or errors recorded for this pipeline.
              </p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {pipeline.errorLogs.map((log, i) => (
                  <div
                    key={i}
                    className={cn(
                      "flex items-start gap-2.5 rounded-md border p-3 text-xs",
                      log.level === "ERROR"
                        ? "border-[#F2CACA] bg-[#FEF2F2] text-[#B91C1C]"
                        : "border-[#F3DFB4] bg-[#FFF9EB] text-[#A16207]",
                    )}
                  >
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <div>
                      <p className="font-mono text-[11px] font-semibold">
                        [{log.timestamp}] {log.level}
                      </p>
                      <p className="mt-0.5 text-foreground">{log.message}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
