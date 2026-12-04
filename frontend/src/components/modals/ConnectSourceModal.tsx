import { useState } from "react";
import { CheckCircle2, FileCode2, FileSpreadsheet, Globe, UploadCloud } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, Input, Select, Textarea } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import type { DataSourceItem, SourceKind } from "@/types/platform";
import { cn } from "@/utils/cn";
import { parseUploadedFile } from "@/utils/fileParser";

interface ConnectSourceModalProps {
  open: boolean;
  onClose: () => void;
  onConnect: (source: DataSourceItem) => void;
}

type ModalSourceChoice = "CSV Upload" | "JSON Upload" | "REST API";

export function ConnectSourceModal({
  open,
  onClose,
  onConnect,
}: ConnectSourceModalProps) {
  const [sourceChoice, setSourceChoice] = useState<ModalSourceChoice>("CSV Upload");
  const [name, setName] = useState("");
  const [fileName, setFileName] = useState("");
  const [fileSizeLabel, setFileSizeLabel] = useState("");
  const [fileSizeBytes, setFileSizeBytes] = useState<number>(0);
  const [detectedCols, setDetectedCols] = useState<string[]>([]);
  const [parsedRows, setParsedRows] = useState<
    Array<Record<string, string | number | boolean | null>>
  >([]);
  const [totalRows, setTotalRows] = useState<number>(0);
  const [apiEndpoint, setApiEndpoint] = useState("");
  const [httpMethod, setHttpMethod] = useState("GET");
  const [authType, setAuthType] = useState("Bearer Token");
  const [headersConfig, setHeadersConfig] = useState('{\n  "Accept": "application/json"\n}');
  const [error, setError] = useState<string | null>(null);

  const resetFileState = () => {
    setFileName("");
    setFileSizeLabel("");
    setFileSizeBytes(0);
    setDetectedCols([]);
    setParsedRows([]);
    setTotalRows(0);
  };

  const handleChoiceChange = (choice: ModalSourceChoice) => {
    setSourceChoice(choice);
    resetFileState();
    setError(null);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const lower = file.name.toLowerCase();
    const valid =
      sourceChoice === "CSV Upload"
        ? lower.endsWith(".csv")
        : lower.endsWith(".json") || lower.endsWith(".ndjson");

    if (!valid) {
      resetFileState();
      setError(
        `Please select a valid ${sourceChoice === "CSV Upload" ? ".csv" : ".json or .ndjson"} file.`,
      );
      return;
    }

    try {
      const parsed = await parseUploadedFile(file);
      setError(null);
      setFileName(file.name);
      setFileSizeBytes(file.size);
      setFileSizeLabel(`${Math.max(1, Math.round(file.size / 1024))} KB`);
      setDetectedCols(parsed.columns);
      setParsedRows(parsed.rows);
      setTotalRows(parsed.totalRows);
      if (!name.trim()) {
        setName(file.name.replace(/\.(csv|json|ndjson)$/i, "").replace(/[_-]+/g, " "));
      }
    } catch (err) {
      resetFileState();
      setError(err instanceof Error ? err.message : "Failed to parse uploaded file.");
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Source name is required.");
      return;
    }
    if (sourceChoice !== "REST API" && !fileName) {
      setError("Please choose a local file to upload and validate.");
      return;
    }
    if (sourceChoice === "REST API" && !apiEndpoint.trim().startsWith("http")) {
      setError("Enter a valid http:// or https:// endpoint URL.");
      return;
    }

    const mappedType: SourceKind =
      sourceChoice === "CSV Upload"
        ? "CSV"
        : sourceChoice === "JSON Upload"
          ? "JSON"
          : "REST API";

    const newSource: DataSourceItem = {
      id: `src-${Date.now()}`,
      name: name.trim(),
      type: mappedType,
      status: "Connected",
      lastSync: "Just now",
      totalRecords: sourceChoice === "REST API" ? 0 : totalRows,
      createdAt: new Date().toISOString().slice(0, 10),
      endpointOrFile: sourceChoice === "REST API" ? apiEndpoint.trim() : fileName,
      columns: detectedCols,
      parsedRows: sourceChoice === "REST API" ? [] : parsedRows,
      fileSizeBytes: sourceChoice === "REST API" ? undefined : fileSizeBytes,
      configSummary:
        sourceChoice === "REST API"
          ? `${httpMethod} · ${authType}`
          : `${fileName} (${fileSizeLabel}) · ${totalRows.toLocaleString()} rows`,
    };

    onConnect(newSource);
    setName("");
    setApiEndpoint("");
    resetFileState();
    setError(null);
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Connect Data Source"
      description="Upload a CSV or JSON file to inspect its schema, or register a REST API endpoint."
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <FieldLabel>Source Type</FieldLabel>
          <div className="grid gap-2.5 sm:grid-cols-3">
            {(
              [
                { label: "CSV Upload", icon: FileSpreadsheet },
                { label: "JSON Upload", icon: FileCode2 },
                { label: "REST API", icon: Globe },
              ] as const
            ).map((opt) => {
              const Icon = opt.icon;
              const active = sourceChoice === opt.label;
              return (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() => handleChoiceChange(opt.label)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg border px-3.5 py-2.5 text-left text-xs font-medium transition-colors cursor-pointer",
                    active
                      ? "border-primary-deep bg-cream text-foreground"
                      : "border-border bg-background text-muted-foreground hover:text-foreground",
                  )}
                >
                  <Icon
                    className={cn(
                      "h-4 w-4 shrink-0",
                      active ? "text-primary-deep" : "text-muted-foreground",
                    )}
                  />
                  <span>{opt.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <FieldLabel htmlFor="source-name">Source Name</FieldLabel>
          <Input
            id="source-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={
              sourceChoice === "REST API"
                ? "Enter REST API source name"
                : "Enter source name (auto-filled from file)"
            }
          />
        </div>

        {sourceChoice !== "REST API" ? (
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-foreground">
              <UploadCloud className="h-4 w-4 text-primary-deep" />
              <span>
                Select a {sourceChoice === "CSV Upload" ? ".csv" : ".json / .ndjson"} file
              </span>
            </div>

            <input
              type="file"
              accept={sourceChoice === "CSV Upload" ? ".csv" : ".json,.ndjson"}
              onChange={handleFileChange}
              aria-label="Upload source file"
              className="block w-full text-xs text-muted-foreground file:mr-3 file:rounded-md file:border file:border-border file:bg-card file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-foreground hover:file:bg-cream cursor-pointer"
            />

            {fileName && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#CFE6D4] bg-[#F1F9F3] px-3 py-2 text-xs">
                <span className="inline-flex items-center gap-1.5 font-mono text-[#1E6B36]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {fileName}
                </span>
                <span className="font-mono text-[11px] text-[#1E6B36]">
                  {fileSizeLabel} · {totalRows.toLocaleString()} rows
                </span>
              </div>
            )}

            {detectedCols.length > 0 && (
              <div>
                <p className="mb-1.5 text-[11px] font-medium text-muted-foreground">
                  Detected Columns ({detectedCols.length})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {detectedCols.map((col) => (
                    <Badge key={col} variant="cream" className="font-mono text-[10px]">
                      {col}
                    </Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
            <div>
              <FieldLabel htmlFor="api-endpoint">API Endpoint</FieldLabel>
              <Input
                id="api-endpoint"
                value={apiEndpoint}
                onChange={(e) => setApiEndpoint(e.target.value)}
                placeholder="https://api.example.com/v1/records"
                className="font-mono text-xs"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <FieldLabel htmlFor="http-method">HTTP Method</FieldLabel>
                <Select
                  id="http-method"
                  value={httpMethod}
                  onChange={(e) => setHttpMethod(e.target.value)}
                >
                  <option value="GET">GET</option>
                  <option value="POST">POST</option>
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="auth-type">Authentication Type</FieldLabel>
                <Select
                  id="auth-type"
                  value={authType}
                  onChange={(e) => setAuthType(e.target.value)}
                >
                  <option value="Bearer Token">Bearer Token</option>
                  <option value="API Key Header">API Key Header</option>
                  <option value="None">None</option>
                </Select>
              </div>
            </div>

            <div>
              <FieldLabel htmlFor="headers-config">Headers Configuration (JSON)</FieldLabel>
              <Textarea
                id="headers-config"
                rows={3}
                value={headersConfig}
                onChange={(e) => setHeadersConfig(e.target.value)}
                className="font-mono text-xs"
              />
            </div>
          </div>
        )}

        {error && (
          <p role="alert" className="text-xs font-medium text-[#B91C1C]">
            {error}
          </p>
        )}

        <div className="flex items-center justify-end gap-2.5 border-t border-border pt-4">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary">
            Connect Source
          </Button>
        </div>
      </form>
    </Modal>
  );
}
