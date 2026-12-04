import {
  BarChart2,
  Cpu,
  Download,
  Layers,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { Container } from "@/components/common/Container";
import { MotionReveal } from "@/components/common/MotionReveal";
import { SectionHeading } from "@/components/common/SectionHeading";
import { PLATFORM_CAPABILITIES } from "@/data/landingData";

const CAPABILITY_ICONS: Record<string, typeof Download> = {
  ingestion: Download,
  processing: Cpu,
  quality: ShieldCheck,
  orchestration: Workflow,
  storage: Layers,
  analytics: BarChart2,
};

export function CapabilitiesSection() {
  return (
    <section
      id="capabilities"
      className="border-b border-border bg-background py-24 sm:py-28"
    >
      <Container>
        <MotionReveal>
          <SectionHeading
            eyebrow="Platform Capabilities"
            title="Built for every step of the data lifecycle."
            description="Thoughtful engineering primitives that take datasets cleanly from ingestion through validation and curated analytics."
          />
        </MotionReveal>

        <MotionReveal delay={0.08} className="mt-16">
          <div className="grid divide-y divide-border overflow-hidden rounded-lg border border-border bg-card sm:grid-cols-2 sm:divide-x sm:divide-y lg:grid-cols-3">
            {PLATFORM_CAPABILITIES.map((item) => {
              const Icon = CAPABILITY_ICONS[item.id] ?? Layers;
              return (
                <div
                  key={item.id}
                  className="group p-7 transition-colors duration-200 hover:bg-cream-soft sm:p-8"
                >
                  <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[#F3D5B5] bg-cream text-primary-deep transition-colors group-hover:border-[#FF8A35]">
                      <Icon className="h-4.5 w-4.5" />
                    </div>
                    <h3 className="text-base font-semibold text-foreground">
                      {item.title}
                    </h3>
                  </div>
                  <p className="mt-3.5 text-sm leading-relaxed text-muted-foreground">
                    {item.description}
                  </p>
                </div>
              );
            })}
          </div>
        </MotionReveal>
      </Container>
    </section>
  );
}
