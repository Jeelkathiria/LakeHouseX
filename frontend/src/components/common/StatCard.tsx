import type { LucideIcon } from "lucide-react";
import { cn } from "@/utils/cn";

interface StatCardProps {
  label: string;
  value: string | number;
  caption?: string;
  icon: LucideIcon;
  accent?: "orange" | "neutral" | "success" | "danger";
  className?: string;
}

export function StatCard({
  label,
  value,
  caption,
  icon: Icon,
  accent = "orange",
  className,
}: StatCardProps) {
  const iconTone =
    accent === "success"
      ? "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]"
      : accent === "danger"
        ? "border-[#F2CACA] bg-[#FEF2F2] text-[#B91C1C]"
        : accent === "neutral"
          ? "border-border bg-surface text-muted-foreground"
          : "border-[#F3D5B5] bg-cream text-primary-deep";

  return (
    <div
      className={cn(
        "rounded-lg border border-border bg-card p-5 transition-colors hover:border-border-strong",
        className,
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        <div
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-md border",
            iconTone,
          )}
        >
          <Icon className="h-4 w-4" />
        </div>
      </div>
      <p className="mt-2.5 font-mono text-2xl font-semibold tracking-tight text-foreground">
        {value}
      </p>
      {caption && (
        <p className="mt-1 text-xs text-muted-foreground">{caption}</p>
      )}
    </div>
  );
}
