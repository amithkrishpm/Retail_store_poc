import { Clock3, Lock, ShieldCheck, ShieldAlert } from "lucide-react";
import type { Severity, SituationStatus, Solvability } from "@/lib/api/types";
import { useLogicalNow } from "@/lib/clock";
import { fmtCountdown, fmtTime } from "@/lib/format";
import { SEVERITY_META, STATUS_META } from "@/lib/status";
import { cn } from "@/lib/utils";
import { Chip } from "../ui/chip";
import { Tooltip } from "../ui/misc";

export function StatusChip({ status, size }: { status: SituationStatus; size?: "sm" | "md" }) {
  const m = STATUS_META[status];
  const spin = m.group === "Working";
  return (
    <Chip tone={m.tone} icon={m.icon} spinIcon={spin} size={size}>
      {m.label}
    </Chip>
  );
}

const SEV_CLASSES: Record<Severity, { chip: string; bar: string }> = {
  critical: { chip: "bg-red text-white border-red", bar: "bg-red" },
  high: { chip: "bg-orange-tint text-ink border-orange/50", bar: "bg-orange" },
  medium: { chip: "bg-amber-tint text-amber border-amber/30", bar: "bg-amber" },
  low: { chip: "bg-info-tint text-info border-info/25", bar: "bg-info" },
};

export function SeverityBadge({ severity, className }: { severity: Severity; className?: string }) {
  const m = SEVERITY_META[severity];
  const Icon = m.icon;
  return (
    <span className={cn("inline-flex h-7 items-center gap-1.5 rounded-chip border px-2.5 text-[13px] font-bold", SEV_CLASSES[severity].chip, className)}>
      <Icon className={cn("size-3.5", severity === "high" && "text-orange")} aria-hidden />
      {m.label}
    </span>
  );
}

export function SeverityBar({ severity, className }: { severity: Severity; className?: string }) {
  return <span className={cn("block w-1.5 self-stretch rounded-chip", SEV_CLASSES[severity].bar, className)} aria-hidden />;
}

/**
 * Countdown to the ORIGINAL deadline, driven by the logical scenario clock.
 * The lock icon signals that this deadline never moves.
 */
export function DeadlineCountdown({
  originalAt,
  revisedAt,
  size = "md",
  label = "Original deadline",
  inverse,
  className,
}: {
  originalAt: string;
  revisedAt?: string | null;
  size?: "sm" | "md" | "lg" | "xl";
  label?: string;
  inverse?: boolean;
  className?: string;
}) {
  const { nowMs } = useLogicalNow();
  const cd = nowMs !== null ? fmtCountdown(originalAt, nowMs) : null;
  const urgent = cd && !cd.overdue && cd.minutes <= 15;
  const numberSize = { sm: "text-[15px]", md: "text-[22px]", lg: "text-[32px]", xl: "text-[44px]" }[size];
  return (
    <div className={cn("flex flex-col", className)} aria-live="off">
      <span className={cn("flex items-center gap-1 text-[12px] font-semibold uppercase tracking-[0.04em]", inverse ? "text-white/85" : "text-ink-muted")}>
        <Lock className="size-3" aria-hidden />
        {label} {fmtTime(originalAt)}
      </span>
      <span
        className={cn(
          "tabular font-bold leading-tight",
          numberSize,
          inverse ? "text-white" : cd?.overdue ? "text-red" : urgent ? "text-red" : "text-ink",
        )}
      >
        {cd ? (cd.overdue ? `${cd.text} overdue` : cd.text) : "—"}
        {size !== "sm" && cd && !cd.overdue && <span className={cn("ml-1.5 text-[0.5em] font-semibold", inverse ? "text-white/80" : "text-ink-muted")}>left</span>}
      </span>
      {revisedAt && revisedAt !== originalAt && (
        <span className={cn("text-[13px] font-semibold", inverse ? "text-white/85" : "text-amber")}>Revised {fmtTime(revisedAt)}</span>
      )}
    </div>
  );
}

/** "Evidence complete 8 of 8": checks passed out of total, never an AI score. */
export function EvidenceGauge({ passed, total, size = 56, label = true }: { passed: number; total: number; size?: number; label?: boolean }) {
  const r = (size - 8) / 2;
  const c = 2 * Math.PI * r;
  const frac = total ? passed / total : 0;
  const full = passed === total;
  return (
    <div className="flex items-center gap-3">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`Evidence complete ${passed} of ${total}`}>
        <circle cx={size / 2} cy={size / 2} r={r} className="fill-none stroke-sand-deep" strokeWidth={6} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          className={cn("fill-none transition-[stroke-dashoffset] duration-500", full ? "stroke-success" : "stroke-amber")}
          strokeWidth={6}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - frac)}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
        <text x="50%" y="52%" dominantBaseline="middle" textAnchor="middle" className="fill-ink text-[13px] font-bold tabular">
          {passed}/{total}
        </text>
      </svg>
      {label && (
        <div className="leading-tight">
          <div className="text-[12px] font-semibold uppercase tracking-[0.04em] text-ink-muted">Evidence</div>
          <div className={cn("text-[15px] font-bold", full ? "text-success-ink" : "text-amber")}>
            {full ? "Complete" : "Incomplete"} {passed} of {total}
          </div>
        </div>
      )}
    </div>
  );
}

export function SolvabilityBadge({ solvability }: { solvability: Solvability }) {
  const failed = solvability.checks.filter((c) => !c.passed);
  return (
    <Tooltip content={failed.length ? failed.map((f) => f.reason).join(" ") : "All solvability checks passed."}>
      <span tabIndex={0}>
        <Chip tone={solvability.passed ? "ok" : "warn"} icon={solvability.passed ? ShieldCheck : ShieldAlert} size="md">
          {solvability.passed ? "Solvable" : "Cannot solve reliably"}
        </Chip>
      </span>
    </Tooltip>
  );
}

export function LogicalTime({ iso, className }: { iso: string; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 tabular", className)}>
      <Clock3 className="size-3.5" aria-hidden />
      {fmtTime(iso)}
    </span>
  );
}
