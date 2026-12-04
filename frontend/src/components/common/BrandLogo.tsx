import { cn } from "@/utils/cn";

interface BrandLogoProps {
  className?: string;
}

/**
 * Custom LakeHouseX emblem inspired by converging data streams and connected nodes.
 */
export function BrandLogo({ className }: BrandLogoProps) {
  return (
    <div className={cn("inline-flex items-center gap-2.5", className)}>
      <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-border bg-cream">
        <svg
          viewBox="0 0 28 28"
          fill="none"
          aria-hidden="true"
          className="h-5 w-5"
        >
          <path
            d="M4 8.5C9.5 8.5 11.5 14 16 14H24"
            stroke="#FF8A35"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <path
            d="M4 19.5C9.5 19.5 11.5 14 16 14"
            stroke="#F46B25"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <path
            d="M16 14C19.5 14 20.5 9.5 24 9.5"
            stroke="#F46B25"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeOpacity="0.7"
          />
          <circle cx="5" cy="8.5" r="2" fill="#FFFDF8" stroke="#FF8A35" strokeWidth="1.5" />
          <circle cx="5" cy="19.5" r="2" fill="#FFFDF8" stroke="#F46B25" strokeWidth="1.5" />
          <circle cx="15.5" cy="14" r="2.4" fill="#F46B25" />
          <circle cx="23.5" cy="14" r="1.9" fill="#FFFDF8" stroke="#F46B25" strokeWidth="1.5" />
        </svg>
      </div>
      <span className="text-[17px] font-semibold tracking-tight text-foreground">
        LakeHouse<span className="text-primary-deep">X</span>
      </span>
    </div>
  );
}
