import { cn } from "@/utils/cn";

type StatusKind =
  | "Successful"
  | "Completed"
  | "Passed"
  | "Synced"
  | "Connected"
  | "Active"
  | "Running"
  | "Syncing"
  | "Pending"
  | "Queued"
  | "Warning"
  | "Attention"
  | "Paused"
  | "Failed"
  | "Bronze"
  | "Silver"
  | "Gold";

const STATUS_STYLE_MAP: Record<StatusKind, { pill: string; dot: string }> = {
  Successful: { pill: "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]", dot: "bg-[#228B44]" },
  Completed: { pill: "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]", dot: "bg-[#228B44]" },
  Passed: { pill: "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]", dot: "bg-[#228B44]" },
  Synced: { pill: "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]", dot: "bg-[#228B44]" },
  Connected: { pill: "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]", dot: "bg-[#228B44]" },
  Active: { pill: "border-[#CFE6D4] bg-[#F1F9F3] text-[#1E6B36]", dot: "bg-[#228B44]" },
  Running: { pill: "border-[#F7CFA9] bg-[#FFF2E4] text-[#C94D12]", dot: "bg-[#F46B25]" },
  Syncing: { pill: "border-[#F7CFA9] bg-[#FFF2E4] text-[#C94D12]", dot: "bg-[#F46B25]" },
  Pending: { pill: "border-[#E9E3DA] bg-[#F8F5F0] text-[#746C62]", dot: "bg-[#9B9184]" },
  Queued: { pill: "border-[#E9E3DA] bg-[#F8F5F0] text-[#746C62]", dot: "bg-[#9B9184]" },
  Paused: { pill: "border-[#E9E3DA] bg-[#F8F5F0] text-[#746C62]", dot: "bg-[#9B9184]" },
  Warning: { pill: "border-[#F3DFB4] bg-[#FFF9EB] text-[#A16207]", dot: "bg-[#D97706]" },
  Attention: { pill: "border-[#F3DFB4] bg-[#FFF9EB] text-[#A16207]", dot: "bg-[#D97706]" },
  Failed: { pill: "border-[#F2CACA] bg-[#FEF2F2] text-[#B91C1C]", dot: "bg-[#DC2626]" },
  Bronze: { pill: "border-[#E8D5C1] bg-[#FDF4EB] text-[#9A5218]", dot: "bg-[#C26A27]" },
  Silver: { pill: "border-[#DFDBD4] bg-[#F7F5F2] text-[#4D473F]", dot: "bg-[#746C62]" },
  Gold: { pill: "border-[#F3D299] bg-[#FFF6E5] text-[#B45309]", dot: "bg-[#E07A12]" },
};

export function StatusBadge({
  status,
  className,
}: {
  status: string;
  className?: string;
}) {
  const style = STATUS_STYLE_MAP[status as StatusKind] ?? {
    pill: "border-border bg-surface text-muted-foreground",
    dot: "bg-muted-foreground",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium whitespace-nowrap",
        style.pill,
        className,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} aria-hidden="true" />
      <span>{status}</span>
    </span>
  );
}
