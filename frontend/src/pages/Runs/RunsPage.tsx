import { useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Clock } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { SearchFilterBar } from "@/components/common/SearchFilterBar";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { Badge } from "@/components/ui/badge";
import { Drawer } from "@/components/ui/drawer";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { PipelineRun } from "@/types/platform";

export function RunsPage() {
  const { runs } = useWorkspaceState();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [selectedRun, setSelectedRun] = useState<PipelineRun | null>(null);

  const filteredRuns = useMemo(() => {
    const q = search.trim().toLowerCase();
    return runs.filter((run) => {
      const matchesStatus = statusFilter === "All" || run.status === statusFilter;
      const matchesQuery =
        !q ||
        run.id.toLowerCase().includes(q) ||
        run.pipelineName.toLowerCase().includes(q) ||
        run.executionType.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [runs, search, statusFilter]);

  const columns: ColumnDef<PipelineRun>[] = [
    {
      key: "id",
      header: "Execution ID",
      sortable: true,
      sortValue: (r) => r.id,
      render: (r) => (
        <span className="font-mono text-xs font-semibold text-foreground">{r.id}</span>
      ),
    },
    {
      key: "pipelineName",
      header: "Pipeline",
      sortable: true,
      sortValue: (r) => r.pipelineName,
      render: (r) => <span className="text-xs font-medium text-foreground">{r.pipelineName}</span>,
    },
    {
      key: "executionType",
      header: "Execution Type",
      render: (r) => (
        <Badge variant="default" className="font-mono text-[11px]">
          {r.executionType}
        </Badge>
      ),
    },
    {
      key: "startTime",
      header: "Start Time",
      sortable: true,
      sortValue: (r) => r.startTime,
      render: (r) => (
        <span className="font-mono text-xs text-muted-foreground">{r.startTime}</span>
      ),
    },
    {
      key: "duration",
      header: "Duration",
      render: (r) => (
        <span className="font-mono text-xs text-muted-foreground">{r.duration}</span>
      ),
    },
    {
      key: "recordsProcessed",
      header: "Records Processed",
      sortable: true,
      sortValue: (r) => r.recordsProcessed,
      align: "right",
      render: (r) => (
        <span className="font-mono text-xs font-medium text-foreground">
          {r.recordsProcessed.toLocaleString()}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      sortValue: (r) => r.status,
      align: "right",
      render: (r) => <StatusBadge status={r.status} />,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Execution History"
        subtitle="Track every ingestion and pipeline execution."
      />

      <SearchFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by execution ID or pipeline name..."
        filters={[
          { label: "All", value: "All" },
          { label: "Successful", value: "Successful" },
          { label: "Failed", value: "Failed" },
          { label: "Running", value: "Running" },
          { label: "Pending", value: "Pending" },
        ]}
        activeFilter={statusFilter}
        onFilterChange={setStatusFilter}
      />

      <DataTable
        data={filteredRuns}
        columns={columns}
        keyExtractor={(r) => r.id}
        onRowClick={(run) => setSelectedRun(run)}
        pageSize={8}
      />

      <Drawer
        open={Boolean(selectedRun)}
        onClose={() => setSelectedRun(null)}
        title={selectedRun ? `Execution ${selectedRun.id}` : ""}
        subtitle={selectedRun?.pipelineName}
        headerExtra={selectedRun && <StatusBadge status={selectedRun.status} />}
        widthClass="max-w-2xl"
      >
        {selectedRun && (
          <div className="space-y-5 text-xs">
            <dl className="grid grid-cols-2 gap-4 rounded-lg border border-border bg-card p-4 sm:grid-cols-4">
              <div>
                <dt className="text-muted-foreground">Started At</dt>
                <dd className="mt-1 font-mono text-foreground">{selectedRun.startTime}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Completed At</dt>
                <dd className="mt-1 font-mono text-foreground">{selectedRun.completedAt}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Duration</dt>
                <dd className="mt-1 font-mono font-semibold text-foreground">{selectedRun.duration}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Records</dt>
                <dd className="mt-1 font-mono font-semibold text-foreground">
                  {selectedRun.recordsProcessed.toLocaleString()}
                </dd>
              </div>
            </dl>

            {selectedRun.errorMessage && (
              <div className="flex items-start gap-2.5 rounded-lg border border-[#F2CACA] bg-[#FEF2F2] p-3.5 text-[#B91C1C]">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="font-semibold">Error Message</p>
                  <p className="mt-0.5 font-mono text-[11px]">{selectedRun.errorMessage}</p>
                </div>
              </div>
            )}

            <div className="rounded-lg border border-border bg-card p-4">
              <h3 className="font-semibold text-foreground">Execution Stages</h3>
              <div className="mt-3 space-y-2">
                {selectedRun.stages.map((st) => (
                  <div
                    key={st.name}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-background px-3 py-2"
                  >
                    <div className="flex items-center gap-2">
                      {st.status === "Successful" ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#228B44]" />
                      ) : st.status === "Failed" ? (
                        <AlertCircle className="h-3.5 w-3.5 text-[#DC2626]" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 text-primary-deep" />
                      )}
                      <span className="font-mono font-semibold text-foreground">{st.name}</span>
                    </div>
                    <div className="flex items-center gap-3 font-mono text-[11px] text-muted-foreground">
                      <span>in: {st.recordsIn.toLocaleString()}</span>
                      <span>out: {st.recordsOut.toLocaleString()}</span>
                      <span>{st.duration}</span>
                      <StatusBadge status={st.status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-border bg-card p-4">
              <h3 className="font-semibold text-foreground">Execution Logs</h3>
              <pre className="mt-3 overflow-x-auto rounded-md bg-surface p-3.5 font-mono text-[11px] leading-relaxed text-foreground">
                {selectedRun.logs.join("\n")}
              </pre>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}
