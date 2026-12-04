import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { SearchFilterBar } from "@/components/common/SearchFilterBar";
import { StatusBadge } from "@/components/common/StatusBadge";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { Badge } from "@/components/ui/badge";
import { Drawer } from "@/components/ui/drawer";
import { Tabs } from "@/components/ui/tabs";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { DatasetItem } from "@/types/platform";

export function DatasetsPage() {
  const { datasets } = useWorkspaceState();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialLayer = searchParams.get("layer") ?? "All";
  const [search, setSearch] = useState("");
  const [layerFilter, setLayerFilter] = useState(
    ["Bronze", "Silver", "Gold"].includes(initialLayer) ? initialLayer : "All",
  );
  const [selectedDataset, setSelectedDataset] = useState<DatasetItem | null>(null);
  const [drawerTab, setDrawerTab] = useState<"overview" | "schema" | "records" | "history">(
    "overview",
  );
  const [samplePage, setSamplePage] = useState(1);

  useEffect(() => {
    const paramLayer = searchParams.get("layer");
    if (paramLayer && ["Bronze", "Silver", "Gold"].includes(paramLayer)) {
      setLayerFilter(paramLayer);
    }
  }, [searchParams]);

  const handleLayerChange = (val: string) => {
    setLayerFilter(val);
    if (val === "All") {
      searchParams.delete("layer");
    } else {
      searchParams.set("layer", val);
    }
    setSearchParams(searchParams, { replace: true });
  };

  const filteredDatasets = useMemo(() => {
    const q = search.trim().toLowerCase();
    return datasets.filter((ds) => {
      const matchesLayer = layerFilter === "All" || ds.layer === layerFilter;
      const matchesQuery =
        !q ||
        ds.name.toLowerCase().includes(q) ||
        ds.source.toLowerCase().includes(q) ||
        ds.format.toLowerCase().includes(q);
      return matchesLayer && matchesQuery;
    });
  }, [datasets, search, layerFilter]);

  const columns: ColumnDef<DatasetItem>[] = [
    {
      key: "name",
      header: "Dataset Name",
      sortable: true,
      sortValue: (d) => d.name,
      render: (d) => (
        <div>
          <p className="font-mono text-xs font-semibold text-foreground">{d.name}</p>
          <p className="mt-0.5 text-xs text-muted-foreground line-clamp-1">{d.description}</p>
        </div>
      ),
    },
    {
      key: "source",
      header: "Source",
      sortable: true,
      sortValue: (d) => d.source,
      render: (d) => <span className="text-xs text-foreground">{d.source}</span>,
    },
    {
      key: "format",
      header: "Format",
      render: (d) => (
        <Badge variant="default" className="font-mono text-[11px]">
          {d.format}
        </Badge>
      ),
    },
    {
      key: "layer",
      header: "Data Layer",
      sortable: true,
      sortValue: (d) => d.layer,
      render: (d) => <StatusBadge status={d.layer} />,
    },
    {
      key: "recordCount",
      header: "Record Count",
      sortable: true,
      sortValue: (d) => d.recordCount,
      align: "right",
      render: (d) => (
        <span className="font-mono text-xs font-medium text-foreground">
          {d.recordCount.toLocaleString()}
        </span>
      ),
    },
    {
      key: "sizeMb",
      header: "Size",
      sortable: true,
      sortValue: (d) => d.sizeMb,
      align: "right",
      render: (d) => (
        <span className="font-mono text-xs text-muted-foreground">{d.sizeBytesLabel}</span>
      ),
    },
    {
      key: "lastUpdated",
      header: "Last Updated",
      align: "right",
      render: (d) => (
        <span className="font-mono text-xs text-muted-foreground">{d.lastUpdated}</span>
      ),
    },
  ];

  const samplePageSize = 5;
  const sampleRows = selectedDataset
    ? selectedDataset.sampleRecords.slice(
        (samplePage - 1) * samplePageSize,
        samplePage * samplePageSize,
      )
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Datasets"
        subtitle="Explore and manage the datasets available in your lakehouse."
      />

      <SearchFilterBar
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search datasets by name, source, or format..."
        filters={[
          { label: "All Layers", value: "All" },
          { label: "Bronze", value: "Bronze" },
          { label: "Silver", value: "Silver" },
          { label: "Gold", value: "Gold" },
        ]}
        activeFilter={layerFilter}
        onFilterChange={handleLayerChange}
      />

      <DataTable
        data={filteredDatasets}
        columns={columns}
        keyExtractor={(d) => d.id}
        onRowClick={(ds) => {
          setSelectedDataset(ds);
          setDrawerTab("overview");
          setSamplePage(1);
        }}
        pageSize={8}
      />

      {/* Dataset Details Drawer */}
      <Drawer
        open={Boolean(selectedDataset)}
        onClose={() => setSelectedDataset(null)}
        title={selectedDataset?.name ?? ""}
        subtitle={selectedDataset?.description}
        headerExtra={selectedDataset && <StatusBadge status={selectedDataset.layer} />}
        widthClass="max-w-3xl"
      >
        {selectedDataset && (
          <div className="space-y-5">
            <Tabs
              activeTab={drawerTab}
              onChange={setDrawerTab}
              items={[
                { id: "overview", label: "Overview" },
                { id: "schema", label: "Schema", count: selectedDataset.schema.length },
                {
                  id: "records",
                  label: "Sample Records",
                  count: selectedDataset.sampleRecords.length,
                },
                { id: "history", label: "Versions & History" },
              ]}
            />

            {drawerTab === "overview" && (
              <div className="space-y-4">
                <dl className="grid grid-cols-2 gap-4 rounded-lg border border-border bg-card p-4 text-xs sm:grid-cols-3">
                  <div>
                    <dt className="text-muted-foreground">Data Layer</dt>
                    <dd className="mt-1"><StatusBadge status={selectedDataset.layer} /></dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Format</dt>
                    <dd className="mt-1 font-mono font-medium text-foreground">{selectedDataset.format}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Source</dt>
                    <dd className="mt-1 font-medium text-foreground">{selectedDataset.source}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Total Records</dt>
                    <dd className="mt-1 font-mono font-semibold text-foreground">
                      {selectedDataset.recordCount.toLocaleString()}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Storage Size</dt>
                    <dd className="mt-1 font-mono font-semibold text-foreground">
                      {selectedDataset.sizeBytesLabel}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Last Updated</dt>
                    <dd className="mt-1 font-mono text-foreground">{selectedDataset.lastUpdated}</dd>
                  </div>
                </dl>

                <div className="rounded-lg border border-border bg-card p-4 text-xs">
                  <h3 className="font-semibold text-foreground">Data Statistics</h3>
                  <div className="mt-3 grid gap-3 sm:grid-cols-3">
                    <div className="rounded-md bg-surface p-3">
                      <p className="text-muted-foreground">Columns</p>
                      <p className="mt-1 font-mono text-lg font-semibold text-foreground">
                        {selectedDataset.schema.length}
                      </p>
                    </div>
                    <div className="rounded-md bg-surface p-3">
                      <p className="text-muted-foreground">Non-Null Columns</p>
                      <p className="mt-1 font-mono text-lg font-semibold text-foreground">
                        {selectedDataset.schema.filter((c) => !c.nullable).length}
                      </p>
                    </div>
                    <div className="rounded-md bg-surface p-3">
                      <p className="text-muted-foreground">Latest Snapshot</p>
                      <p className="mt-1 font-mono text-lg font-semibold text-primary-deep">
                        {selectedDataset.versions[0]?.version ?? "v1"}
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {drawerTab === "schema" && (
              <div className="overflow-hidden rounded-lg border border-border bg-card">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-surface text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Column Name</th>
                      <th className="px-4 py-2.5 font-medium">Data Type</th>
                      <th className="px-4 py-2.5 font-medium">Null %</th>
                      <th className="px-4 py-2.5 font-medium">Description</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/80">
                    {selectedDataset.schema.map((col) => (
                      <tr key={col.name}>
                        <td className="px-4 py-2.5 font-mono font-medium text-foreground">
                          {col.name}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-primary-deep">
                          {col.type}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-muted-foreground">
                          {col.nullPercentage.toFixed(1)}%
                        </td>
                        <td className="px-4 py-2.5 text-muted-foreground">
                          {col.description}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {drawerTab === "records" && (
              <div className="overflow-hidden rounded-lg border border-border bg-card">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-surface text-muted-foreground">
                      <tr>
                        {selectedDataset.schema.map((col) => (
                          <th key={col.name} className="px-3.5 py-2.5 font-mono font-medium whitespace-nowrap">
                            {col.name}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/80 font-mono text-[11px]">
                      {sampleRows.map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-surface/60">
                          {selectedDataset.schema.map((col) => (
                            <td key={col.name} className="px-3.5 py-2.5 whitespace-nowrap text-foreground">
                              {row[col.name] === null || row[col.name] === undefined ? (
                                <span className="italic text-muted-foreground">NULL</span>
                              ) : (
                                String(row[col.name])
                              )}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  currentPage={samplePage}
                  totalItems={selectedDataset.sampleRecords.length}
                  pageSize={samplePageSize}
                  onPageChange={setSamplePage}
                />
              </div>
            )}

            {drawerTab === "history" && (
              <div className="space-y-4 text-xs">
                <div className="rounded-lg border border-border bg-card p-4">
                  <h3 className="font-semibold text-foreground">Version Information</h3>
                  <div className="mt-3 divide-y divide-border/80">
                    {selectedDataset.versions.map((ver) => (
                      <div key={ver.version} className="flex items-center justify-between gap-3 py-2.5">
                        <div>
                          <span className="font-mono font-semibold text-primary-deep">
                            {ver.version}
                          </span>
                          <p className="mt-0.5 text-muted-foreground">{ver.note}</p>
                        </div>
                        <div className="text-right font-mono">
                          <p className="text-foreground">{ver.recordsDelta}</p>
                          <p className="text-[11px] text-muted-foreground">{ver.updatedAt}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-card p-4">
                  <h3 className="font-semibold text-foreground">Processing History</h3>
                  <div className="mt-3 divide-y divide-border/80">
                    {selectedDataset.processingHistory.map((proc) => (
                      <div key={proc.runId} className="flex items-center justify-between gap-3 py-2.5">
                        <div>
                          <p className="font-medium text-foreground">{proc.pipelineName}</p>
                          <p className="font-mono text-[11px] text-muted-foreground">
                            {proc.runId} · {proc.timestamp}
                          </p>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="font-mono text-foreground">
                            {proc.recordsAffected.toLocaleString()} rows
                          </span>
                          <StatusBadge status={proc.status} />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </Drawer>
    </div>
  );
}
