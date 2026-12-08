import { ArrowRight, CheckCircle2, ClipboardCheck, Eye, Hand, History, ListChecks, MessageCircleQuestion, RefreshCcw, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CitationCard } from "@/components/domain/evidence";
import { CardSkeleton, EmptyState, ErrorState, PageHeader } from "@/components/domain/states";
import { DeadlineCountdown, SeverityBar, StatusChip } from "@/components/domain/status";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label, Textarea } from "@/components/ui/misc";
import { useBlockerAction, useBlockers, useExecuted, usePendingProposals, useSituations } from "@/lib/api/queries";
import type { BlockerView, SituationStatus, SituationView } from "@/lib/api/types";
import { useLogicalNow } from "@/lib/clock";
import { fmtTime } from "@/lib/format";
import { errorMessage } from "@/lib/messages";
import { cn } from "@/lib/utils";

function QueueTemplate({
  crumb,
  title,
  subtitle,
  loading,
  error,
  onRetry,
  empty,
  emptyIcon,
  children,
}: {
  crumb: string;
  title: string;
  subtitle: string;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  empty: { title: string; hint: string } | null;
  emptyIcon: typeof Eye;
  children?: React.ReactNode;
}) {
  return (
    <div className="space-y-5">
      <PageHeader crumbs={[crumb, title]} title={title} subtitle={subtitle} />
      {loading ? (
        <div className="space-y-3">
          <CardSkeleton lines={2} />
          <CardSkeleton lines={2} />
        </div>
      ) : error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : empty ? (
        <EmptyState icon={emptyIcon} title={empty.title} hint={empty.hint} className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <ul className="space-y-3">{children}</ul>
      )}
    </div>
  );
}

function QueueRow({ severity, children, className }: { severity?: SituationView["severity"]; children: React.ReactNode; className?: string }) {
  return (
    <li className={cn("flex items-stretch gap-4 rounded-card border border-stone bg-white p-4 shadow-card", className)}>
      {severity && <SeverityBar severity={severity} />}
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-6 gap-y-3">{children}</div>
    </li>
  );
}

function useSituationsIn(statuses: SituationStatus[]) {
  const q = useSituations();
  return { ...q, rows: (q.data ?? []).filter((s) => statuses.includes(s.status)) };
}

// ---------------------------------------------------------------- Approvals
export function ApprovalsQueue() {
  const q = usePendingProposals();
  const { nowMs } = useLogicalNow();
  const rows = q.data ?? [];
  return (
    <QueueTemplate
      crumb="Decisions"
      title="Approvals"
      subtitle="Plans waiting for a lead. Nothing changes in the store until you approve."
      loading={q.isLoading}
      error={q.error}
      onRetry={() => void q.refetch()}
      empty={rows.length ? null : { title: "No decisions waiting", hint: "New proposals appear here when the engine finds a plan." }}
      emptyIcon={ClipboardCheck}
    >
      {rows.map((p) => {
        const rec = p.alternatives.find((a) => a.alternative_id === p.recommended_alternative_id);
        const waited = nowMs !== null ? Math.max(0, Math.round((nowMs - new Date(p.created_at).getTime()) / 60000)) : null;
        return (
          <QueueRow key={p.proposal_id} severity={p.severity}>
            <div className="min-w-0 flex-1">
              <p className="text-[17px] font-semibold text-ink">{p.situation_title}</p>
              <p className="text-[14px] text-ink-muted">Recommended: {rec?.name ?? "—"}</p>
              <p className="mt-1 text-[13px] font-semibold text-maroon">{waited !== null ? `Waiting for your decision for ${waited} min` : "Waiting for your decision"}</p>
            </div>
            {rec && (
              <Chip tone="ok" icon={CheckCircle2}>
                {rec.on_time.met} of {rec.on_time.total} on time
              </Chip>
            )}
            {p.original_deadline_at && <DeadlineCountdown originalAt={p.original_deadline_at} />}
            <Button asChild>
              <Link to={`/lead/proposals/${p.proposal_id}`}>
                Review proposal <ArrowRight />
              </Link>
            </Button>
          </QueueRow>
        );
      })}
    </QueueTemplate>
  );
}

