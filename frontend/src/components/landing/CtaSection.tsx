import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Container } from "@/components/common/Container";
import { MotionReveal } from "@/components/common/MotionReveal";
import { GitHubMark } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/button";
import { GITHUB_REPO_URL } from "@/data/landingData";

export function CtaSection() {
  return (
    <section id="cta" className="bg-background py-24 sm:py-28">
      <Container>
        <MotionReveal>
          <div className="relative overflow-hidden rounded-xl border border-[#F0D8BF] bg-cream px-6 py-16 text-center sm:px-12 sm:py-20">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-[#FF8A35]/15 blur-3xl"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -bottom-24 -left-24 h-64 w-64 rounded-full bg-[#FFFDF8] blur-2xl"
            />

            <div className="relative mx-auto max-w-2xl space-y-5">
              <p className="font-mono text-xs font-medium uppercase tracking-[0.14em] text-primary-deep">
                Unified Lakehouse
              </p>
              <h2 className="text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
                Build your data journey with LakeHouseX.
              </h2>
              <p className="text-base leading-relaxed text-muted-foreground">
                From ingestion to analytics, bring every layer of your data
                together.
              </p>

              <div className="flex flex-col items-center justify-center gap-3 pt-3 sm:flex-row sm:gap-4">
                <Button asChild size="lg" variant="primary" className="w-full sm:w-auto">
                  <Link to="/app/dashboard">
                    <span>Explore Platform</span>
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
                <Button asChild size="lg" variant="outline" className="w-full sm:w-auto">
                  <a
                    href={GITHUB_REPO_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <GitHubMark className="h-4 w-4" />
                    <span>View on GitHub</span>
                  </a>
                </Button>
              </div>
            </div>
          </div>
        </MotionReveal>
      </Container>
    </section>
  );
}
