import { motion } from "framer-motion";
import { ArrowLeft, Ban, CheckCircle2, GitCompareArrows, Lightbulb, List, Lock, PencilLine, RefreshCcw, Rows3, Sparkles, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { EvidenceChip } from "@/components/domain/evidence";
import { CHANGE_LABELS, DiffRow, ImpactPanel, MethodChips, MethodTracePanel } from "@/components/domain/proposal-parts";
import { CardSkeleton, DegradedChip, ErrorState, ForbiddenState, StaleBanner } from "@/components/domain/states";
import { DeadlineCountdown, EvidenceGauge, SeverityBadge, SolvabilityBadge } from "@/components/domain/status";
import { ShiftTimeline } from "@/components/domain/timeline";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label, RadioCards, Skeleton, Textarea, Tooltip } from "@/components/ui/misc";
import { useAssistant, usePageAnchor } from "@/features/assistant/store";
import { ApiError, newIdempotencyKey } from "@/lib/api/client";
import { useApprove, useDemoState, useProposal, useReject, useRequestAlternative, useStaff, useTimeline, validateModifications } from "@/lib/api/queries";
import type { Alternative, ApproveResponse, ChangeKind, Modification, ProposalView, ValidationIssue } from "@/lib/api/types";
import { useSessionValue } from "@/lib/auth";
import { useLogicalNow } from "@/lib/clock";
import { fmtTime, plural } from "@/lib/format";
import { errorMessage } from "@/lib/messages";
import { cn } from "@/lib/utils";

const GROUP_ORDER: ChangeKind[] = ["moved_up", "reassigned", "deferred", "created", "cancelled"];

function AlternativeCard({ alt, selected, onSelect }: { alt: Alternative; selected: boolean; onSelect: () => void }) {
  const infeasible = alt.kind === "infeasible";
  const tag = { recommended: "Recommended", baseline: "If we do nothing", feasible: "Alternative", infeasible: "Not feasible" }[alt.kind];
  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={infeasible}
      aria-pressed={selected}
      className={cn(
        "w-full rounded-card border p-4 text-left transition-[border,box-shadow,background]",
        infeasible ? "cursor-not-allowed border-dashed border-stone bg-canvas opacity-80" : selected ? "border-red bg-white shadow-raised ring-1 ring-red" : "border-stone bg-white hover:border-stone-deep",
      )}
    >
      <span
        className={cn(
          "inline-flex rounded-chip px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.05em]",
          alt.kind === "recommended" ? "bg-gradient-red-maroon text-white" : alt.kind === "baseline" ? "bg-sand-deep text-ink" : infeasible ? "bg-stone/60 text-ink" : "bg-info-tint text-info",
        )}
      >
        {tag}
      </span>
      <p className={cn("mt-2 text-[15px] font-semibold leading-5", infeasible ? "text-ink-muted" : "text-ink")}>{alt.name}</p>
      <p className="mt-1 text-[13px] leading-5 text-ink-muted">{alt.summary}</p>
      {infeasible ? (
        <ul className="mt-2 space-y-1">
          {alt.reason_codes.map((r) => (
            <li key={r.code} className="flex gap-1.5 text-[13px] font-semibold text-red">
              <Ban className="mt-0.5 size-3.5 shrink-0" /> {r.text}
            </li>
          ))}
        </ul>
      ) : (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {alt.impact_chips.map((c) => (
            <Chip key={c.label} tone={c.tone}>
              {c.label}
            </Chip>
          ))}
        </div>
      )}
      <div className="mt-3">
        <MethodChips methods={alt.methods} />
      </div>
    </button>
  );
}

function SuccessPanel({ res, onTimeline }: { res: ApproveResponse; onTimeline: () => void }) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} role="status" aria-live="assertive" className="flex flex-wrap items-center gap-4 rounded-card border border-success/30 bg-success-tint px-5 py-4">
      <span className="grid size-11 place-items-center rounded-full bg-success text-white">
        <CheckCircle2 className="size-6" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-[18px] font-semibold text-success-ink">
          Revision {res.revision} published. {plural(res.associates_notified, "associate")} notified.
        </p>
        <p className="text-[14px] text-ink">
          {res.tasks_moved} task{res.tasks_moved === 1 ? "" : "s"} changed, {res.tasks_deferred} deferred. Original deadlines stay unchanged.
        </p>
      </div>
      <Button variant="secondary" onClick={onTimeline}>
        View on timeline
      </Button>
      <Button asChild>
        <Link to="/lead/executed">Open Executed</Link>
      </Button>
    </motion.div>
  );
}

