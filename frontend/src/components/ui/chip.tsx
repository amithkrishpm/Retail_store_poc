import type { LucideIcon } from "lucide-react";
import type { Tone } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const TONES: Record<Tone | "brand" | "dashed", string> = {
  risk: "bg-red-tint text-red border-red/25",
  warn: "bg-amber-tint text-amber border-amber/25",
  ok: "bg-success-tint text-success-ink border-success/30",
  info: "bg-info-tint text-info border-info/25",
  neutral: "bg-white text-ink-muted border-stone",
  brand: "bg-maroon text-white border-maroon",
  dashed: "bg-white text-ink-muted border-dashed border-stone-deep",
};

export interface ChipProps extends React.HTMLAttributes<HTMLSpanElement> {
  tone?: Tone | "brand" | "dashed";
  icon?: LucideIcon;
  size?: "sm" | "md";
  spinIcon?: boolean;
}

export function Chip({ tone = "neutral", icon: Icon, size = "sm", spinIcon, className, children, ...props }: ChipProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-chip border font-semibold whitespace-nowrap",
        size === "sm" ? "h-7 px-2.5 text-[13px]" : "h-8 px-3 text-sm",
        TONES[tone],
        className,
      )}
      {...props}
    >
      {Icon && <Icon className={cn("size-3.5 shrink-0", spinIcon && "animate-spin [animation-duration:2.4s]")} aria-hidden />}
      {children}
    </span>
  );
}

export function CountBadge({ count, className }: { count: number; className?: string }) {
  if (!count) return null;
  return (
    <span
      className={cn("inline-flex min-w-5 h-5 items-center justify-center rounded-chip bg-red px-1.5 text-[12px] font-bold text-white tabular", className)}
      aria-label={`${count} new`}
    >
      {count}
    </span>
  );
}
