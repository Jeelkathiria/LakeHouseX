import { useMemo, useState } from "react";
import { ArrowRight, Play, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/common/PageHeader";
import { SearchFilterBar } from "@/components/common/SearchFilterBar";
import { StatusBadge } from "@/components/common/StatusBadge";
import { CreatePipelineModal } from "@/components/modals/CreatePipelineModal";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { Button } from "@/components/ui/button";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { PipelineItem } from "@/types/platform";

export function PipelinesPage() {
  const { pipelines, sources, addPipeline, triggerPipelineRun } = useWorkspaceState();
  const { showToast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [createOpen, setCreateOpen] = useState(false);

  const filteredPipelines = useMemo(() => {
    const q = search.trim().toLowerCase();
    return pipelines.filter((p) => {
      const matchesStatus = statusFilter === "All" || p.status === statusFilter;
      const matchesQuery =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.description.toLowerCase().includes(q) ||
        p.source.toLowerCase().includes(q) ||
        p.destination.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [pipelines, search, statusFilter]);

  const handleRun = (e: React.MouseEvent, pipeline: PipelineItem) => {
    e.stopPropagation();
    const run = triggerPipelineRun(pipeline.id);
    if (run) {
      showToast({
        title: `Executed "${pipeline.name}"`,
        description: `Mock run ${run.id} completed (${run.recordsProcessed.toLocaleString()} records).`,
        tone: "success",
      });
    }
  };

  const columns: ColumnDef<PipelineItem>[] = [
    {
      key: "name",
      header: "Pipeline",
      sortable: true,
      sortValue: (p) => p.name,
      render: (p) => (
        <div className="max-w-xs">
          <Link
            to={`/app/pipelines/${p.id}`}
            className="font-semibold text-foreground hover:text-primary-deep hover:underline"
          >
            {p.name}
          </Link>
          <p className="mt-0.5 text-xs text-muted-foreground line-clamp-1">
            {p.description}
          </p>
        </div>
      ),
    },
    {
      key: "flow",
      header: "Source → Destination",
      render: (p) => (
        <div className="text-xs">
          <p className="text-foreground">{p.source}</p>
          <p className="font-mono text-[11px] text-muted-foreground">→ {p.destination}</p>
        </div>
      ),
    },
    {
      key: "schedule",
      header: "Schedule",
      render: (p) => <span className="font-mono text-xs text-muted-foreground">{p.schedule}</span>,
    },
    {
      key: "lastExecution",
      header: "Last Execution",
      render: (p) => (
        <span className="font-mono text-xs text-muted-foreground">{p.lastExecution}</span>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      sortValue: (p) => p.status,
      render: (p) => <StatusBadge status={p.status} />,
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (p) => (
        <div className="flex items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={(e) => handleRun(e, p)}
          >
            <Play className="h-3 w-3 text-primary-deep" />
            <span>Run</span>
          </Button>
          <Button asChild variant="ghost" size="sm">
            <Link to={`/app/pipelines/${p.id}`}>
              <span>Details</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Pipelines"
        subtitle="Build, monitor and manage your data processing workflows."
        actions={
          <Button variant="primary" size="md" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            <span>Create Pipeline</span>
          </Button>
        }
      />

      <SearchFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search pipelines by name, source, or target..."
        filters={[
          { label: "All", value: "All" },
          { label: "Active", value: "Active" },
          { label: "Running", value: "Running" },
          { label: "Failed", value: "Failed" },
          { label: "Paused", value: "Paused" },
        ]}
        activeFilter={statusFilter}
        onFilterChange={setStatusFilter}
      />

      <DataTable
        data={filteredPipelines}
        columns={columns}
        keyExtractor={(p) => p.id}
        pageSize={8}
      />

      <CreatePipelineModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        sources={sources}
        onCreate={(pipeline) => {
          addPipeline(pipeline);
          showToast({
            title: `Pipeline "${pipeline.name}" created`,
            description: "Ready in workspace builder and execution list.",
            tone: "success",
          });
        }}
      />
    </div>
  );
}
