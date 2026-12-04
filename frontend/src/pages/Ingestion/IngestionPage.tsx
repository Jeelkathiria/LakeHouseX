import { useMemo, useState } from "react";
import { UploadCloud } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { SearchFilterBar } from "@/components/common/SearchFilterBar";
import { StatusBadge } from "@/components/common/StatusBadge";
import { IngestionWorkflowModal } from "@/components/modals/IngestionWorkflowModal";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Drawer } from "@/components/ui/drawer";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { IngestionJob } from "@/types/platform";

export function IngestionPage() {
  const { sources, ingestionJobs, addIngestionJob } = useWorkspaceState();
  const { showToast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [modalOpen, setModalOpen] = useState(false);
  const [selectedJob, setSelectedJob] = useState<IngestionJob | null>(null);

  const filteredJobs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return ingestionJobs.filter((job) => {
      const matchesStatus = statusFilter === "All" || job.status === statusFilter;
      const matchesQuery =
        !q ||
        job.id.toLowerCase().includes(q) ||
        job.sourceName.toLowerCase().includes(q) ||
        job.targetDataset.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [ingestionJobs, search, statusFilter]);

  const columns: ColumnDef<IngestionJob>[] = [
    {
      key: "id",
      header: "Job ID",
      sortable: true,
      sortValue: (j) => j.id,
      render: (j) => <span className="font-mono text-xs font-medium text-foreground">{j.id}</span>,
    },
    {
      key: "sourceName",
      header: "Source",
      sortable: true,
      sortValue: (j) => j.sourceName,
      render: (j) => (
        <div>
          <p className="font-medium text-foreground">{j.sourceName}</p>
          <p className="font-mono text-[11px] text-muted-foreground">{j.targetDataset}</p>
        </div>
      ),
    },
    {
      key: "destinationLayer",
      header: "Destination Layer",
      sortable: true,
      sortValue: (j) => j.destinationLayer,
      render: (j) => <StatusBadge status={j.destinationLayer} />,
    },
    {
      key: "fileFormat",
      header: "Format",
      render: (j) => (
        <Badge variant="default" className="font-mono text-[11px]">
          {j.fileFormat}
        </Badge>
      ),
    },
    {
      key: "recordCount",
      header: "Record Count",
      sortable: true,
      sortValue: (j) => j.recordCount,
      align: "right",
      render: (j) => (
        <span className="font-mono text-xs text-foreground">
          {j.recordCount.toLocaleString()}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      sortValue: (j) => j.status,
      render: (j) => <StatusBadge status={j.status} />,
    },
    {
      key: "executionTime",
      header: "Execution Time",
      align: "right",
      render: (j) => (
        <span className="font-mono text-xs text-muted-foreground">{j.executionTime}</span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Ingestion"
        subtitle="Bring structured and semi-structured data into your lakehouse."
        actions={
          <Button variant="primary" size="md" onClick={() => setModalOpen(true)}>
            <UploadCloud className="h-4 w-4" />
            <span>Upload New Data</span>
          </Button>
        }
      />

      <SearchFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search job ID, source, or target dataset..."
        filters={[
          { label: "All", value: "All" },
          { label: "Successful", value: "Successful" },
          { label: "Running", value: "Running" },
          { label: "Pending", value: "Pending" },
          { label: "Failed", value: "Failed" },
        ]}
        activeFilter={statusFilter}
        onFilterChange={setStatusFilter}
      />

      <DataTable
        data={filteredJobs}
        columns={columns}
        keyExtractor={(j) => j.id}
        onRowClick={(job) => setSelectedJob(job)}
        pageSize={8}
      />

      <IngestionWorkflowModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        sources={sources}
        onStartIngestion={(job, source) => {
          addIngestionJob(job, source);
          showToast({
            title: `Ingestion job ${job.id} completed`,
            description: `Loaded ${job.sourceName} into ${job.destinationLayer} (${job.targetDataset}).`,
            tone: "success",
          });
        }}
      />

      <Drawer
        open={Boolean(selectedJob)}
        onClose={() => setSelectedJob(null)}
        title={selectedJob ? `Ingestion Job ${selectedJob.id}` : ""}
        subtitle={selectedJob ? `${selectedJob.sourceName} → ${selectedJob.targetDataset}` : ""}
        headerExtra={selectedJob && <StatusBadge status={selectedJob.status} />}
      >
        {selectedJob && (
          <div className="space-y-5 text-xs">
            <dl className="grid grid-cols-2 gap-4 rounded-lg border border-border bg-card p-4">
              <div>
                <dt className="text-muted-foreground">Source Type</dt>
                <dd className="mt-1 font-mono font-medium text-foreground">{selectedJob.sourceType}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Destination Layer</dt>
                <dd className="mt-1"><StatusBadge status={selectedJob.destinationLayer} /></dd>
              </div>
              <div>
                <dt className="text-muted-foreground">File Format</dt>
                <dd className="mt-1 font-mono font-medium text-foreground">{selectedJob.fileFormat}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Records Ingested</dt>
                <dd className="mt-1 font-mono font-medium text-foreground">
                  {selectedJob.recordCount.toLocaleString()}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Started At</dt>
                <dd className="mt-1 font-mono text-foreground">{selectedJob.startedAt}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Execution Time</dt>
                <dd className="mt-1 font-mono text-foreground">{selectedJob.executionTime}</dd>
              </div>
            </dl>

            <div className="rounded-lg border border-border bg-card p-4">
              <p className="mb-2 font-semibold text-foreground">Ingestion Trace (Mock)</p>
              <pre className="overflow-x-auto rounded-md bg-surface p-3 font-mono text-[11px] leading-relaxed text-foreground">
{`[INFO] Source: ${selectedJob.sourceName} (${selectedJob.sourceType})
[INFO] Target: ${selectedJob.destinationLayer.toLowerCase()}.${selectedJob.targetDataset}
[INFO] Format: ${selectedJob.fileFormat}
[INFO] Records processed: ${selectedJob.recordCount.toLocaleString()}
[INFO] Status: ${selectedJob.status}`}
              </pre>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}
