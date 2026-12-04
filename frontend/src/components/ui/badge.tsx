import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/utils/cn";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors",
  {
    variants: {
      variant: {
        default: "border-border bg-surface text-muted-foreground",
        cream: "border-[#F3D5B5] bg-cream text-[#9A4316]",
        orange: "border-[#FF8A35]/40 bg-[#FFF0DF] text-[#C94D12]",
        outline: "border-border bg-card text-foreground",
        success: "border-[#D6E6D4] bg-[#F1F8F0] text-[#2F6A3B]",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}