// ---------------------------------------------------------------- Situation-based queues
function SituationQueue({ crumb, title, subtitle, statuses, empty, icon, extra }: { crumb: string; title: string; subtitle: string; statuses: SituationStatus[]; empty: { title: string; hint: string }; icon: typeof Eye; extra?: (s: SituationView) => React.ReactNode }) {
  const q = useSituationsIn(statuses);
  const nav = useNavigate();
  return (
    <QueueTemplate crumb={crumb} title={title} subtitle={subtitle} loading={q.isLoading} error={q.error} onRetry={() => void q.refetch()} empty={q.rows.length ? null : empty} emptyIcon={icon}>
      {q.rows.map((s) => (
        <QueueRow key={s.situation_id} severity={s.severity}>
          <div className="min-w-0 flex-1">
            <p className="text-[17px] font-semibold text-ink">{s.title}</p>
            <p className="text-[14px] text-ink-muted">
              {s.type_label} · updated {fmtTime(s.updated_at)}
            </p>
            {extra?.(s)}
          </div>
          <StatusChip status={s.status} size="md" />
          {s.original_deadline_at && <DeadlineCountdown originalAt={s.original_deadline_at} />}
          <Button variant="secondary" onClick={() => nav(`/lead/situations/${s.situation_id}`)}>
            Open <ArrowRight />
          </Button>
        </QueueRow>
      ))}
    </QueueTemplate>
  );
}

export function NeedsInfoQueue() {
  return (
    <SituationQueue
      crumb="Decisions"
      title="Needs info"
      subtitle="Situations the engine cannot solve until someone supplies a missing fact."
      statuses={["needs_info", "escalated"]}
      empty={{ title: "Nothing is missing", hint: "When a fact is missing or stale, the situation waits here." }}
      icon={MessageCircleQuestion}
      extra={(s) =>
        s.escalation && (
          <div className="mt-3 space-y-2">
            <p className="text-[13px] font-bold text-amber">Missing: {s.escalation.missing_facts.join(", ")}</p>
            {s.escalation.manual_steps[0] && <CitationCard citation={s.escalation.manual_steps[0]} />}
          </div>
        )
      }
    />
  );
}

export function MonitoringQueue() {
  return (
    <SituationQueue
      crumb="Decisions"
      title="Monitoring"
      subtitle="Approved plans being watched until the original deadline passes."
      statuses={["approved", "approved_modified", "executing", "monitoring"]}
      empty={{ title: "Nothing to monitor", hint: "Approved plans are tracked here until their deadline." }}
      icon={Eye}
    />
  );
}

export function ReplanningQueue() {
  return (
    <SituationQueue
      crumb="Problems"
      title="Replanning"
      subtitle="Plans that need another solution because something changed."
      statuses={["replanning", "failed", "alternative_requested"]}
      empty={{ title: "No replanning needed", hint: "Blockers you send to replanning appear here." }}
      icon={RefreshCcw}
    />
  );
}

