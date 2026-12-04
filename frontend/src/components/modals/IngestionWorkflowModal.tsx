import { useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, Database, Play } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, Input, Select } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import type { DataSourceItem, IngestionJob, LayerType } from "@/types/platform";
import { cn } from "@/utils/cn";

interface IngestionWorkflowModalProps {
  open: boolean;
  onClose: () => void;
  sources: DataSourceItem[];
  onStartIngestion: (job: IngestionJob, source: DataSourceItem) => void;
}

const STEPS = [
  "Select source",
  "Configure payload",
  "Preview data",
  "Configure destination",
  "Review & start",
];

export function IngestionWorkflowModal({
  open,
  onClose,
  sources,
  onStartIngestion,
}: IngestionWorkflowModalProps) {
  const [step, setStep] = useState(0);
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [payloadRef, setPayloadRef] = useState("");
  const [destinationLayer, setDestinationLayer] = useState<LayerType>("Bronze");
  const [targetDataset, setTargetDataset] = useState("");
  const [fileFormat, setFileFormat] = useState("Parquet / Iceberg");

  const activeSource =
    sources.find((s) => s.id === selectedSourceId) ?? sources[0];

  const handleNext = () => {
    if (!activeSource) return;
    if (step === 0) {
      if (!payloadRef) setPayloadRef(activeSource.endpointOrFile);
      if (!targetDataset) {
        setTargetDataset(
          `${destinationLayer.toLowerCase()}_${activeSource.name
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")}`,
        );
      }
    }
    setStep((s) => Math.min(STEPS.length - 1, s + 1));
  };

  const handleStart = () => {
    if (!activeSource) return;
    const cleanTarget =
      targetDataset.trim() ||
      `${destinationLayer.toLowerCase()}_${activeSource.name
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")}`;

    const job: IngestionJob = {
      id: `ing-${Date.now().toString().slice(-4)}`,
      sourceId: activeSource.id,
      sourceName: activeSource.name,
      sourceType: activeSource.type,
      destinationLayer,
      fileFormat,
      recordCount: activeSource.totalRecords,
      status: "Successful",
      executionTime: "< 1s",
      startedAt: new Date().toISOString().slice(0, 16).replace("T", " "),
      targetDataset: cleanTarget,
    };
    onStartIngestion(job, activeSource);
    setStep(0);
    setPayloadRef("");
    setTargetDataset("");
    onClose();
  };

  const previewRows = (activeSource?.parsedRows ?? []).slice(0, 5);
  const previewCols = activeSource?.columns ?? [];

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="New Data Ingestion Workflow"
      description="Guided 5-step ingestion workflow."
      maxWidthClass="max-w-3xl"
    >
      {sources.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-8 text-center">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-[#F3D5B5] bg-cream text-primary-deep">
            <Database className="h-5 w-5" />
          </div>
          <p className="mt-3 text-sm font-semibold text-foreground">
            No connected sources available
          </p>
          <p className="mt-1 max-w-sm text-xs text-muted-foreground">
            Connect a CSV, JSON, or REST API data source first before starting an ingestion job.
          </p>
          <div className="mt-5 flex items-center gap-2">
            <Button type="button" variant="outline" onClick={onClose}>
              Close
            </Button>
            <Button asChild variant="primary">
              <Link to="/app/sources" onClick={onClose}>
                Go to Data Sources
              </Link>
            </Button>
          </div>
        </div>
      ) : (
        <>
          {/* Stepper */}
          <div className="mb-6 grid grid-cols-5 gap-1.5">
            {STEPS.map((label, idx) => {
              const isCurrent = idx === step;
              const isDone = idx < step;
              return (
                <div key={label} className="space-y-1.5">
                  <div
                    className={cn(
                      "h-1.5 rounded-full transition-colors",
                      isDone || isCurrent ? "bg-primary-deep" : "bg-border",
                    )}
                  />
                  <p
                    className={cn(
                      "truncate text-[10px] font-medium",
                      isCurrent ? "text-foreground" : "text-muted-foreground",
                    )}
                  >
                    {idx + 1}. {label}
                  </p>
                </div>
              );
            })}
          </div>

          <div className="min-h-[220px] space-y-4">
            {step === 0 && (
              <div className="space-y-2.5">
                <FieldLabel>Choose Connected Source</FieldLabel>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {sources.map((src) => {
                    const selected = src.id === (activeSource?.id ?? "");
                    return (
                      <button
                        key={src.id}
                        type="button"
                        onClick={() => {
                          setSelectedSourceId(src.id);
                          setPayloadRef(src.endpointOrFile);
                          setTargetDataset(
                            `${destinationLayer.toLowerCase()}_${src.name
                              .toLowerCase()
                              .replace(/[^a-z0-9]+/g, "_")}`,
                          );
                        }}
                        className={cn(
                          "rounded-lg border p-3.5 text-left transition-colors cursor-pointer",
                          selected
                            ? "border-primary-deep bg-cream-soft"
                            : "border-border bg-background hover:border-border-strong",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-foreground">
                            {src.name}
                          </span>
                          <Badge variant="cream" className="font-mono text-[10px]">
                            {src.type}
                          </Badge>
                        </div>
                        <p className="mt-1 truncate font-mono text-[11px] text-muted-foreground">
                          {src.endpointOrFile}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {step === 1 && activeSource && (
              <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-foreground">
                    {activeSource.type === "REST API"
                      ? "Configure API Request"
                      : "Source File Reference"}
                  </span>
                  <Badge variant="cream">{activeSource.type}</Badge>
                </div>
                <div>
                  <FieldLabel htmlFor="payload-ref">
                    {activeSource.type === "REST API" ? "Endpoint Path" : "Source File"}
                  </FieldLabel>
                  <Input
                    id="payload-ref"
                    value={payloadRef || activeSource.endpointOrFile}
                    onChange={(e) => setPayloadRef(e.target.value)}
                    className="font-mono text-xs"
                  />
                </div>
                <p className="text-xs text-muted-foreground">
                  Configuration: {activeSource.configSummary}
                </p>
              </div>
            )}

            {step === 2 && activeSource && (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold text-foreground">
                    Detected Schema &amp; Rows
                  </p>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {previewCols.length} columns · {previewRows.length} preview rows
                  </span>
                </div>
                {previewRows.length === 0 || previewCols.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-border bg-surface p-6 text-center text-xs text-muted-foreground">
                    No inline rows available for this source (e.g. REST API awaiting backend execution).
                  </div>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border bg-surface text-[11px] text-muted-foreground">
                        <tr>
                          {previewCols.slice(0, 6).map((col) => (
                            <th key={col} className="px-3 py-2 font-mono font-medium">
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border font-mono text-[11px]">
                        {previewRows.map((row, rowIdx) => (
                          <tr key={rowIdx}>
                            {previewCols.slice(0, 6).map((col) => (
                              <td key={col} className="px-3 py-2 text-foreground">
                                {row[col] === null || row[col] === undefined
                                  ? "NULL"
                                  : String(row[col])}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {step === 3 && (
              <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <FieldLabel htmlFor="dest-layer">Destination Layer</FieldLabel>
                    <Select
                      id="dest-layer"
                      value={destinationLayer}
                      onChange={(e) => setDestinationLayer(e.target.value as LayerType)}
                    >
                      <option value="Bronze">Bronze (Raw Landing)</option>
                      <option value="Silver">Silver (Validated)</option>
                      <option value="Gold">Gold (Curated)</option>
                    </Select>
                  </div>
                  <div>
                    <FieldLabel htmlFor="dest-format">Output Format</FieldLabel>
                    <Select
                      id="dest-format"
                      value={fileFormat}
                      onChange={(e) => setFileFormat(e.target.value)}
                    >
                      <option value="Parquet / Iceberg">Parquet / Iceberg</option>
                      <option value="Apache Iceberg">Apache Iceberg</option>
                      <option value="NDJSON">NDJSON</option>
                    </Select>
                  </div>
                </div>
                <div>
                  <FieldLabel htmlFor="target-dataset">Target Dataset Name</FieldLabel>
                  <Input
                    id="target-dataset"
                    value={targetDataset}
                    onChange={(e) => setTargetDataset(e.target.value)}
                    placeholder="e.g., bronze_uploaded_dataset"
                    className="font-mono text-xs"
                  />
                </div>
              </div>
            )}

            {step === 4 && activeSource && (
              <div className="space-y-3 rounded-lg border border-[#F3D5B5] bg-cream-soft p-5">
                <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
                  <CheckCircle2 className="h-4 w-4 text-primary-deep" />
                  <span>Ready to Start Ingestion</span>
                </div>
                <dl className="grid gap-2 text-xs sm:grid-cols-2">
                  <div>
                    <dt className="text-muted-foreground">Source</dt>
                    <dd className="font-medium text-foreground">{activeSource.name}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Source Type</dt>
                    <dd className="font-mono text-foreground">{activeSource.type}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Destination Layer</dt>
                    <dd className="font-medium text-primary-deep">{destinationLayer}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Target Dataset</dt>
                    <dd className="font-mono text-foreground">{targetDataset}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Format</dt>
                    <dd className="font-mono text-foreground">{fileFormat}</dd>
                  </div>
                </dl>
              </div>
            )}
          </div>

          <div className="mt-6 flex items-center justify-between border-t border-border pt-4">
            <Button
              type="button"
              variant="outline"
              onClick={() => setStep((s) => Math.max(0, s - 1))}
              disabled={step === 0}
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back</span>
            </Button>

            {step < STEPS.length - 1 ? (
              <Button type="button" variant="primary" onClick={handleNext}>
                <span>Continue</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            ) : (
              <Button type="button" variant="primary" onClick={handleStart}>
                <Play className="h-3.5 w-3.5" />
                <span>Start Ingestion</span>
              </Button>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}
