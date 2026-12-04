import { Container } from "@/components/common/Container";
import { MotionReveal } from "@/components/common/MotionReveal";
import { SectionHeading } from "@/components/common/SectionHeading";
import { PLANNED_TECHNOLOGIES } from "@/data/landingData";

export function TechStackSection() {
  return (
    <section
      id="technologies"
      className="border-b border-border bg-background py-24 sm:py-28"
    >
      <Container>
        <MotionReveal>
          <SectionHeading
            eyebrow="Planned Stack"
            title="Open, proven foundations at every layer."
            description="An overview of the planned technology stack powering LakeHouseX across ingestion, storage, compute, orchestration, and serving."
          />
        </MotionReveal>

        <MotionReveal delay={0.08} className="mt-14">
          <div className="grid gap-x-8 gap-y-2 border-t border-border sm:grid-cols-2 lg:grid-cols-4">
            {PLANNED_TECHNOLOGIES.map((tech) => (
              <div
                key={tech.name}
                className="border-b border-border py-6 transition-colors"
              >
                <p className="font-mono text-[11px] uppercase tracking-wider text-primary-deep">
                  {tech.category}
                </p>
                <h3 className="mt-2 text-lg font-semibold tracking-tight text-foreground">
                  {tech.name}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  {tech.purpose}
                </p>
              </div>
            ))}
          </div>

          <p className="mt-6 text-center text-xs text-muted-foreground">
            Note: Core repository setup and base infrastructure containers are initialized; full Spark, Airflow, and Iceberg pipeline integrations are planned for upcoming phases.
          </p>
        </MotionReveal>
      </Container>
    </section>
  );
}