export function ProposalReviewPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const session = useSessionValue();
  const q = useProposal(id);
  const demo = useDemoState();
  const staff = useStaff();
  const { nowMs } = useLogicalNow();
  const openWith = useAssistant((s) => s.openWith);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<"list" | "timeline">("list");
  const [editing, setEditing] = useState(false);
  const [mods, setMods] = useState<Record<string, string>>({});
  const [issues, setIssues] = useState<ValidationIssue[]>([]);
  const [validating, setValidating] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [altOpen, setAltOpen] = useState(false);
  const [stale, setStale] = useState<{ refreshed: string | null; changes: string[] } | null>(null);
  const [acceptRisk, setAcceptRisk] = useState(false);
  const [riskReason, setRiskReason] = useState("");
  const [done, setDone] = useState<ApproveResponse | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const approveKey = useRef<string>(newIdempotencyKey());
  const approve = useApprove(id);
  usePageAnchor(q.data ? { kind: "proposal", id: q.data.proposal_id, title: q.data.title } : null);

  const p = q.data;
  useEffect(() => {
    if (p && !selected) setSelected(p.recommended_alternative_id);
  }, [p, selected]);
  useEffect(() => {
    setSelected(null);
    setEditing(false);
    setMods({});
    setIssues([]);
    setDone(null);
    approveKey.current = newIdempotencyKey();
  }, [id]);

  const alt = p?.alternatives.find((a) => a.alternative_id === selected) ?? p?.alternatives.find((a) => a.alternative_id === p.recommended_alternative_id) ?? p?.alternatives[0] ?? null;
  const modList: Modification[] = useMemo(() => Object.entries(mods).map(([task_id, employee_id]) => ({ task_id, employee_id })), [mods]);
  const timeline = useTimeline(p ? p.proposal_id : null, "after");

  useEffect(() => {
    if (!p || !alt || !editing || modList.length === 0) {
      setIssues([]);
      return;
    }
    let cancelled = false;
    setValidating(true);
    validateModifications(p.proposal_id, alt.alternative_id, modList)
      .then((r) => !cancelled && setIssues(r.issues))
      .finally(() => !cancelled && setValidating(false));
    return () => {
      cancelled = true;
    };
  }, [p, alt, editing, modList]);

  if (q.isLoading)
    return (
      <div className="space-y-4">
        <Skeleton className="h-24 w-full rounded-card" />
        <div className="grid gap-5 lg:grid-cols-12">
          <CardSkeleton className="lg:col-span-3" lines={6} />
          <CardSkeleton className="lg:col-span-6" lines={10} />
          <CardSkeleton className="lg:col-span-3" lines={8} />
        </div>
      </div>
    );
  if (q.error instanceof ApiError && q.error.status === 403) return <ForbiddenState />;
  if (q.error || !p || !alt) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;

  const decided = p.status !== "proposed";
  const actionable = alt.kind === "recommended" || alt.kind === "feasible";
  const hard = issues.filter((i) => i.severity === "hard");
  const soft = issues.filter((i) => i.severity === "soft");
  const staleFeeds = p.stale_feeds;
  const managerOnly = p.requires_store_manager && !session.can_approve_manager_only;
  const approveBlocked = decided || !actionable || staleFeeds.length > 0 || managerOnly || hard.length > 0 || (soft.length > 0 && (!acceptRisk || !riskReason.trim())) || validating;
  const approveTooltip = staleFeeds.length
    ? `Needs fresh ${staleFeeds.join(", ")} data`
    : managerOnly
      ? "Requires Store Manager"
      : !actionable
        ? "Choose a feasible plan"
        : hard.length
          ? "Your changes break a hard rule"
          : soft.length && (!acceptRisk || !riskReason.trim())
            ? "Accept the at-risk outcome with a reason"
            : decided
              ? "This proposal has already been decided"
              : undefined;
  const groups = GROUP_ORDER.map((k) => ({ k, rows: alt.diffs.filter((d) => d.change === k) })).filter((g) => g.rows.length);
  const onShift = (staff.data ?? []).filter((s) => s.on_shift_now).map((s) => ({ employee_id: s.employee_id, display_name: s.display_name }));
  const changeCount = alt.diffs.length;
  const deferred = alt.diffs.filter((d) => d.change === "deferred").length;
  const people = new Set(alt.diffs.flatMap((d) => [d.person_after?.employee_id, mods[d.task_id]]).filter(Boolean)).size;

  const doApprove = async () => {
    setActionError(null);
    try {
      const res = await approve.mutateAsync({
        key: approveKey.current,
        body: {
          expected_revision: p.plan_revision,
          expected_snapshot_version: p.snapshot_version,
          alternative_id: alt.alternative_id,
          modifications: modList.length ? modList : undefined,
          accept_at_risk: soft.length ? acceptRisk : undefined,
          reason: soft.length ? riskReason : undefined,
        },
      });
      setConfirmOpen(false);
      setEditing(false);
      setDone(res);
    } catch (e) {
      setConfirmOpen(false);
      approveKey.current = newIdempotencyKey();
      if (e instanceof ApiError && e.code === "STALE_PROPOSAL") {
        setStale({ refreshed: (e.problem.extra?.refreshed_proposal_id as string) ?? null, changes: (e.problem.extra?.changes as string[]) ?? [] });
      } else if (e instanceof ApiError && e.code === "MODIFIED_PROPOSAL_INFEASIBLE") {
        setIssues((e.problem.extra?.issues as ValidationIssue[]) ?? []);
        setActionError(errorMessage(e));
      } else setActionError(errorMessage(e));
    }
  };

  return (
    <div className="space-y-5 pb-28">
      <div className="sticky top-16 z-20 -mx-4 border-b border-stone bg-canvas/95 px-4 py-3 backdrop-blur md:-mx-6 md:px-6 lg:-mx-8 lg:px-8">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <div className="min-w-0 flex-1">
            <Link to={`/lead/situations/${p.situation_id}`} className="inline-flex min-h-8 items-center gap-1.5 text-[13px] font-semibold text-maroon hover:underline">
              <ArrowLeft className="size-4" /> {p.situation_title}
            </Link>
            <h1 className="text-[26px] font-light leading-8 text-ink">Proposal review</h1>
            <p className="text-[13px] font-semibold text-ink-muted tabular">
              Snapshot v{p.snapshot_version} · Plan revision {p.plan_revision} · Proposal revision {p.proposal_revision}
            </p>
          </div>
          {p.original_deadline_at && <DeadlineCountdown originalAt={p.original_deadline_at} size="lg" />}
          <EvidenceGauge passed={p.solvability.checks_passed} total={p.solvability.checks_total} />
          <div className="flex flex-col items-start gap-1.5">
            <SolvabilityBadge solvability={p.solvability} />
            <SeverityBadge severity={p.severity} />
          </div>
        </div>
      </div>

      <StaleBanner feeds={staleFeeds} />
      {decided && !done && (
        <div className="flex items-center gap-3 rounded-button border border-stone bg-sand px-4 py-3 text-[15px]">
          <Lock className="size-5 text-maroon" />
          <span className="text-ink">
            This proposal has already been decided ({p.status.replace(/_/g, " ")}
            {p.decided_by ? ` by ${p.decided_by} at ${fmtTime(p.decided_at)}` : ""}).
          </span>
          {p.superseded_by_id && (
            <Button variant="secondary" size="sm" className="ml-auto" onClick={() => nav(`/lead/proposals/${p.superseded_by_id}`)}>
              Open the newer proposal
            </Button>
          )}
        </div>
      )}
      {done && <SuccessPanel res={done} onTimeline={() => nav("/lead/dashboard")} />}

      <div className="grid gap-5 xl:grid-cols-12">
        <section className="space-y-3 xl:col-span-3" aria-label="Alternatives">
          <h2 className="text-[20px] font-semibold text-maroon">Alternatives</h2>
          {p.alternatives.map((a) => (
            <AlternativeCard
              key={a.alternative_id}
              alt={a}
              selected={a.alternative_id === selected}
              onSelect={() => {
                setSelected(a.alternative_id);
                setMods({});
                setEditing(false);
              }}
            />
          ))}
        </section>

        <section className="xl:col-span-6" aria-label="What changes">
          <Card>
            <CardHeader className="flex-wrap">
              <div>
                <CardTitle className="text-[20px]">What changes</CardTitle>
                <p className="text-[13px] text-ink-muted">{alt.kind === "baseline" ? "Nothing changes in this option." : `${changeCount} task change${changeCount === 1 ? "" : "s"} · original deadlines locked`}</p>
              </div>
              <div className="flex items-center gap-2">
                <div className="inline-flex rounded-button border border-stone bg-white p-0.5" role="group" aria-label="View">
                  <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")} className={cn("inline-flex h-9 items-center gap-1 rounded-[10px] px-3 text-[13px] font-semibold", view === "list" ? "bg-maroon text-white" : "text-ink")}>
                    <List className="size-4" /> List
                  </button>
                  <button type="button" aria-pressed={view === "timeline"} onClick={() => setView("timeline")} className={cn("inline-flex h-9 items-center gap-1 rounded-[10px] px-3 text-[13px] font-semibold", view === "timeline" ? "bg-maroon text-white" : "text-ink")}>
                    <Rows3 className="size-4" /> Timeline
                  </button>
                </div>
                <Button variant="secondary" size="sm" onClick={() => openWith({ kind: "proposal", id: p.proposal_id, title: p.title }, true)}>
                  <Lightbulb className="text-orange" /> Why this plan?
                </Button>
              </div>
            </CardHeader>
            <CardBody className="space-y-5">
              {editing && (
                <div className="flex items-start gap-2 rounded-button border border-info/30 bg-info-tint px-3.5 py-2.5 text-[14px] text-info">
                  <PencilLine className="mt-0.5 size-4 shrink-0" />
                  Change who does a task. Each change is re-checked against the rules as you make it.
                </div>
              )}
              {view === "list" ? (
                alt.diffs.length === 0 ? (
                  <div className="rounded-button border border-dashed border-stone bg-white p-6 text-center">
                    <p className="text-[15px] font-semibold text-ink">{alt.kind === "baseline" ? "The plan stays as it is." : "No task changes."}</p>
                    <p className="mt-1 text-[14px] text-ink-muted">{alt.impact.find((r) => r.key === "do_nothing")?.after ?? alt.summary}</p>
                  </div>
                ) : (
                  groups.map((g) => (
                    <div key={g.k}>
                      <p className="mb-2 text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">
                        {CHANGE_LABELS[g.k]} · {g.rows.length}
                      </p>
                      <div className="space-y-2">
                        {g.rows.map((r) => {
                          const iss = issues.find((i) => i.task_id === r.task_id && i.severity === "hard") ?? issues.find((i) => i.task_id === r.task_id) ?? null;
                          return (
                            <DiffRow
                              key={r.task_id}
                              row={r}
                              editing={editing}
                              people={onShift}
                              value={mods[r.task_id]}
                              onChange={(emp) => setMods((m) => (emp === r.person_after?.employee_id ? Object.fromEntries(Object.entries(m).filter(([k]) => k !== r.task_id)) : { ...m, [r.task_id]: emp }))}
                              issue={iss}
                            />
                          );
                        })}
                      </div>
                    </div>
                  ))
                )
              ) : timeline.data ? (
                <ShiftTimeline view={timeline.data} nowMs={nowMs} zoomHours={2} />
              ) : (
                <Skeleton className="h-72 w-full" />
              )}

              {(p.assumptions.length > 0 || p.gaps.length > 0) && (
                <div className="rounded-button border border-amber/30 bg-amber-tint p-4">
                  <p className="flex items-center gap-2 text-[14px] font-bold text-amber">
                    <TriangleAlert className="size-4" /> Assumptions and gaps
                  </p>
                  <ul className="mt-2 space-y-1 text-[14px] text-ink">
                    {p.assumptions.map((a) => (
                      <li key={a}>• {a}</li>
                    ))}
                    {p.gaps.map((g) => (
                      <li key={g}>
                        • <span className="font-semibold text-amber">Gap:</span> {g}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {editing && soft.length > 0 && hard.length === 0 && (
                <div className="space-y-3 rounded-button border border-amber/40 bg-white p-4">
                  <p className="text-[14px] font-semibold text-amber">These changes put an outcome at risk. You can still approve with a reason.</p>
                  <label className="flex min-h-11 items-center gap-2.5 text-[15px] text-ink">
                    <input type="checkbox" checked={acceptRisk} onChange={(e) => setAcceptRisk(e.target.checked)} className="size-5 accent-[currentColor] text-red" />
                    I accept the at-risk outcome
                  </label>
                  <div>
                    <Label htmlFor="risk-reason">Reason</Label>
                    <Textarea id="risk-reason" value={riskReason} onChange={(e) => setRiskReason(e.target.value)} className="min-h-20" />
                  </div>
                </div>
              )}
            </CardBody>
          </Card>
        </section>

        <section className="space-y-5 xl:col-span-3" aria-label="Impact and method">
          <Card>
            <CardHeader>
              <CardTitle className="text-[20px]">Impact</CardTitle>
            </CardHeader>
            <CardBody className="pt-1">{alt.impact.length ? <ImpactPanel rows={alt.impact} /> : <p className="text-[14px] text-ink-muted">Not computed for an infeasible option.</p>}</CardBody>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-[20px]">How this was decided</CardTitle>
            </CardHeader>
            <CardBody>
              <MethodTracePanel trace={p.trace} />
            </CardBody>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Evidence</CardTitle>
              {demo.data?.lumix_degraded && <DegradedChip />}
            </CardHeader>
            <CardBody className="flex flex-wrap gap-1.5">
              {p.evidence_refs.map((e) => (
                <EvidenceChip key={e.ref_id} evidence={e} />
              ))}
            </CardBody>
          </Card>
        </section>
      </div>

      {!done && (
        <div className="fixed bottom-0 left-[var(--rail-w)] right-0 z-30 border-t border-stone bg-white/95 backdrop-blur">
          <div className="mx-auto flex min-h-[72px] max-w-[1480px] flex-wrap items-center gap-2 px-4 py-3 md:px-6 lg:px-8">
            {actionError && (
              <p role="alert" className="mr-auto text-[14px] font-semibold text-red">
                {actionError}
              </p>
            )}
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <Button variant="destructive" onClick={() => setRejectOpen(true)} disabled={decided}>
                Reject…
              </Button>
              <Button variant="secondary" onClick={() => setAltOpen(true)} disabled={decided}>
                <RefreshCcw /> Request another solution…
              </Button>
              <Button variant="secondary" onClick={() => setEditing((e) => !e)} disabled={decided || !actionable} aria-pressed={editing}>
                <PencilLine /> {editing ? "Stop modifying" : "Modify plan"}
              </Button>
              <Tooltip content={approveTooltip}>
                <span>
                  <Button variant="hero" size="lg" onClick={() => setConfirmOpen(true)} disabled={approveBlocked} loading={approve.isPending}>
                    <Sparkles /> {modList.length ? "Approve modified plan" : "Approve and publish"}
                  </Button>
                </span>
              </Tooltip>
            </div>
          </div>
        </div>
      )}

      <Dialog open={confirmOpen} onOpenChange={(o) => !approve.isPending && setConfirmOpen(o)}>
        <DialogContent size="md" hideClose={approve.isPending}>
          <DialogHeader>
            <DialogTitle>Publish revision {p.plan_revision + 1}?</DialogTitle>
            <DialogDescription>
              {plural(people, "associate")} will see updated tasks. {changeCount - deferred} task{changeCount - deferred === 1 ? "" : "s"} move, {deferred} {deferred === 1 ? "is" : "are"} deferred. Original deadlines stay unchanged.
            </DialogDescription>
          </DialogHeader>
          <DialogBody>
            <p className="mb-2 text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">Top changes</p>
            <ul className="space-y-1.5">
              {alt.diffs.slice(0, 5).map((d) => (
                <li key={d.task_id} className="flex items-start gap-2 rounded-button bg-sand px-3 py-2 text-[14px]">
                  <GitCompareArrows className="mt-0.5 size-4 shrink-0 text-maroon" />
                  <span>
                    <span className="font-semibold text-ink">{d.task_title}</span>
                    <span className="block text-ink-muted tabular">
                      {CHANGE_LABELS[d.change]} · {(mods[d.task_id] ? onShift.find((x) => x.employee_id === mods[d.task_id])?.display_name : d.person_after?.display_name) ?? "—"} · {fmtTime(d.start_after)}–{fmtTime(d.end_after)} · due {fmtTime(d.original_due_at)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </DialogBody>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setConfirmOpen(false)} disabled={approve.isPending}>
              Cancel
            </Button>
            <Button variant="hero" onClick={() => void doApprove()} loading={approve.isPending}>
              {approve.isPending ? "Publishing…" : "Publish now"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <RejectDialog proposal={p} open={rejectOpen} onOpenChange={setRejectOpen} />
      <AlternativeDialog proposal={p} open={altOpen} onOpenChange={setAltOpen} />

      <Dialog open={!!stale} onOpenChange={(o) => !o && setStale(null)}>
        <DialogContent size="sm">
          <DialogHeader>
            <DialogTitle>This plan changed while you were reviewing</DialogTitle>
            <DialogDescription>Nothing was published. Review the refreshed proposal before deciding.</DialogDescription>
          </DialogHeader>
          <DialogBody>
            <ul className="space-y-1 text-[14px] text-ink">
              {(stale?.changes ?? []).map((c) => (
                <li key={c}>• {c}</li>
              ))}
            </ul>
          </DialogBody>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setStale(null)}>
              Close
            </Button>
            {stale?.refreshed && (
              <Button
                onClick={() => {
                  const target = stale.refreshed!;
                  setStale(null);
                  nav(`/lead/proposals/${target}`);
                }}
              >
                Review refreshed proposal
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function RejectDialog({ proposal, open, onOpenChange }: { proposal: ProposalView; open: boolean; onOpenChange: (o: boolean) => void }) {
  const reject = useReject(proposal.proposal_id);
  const [code, setCode] = useState("");
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const key = useRef(newIdempotencyKey());
  useEffect(() => {
    if (open) key.current = newIdempotencyKey();
  }, [open]);
  return (
    <Dialog open={open} onOpenChange={(o) => !reject.isPending && onOpenChange(o)}>
      <DialogContent size="md">
        <DialogHeader>
          <DialogTitle>Reject this proposal?</DialogTitle>
          <DialogDescription>Nothing changes in the store. Your reason is recorded in the audit trail.</DialogDescription>
        </DialogHeader>
        <DialogBody className="space-y-4">
          <RadioCards name="Reason" value={code} onValueChange={setCode} options={proposal.reject_reasons.map((r) => ({ value: r.code, label: r.label }))} />
          <div>
            <Label htmlFor="reject-note">Details {code === "other" ? "(required)" : "(optional)"}</Label>
            <Textarea id="reject-note" value={text} onChange={(e) => setText(e.target.value)} invalid={!!err} />
          </div>
          {err && (
            <p role="alert" className="text-[13px] font-semibold text-red">
              {err}
            </p>
          )}
        </DialogBody>
        <DialogFooter>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            loading={reject.isPending}
            onClick={async () => {
              if (!code) return setErr("Choose a reason.");
              if (code === "other" && !text.trim()) return setErr("Describe the reason.");
              const label = proposal.reject_reasons.find((r) => r.code === code)?.label ?? code;
              try {
                await reject.mutateAsync({ reason: text ? `${label}: ${text}` : label, key: key.current });
                onOpenChange(false);
              } catch (e) {
                setErr(errorMessage(e));
              }
            }}
          >
            Reject proposal
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AlternativeDialog({ proposal, open, onOpenChange, preset }: { proposal: ProposalView; open: boolean; onOpenChange: (o: boolean) => void; preset?: string }) {
  const req = useRequestAlternative(proposal.proposal_id);
  const nav = useNavigate();
  const [chosen, setChosen] = useState<string[]>([]);
  const [note, setNote] = useState(preset ?? "");
  const [err, setErr] = useState<string | null>(null);
  const key = useRef(newIdempotencyKey());
  useEffect(() => {
    if (open) {
      key.current = newIdempotencyKey();
      setNote(preset ?? "");
    }
  }, [open, preset]);
  return (
    <Dialog open={open} onOpenChange={(o) => !req.isPending && onOpenChange(o)}>
      <DialogContent size="md">
        <DialogHeader>
          <DialogTitle>Request another solution</DialogTitle>
          <DialogDescription>Add constraints. The engine recomputes; nothing changes until you approve.</DialogDescription>
        </DialogHeader>
        <DialogBody className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {proposal.constraint_options.map((c) => {
              const on = chosen.includes(c.code);
              return (
                <button
                  key={c.code}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setChosen((x) => (on ? x.filter((y) => y !== c.code) : [...x, c.code]))}
                  className={cn("min-h-11 rounded-chip border px-4 text-[14px] font-semibold", on ? "border-maroon bg-maroon text-white" : "border-stone bg-white text-ink hover:border-stone-deep")}
                >
                  {c.label}
                </button>
              );
            })}
          </div>
          <div>
            <Label htmlFor="alt-note">Note (optional)</Label>
            <Textarea id="alt-note" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          {err && (
            <p role="alert" className="text-[13px] font-semibold text-red">
              {err}
            </p>
          )}
        </DialogBody>
        <DialogFooter>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            loading={req.isPending}
            onClick={async () => {
              try {
                const r = await req.mutateAsync({ constraints: chosen, note, key: key.current });
                onOpenChange(false);
                nav(`/lead/proposals/${r.proposal_id}`);
              } catch (e) {
                setErr(errorMessage(e));
              }
            }}
          >
            Request alternative
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
