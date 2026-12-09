import { CheckCircle2 } from "lucide-react";
import type { SituationTracking } from "@/lib/api/types";
import { fmtTime } from "@/lib/format";
import { STATUS_LIGHT } from "@/lib/status";
import { Chip } from "@/components/ui/chip";
import { cn } from "@/lib/utils";

const TASK_STATUS_LABEL: Record<string, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  completed: "Done",
  blocked: "Blocked",
  deferred: "Deferred",
  cancelled: "Cancelled",
};

export function TrackingPanel({ tracking }: { tracking: SituationTracking }) {
  const pct = tracking.progress_total ? Math.round((tracking.progress_done / tracking.progress_total) * 100) : 0;
  return (
    <section aria-label="Tracking" className="space-y-4">
      <div className="rounded-card border border-stone bg-white p-5 shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[18px] font-semibold text-ink">Track the work</h2>
            <p className="mt-1 text-[14px] text-ink-muted">
              {tracking.progress_done} of {tracking.progress_total} commitments done
            </p>
          </div>
          {tracking.resolved && (
            <span className="inline-flex items-center gap-1.5 rounded-chip bg-success-tint px-3 py-1.5 text-[13px] font-bold text-success-ink">
              <CheckCircle2 className="size-4" aria-hidden /> All done
              {tracking.resolved_at && <span className="font-semibold tabular">· {fmtTime(tracking.resolved_at)}</span>}
            </span>
          )}
        </div>
        <div className="mt-4 h-2 overflow-hidden rounded-chip bg-sand-deep" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className={cn("h-full rounded-chip transition-all", pct === 100 ? "bg-success" : "bg-info")} style={{ width: `${pct}%` }} />
        </div>
        <ul className="mt-4 divide-y divide-stone/70">
          {tracking.tasks.map((t) => (
            <li key={t.task_id} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0">
              <div className="min-w-0">
                <p className="font-semibold text-ink">{t.title}</p>
                <p className="text-[13px] text-ink-muted">{t.assignee_name}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Chip tone={STATUS_LIGHT[t.tone].chip}>{TASK_STATUS_LABEL[t.status] ?? t.status}</Chip>
                <Chip tone={t.acknowledged ? "ok" : "warn"}>{t.acknowledged ? "Acknowledged" : "Pending ack"}</Chip>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
