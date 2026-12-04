import { useMemo, useState } from "react";
import { BarChart3, Calendar } from "lucide-react";
import {
  DatasetGrowthChart,
  LayerStorageChart,
  PipelineSuccessRateChart,
  QualityTrendChart,
  RecordsProcessedChart,
  SourceDistributionChart,
} from "@/components/charts/AnalyticsCharts";
import { ChartCard } from "@/components/charts/ChartCard";
import { EmptyState } from "@/components/common/EmptyState";
import { PageHeader } from "@/components/common/PageHeader";
import { Select } from "@/components/ui/input";
import {
  buildLayerStorage,
  buildLiveAnalyticsSeries,
  buildSourceDistribution,
  type DateRangeOption,
} from "@/data/mockAnalytics";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";

export function AnalyticsPage() {
  const { datasets, sources, runs, qualityChecks } = useWorkspaceState();
  const [dateRange, setDateRange] = useState<DateRangeOption>("7d");
  const [selectedDataset, setSelectedDataset] = useState<string>("all");

  const filteredDatasets = useMemo(() => {
    if (selectedDataset === "all") return datasets;
    return datasets.filter((d) => d.id === selectedDataset);
  }, [datasets, selectedDataset]);

  const seriesData = useMemo(
    () => buildLiveAnalyticsSeries(filteredDatasets, runs, qualityChecks),
    [filteredDatasets, runs, qualityChecks],
  );

  const sourceDistribution = useMemo(
    () => buildSourceDistribution(sources),
    [sources],
  );

  const layerStorage = useMemo(
    () => buildLayerStorage(filteredDatasets),
    [filteredDatasets],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        subtitle="Explore insights from your processed datasets."
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-1 rounded-lg border border-border bg-card p-1">
              <Calendar className="ml-2 h-3.5 w-3.5 text-muted-foreground" />
              {(["7d", "30d", "90d"] as DateRangeOption[]).map((range) => (
                <button
                  key={range}
                  type="button"
                  onClick={() => setDateRange(range)}
                  className={
                    dateRange === range
                      ? "rounded-md border border-[#F3D5B5] bg-secondary px-2.5 py-1 font-mono text-xs font-semibold text-[#C94D12] cursor-pointer"
                      : "rounded-md px-2.5 py-1 font-mono text-xs text-muted-foreground hover:text-foreground cursor-pointer"
                  }
                >
                  {range}
                </button>
              ))}
            </div>

            <Select
              aria-label="Filter by dataset"
              value={selectedDataset}
              onChange={(e) => setSelectedDataset(e.target.value)}
              className="w-52 text-xs"
            >
              <option value="all">All Lakehouse Datasets</option>
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.layer}: {d.name}
                </option>
              ))}
            </Select>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <ChartCard
          title="Records Processed Over Time"
          subtitle={`Volume processed (${dateRange} window)`}
        >
          {seriesData.length > 0 ? (
            <RecordsProcessedChart data={seriesData} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No processing metrics yet"
              description="Ingest a dataset or execute a pipeline to populate volume metrics."
            />
          )}
        </ChartCard>

        <ChartCard
          title="Dataset Growth"
          subtitle="Cumulative lakehouse storage footprint (MB)"
        >
          {seriesData.length > 0 ? (
            <DatasetGrowthChart data={seriesData} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No storage growth data"
              description="Ingested datasets will appear here as storage grows."
            />
          )}
        </ChartCard>

        <ChartCard
          title="Pipeline Success Rate"
          subtitle="Percentage of pipeline runs completing without errors"
        >
          {runs.length > 0 ? (
            <PipelineSuccessRateChart data={seriesData} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No pipeline runs yet"
              description="Execute a pipeline to track run success rates."
            />
          )}
        </ChartCard>

        <ChartCard
          title="Data Quality Trends"
          subtitle="Average validation pass score across checked tables"
        >
          {qualityChecks.length > 0 ? (
            <QualityTrendChart data={seriesData} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No quality metrics yet"
              description="Quality trends populate after dataset ingestion."
            />
          )}
        </ChartCard>

        <ChartCard
          title="Source Distribution"
          subtitle="Share of ingested records across source formats"
        >
          {sourceDistribution.length > 0 ? (
            <SourceDistributionChart data={sourceDistribution} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No connected sources"
              description="Connect CSV, JSON, or REST API sources to view distribution."
            />
          )}
        </ChartCard>

        <ChartCard
          title="Layer-Wise Storage Usage"
          subtitle="Storage allocation across Bronze, Silver, and Gold zones"
        >
          {layerStorage.length > 0 ? (
            <LayerStorageChart data={layerStorage} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No layer storage yet"
              description="Datasets ingested into Bronze, Silver, or Gold appear here."
            />
          )}
        </ChartCard>
      </div>
    </div>
  );
}
