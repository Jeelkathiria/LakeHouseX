import { useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Copy, FileWarning, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { SearchFilterBar } from "@/components/common/SearchFilterBar";
import { StatCard } from "@/components/common/StatCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { Drawer } from "@/components/ui/drawer";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { QualityCheckResult } from "@/types/platform";

export function QualityPage() {
  const { qualityChecks } = useWorkspaceState();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [selectedIssue, setSelectedIssue] = useState<QualityCheckResult | null>(null);

  const totalChecked = qualityChecks.reduce((s, q) => s + q.totalRecords, 0);
  const failedTotal = qualityChecks.reduce((s, q) => s + q.failedRecords, 0);
  const validTotal = Math.max(0, totalChecked - failedTotal);
  const qualityScore =
    totalChecked > 0 ? `${((validTotal / totalChecked) * 100).toFixed(2)}%` : "—";

  const duplicateCount = qualityChecks
    .filter((q) => q.rule === "Duplicate Detection")
    .reduce((s, q) => s + q.failedRecords, 0);

  const missingCount = qualityChecks
    .filter((q) => q.rule === "Null Value Detection")
    .reduce((s, q) => s + q.failedRecords, 0);

  const filteredChecks = useMemo(() => {
    const q = search.trim().toLowerCase();
    return qualityChecks.filter((item) => {
      const matchesStatus = statusFilter === "All" || item.status === statusFilter;
      const matchesQuery =
        !q ||
        item.datasetName.toLowerCase().includes(q) ||
        item.rule.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [qualityChecks, search, statusFilter]);

  const columns: ColumnDef<QualityCheckResult>[] = [
    {
      key: "datasetName",
      header: "Dataset",
      sortable: true,
      sortValue: (q) => q.datasetName,
      render: (q) => (
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs font-semibold text-foreground">
            {q.datasetName}
          </span>
          <StatusBadge status={q.layer} />
        </div>
      ),
    },
    {
      key: "rule",
      header: "Rule",
      sortable: true,
      sortValue: (q) => q.rule,
      render: (q) => (
        <div>
          <p className="text-xs font-medium text-foreground">{q.rule}</p>
          <p className="text-[11px] text-muted-foreground line-clamp-1">{q.ruleDescription}</p>
        </div>
      ),
    },
    {
      key: "totalRecords",
      header: "Total Records",
      sortable: true,
      sortValue: (q) => q.totalRecords,
      align: "right",
      render: (q) => (
        <span className="font-mono text-xs text-foreground">
          {q.totalRecords.toLocaleString()}
        </span>
      ),
    },
    {
      key: "failedRecords",
      header: "Failed Records",
      sortable: true,
      sortValue: (q) => q.failedRecords,
      align: "right",
      render: (q) => (
        <span
          className={
            q.failedRecords > 0
              ? "font-mono text-xs font-semibold text-[#B91C1C]"
              : "font-mono text-xs text-muted-foreground"
          }
        >
          {q.failedRecords.toLocaleString()}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      sortValue: (q) => q.status,
      render: (q) => <StatusBadge status={q.status} />,
    },
    {
      key: "lastChecked",
      header: "Last Checked",
      align: "right",
      render: (q) => (
        <span className="font-mono text-xs text-muted-foreground">{q.lastChecked}</span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Quality"
        subtitle="Monitor the accuracy, consistency and reliability of your datasets."
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="Overall Quality Score" value={qualityScore} icon={ShieldCheck} />
        <StatCard
          label="Valid Records"
          value={validTotal.toLocaleString()}
          icon={CheckCircle2}
          accent="success"
        />
        <StatCard
          label="Invalid Records"
          value={failedTotal.toLocaleString()}
          icon={AlertCircle}
          accent="danger"
        />
        <StatCard
          label="Duplicate Records"
          value={duplicateCount.toLocaleString()}
          icon={Copy}
          accent="neutral"
        />
        <StatCard
          label="Missing Values"
          value={missingCount.toLocaleString()}
          icon={FileWarning}
          accent="neutral"
        />
      </div>

      <SearchFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by dataset or quality rule..."
        filters={[
          { label: "All", value: "All" },
          { label: "Passed", value: "Passed" },
          { label: "Warning", value: "Warning" },
          { label: "Failed", value: "Failed" },
        ]}
        activeFilter={statusFilter}
        onFilterChange={setStatusFilter}
      />

      <DataTable
        data={filteredChecks}
        columns={columns}
        keyExtractor={(q) => q.id}
        onRowClick={(item) => setSelectedIssue(item)}
        pageSize={8}
      />

      <Drawer
        open={Boolean(selectedIssue)}
        onClose={() => setSelectedIssue(null)}
        title={selectedIssue ? `${selectedIssue.rule}` : ""}
        subtitle={
          selectedIssue
            ? `Dataset: ${selectedIssue.datasetName} (${selectedIssue.layer})`
            : ""
        }
        headerExtra={selectedIssue && <StatusBadge status={selectedIssue.status} />}
      >
        {selectedIssue && (
          <div className="space-y-5 text-xs">
            <div className="rounded-lg border border-border bg-card p-4 space-y-2">
              <p className="font-semibold text-foreground">Rule Definition</p>
              <p className="text-muted-foreground">{selectedIssue.ruleDescription}</p>
              <div className="grid grid-cols-3 gap-3 pt-2 border-t border-border">
                <div>
                  <span className="text-muted-foreground">Total Checked</span>
                  <p className="mt-0.5 font-mono font-semibold text-foreground">
                    {selectedIssue.totalRecords.toLocaleString()}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">Failed Rows</span>
                  <p className="mt-0.5 font-mono font-semibold text-[#B91C1C]">
                    {selectedIssue.failedRecords.toLocaleString()}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">Last Checked</span>
                  <p className="mt-0.5 font-mono text-foreground">{selectedIssue.lastChecked}</p>
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-border bg-card p-4">
              <h3 className="font-semibold text-foreground">
                Example Invalid Records &amp; Failure Reasons
              </h3>
              {selectedIssue.invalidSamples.length === 0 ? (
                <p className="mt-2 text-muted-foreground">
                  All records passed this rule with zero anomalies.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {selectedIssue.invalidSamples.map((sample) => (
                    <div
                      key={`${sample.rowNumber}-${sample.identifier}`}
                      className="rounded-md border border-[#F3DFB4] bg-surface p-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-foreground">
                          Row #{sample.rowNumber} · {sample.identifier}
                        </span>
                        <code className="rounded bg-card px-2 py-0.5 font-mono text-[11px] text-[#B91C1C] border border-[#F2CACA]">
                          {sample.fieldValue}
                        </code>
                      </div>
                      <p className="mt-1.5 text-muted-foreground">{sample.reason}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}
