import { Check } from "lucide-react";
import { Link } from "react-router-dom";
import type { SituationStatus } from "@/lib/api/types";
import { situationDiagnosisPath } from "@/lib/links";
import { cn } from "@/lib/utils";

const STEPS = [
  { id: "see", label: "See" },
  { id: "understand", label: "Understand" },
  { id: "decide", label: "Decide" },
  { id: "adjust", label: "Adjust" },
  { id: "publish", label: "Publish" },
  { id: "track", label: "Track" },
] as const;

export type JourneyContext = "dashboard" | "situation" | "proposal";

function stepIndex(status: SituationStatus, context: JourneyContext): number {
  if (status === "resolved" || status === "dismissed" || status === "rejected") return STEPS.length;
  if (status === "monitoring" || status === "executing" || status === "approved" || status === "approved_modified") return 5;
  if (context === "proposal" && status === "proposed") return 2;
  if (status === "proposed") return 1;
  return 1;
}

function hrefForStep(idx: number, situationId: string, proposalId: string | null): string | null {
  if (idx === 0) return "/lead/dashboard";
  if (idx === 1) return situationDiagnosisPath(situationId);
  if (idx >= 2 && idx <= 4 && proposalId) return `/lead/proposals/${proposalId}`;
  if (idx === 5) return situationDiagnosisPath(situationId, true);
  return situationDiagnosisPath(situationId);
}

export function JourneyRail({
  situationId,
  status,
  proposalId,
  context,
  compact,
}: {
  situationId: string;
  status: SituationStatus;
  proposalId: string | null;
  context: JourneyContext;
  compact?: boolean;
}) {
  const current = stepIndex(status, context);
  return (
    <nav aria-label="Guided flow" className={cn("flex flex-wrap items-center gap-y-2", compact ? "gap-x-1" : "gap-x-0")}>
      {STEPS.map((st, i) => {
        const done = i < current || current >= STEPS.length;
        const isCurrent = i === current && current < STEPS.length;
        const href = done || isCurrent ? hrefForStep(i, situationId, proposalId) : null;
        const inner = (
          <span
            className={cn(
              "flex h-8 items-center gap-1.5 rounded-chip border px-2.5 text-[12px] font-semibold",
              isCurrent ? "border-red bg-white text-maroon shadow-card" : done ? "border-success/30 bg-success-tint text-success-ink" : "border-stone bg-white text-ink-muted",
            )}
          >
            {done ? <Check className="size-3.5" aria-hidden /> : <span className={cn("size-2 rounded-full", isCurrent ? "bg-red" : "bg-stone")} aria-hidden />}
            {st.label}
          </span>
        );
        return (
          <span key={st.id} className="flex items-center">
            {href ? (
              <Link to={href} className="rounded-chip outline-none focus-visible:ring-2 focus-visible:ring-red">
                {inner}
              </Link>
            ) : (
              inner
            )}
            {i < STEPS.length - 1 && <span className={cn("mx-0.5 h-0.5 w-2.5", done ? "bg-success/50" : "bg-stone")} aria-hidden />}
          </span>
        );
      })}
    </nav>
  );
}