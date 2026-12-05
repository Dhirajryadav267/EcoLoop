import { cn } from "@/utils/cn";

export function Logo({ className, inverted = false }: { className?: string; inverted?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <svg viewBox="0 0 32 32" className="size-8" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill={inverted ? "#bef264" : "#14532d"} />
        <path
          d="M16 7a9 9 0 1 0 8.5 6"
          fill="none"
          stroke={inverted ? "#14532d" : "#bef264"}
          strokeWidth="3"
          strokeLinecap="round"
        />
        <path
          d="M25.5 7.5 24.5 13l-5.5-1"
          fill="none"
          stroke={inverted ? "#14532d" : "#bef264"}
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="font-display text-xl font-semibold tracking-tight">EcoLoop</span>
    </span>
  );
}
