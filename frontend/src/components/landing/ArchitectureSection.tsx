import { useReducedMotion } from "framer-motion";
import {
  ArrowDownToLine,
  BarChart3,
  Database,
  FileStack,
  Layers,
  Sparkles,
} from "lucide-react";
import { Container } from "@/components/common/Container";
import { MotionReveal } from "@/components/common/MotionReveal";
import { SectionHeading } from "@/components/common/SectionHeading";
import { ARCHITECTURE_PIPELINE, type PipelineStage } from "@/data/landingData";

const STAGE_ICONS: Record<PipelineStage["id"], typeof Database> = {
  sources: Database,
  ingestion: ArrowDownToLine,
  bronze: FileStack,
  silver: Sparkles,
  gold: Layers,
  analytics: BarChart3,
};

function PipelineConnector({ index }: { index: number }) {
  const prefersReducedMotion = useReducedMotion();
  const pathId = `arch-conn-${index}`;

  return (
    <div
      aria-hidden="true"
      className="flex items-center justify-center py-2 lg:px-1.5 lg:py-0"
    >
      {/* Mobile / Tablet vertical connector */}
      <svg viewBox="0 0 16 32" className="h-7 w-4 lg:hidden">
        <line
          x1="8"
          y1="0"
          x2="8"
          y2="32"
          stroke="#FF8A35"
          strokeWidth="1.5"
          strokeOpacity="0.55"
        />
        {!prefersReducedMotion && (
          <circle cx="8" cy="4" r="2.5" fill="#F46B25">
            <animate
              attributeName="cy"
              values="2;30"
              dur="1.8s"
              begin={`${index * 0.25}s`}
              repeatCount="indefinite"
            />
          </circle>
        )}
      </svg>

      {/* Desktop horizontal connector */}
      <svg viewBox="0 0 36 16" className="hidden h-4 w-8 shrink-0 lg:block">
        <path
          id={pathId}
          d="M 0 8 L 36 8"
          stroke="#FF8A35"
          strokeWidth="1.5"
          strokeOpacity="0.6"
          fill="none"
        />
        <polyline
          points="29,4 34,8 29,12"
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
              begin={`${index * 0.28}s`}
              repeatCount="indefinite"
            >
              <mpath href={`#${pathId}`} />
            </animateMotion>
          </circle>
        )}
      </svg>
    </div>
  );
}

export function ArchitectureSection() {
  return (
    <section
      id="architecture"
      className="border-b border-border bg-surface py-24 sm:py-28"
    >
      <Container>
        <MotionReveal>
          <SectionHeading
            eyebrow="Unified Architecture"
            title="From raw data to refined insights."
            description="Every stage of your data journey, connected in one unified architecture."
          />
        </MotionReveal>

        <MotionReveal delay={0.06} className="mt-16">
          <div className="flex flex-col items-stretch lg:flex-row lg:items-stretch">
            {ARCHITECTURE_PIPELINE.map((stage, index) => {
              const Icon = STAGE_ICONS[stage.id];
              return (
                <div
                  key={stage.id}
                  className="flex flex-1 flex-col items-stretch lg:flex-row lg:items-center"
                >
                  <div className="flex flex-1 flex-col justify-between rounded-lg border border-border bg-card p-5 transition-colors duration-200 hover:border-[#FF8A35]/60">
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[#F3D5B5] bg-cream text-primary-deep">
                          <Icon className="h-4.5 w-4.5" />
                        </div>
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {stage.step}
                        </span>
                      </div>

                      <h3 className="mt-4 text-base font-semibold text-foreground">
                        {stage.title}
                      </h3>
                      <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
                        {stage.description}
                      </p>
                    </div>

                    <p className="mt-5 border-t border-border/80 pt-3 font-mono text-[11px] text-muted-foreground">
                      {stage.detail}
                    </p>
                  </div>

                  {index < ARCHITECTURE_PIPELINE.length - 1 && (
                    <PipelineConnector index={index} />
                  )}
                </div>
              );
            })}
          </div>
        </MotionReveal>
      </Container>
    </section>
  );
}
