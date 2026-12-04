import { useMemo, useState } from "react";
import { FileCode2, FileSpreadsheet, Globe, Plus } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { SearchFilterBar } from "@/components/common/SearchFilterBar";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ConnectSourceModal } from "@/components/modals/ConnectSourceModal";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { DataSourceItem } from "@/types/platform";

export function SourcesPage() {
  const { sources, addSource } = useWorkspaceState();
  const { showToast } = useToast();

  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("All");
  const [modalOpen, setModalOpen] = useState(false);

  const filteredSources = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sources.filter((src) => {
      const matchesType = typeFilter === "All" || src.type === typeFilter;
      const matchesQuery =
        !q ||
        src.name.toLowerCase().includes(q) ||
        src.endpointOrFile.toLowerCase().includes(q);
      return matchesType && matchesQuery;
    });
  }, [sources, search, typeFilter]);

  const columns: ColumnDef<DataSourceItem>[] = [
    {
      key: "name",
      header: "Source Name",
      sortable: true,
      sortValue: (s) => s.name,
      render: (s) => (
        <div>
          <p className="font-medium text-foreground">{s.name}</p>
          <p className="mt-0.5 truncate max-w-xs font-mono text-[11px] text-muted-foreground">
            {s.endpointOrFile}
          </p>
        </div>
      ),
    },
    {
      key: "type",
      header: "Source Type",
      sortable: true,
      sortValue: (s) => s.type,
      render: (s) => {
        const Icon =
          s.type === "CSV"
            ? FileSpreadsheet
            : s.type === "JSON"
              ? FileCode2
              : Globe;
        return (
          <Badge variant="cream" className="font-mono text-[11px]">
            <Icon className="h-3 w-3 text-primary-deep" />
            <span>{s.type}</span>
          </Badge>
        );
      },
    },
    {
      key: "status",
      header: "Connection Status",
      sortable: true,
      sortValue: (s) => s.status,
      render: (s) => <StatusBadge status={s.status} />,
    },
    {
      key: "lastSync",
      header: "Last Synchronized",
      render: (s) => (
        <span className="font-mono text-xs text-muted-foreground">{s.lastSync}</span>
      ),
    },
    {
      key: "totalRecords",
      header: "Total Records",
      sortable: true,
      sortValue: (s) => s.totalRecords,
      align: "right",
      render: (s) => (
        <span className="font-mono text-xs font-medium text-foreground">
          {s.totalRecords.toLocaleString()}
        </span>
      ),
    },
    {
      key: "createdAt",
      header: "Created Date",
      sortable: true,
      sortValue: (s) => s.createdAt,
      align: "right",
      render: (s) => (
        <span className="font-mono text-xs text-muted-foreground">{s.createdAt}</span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Sources"
        subtitle="Connect and manage the sources feeding your data platform."
        actions={
          <Button variant="primary" size="md" onClick={() => setModalOpen(true)}>
            <Plus className="h-4 w-4" />
            <span>Connect Source</span>
          </Button>
        }
      />

      {/* Source Type Summary Strip */}
      <div className="grid gap-4 sm:grid-cols-3">
        {(
          [
            { label: "CSV Files", type: "CSV", icon: FileSpreadsheet },
            { label: "JSON Files", type: "JSON", icon: FileCode2 },
            { label: "REST APIs", type: "REST API", icon: Globe },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          const matching = sources.filter((s) => s.type === item.type);
          const records = matching.reduce((acc, s) => acc + s.totalRecords, 0);
          return (
            <div
              key={item.type}
              className="flex items-center justify-between rounded-lg border border-border bg-card p-4"
            >
              <div className="flex items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[#F3D5B5] bg-secondary text-primary-deep">
                  <Icon className="h-4.5 w-4.5" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-foreground">{item.label}</p>
                  <p className="font-mono text-[11px] text-muted-foreground">
                    {records.toLocaleString()} records
                  </p>
                </div>
              </div>
              <span className="font-mono text-lg font-semibold text-foreground">
                {matching.length}
              </span>
            </div>
          );
        })}
      </div>

      <SearchFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search sources by name or endpoint..."
        filters={[
          { label: "All", value: "All" },
          { label: "CSV", value: "CSV" },
          { label: "JSON", value: "JSON" },
          { label: "REST API", value: "REST API" },
        ]}
        activeFilter={typeFilter}
        onFilterChange={setTypeFilter}
      />

      <DataTable
        data={filteredSources}
        columns={columns}
        keyExtractor={(s) => s.id}
        pageSize={8}
      />

      <ConnectSourceModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onConnect={(newSource) => {
          addSource(newSource);
          showToast({
            title: `Connected "${newSource.name}"`,
            description: `${newSource.type} connector registered in workspace.`,
            tone: "success",
          });
        }}
      />
    </div>
  );
}
