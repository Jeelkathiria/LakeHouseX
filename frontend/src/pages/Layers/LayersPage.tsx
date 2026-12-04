import { useReducedMotion } from "framer-motion";
import {
  ArrowDownToLine,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Database,
  FileStack,
  Layers,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Button } from "@/components/ui/button";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { LayerType } from "@/types/platform";

const FLOW_NODES = [
  { id: "sources", label: "Sources", sub: "CSV · JSON · APIs", icon: Database },
  { id: "ingestion", label: "Ingestion", sub: "Capture & Land", icon: ArrowDownToLine },
  { id: "bronze", label: "Bronze", sub: "Raw Storage", icon: FileStack },
  { id: "silver", label: "Silver", sub: "Cleaned & Valid", icon: Sparkles },
  { id: "gold", label: "Gold", sub: "Curated Marts", icon: Layers },
  { id: "analytics", label: "Analytics", sub: "SQL & Insights", icon: BarChart3 },
];

const LAYER_DETAILS: Record<
  LayerType,
  {
    title: string;
    subtitle: string;
    bullets: string[];
  }
> = {
  Bronze: {
    title: "Bronze Layer",
    subtitle: "Immutable raw landing zone preserving source structure.",
    bullets: [
      "Raw ingested data stored as-received",
      "Original source structure and payloads",
      "Ingestion timestamps & batch metadata",
      "Raw record count tracking for auditability",
    ],
  },
  Silver: {
    title: "Silver Layer",
    subtitle: "Conformed, validated datasets ready for downstream modeling.",
    bullets: [
      "Cleaned datasets with normalized types",
      "Schema validation & contract enforcement",
      "Duplicate removal across incremental loads",
      "Missing value handling & standardized formats",
    ],
  },
  Gold: {
    title: "Gold Layer",
    subtitle: "Business-level aggregates optimized for analytical consumption.",
    bullets: [
      "Aggregated datasets & dimensional marts",
      "Business-ready tables with consistent KPIs",
      "Analytics-ready information for SQL & BI",
    ],
  },
};

export function LayersPage() {
  const { datasets } = useWorkspaceState();
  const prefersReducedMotion = useReducedMotion();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lakehouse Architecture"
        subtitle="Understand how data moves through the Bronze, Silver and Gold layers."
      />

      {/* Animated End-to-End Flow */}
      <div className="rounded-xl border border-border bg-card p-6">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-foreground">
              End-to-End Medallion Data Flow
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Continuous progression from raw upstream sources to analytics-ready tables
            </p>
          </div>
          <span className="rounded-full border border-[#F3D5B5] bg-secondary px-3 py-1 font-mono text-[11px] text-[#C94D12]">
            Sources → Analytics
          </span>
        </div>

        <div className="flex flex-col items-stretch gap-2 lg:flex-row lg:items-center">
          {FLOW_NODES.map((node, index) => {
            const Icon = node.icon;
            const pathId = `layer-flow-conn-${index}`;
            return (
              <div
                key={node.id}
                className="flex flex-1 flex-col items-stretch lg:flex-row lg:items-center"
              >
                <div className="flex flex-1 flex-col justify-between rounded-lg border border-border bg-background p-4 transition-colors hover:border-[#FF8A35]/60">
                  <div className="flex items-center justify-between">
                    <div className="flex h-8 w-8 items-center justify-center rounded-md border border-[#F3D5B5] bg-secondary text-primary-deep">
                      <Icon className="h-4 w-4" />
                    </div>
                    <span className="font-mono text-[10px] text-muted-foreground">
                      0{index + 1}
                    </span>
                  </div>
                  <p className="mt-3 text-sm font-semibold text-foreground">
                    {node.label}
                  </p>
                  <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                    {node.sub}
                  </p>
                </div>

                {index < FLOW_NODES.length - 1 && (
                  <div
                    aria-hidden="true"
                    className="flex items-center justify-center py-1 lg:px-1 lg:py-0"
                  >
                    <svg viewBox="0 0 16 24" className="h-5 w-4 lg:hidden">
                      <line
                        x1="8"
                        y1="0"
                        x2="8"
                        y2="24"
                        stroke="#FF8A35"
                        strokeWidth="1.5"
                      />
                    </svg>
                    <svg viewBox="0 0 32 16" className="hidden h-4 w-7 shrink-0 lg:block">
                      <path
                        id={pathId}
                        d="M 0 8 L 32 8"
                        stroke="#FF8A35"
                        strokeWidth="1.5"
                        strokeOpacity="0.65"
                        fill="none"
                      />
                      <polyline
                        points="25,4 30,8 25,12"
                        fill="none"
                        stroke="#F46B25"
                        strokeWidth="1.4"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                      {!prefersReducedMotion && (
                        <circle r="2.6" fill="#F46B25">
                          <animateMotion
                            dur="1.7s"
                            begin={`${index * 0.25}s`}
                            repeatCount="indefinite"
                          >
                            <mpath href={`#${pathId}`} />
                          </animateMotion>
                        </circle>
                      )}
                    </svg>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Bronze, Silver, Gold Cards */}
      <div className="grid gap-6 lg:grid-cols-3">
        {(["Bronze", "Silver", "Gold"] as LayerType[]).map((layer) => {
          const info = LAYER_DETAILS[layer];
          const layerDatasets = datasets.filter((d) => d.layer === layer);
          const totalRecords = layerDatasets.reduce((sum, d) => sum + d.recordCount, 0);
          const totalStorageMb = layerDatasets.reduce((sum, d) => sum + d.sizeMb, 0);
          const lastProcessed = layerDatasets[0]?.lastUpdated ?? "—";

          return (
            <div
              key={layer}
              className="flex flex-col justify-between rounded-xl border border-border bg-card p-6"
            >
              <div>
                <div className="flex items-center justify-between">
                  <StatusBadge status={layer} />
                  <span className="font-mono text-xs text-muted-foreground">
                    {layerDatasets.length} datasets
                  </span>
                </div>

                <h3 className="mt-4 text-lg font-semibold text-foreground">
                  {info.title}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                  {info.subtitle}
                </p>

                <dl className="mt-5 grid grid-cols-2 gap-3 rounded-lg border border-border bg-background p-3.5 text-xs">
                  <div>
                    <dt className="text-muted-foreground">Dataset count</dt>
                    <dd className="mt-0.5 font-mono text-base font-semibold text-foreground">
                      {layerDatasets.length}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Storage usage</dt>
                    <dd className="mt-0.5 font-mono text-base font-semibold text-foreground">
                      {totalStorageMb.toFixed(1)} MB
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Record count</dt>
                    <dd className="mt-0.5 font-mono font-medium text-foreground">
                      {totalRecords.toLocaleString()}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Last processed</dt>
                    <dd className="mt-0.5 font-mono font-medium text-foreground">
                      {lastProcessed}
                    </dd>
                  </div>
                </dl>

                <ul className="mt-5 space-y-2 text-xs text-muted-foreground">
                  {info.bullets.map((bullet) => (
                    <li key={bullet} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary-deep" />
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="mt-6 border-t border-border pt-4">
                <Button asChild variant="outline" size="sm" className="w-full">
                  <Link to={`/app/datasets?layer=${layer}`}>
                    <span>View {layer} Datasets</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </Button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
