import {
  Activity,
  CheckCircle2,
  Database,
  Layers,
  ShieldCheck,
  Table2,
} from "lucide-react";
import { Container } from "@/components/common/Container";
import { MotionReveal } from "@/components/common/MotionReveal";
import { SectionHeading } from "@/components/common/SectionHeading";
import { Badge } from "@/components/ui/badge";
import {
  MOCK_DATASET_STATS,
  MOCK_INGESTION_STATUS,
  MOCK_LAYER_STATUS,
  MOCK_PIPELINE_OVERVIEW,
  MOCK_QUALITY_SUMMARY,
  MOCK_RECENT_EXECUTIONS,
} from "@/data/landingData";

export function ProductPreview() {
  return (
    <section
      id="platform"
      className="border-b border-border bg-surface py-24 sm:py-28"
    >
      <Container>
        <MotionReveal>
          <SectionHeading
            eyebrow="Product Preview"
            title="A calm workspace for complex data flows."
            description="Inspect pipelines, medallion layers, dataset freshness, and quality checks from one unified engineering surface."
          />
        </MotionReveal>

        <MotionReveal delay={0.08} className="mt-14">
          <div className="overflow-hidden rounded-xl border border-border bg-card shadow-[0_20px_50px_-28px_rgba(41,37,31,0.14)]">
            {/* Top Workspace Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-cream-soft px-5 py-3.5">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1.5" aria-hidden="true">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#E0D6C8]" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#E0D6C8]" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#E0D6C8]" />
                </div>
                <span className="font-mono text-xs text-muted-foreground">
                  workspace / lakehousex-production-preview
                </span>
              </div>
              <Badge variant="orange" className="font-mono text-[11px]">
                Illustrative Mock Data
              </Badge>
            </div>

            <div className="space-y-6 p-5 sm:p-7">
              {/* Pipeline Overview Metrics */}
              <div>
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <Activity className="h-3.5 w-3.5 text-primary-deep" />
                    <span>Pipeline Overview</span>
                  </h3>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    Snapshot · Mock Telemetry
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  {MOCK_PIPELINE_OVERVIEW.map((metric) => (
                    <div
                      key={metric.label}
                      className="rounded-lg border border-border bg-background p-4"
                    >
                      <p className="text-xs text-muted-foreground">{metric.label}</p>
                      <p className="mt-1.5 font-mono text-2xl font-semibold text-foreground">
                        {metric.value}
                      </p>
                      <p className="mt-1 text-[11px] text-muted-foreground">
                        {metric.detail}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              {/* Bronze / Silver / Gold Layer Status + Ingestion Status */}
              <div className="grid gap-6 lg:grid-cols-12">
                <div className="rounded-lg border border-border bg-background p-4 sm:p-5 lg:col-span-7">
                  <div className="flex items-center justify-between border-b border-border pb-3">
                    <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-foreground">
                      <Layers className="h-3.5 w-3.5 text-primary-deep" />
                      <span>Bronze, Silver &amp; Gold Layer Status</span>
                    </h3>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      Medallion Zones
                    </span>
                  </div>

                  <div className="mt-4 grid gap-3 sm:grid-cols-3">
                    {MOCK_LAYER_STATUS.map((item) => (
                      <div
                        key={item.layer}
                        className="rounded-md border border-border bg-card p-3.5"
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-semibold text-foreground">
                            {item.layer}
                          </span>
                          <span className="inline-flex items-center gap-1 rounded-full bg-cream px-2 py-0.5 font-mono text-[10px] font-medium text-[#C94D12]">
                            <span className="h-1.5 w-1.5 rounded-full bg-primary-deep" />
                            {item.status}
                          </span>
                        </div>
                        <p className="mt-2 truncate font-mono text-[11px] text-muted-foreground">
                          {item.path}
                        </p>
                        <p className="mt-1 text-xs font-medium text-foreground">
                          {item.records}
                        </p>
                        <p className="mt-1 text-[11px] text-muted-foreground">
                          {item.format}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-background p-4 sm:p-5 lg:col-span-5">
                  <div className="flex items-center justify-between border-b border-border pb-3">
                    <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-foreground">
                      <Database className="h-3.5 w-3.5 text-primary-deep" />
                      <span>Ingestion Status</span>
                    </h3>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      Connectors
                    </span>
                  </div>

                  <div className="mt-3 divide-y divide-border">
                    {MOCK_INGESTION_STATUS.map((src) => (
                      <div
                        key={src.source}
                        className="flex items-center justify-between gap-3 py-2.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-mono font-medium text-foreground">
                            {src.source}
                          </p>
                          <p className="text-[11px] text-muted-foreground">
                            {src.cadence} · {src.volume}
                          </p>
                        </div>
                        <Badge
                          variant={src.state === "Synced" ? "cream" : "default"}
                          className="shrink-0 font-mono text-[10px]"
                        >
                          {src.state}
                        </Badge>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Recent Pipeline Executions + Dataset Stats & Data Quality */}
              <div className="grid gap-6 lg:grid-cols-12">
                {/* Recent Pipeline Executions */}
                <div className="rounded-lg border border-border bg-background p-4 sm:p-5 lg:col-span-7">
                  <div className="flex items-center justify-between border-b border-border pb-3">
                    <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-foreground">
                      <CheckCircle2 className="h-3.5 w-3.5 text-primary-deep" />
                      <span>Recent Pipeline Executions</span>
                    </h3>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      Last 3 Runs
                    </span>
                  </div>

                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-border text-[11px] text-muted-foreground">
                          <th className="pb-2 pr-3 font-medium">Run ID</th>
                          <th className="pb-2 pr-3 font-medium">Pipeline</th>
                          <th className="pb-2 pr-3 font-medium">Stage</th>
                          <th className="pb-2 pr-3 font-medium">Duration</th>
                          <th className="pb-2 font-medium text-right">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/80">
                        {MOCK_RECENT_EXECUTIONS.map((run) => (
                          <tr key={run.runId}>
                            <td className="py-2.5 pr-3 font-mono text-[11px] text-muted-foreground">
                              {run.runId}
                            </td>
                            <td className="py-2.5 pr-3 font-mono font-medium text-foreground">
                              {run.pipeline}
                            </td>
                            <td className="py-2.5 pr-3 text-muted-foreground">
                              {run.stage}
                            </td>
                            <td className="py-2.5 pr-3 font-mono text-muted-foreground">
                              {run.duration}
                            </td>
                            <td className="py-2.5 text-right">
                              <span
                                className={
                                  run.status === "Running"
                                    ? "inline-flex items-center gap-1 rounded-full bg-cream px-2 py-0.5 font-mono text-[10px] font-medium text-[#C94D12]"
                                    : "inline-flex items-center rounded-full border border-border bg-card px-2 py-0.5 font-mono text-[10px] text-foreground"
                                }
                              >
                                {run.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Dataset Statistics + Data Quality Summary */}
                <div className="space-y-4 lg:col-span-5">
                  <div className="rounded-lg border border-border bg-background p-4 sm:p-5">
                    <div className="flex items-center justify-between border-b border-border pb-2.5">
                      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-foreground">
                        <Table2 className="h-3.5 w-3.5 text-primary-deep" />
                        <span>Dataset Statistics</span>
                      </h3>
                      <span className="font-mono text-[11px] text-muted-foreground">
                        Rows &amp; Freshness
                      </span>
                    </div>
                    <div className="mt-3 space-y-2">
                      {MOCK_DATASET_STATS.map((ds) => (
                        <div
                          key={ds.table}
                          className="flex items-center justify-between gap-2 text-xs"
                        >
                          <span className="truncate font-mono text-foreground">
                            {ds.table}
                          </span>
                          <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                            {ds.rows} · {ds.freshness}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-lg border border-border bg-background p-4 sm:p-5">
                    <div className="flex items-center justify-between border-b border-border pb-2.5">
                      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-foreground">
                        <ShieldCheck className="h-3.5 w-3.5 text-primary-deep" />
                        <span>Data Quality Summary</span>
                      </h3>
                      <span className="font-mono text-[11px] text-[#C94D12]">
                        99.5% Avg
                      </span>
                    </div>
                    <div className="mt-3 space-y-2.5">
                      {MOCK_QUALITY_SUMMARY.map((q) => (
                        <div key={q.check} className="space-y-1">
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="text-muted-foreground">{q.check}</span>
                            <span className="font-mono font-medium text-foreground">
                              {q.score}%
                            </span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-cream">
                            <div
                              className="h-full rounded-full bg-gradient-to-r from-primary to-primary-deep"
                              style={{ width: `${q.score}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </MotionReveal>
      </Container>
    </section>
  );
}
