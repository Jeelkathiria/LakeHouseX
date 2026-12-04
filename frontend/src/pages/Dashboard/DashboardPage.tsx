import { useMemo } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Database,
  HardDrive,
  Layers,
  ShieldCheck,
  Table2,
  Workflow,
} from "lucide-react";
import { Link } from "react-router-dom";
import { ChartCard } from "@/components/charts/ChartCard";
import { PipelineActivityChart } from "@/components/charts/PipelineActivityChart";
import { EmptyState } from "@/components/common/EmptyState";
import { PageHeader } from "@/components/common/PageHeader";
import { StatCard } from "@/components/common/StatCard";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { LayerType } from "@/types/platform";

export function DashboardPage() {
  const { datasets, pipelines, runs, qualityChecks, activities } = useWorkspaceState();

  const totalDatasets = datasets.length;
  const activePipelines = pipelines.filter(
    (p) => p.status === "Active" || p.status === "Running",
  ).length;
  const successfulRuns = runs.filter((r) => r.status === "Successful").length;
  const totalProcessedRecords = runs.reduce((acc, r) => acc + r.recordsProcessed, 0);

  const chartData = useMemo(() => {
    if (runs.length === 0) return [];
    const grouped = new Map<string, { successful: number; failed: number; recordsK: number }>();
    runs.forEach((run) => {
      const dayKey = run.startTime.slice(0, 10) || "Today";
      const current = grouped.get(dayKey) ?? { successful: 0, failed: 0, recordsK: 0 };
      if (run.status === "Successful") current.successful += 1;
      if (run.status === "Failed") current.failed += 1;
      current.recordsK += Math.round(run.recordsProcessed / 1000);
      grouped.set(dayKey, current);
    });
    return Array.from(grouped.entries()).map(([day, vals]) => ({
      day,
      ...vals,
    }));
  }, [runs]);

  const layerStats = (["Bronze", "Silver", "Gold"] as LayerType[]).map((layer) => {
    const layerDatasets = datasets.filter((d) => d.layer === layer);
    const totalRecords = layerDatasets.reduce((sum, d) => sum + d.recordCount, 0);
    const totalMb = layerDatasets.reduce((sum, d) => sum + d.sizeMb, 0);
    return {
      layer,
      count: layerDatasets.length,
      records: totalRecords,
      storage: `${totalMb.toFixed(1)} MB`,
      lastUpdated: layerDatasets[0]?.lastUpdated ?? "—",
    };
  });

  const totalChecked = qualityChecks.reduce((sum, q) => sum + q.totalRecords, 0);
  const failedChecked = qualityChecks.reduce((sum, q) => sum + q.failedRecords, 0);
  const validChecked = Math.max(0, totalChecked - failedChecked);
  const overallQualityPct =
    totalChecked > 0 ? ((validChecked / totalChecked) * 100).toFixed(2) : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Good morning, welcome to LakeHouseX."
        subtitle="Monitor your data platform and track pipeline activity."
        actions={
          <>
            <Button asChild variant="outline" size="sm">
              <Link to="/app/sources">Connect Source</Link>
            </Button>
            <Button asChild variant="primary" size="sm">
              <Link to="/app/pipelines">
                <span>View Pipelines</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </>
        }
      />

      {/* Summary Statistics */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Datasets"
          value={totalDatasets}
          caption="Across Bronze, Silver & Gold"
          icon={Table2}
        />
        <StatCard
          label="Active Pipelines"
          value={activePipelines}
          caption={`${pipelines.length} configured workflows`}
          icon={Workflow}
        />
        <StatCard
          label="Successful Runs"
          value={successfulRuns}
          caption="Recent tracked executions"
          icon={CheckCircle2}
          accent="success"
        />
        <StatCard
          label="Data Processed"
          value={
            totalProcessedRecords >= 1000
              ? `${(totalProcessedRecords / 1000).toFixed(1)}K`
              : totalProcessedRecords
          }
          caption={`${totalProcessedRecords.toLocaleString()} records processed`}
          icon={Database}
        />
      </div>

      {/* Pipeline Activity Chart + Data Quality Overview */}
      <div className="grid gap-6 lg:grid-cols-12">
        <ChartCard
          title="Pipeline Activity"
          subtitle="Pipeline executions by date"
          className="lg:col-span-8"
          action={
            <Link
              to="/app/analytics"
              className="text-xs font-medium text-primary-deep hover:underline"
            >
              Open Analytics
            </Link>
          }
        >
          {chartData.length > 0 ? (
            <PipelineActivityChart data={chartData} />
          ) : (
            <EmptyState
              icon={BarChart3}
              title="No pipeline activity yet"
              description="Create and run a pipeline to see execution trends here."
            />
          )}
        </ChartCard>

        <div className="flex flex-col justify-between rounded-lg border border-border bg-card p-5 lg:col-span-4">
          <div>
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-foreground">
                Data Quality Overview
              </h3>
              <ShieldCheck className="h-4 w-4 text-primary-deep" />
            </div>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Aggregated validation results across active rules
            </p>

            <div className="mt-5 rounded-lg border border-[#F3D5B5] bg-secondary/70 p-4">
              <p className="text-xs text-muted-foreground">Overall Quality Score</p>
              <p className="mt-1 font-mono text-3xl font-semibold text-foreground">
                {overallQualityPct !== null ? `${overallQualityPct}%` : "—"}
              </p>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-card">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-primary to-primary-deep"
                  style={{ width: overallQualityPct ? `${overallQualityPct}%` : "0%" }}
                />
              </div>
            </div>

            <dl className="mt-4 space-y-2.5 text-xs">
              <div className="flex items-center justify-between border-b border-border/70 pb-2">
                <dt className="text-muted-foreground">Total records checked</dt>
                <dd className="font-mono font-medium text-foreground">
                  {totalChecked.toLocaleString()}
                </dd>
              </div>
              <div className="flex items-center justify-between border-b border-border/70 pb-2">
                <dt className="text-muted-foreground">Valid records</dt>
                <dd className="font-mono font-medium text-[#1E6B36]">
                  {validChecked.toLocaleString()}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted-foreground">Failed records</dt>
                <dd className="font-mono font-medium text-[#B91C1C]">
                  {failedChecked.toLocaleString()}
                </dd>
              </div>
            </dl>
          </div>

          <Link
            to="/app/quality"
            className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-primary-deep hover:underline"
          >
            <span>Inspect quality rules</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* Data Layer Overview */}
      <div className="rounded-lg border border-border bg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-4">
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-primary-deep" />
            <h2 className="text-sm font-semibold text-foreground">
              Data Layer Overview
            </h2>
          </div>
          <Link
            to="/app/layers"
            className="text-xs font-medium text-primary-deep hover:underline"
          >
            Explore Architecture
          </Link>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {layerStats.map((item) => (
            <Link
              key={item.layer}
              to={`/app/datasets?layer=${item.layer}`}
              className="group rounded-lg border border-border bg-background p-4 transition-colors hover:border-[#FF8A35]/60 hover:bg-secondary/40"
            >
              <div className="flex items-center justify-between">
                <StatusBadge status={item.layer} />
                <HardDrive className="h-4 w-4 text-muted-foreground group-hover:text-primary-deep" />
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-muted-foreground">Datasets</dt>
                  <dd className="mt-0.5 font-mono text-base font-semibold text-foreground">
                    {item.count}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Storage used</dt>
                  <dd className="mt-0.5 font-mono text-base font-semibold text-foreground">
                    {item.storage}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Total records</dt>
                  <dd className="mt-0.5 font-mono font-medium text-foreground">
                    {item.records.toLocaleString()}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Last updated</dt>
                  <dd className="mt-0.5 font-mono font-medium text-foreground">
                    {item.lastUpdated}
                  </dd>
                </div>
              </dl>
            </Link>
          ))}
        </div>
      </div>

      {/* Recent Pipeline Runs + Recent Activity */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-lg border border-border bg-card p-5 lg:col-span-7">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <h2 className="text-sm font-semibold text-foreground">
              Recent Pipeline Runs
            </h2>
            <Link
              to="/app/runs"
              className="text-xs font-medium text-primary-deep hover:underline"
            >
              View all runs
            </Link>
          </div>

          {runs.length === 0 ? (
            <div className="py-10 text-center text-xs text-muted-foreground">
              No pipeline runs recorded yet.
            </div>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-[11px] text-muted-foreground">
                    <th className="pb-2.5 pr-3 font-medium">Pipeline Name</th>
                    <th className="pb-2.5 pr-3 font-medium">Status</th>
                    <th className="pb-2.5 pr-3 font-medium">Started At</th>
                    <th className="pb-2.5 pr-3 font-medium">Duration</th>
                    <th className="pb-2.5 font-medium text-right">Records</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/80">
                  {runs.slice(0, 5).map((run) => (
                    <tr key={run.id} className="hover:bg-surface/70">
                      <td className="py-3 pr-3 font-medium text-foreground">
                        <Link
                          to={`/app/pipelines/${run.pipelineId}`}
                          className="hover:text-primary-deep hover:underline"
                        >
                          {run.pipelineName}
                        </Link>
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={run.status} />
                      </td>
                      <td className="py-3 pr-3 font-mono text-[11px] text-muted-foreground">
                        {run.startTime}
                      </td>
                      <td className="py-3 pr-3 font-mono text-muted-foreground">
                        {run.duration}
                      </td>
                      <td className="py-3 text-right font-mono text-foreground">
                        {run.recordsProcessed.toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-border bg-card p-5 lg:col-span-5">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-primary-deep" />
              <h2 className="text-sm font-semibold text-foreground">
                Recent Activity
              </h2>
            </div>
            <span className="font-mono text-[11px] text-muted-foreground">
              Event Stream
            </span>
          </div>

          {activities.length === 0 ? (
            <div className="py-10 text-center text-xs text-muted-foreground">
              No activity events yet. Connect a source or ingest data to begin.
            </div>
          ) : (
            <div className="mt-3 divide-y divide-border/80">
              {activities.slice(0, 5).map((event) => (
                <div key={event.id} className="py-3 first:pt-1 last:pb-0">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-medium text-foreground">{event.title}</p>
                    <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
                      {event.timestamp}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{event.detail}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
