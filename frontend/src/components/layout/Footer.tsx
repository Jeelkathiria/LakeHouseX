import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Container } from "@/components/common/Container";
import { GitHubMark } from "@/components/layout/Navbar";
import { GITHUB_REPO_URL } from "@/data/landingData";

const PLATFORM_LINKS = [
  { label: "Dashboard", to: "/app/dashboard" },
  { label: "Datasets", to: "/app/datasets" },
  { label: "SQL Workspace", to: "/app/sql" },
];

const ARCHITECTURE_LINKS = [
  { label: "Lakehouse Layers", to: "/app/layers" },
  { label: "Data Pipelines", to: "/app/pipelines" },
  { label: "Data Quality", to: "/app/quality" },
];

export function Footer() {
  return (
    <footer className="border-t border-border bg-surface">
      <Container className="py-14">
        <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            <BrandLogo />
            <p className="max-w-sm text-sm leading-relaxed text-muted-foreground">
              End-to-end Data Lakehouse Platform bringing ingestion, distributed
              processing, medallion storage, and analytics into one calm workflow.
            </p>
          </div>

          <div className="space-y-3 lg:col-span-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">
              Platform
            </h3>
            <ul className="space-y-2.5">
              {PLATFORM_LINKS.map((link) => (
                <li key={link.to}>
                  <Link
                    to={link.to}
                    className="text-sm text-muted-foreground transition-colors hover:text-foreground"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-3 lg:col-span-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">
              Architecture
            </h3>
            <ul className="space-y-2.5">
              {ARCHITECTURE_LINKS.map((link) => (
                <li key={link.to}>
                  <Link
                    to={link.to}
                    className="text-sm text-muted-foreground transition-colors hover:text-foreground"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-3 lg:col-span-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">
              Repository
            </h3>
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-lg border border-border bg-card px-3.5 py-2 text-xs font-medium text-foreground transition-colors hover:border-border-strong hover:bg-cream-soft"
            >
              <GitHubMark className="h-3.5 w-3.5" />
              <span>View on GitHub</span>
              <ArrowUpRight className="h-3.5 w-3.5 text-muted-foreground" />
            </a>
          </div>
        </div>

        <div className="mt-12 flex flex-col items-start justify-between gap-3 border-t border-border pt-6 text-xs text-muted-foreground sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} LakeHouseX. All rights reserved.</p>
          <p className="font-mono text-[11px]">
            End-to-End Data Lakehouse Platform
          </p>
        </div>
      </Container>
    </footer>
  );
}
