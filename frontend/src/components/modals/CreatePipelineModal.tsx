import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldLabel, Input, Select, Textarea } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import type { DataSourceItem, PipelineItem } from "@/types/platform";

interface CreatePipelineModalProps {
  open: boolean;
  onClose: () => void;
  sources: DataSourceItem[];
  onCreate: (pipeline: PipelineItem) => void;
}

export function CreatePipelineModal({
  open,
  onClose,
  sources,
  onCreate,
}: CreatePipelineModalProps) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedSource, setSelectedSource] = useState("");
  const [destination, setDestination] = useState("");
  const [schedule, setSchedule] = useState("Every 6 hours");
  const [error, setError] = useState<string | null>(null);

  const effectiveSource = selectedSource || sources[0]?.name || "";

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Pipeline name is required.");
      return;
    }

    const sourceLabel = effectiveSource || "Unassigned Source";
    const destLabel = destination.trim() || "silver.target_table";
    const matchedSource = sources.find((s) => s.name === effectiveSource);

    const newPipeline: PipelineItem = {
      id: `pip-${Date.now()}`,
      name: name.trim(),
      description:
        description.trim() || "Custom lakehouse workflow.",
      source: sourceLabel,
      destination: destLabel,
      schedule,
      lastExecution: "Not yet run",
      status: "Active",
      successRate: 100,
      avgDuration: "—",
      recordsPerRun: matchedSource?.totalRecords ?? 0,
      stages: [
        {
          id: `st-${Date.now()}-1`,
          type: "Extract",
          label: `Extract ${sourceLabel}`,
          configSummary: "Read latest partition",
          target: destLabel,
        },
        {
          id: `st-${Date.now()}-2`,
          type: "Validate",
          label: "Validate Schema",
          configSummary: "Verify non-null keys & types",
          target: destLabel,
        },
        {
          id: `st-${Date.now()}-3`,
          type: "Transform",
          label: "Normalize Records",
          configSummary: "Standardize fields & deduplicate",
          target: destLabel,
        },
        {
          id: `st-${Date.now()}-4`,
          type: "Load",
          label: "Write Target Table",
          configSummary: "Commit to target layer",
          target: destLabel,
        },
      ],
      errorLogs: [],
    };

    onCreate(newPipeline);
    setName("");
    setDescription("");
    setDestination("");
    setError(null);
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Create Data Pipeline"
      description="Configure source, destination, schedule, and default Extract → Validate → Transform → Load stages."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <FieldLabel htmlFor="pip-name">Pipeline Name</FieldLabel>
          <Input
            id="pip-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Enter pipeline name"
          />
        </div>

        <div>
          <FieldLabel htmlFor="pip-desc">Description</FieldLabel>
          <Textarea
            id="pip-desc"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe transformations and target layer..."
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <FieldLabel htmlFor="pip-source">Source</FieldLabel>
            {sources.length > 0 ? (
              <Select
                id="pip-source"
                value={effectiveSource}
                onChange={(e) => setSelectedSource(e.target.value)}
              >
                {sources.map((s) => (
                  <option key={s.id} value={s.name}>
                    {s.name}
                  </option>
                ))}
              </Select>
            ) : (
              <Input
                id="pip-source"
                value={selectedSource}
                onChange={(e) => setSelectedSource(e.target.value)}
                placeholder="Enter source name"
              />
            )}
          </div>
          <div>
            <FieldLabel htmlFor="pip-schedule">Schedule</FieldLabel>
            <Select
              id="pip-schedule"
              value={schedule}
              onChange={(e) => setSchedule(e.target.value)}
            >
              <option value="Every 15 minutes">Every 15 minutes</option>
              <option value="Hourly">Hourly</option>
              <option value="Every 6 hours">Every 6 hours</option>
              <option value="Daily at 20:00 UTC">Daily at 20:00 UTC</option>
            </Select>
          </div>
        </div>

        <div>
          <FieldLabel htmlFor="pip-dest">Destination Layer / Table</FieldLabel>
          <Input
            id="pip-dest"
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
            placeholder="e.g., silver.target_table"
            className="font-mono text-xs"
          />
        </div>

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
            Create Pipeline
          </Button>
        </div>
      </form>
    </Modal>
  );
}