// ---------------------------------------------------------------- Executed
export function ExecutedQueue() {
  const q = useExecuted();
  const rows = q.data ?? [];
  return (
    <div className="space-y-5">
      <QueueTemplate
        crumb="Decisions"
        title="Executed"
        subtitle="Actions taken after approval. Outbound messages are simulated in this demo."
        loading={q.isLoading}
        error={q.error}
        onRetry={() => void q.refetch()}
        empty={rows.length ? null : { title: "Nothing executed yet", hint: "Approve a proposal to see its actions here." }}
        emptyIcon={ListChecks}
      >
        {rows.map((a) => (
          <QueueRow key={a.action_id}>
            <span className={cn("grid size-10 shrink-0 place-items-center rounded-full", a.status === "succeeded" ? "bg-success-tint text-success-ink" : "bg-red-tint text-red")}>
              <CheckCircle2 className="size-5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[16px] font-semibold text-ink">{a.description}</p>
              <p className="text-[14px] text-ink-muted tabular">
                {fmtTime(a.at)} · {a.action_type.replace(/_/g, " ")} · {a.outbound}
              </p>
            </div>
            <Chip tone={a.status === "succeeded" ? "ok" : "risk"}>{a.status === "succeeded" ? "Succeeded" : "Failed"}</Chip>
            <Chip tone="dashed">Simulated</Chip>
          </QueueRow>
        ))}
      </QueueTemplate>
      {rows.length > 0 && (
        <div className="flex justify-end">
          <Button variant="secondary" asChild>
            <Link to="/lead/audit">
              <History /> Open audit trail
            </Link>
          </Button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Blockers
function ReplanDialog({ blocker, onClose }: { blocker: BlockerView | null; onClose: () => void }) {
  const navigate = useNavigate();
  const act = useBlockerAction();
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <Dialog open={!!blocker} onOpenChange={(o) => !o && !act.isPending && onClose()}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Send to replanning?</DialogTitle>
          <DialogDescription>The blocker becomes a constraint for a new plan. Nothing changes until a lead approves it.</DialogDescription>
        </DialogHeader>
        <DialogBody className="space-y-3">
          {blocker && (
            <p className="rounded-button bg-sand px-3 py-2 text-[14px]">
              <span className="font-semibold text-ink">{blocker.task_title}</span>
              <span className="block text-ink-muted">
                {blocker.reason_label} · reported by {blocker.reported_by.display_name}
              </span>
            </p>
          )}
          <div>
            <Label htmlFor="replan-note">Note (optional)</Label>
            <Textarea id="replan-note" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          {err && (
            <p role="alert" className="text-[13px] font-semibold text-red">
              {err}
            </p>
          )}
        </DialogBody>
        <DialogFooter>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            loading={act.isPending}
            onClick={async () => {
              if (!blocker) return;
              try {
                const res = await act.mutateAsync({
                  blockerId: blocker.blocker_id,
                  action: "replan",
                  body: { constraints: [blocker.reason_code], note },
                });
                setNote("");
                onClose();
                const pid = (res as BlockerView & { proposal_id?: string }).proposal_id;
                if (pid) navigate(`/lead/proposals/${pid}`);
                else if (res.situation_id) navigate(`/lead/situations/${res.situation_id}`);
              } catch (e) {
                setErr(errorMessage(e));
              }
            }}
          >
            <RefreshCcw /> Send to replanning
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const BLOCKER_STATUS: Record<string, { label: string; tone: "risk" | "warn" | "ok" | "neutral" }> = {
  open: { label: "Open", tone: "risk" },
  acknowledged: { label: "Acknowledged", tone: "warn" },
  in_progress: { label: "Plan in progress", tone: "ok" },
  escalated: { label: "Escalated", tone: "risk" },
  resolved: { label: "Resolved", tone: "ok" },
};

function blockerStatusMeta(status: string) {
  return BLOCKER_STATUS[status] ?? { label: status.replaceAll("_", " "), tone: "neutral" as const };
}

export function BlockersQueue() {
  const q = useBlockers();
  const act = useBlockerAction();
  const [replan, setReplan] = useState<BlockerView | null>(null);
  const rows = q.data ?? [];
  return (
    <>
      <QueueTemplate
        crumb="Problems"
        title="Blockers"
        subtitle="Associates who cannot finish a task. The original deadline does not move."
        loading={q.isLoading}
        error={q.error}
        onRetry={() => void q.refetch()}
        empty={rows.length ? null : { title: "No blockers", hint: "When an associate reports a blocker, it appears here straight away." }}
        emptyIcon={ShieldCheck}
      >
        {rows.map((b) => {
          const statusMeta = blockerStatusMeta(b.status);
          return (
          <QueueRow key={b.blocker_id} className={b.status === "resolved" ? "opacity-75" : undefined}>
            <DeadlineCountdown originalAt={b.original_due_at} size="lg" className="min-w-[180px]" />
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-2 text-[17px] font-semibold text-ink">
                <Hand className="size-4 text-red" aria-hidden /> {b.reason_label}
              </p>
              <p className="text-[15px] text-ink">{b.task_title}</p>
              <p className="text-[13px] text-ink-muted tabular">
                {b.reported_by.display_name} · reported {fmtTime(b.reported_at)}
                {b.note ? ` · “${b.note}”` : ""}
              </p>
            </div>
            <Chip tone={statusMeta.tone}>{statusMeta.label}</Chip>
            {b.status !== "resolved" && (
              <div className="flex flex-wrap gap-2">
                {b.status === "open" && (
                  <Button variant="secondary" onClick={() => act.mutate({ blockerId: b.blocker_id, action: "ack" })} loading={act.isPending && act.variables?.blockerId === b.blocker_id && act.variables.action === "ack"}>
                    Acknowledge
                  </Button>
                )}
                {b.status !== "in_progress" && (
                <Button variant="secondary" onClick={() => setReplan(b)}>
                  <RefreshCcw /> Replan…
                </Button>
                )}
                {b.proposal_id && (
                  <Link to={`/lead/proposals/${b.proposal_id}`} className="text-[14px] font-semibold text-maroon hover:underline self-center px-2">
                    View plan
                  </Link>
                )}
                <Button variant="tertiary" onClick={() => act.mutate({ blockerId: b.blocker_id, action: "resolve" })}>
                  Resolve
                </Button>
              </div>
            )}
            {b.situation_id && (
              <Link to={`/lead/situations/${b.situation_id}`} className="text-[14px] font-semibold text-maroon hover:underline">
                Situation
              </Link>
            )}
          </QueueRow>
          );
        })}
      </QueueTemplate>
      <ReplanDialog blocker={replan} onClose={() => setReplan(null)} />
    </>
  );
}