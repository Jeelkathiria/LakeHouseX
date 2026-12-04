import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Container } from "@/components/common/Container";
import { DataFlowVisual } from "@/components/landing/DataFlowVisual";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function HeroSection() {
  return (
    <section
      id="top"
      className="relative overflow-hidden border-b border-border bg-background pb-20 pt-16 sm:pb-28 sm:pt-24 lg:pt-28"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 h-96 cream-wash" />

      <Container className="relative">
        <div className="mx-auto max-w-3xl text-center">
          <Badge variant="cream" className="mb-6 px-3.5 py-1 font-mono text-[11px] uppercase tracking-wider">
            Unified Data Lakehouse Platform
          </Badge>

          <h1 className="text-4xl font-semibold tracking-tight text-foreground sm:text-5xl lg:text-[3.5rem] lg:leading-[1.1]">
            Data,{" "}
            <span className="font-serif italic font-normal text-primary-deep">
              flowing
            </span>{" "}
            without boundaries.
          </h1>

          <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
            One unified platform to ingest, transform, process and explore data
            — from raw sources to analytics-ready insights.
          </p>

          <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row sm:gap-4">
            <Button asChild size="lg" variant="primary" className="w-full sm:w-auto">
              <Link to="/app/dashboard">
                <span>Explore Platform</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>

            <Button asChild size="lg" variant="outline" className="w-full sm:w-auto">
              <Link to="/app/layers">View Architecture</Link>
            </Button>
          </div>
        </div>

        <DataFlowVisual />
      </Container>
    </section>
  );
}
