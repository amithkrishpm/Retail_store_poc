import { ArrowLeft, ArrowRight, Check, CheckCircle2, Lightbulb, RotateCcw, XCircle } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CitationCard, EvidenceChip } from "@/components/domain/evidence";
import { SituationCard } from "@/components/domain/situation-cards";
import { CardSkeleton, ErrorState, ForbiddenState, StaleBanner } from "@/components/domain/states";
import { EvidenceGauge, SeverityBadge, StatusChip } from "@/components/domain/status";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label, Tabs, TabsContent, TabsList, TabsTrigger, Textarea, Tooltip } from "@/components/ui/misc";
import { useAssistant, usePageAnchor } from "@/features/assistant/store";
import { ApiError } from "@/lib/api/client";
import { useBlockerAction, useFreshness, useSituation, useSituationAction, useSituationEvents } from "@/lib/api/queries";
import type { SituationView } from "@/lib/api/types";
import { fmtTime } from "@/lib/format";
import { LIFECYCLE_STEPS } from "@/lib/status";
import { cn } from "@/lib/utils";

function Stepper({ s }: { s: SituationView }) {
  const idx = LIFECYCLE_STEPS.findIndex((x) => x.step === s.lifecycle_step);
  const closed = s.status === "resolved";
  return (
    <ol className="flex flex-wrap items-center gap-y-3" aria-label="Lifecycle">
      {LIFECYCLE_STEPS.map((st, i) => {
        const done = closed || i < idx;
        const current = !closed && i === idx;
        const failed = current && !!s.lifecycle_failed_reason;
        return (
          <li key={st.step} className="flex items-center" aria-current={current ? "step" : undefined}>
            <span
              className={cn(
                "flex h-8 items-center gap-1.5 rounded-chip border px-2.5 text-[12px] font-semibold",
                failed ? "border-red bg-red-tint text-red" : current ? "border-red bg-white text-maroon shadow-card" : done ? "border-success/30 bg-success-tint text-success-ink" : "border-stone bg-white text-ink-muted",
              )}
            >
              {failed ? <XCircle className="size-3.5" /> : done ? <Check className="size-3.5" /> : <span className={cn("size-2 rounded-full", current ? "bg-red" : "bg-stone")} />}
              {st.label}
            </span>
            {i < LIFECYCLE_STEPS.length - 1 && <span className={cn("mx-0.5 h-0.5 w-2.5", done ? "bg-success/50" : "bg-stone")} aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}

function DismissDialog({ id, open, onOpenChange }: { id: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const act = useSituationAction();
  const [reason, setReason] = useState("");
  const [err, setErr] = useState(false);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Dismiss this situation?</DialogTitle>
          <DialogDescription>It leaves the active list. This is recorded in the audit trail.</DialogDescription>
        </DialogHeader>
        <DialogBody>
          <Label htmlFor="dismiss-reason">Reason</Label>
          <Textarea id="dismiss-reason" value={reason} onChange={(e) => setReason(e.target.value)} invalid={err} aria-describedby={err ? "dismiss-err" : undefined} />
          {err && (
            <p id="dismiss-err" className="mt-1 text-[13px] font-semibold text-red">
              A reason is required.
            </p>
          )}
        </DialogBody>
        <DialogFooter>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            loading={act.isPending}
            onClick={async () => {
              if (!reason.trim()) return setErr(true);
              await act.mutateAsync({ id, action: "dismiss", reason });
              onOpenChange(false);
            }}
          >
            Dismiss
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function SituationDetailPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const sit = useSituation(id);
  const events = useSituationEvents(id);
  const fresh = useFreshness();
  const reopen = useSituationAction();
  const blockerAct = useBlockerAction();
  const openWith = useAssistant((s) => s.openWith);
  const [dismissOpen, setDismissOpen] = useState(false);
  usePageAnchor(sit.data ? { kind: "situation", id: sit.data.situation_id, title: sit.data.title } : null);

  if (sit.isLoading)
    return (
      <div className="space-y-4">
        <CardSkeleton lines={2} />
        <CardSkeleton lines={6} />
      </div>
    );
  if (sit.error instanceof ApiError && sit.error.status === 403) return <ForbiddenState />;
  if (sit.error || !sit.data) return <ErrorState error={sit.error} onRetry={() => void sit.refetch()} />;
  const s = sit.data;
  const stale = fresh.data?.feeds.filter((f) => f.is_stale).map((f) => f.label) ?? [];
  const actionDisabled = stale.length > 0 && s.next_step.action === "review_proposal";

  const primary = () => {
    if (s.next_step.action === "review_proposal" && s.next_step.target_id) nav(`/lead/proposals/${s.next_step.target_id}`);
    else if (s.next_step.action === "acknowledge_blocker" && s.next_step.target_id) blockerAct.mutate({ blockerId: s.next_step.target_id, action: "ack" });
    else if (s.next_step.action === "view_monitoring") nav("/lead/dashboard");
  };

  return (
    <div className="space-y-5">
      <div>
        <Link to="/lead/situations" className="inline-flex min-h-9 items-center gap-1.5 text-[14px] font-semibold text-maroon hover:underline">
          <ArrowLeft className="size-4" /> Situations
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-[13px] font-semibold text-maroon">
              {s.type_label} · detected {fmtTime(s.detected_at)} (scenario time)
            </p>
            <h1 className="mt-1 text-[32px] font-light leading-10 text-ink">{s.title}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <SeverityBadge severity={s.severity} />
              <StatusChip status={s.status} size="md" />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={() => openWith({ kind: "situation", id: s.situation_id, title: s.title }, true)}>
              <Lightbulb className="text-orange" /> Ask LumiX
            </Button>
            {s.status === "resolved" || s.status === "dismissed" ? (
              <Button variant="tertiary" onClick={() => reopen.mutate({ id: s.situation_id, action: "reopen" })}>
                <RotateCcw className="size-4" /> Reopen
              </Button>
            ) : (
              <Button variant="tertiary" onClick={() => setDismissOpen(true)}>
                Dismiss…
              </Button>
            )}
          </div>
        </div>
      </div>
      <Card tone="white" className="px-5 py-4">
        <Stepper s={s} />
      </Card>
      <StaleBanner feeds={stale} />

      <div className="grid gap-6 min-[1100px]:grid-cols-12">
        <div className="min-[1100px]:col-span-8">
          <Tabs defaultValue="overview">
            <TabsList>
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="events">Events</TabsTrigger>
              <TabsTrigger value="evidence">Evidence</TabsTrigger>
              <TabsTrigger value="proposals">Proposals</TabsTrigger>
            </TabsList>
            <TabsContent value="overview" className="pt-5">
              <Card>
                <CardBody className="space-y-4">
                  <p className="text-[16px] leading-7 text-ink">{s.summary}</p>
                  <SituationCard situation={s} />
                </CardBody>
              </Card>
            </TabsContent>
            <TabsContent value="events" className="pt-5">
              <Card>
                <CardBody>
                  <ol className="relative ml-2 border-l-2 border-stone">
                    {(events.data ?? []).map((e) => (
                      <li key={e.event_id} className="relative pb-5 pl-6 last:pb-0">
                        <span className="absolute -left-[7px] top-1 size-3 rounded-full border-2 border-white bg-red" aria-hidden />
                        <p className="text-[13px] font-bold text-maroon tabular">{fmtTime(e.at)}</p>
                        <p className="text-[15px] font-semibold text-ink">{e.label}</p>
                        <p className="text-[14px] text-ink-muted">
                          {e.detail} · {e.actor}
                        </p>
                      </li>
                    ))}
                  </ol>
                </CardBody>
              </Card>
            </TabsContent>
            <TabsContent value="evidence" className="space-y-4 pt-5">
              <Card>
                <CardHeader>
                  <CardTitle>Sources used</CardTitle>
                </CardHeader>
                <CardBody className="flex flex-wrap gap-2">
                  {s.evidence_refs.map((e) => (
                    <EvidenceChip key={e.ref_id} evidence={e} />
                  ))}
                </CardBody>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Approved procedures that apply</CardTitle>
                </CardHeader>
                <CardBody className="grid gap-3 md:grid-cols-2">
                  {s.sop_citations.map((c) => (
                    <CitationCard key={c.section_id} citation={c} />
                  ))}
                </CardBody>
              </Card>
            </TabsContent>
            <TabsContent value="proposals" className="pt-5">
              <Card>
                <CardBody className="space-y-2">
                  {s.proposal_ids.length === 0 && <p className="text-[14px] text-ink-muted">No proposals for this situation.</p>}
                  {[...s.proposal_ids].reverse().map((pid, i) => (
                    <Link key={pid} to={`/lead/proposals/${pid}`} className="flex items-center justify-between rounded-button border border-stone bg-white px-4 py-3 hover:border-stone-deep">
                      <span className="text-[15px] font-semibold text-ink">
                        Proposal revision {s.proposal_ids.length - i}
                        {pid === s.current_proposal_id ? <span className="ml-2 text-[12px] font-bold text-success-ink">Current</span> : <span className="ml-2 text-[12px] font-semibold text-ink-muted">Superseded</span>}
                      </span>
                      <ArrowRight className="size-4 text-ink-muted" />
                    </Link>
                  ))}
                </CardBody>
              </Card>
            </TabsContent>
          </Tabs>
        </div>

        <aside className="space-y-4 min-[1100px]:col-span-4">
          <div className="space-y-4 min-[1100px]:sticky min-[1100px]:top-20">
            <Card className="overflow-hidden">
              <div className="bg-gradient-red-maroon px-5 py-3 text-[20px] font-semibold text-white">Next step</div>
              <CardBody>
                <p className="text-[16px] font-semibold text-ink">{s.next_step.label}</p>
                <p className="mt-1 text-[14px] text-ink-muted">{s.next_step.description}</p>
                {s.next_step.action !== "none" && (
                  <div className="mt-4 flex justify-end">
                    <Tooltip content={actionDisabled ? `Needs fresh ${stale.join(", ")} data` : undefined}>
                      <span>
                        <Button onClick={primary} disabled={actionDisabled} loading={blockerAct.isPending}>
                          {s.next_step.label} <ArrowRight />
                        </Button>
                      </span>
                    </Tooltip>
                  </div>
                )}
              </CardBody>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Solvability</CardTitle>
              </CardHeader>
              <CardBody className="space-y-4">
                <EvidenceGauge passed={s.solvability.checks_passed} total={s.solvability.checks_total} />
                <ul className="space-y-2">
                  {s.solvability.checks.map((c) => (
                    <li key={c.code} className="flex items-start gap-2.5 text-[14px]">
                      {c.passed ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-label="Passed" /> : <XCircle className="mt-0.5 size-4 shrink-0 text-red" aria-label="Failed" />}
                      <span>
                        <span className="font-semibold text-ink">{c.label}</span>
                        <span className="block text-[13px] text-ink-muted">{c.reason}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </CardBody>
            </Card>
          </div>
        </aside>
      </div>
      <DismissDialog id={s.situation_id} open={dismissOpen} onOpenChange={setDismissOpen} />
    </div>
  );
}
