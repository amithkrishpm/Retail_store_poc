import { motion } from "framer-motion";
import {
  ArrowLeft,
  Ban,
  CheckCircle2,
  ChevronDown,
  GitCompareArrows,
  List,
  Lock,
  MessageCircle,
  PencilLine,
  RefreshCcw,
  Rows3,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  Undo2,
  Users,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CitationCard, EvidenceChip } from "@/components/domain/evidence";
import { CHANGE_LABELS, DiffRow, ImpactPanel, MethodTracePanel } from "@/components/domain/proposal-parts";
import { CardSkeleton, DegradedChip, ErrorState, ForbiddenState, StaleBanner } from "@/components/domain/states";
import { DeadlineCountdown, SeverityBadge, SolvabilityBadge } from "@/components/domain/status";
import { JourneyRail } from "@/components/domain/journey-rail";
import { ShiftTimeline } from "@/components/domain/timeline";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label, RadioCards, Skeleton, Textarea } from "@/components/ui/misc";
import { useAssistant, usePageAnchor } from "@/features/assistant/store";
import { ApiError, newIdempotencyKey } from "@/lib/api/client";
import { useApprove, useDemoState, useProposal, useReject, useRequestAlternative, useSituation, useStaff, useTimeline, validateModifications } from "@/lib/api/queries";
import { situationDiagnosisPath } from "@/lib/links";
import type { Alternative, ApproveResponse, ChangeKind, Modification, ProposalView, ValidationIssue } from "@/lib/api/types";
import { useSessionValue } from "@/lib/auth";
import { useLogicalNow } from "@/lib/clock";
import { fmtTime, plural } from "@/lib/format";
import { errorMessage } from "@/lib/messages";
import { cn } from "@/lib/utils";

const GROUP_ORDER: ChangeKind[] = ["moved_up", "reassigned", "deferred", "created", "cancelled"];

const KIND_TAG: Record<Alternative["kind"], string> = { recommended: "Recommended", baseline: "If we do nothing", feasible: "Alternative", infeasible: "Not feasible" };

/** One plain-language outcome figure. */
function Stat({ label, value, note, tone = "neutral" }: { label: string; value: string; note?: string; tone?: "ok" | "warn" | "neutral" }) {
  return (
    <div className="rounded-card bg-white/10 px-4 py-3 ring-1 ring-white/15">
      <p className="text-[11px] font-bold uppercase tracking-[0.08em] text-white/70">{label}</p>
      <p className="mt-0.5 text-[26px] font-bold leading-8 text-white tabular">{value}</p>
      {note && <p className={cn("mt-0.5 text-[12.5px] font-semibold leading-4", tone === "ok" ? "text-success-soft" : tone === "warn" ? "text-amber-soft" : "text-white/75")}>{note}</p>}
    </div>
  );
}

/** The plan being reviewed, explained for someone who has ten seconds. */
function PlanHero({
  alt,
  baseline,
  recommended,
  people,
  moved,
  deferred,
  onBack,
  settledLabel,
}: {
  alt: Alternative;
  baseline: Alternative | null;
  recommended: boolean;
  people: number;
  moved: number;
  deferred: number;
  onBack: () => void;
  /** Set once the proposal has been decided, e.g. "Published plan". */
  settledLabel?: string | null;
}) {
  const total = alt.on_time.total;
  const showTime = total > 0;
  const baseMet = baseline && baseline.on_time.total > 0 ? baseline.on_time.met : null;
  const delta = baseMet !== null ? alt.on_time.met - baseMet : null;
  const isBaseline = alt.kind === "baseline";
  const reason = (() => {
    if (isBaseline) return baseMet !== null ? `Nothing changes, so ${plural(total - alt.on_time.met, "pickup")} would miss the deadline.` : "Nothing changes in the store.";
    const bits: string[] = [];
    if (showTime) bits.push(alt.on_time.met === total ? `Every one of the ${total} pickups is ready on time` : `${alt.on_time.met} of ${total} pickups are ready on time`);
    if (delta !== null && delta > 0) bits.push(`${plural(delta, "more pickup")} on time than the baseline plan`);
    const lead = bits.length ? `${bits.join(", ")}.` : "";
    const cost = deferred > 0 ? ` Only deferrable work moves (${plural(deferred, "task")}), and original deadlines never change.` : " Original deadlines never change.";
    return `${lead}${cost}`.trim();
  })();
  return (
    <motion.section initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} aria-label="Plan summary" className="overflow-hidden rounded-card bg-gradient-maroon-deep text-white shadow-raised">
      <div className="px-6 pb-5 pt-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-chip bg-white/15 px-2.5 py-1 text-[12px] font-bold uppercase tracking-[0.08em]">
            {settledLabel ? <CheckCircle2 className="size-3.5 text-success-soft" aria-hidden /> : recommended ? <Sparkles className="size-3.5 text-orange-soft" aria-hidden /> : <GitCompareArrows className="size-3.5" aria-hidden />}
            {settledLabel ?? (recommended ? "LumiX recommends" : KIND_TAG[alt.kind])}
          </span>
          {!recommended && !settledLabel && (
            <button type="button" onClick={onBack} className="inline-flex items-center gap-1 rounded-chip px-2 py-1 text-[13px] font-semibold text-white/85 underline-offset-4 hover:underline">
              <Undo2 className="size-3.5" aria-hidden /> Back to recommended plan
            </button>
          )}
        </div>
        <h2 className="mt-3 max-w-[40ch] text-[26px] font-semibold leading-[1.2] text-white">{alt.name}</h2>
        <p className="mt-1.5 max-w-[62ch] text-[15px] leading-6 text-white/85">{alt.summary}</p>
        <p className="mt-3 max-w-[62ch] border-l-2 border-orange pl-3 text-[14.5px] leading-6 text-white/90">{reason}</p>
      </div>
      <div className={cn("grid gap-3 border-t border-white/10 bg-black/10 px-6 py-4", showTime ? "sm:grid-cols-3" : "sm:grid-cols-2")}>
        {showTime && (
          <Stat
            label="Pickups on time"
            value={`${alt.on_time.met} of ${total}`}
            tone={alt.on_time.met === total ? "ok" : "warn"}
            note={baseMet !== null && !isBaseline ? (delta! > 0 ? `up from ${baseMet} of ${baseline!.on_time.total} today` : delta === 0 ? "same as the baseline plan" : `down from ${baseMet} today`) : alt.on_time.met === total ? "all on time" : "some at risk"}
          />
        )}
        <Stat label="People involved" value={String(people)} note={people === 0 ? "no one affected" : people === 1 ? "one teammate affected" : "teammates affected"} />
        <Stat label="Tasks changing" value={String(moved + deferred)} note={deferred ? `${moved} moved · ${deferred} deferred` : moved ? "none deferred" : "no changes"} />
      </div>
    </motion.section>
  );
}

/** Side-by-side choice cards: the numbers first, the name second. */
function OptionPicker({ alts, selected, onSelect }: { alts: Alternative[]; selected: string | null; onSelect: (id: string) => void }) {
  return (
    <section aria-label="Choose a plan">
      <div className="mb-2.5 flex items-baseline justify-between">
        <h2 className="text-[18px] font-semibold text-maroon">Choose a plan</h2>
        <span className="text-[13px] text-ink-muted">{plural(alts.length, "option")}</span>
      </div>
      <div role="radiogroup" aria-label="Plan options" className="grid gap-3 md:grid-cols-3">
        {alts.map((a) => {
          const infeasible = a.kind === "infeasible";
          const isSel = a.alternative_id === selected;
          const full = a.on_time.total > 0 && a.on_time.met === a.on_time.total;
          return (
            <button
              key={a.alternative_id}
              type="button"
              role="radio"
              aria-checked={isSel}
              disabled={infeasible}
              onClick={() => onSelect(a.alternative_id)}
              className={cn(
                "group relative flex flex-col rounded-card border p-4 text-left transition-[border,box-shadow,background]",
                infeasible ? "cursor-not-allowed border-dashed border-stone bg-canvas opacity-80" : isSel ? "border-red bg-white shadow-raised ring-1 ring-red" : "border-stone bg-white hover:border-stone-deep hover:shadow-card",
              )}
            >
              <span className="flex items-center justify-between gap-2">
                <span
                  className={cn(
                    "inline-flex rounded-chip px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.05em]",
                    a.kind === "recommended" ? "bg-gradient-red-maroon text-white" : a.kind === "baseline" ? "bg-sand-deep text-ink" : infeasible ? "bg-stone/60 text-ink" : "bg-info-tint text-info",
                  )}
                >
                  {KIND_TAG[a.kind]}
                </span>
                <span className={cn("grid size-5 place-items-center rounded-full border-2", isSel ? "border-red bg-red text-white" : "border-stone-deep bg-white")} aria-hidden>
                  {isSel && <CheckCircle2 className="size-3.5" />}
                </span>
              </span>
              <span className={cn("mt-2.5 text-[15px] font-semibold leading-5", infeasible ? "text-ink-muted" : "text-ink")}>{a.name}</span>
              {infeasible ? (
                <ul className="mt-2 space-y-1">
                  {a.reason_codes.map((r) => (
                    <li key={r.code} className="flex gap-1.5 text-[13px] font-semibold text-red">
                      <Ban className="mt-0.5 size-3.5 shrink-0" /> {r.text}
                    </li>
                  ))}
                </ul>
              ) : (
                <>
                  <span className="mt-1 line-clamp-2 text-[13px] leading-5 text-ink-muted">{a.summary}</span>
                  {a.on_time.total > 0 && (
                    <span className={cn("mt-3 inline-flex w-fit items-center gap-1.5 rounded-chip px-2.5 py-1 text-[13px] font-bold tabular", full ? "bg-success-tint text-success-ink" : "bg-red-tint text-red")}>
                      {a.on_time.met} of {a.on_time.total} on time
                    </span>
                  )}
                </>
              )}
            </button>
          );
        })}
      </div>
    </section>
  );
}

function SuccessPanel({
  res,
  decidedBy,
  decidedAt,
  onTimeline,
  onTrack,
}: {
  res: ApproveResponse;
  decidedBy?: string | null;
  decidedAt?: string | null;
  onTimeline: () => void;
  onTrack: () => void;
}) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} role="status" aria-live="assertive" className="rounded-card border border-success/30 bg-success-tint px-5 py-4">
      <p className="text-[12px] font-bold uppercase tracking-[0.06em] text-success-ink">Published</p>
      <div className="mt-2 flex flex-wrap items-center gap-4">
        <span className="grid size-11 place-items-center rounded-full bg-success text-white">
          <CheckCircle2 className="size-6" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[18px] font-semibold text-success-ink">
            Approved{decidedBy ? ` by ${decidedBy}` : ""}
            {decidedAt ? ` at ${fmtTime(decidedAt)}` : ""} · {plural(res.associates_notified, "associate")} notified
          </p>
          <p className="text-[14px] text-ink">
            {res.tasks_moved} task{res.tasks_moved === 1 ? "" : "s"} changed, {res.tasks_deferred} deferred.
          </p>
        </div>
        <Button onClick={onTrack}>Track this</Button>
        <Button variant="secondary" onClick={onTimeline}>
          Back to overview
        </Button>
        <Button variant="tertiary" asChild>
          <Link to="/lead/situations">Situations</Link>
        </Button>
      </div>
    </motion.div>
  );
}

/** Rules, SOP guidance, data sources and method: everything that supports the plan, after the plan. */
function WhyItsSafe({ p, degraded, settled }: { p: ProposalView; degraded: boolean; settled?: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const rules = p.rules_checked ?? [];
  const failing = rules.filter((r) => !r.passed).length;
  const sections: { id: string; title: string; hint: string; body: React.ReactNode }[] = [];
  if (rules.length)
    sections.push({
      id: "rules",
      title: "Store rules",
      hint: failing ? `${failing} need attention` : `${rules.length} of ${rules.length} pass`,
      body: (
        <ul className="grid gap-2 md:grid-cols-2">
          {rules.map((r) => (
            <li key={r.rule_id} className="flex gap-2.5 rounded-button border border-stone bg-white p-3">
              {r.passed ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-label="Passes" /> : <TriangleAlert className="mt-0.5 size-4 shrink-0 text-red" aria-label="Needs attention" />}
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-x-2 text-[14px] font-semibold text-ink">
                  {r.rule_name}
                  {r.hard && (
                    <span className="inline-flex items-center gap-1 text-[11.5px] font-bold uppercase tracking-[0.05em] text-maroon">
                      <Lock className="size-3" aria-hidden /> Must hold
                    </span>
                  )}
                </p>
                <p className="mt-0.5 text-[13px] leading-5 text-ink-muted">{r.summary}</p>
              </div>
            </li>
          ))}
        </ul>
      ),
    });
  if (p.trace.sop_citations.length)
    sections.push({
      id: "sop",
      title: "Procedures cited",
      hint: plural(p.trace.sop_citations.length, "SOP section"),
      body: (
        <div className="grid gap-2 md:grid-cols-2">
          {p.trace.sop_citations.map((c) => (
            <CitationCard key={c.section_id} citation={c} />
          ))}
        </div>
      ),
    });
  sections.push({
    id: "data",
    title: "Data used",
    hint: `${p.solvability.checks_passed} of ${p.solvability.checks_total} sources checked`,
    body: (
      <div className="flex flex-wrap items-center gap-1.5">
        {p.evidence_refs.map((e) => (
          <EvidenceChip key={e.ref_id} evidence={e} />
        ))}
        {degraded && <DegradedChip />}
      </div>
    ),
  });
  sections.push({
    id: "tech",
    title: "How it was worked out",
    hint: "Technical detail",
    body: (
      <div className="space-y-3">
        <MethodTracePanel trace={p.trace} showRules={!rules.length} showSop={false} />
        <p className="text-[12.5px] text-ink-muted tabular">
          Snapshot v{p.snapshot_version} · Plan revision {p.plan_revision} · Proposal revision {p.proposal_revision}
        </p>
      </div>
    ),
  });
  return (
    <section aria-label="Why this is safe" className="rounded-card border border-stone bg-sand">
      <div className="flex flex-wrap items-center gap-3 px-5 py-4">
        <span className={cn("grid size-9 place-items-center rounded-full", failing ? "bg-red-tint text-red" : "bg-success-tint text-success-ink")}>
          <ShieldCheck className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] font-semibold text-ink">{failing ? "Some checks need attention" : settled ? "Checks behind this plan" : "Why this is safe to approve"}</h2>
          <p className="text-[13px] text-ink-muted">
            {rules.length ? `${rules.length - failing} of ${rules.length} store rules pass` : "Checks behind this plan"} · {p.solvability.checks_passed} of {p.solvability.checks_total} data sources complete
          </p>
        </div>
      </div>
      <div className="divide-y divide-stone/70 border-t border-stone/70">
        {sections.map((s) => {
          const isOpen = open === s.id;
          return (
            <div key={s.id}>
              <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : s.id)} className="flex min-h-12 w-full items-center gap-3 px-5 py-2 text-left hover:bg-sand-deep/50">
                <span className="text-[14.5px] font-semibold text-ink">{s.title}</span>
                <span className="text-[13px] text-ink-muted">{s.hint}</span>
                <ChevronDown className={cn("ml-auto size-4 text-ink-muted transition-transform", isOpen && "rotate-180")} aria-hidden />
              </button>
              {isOpen && <div className="px-5 pb-4">{s.body}</div>}
            </div>
          );
        })}
      </div>
    </section>
  );
}

const ASK_PROMPTS = ["Why this plan?", "What happens if I do nothing?", "Who is affected by this plan?"];

export function ProposalReviewPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const session = useSessionValue();
  const q = useProposal(id);
  const sitQ = useSituation(q.data?.situation_id ?? "");
  const demo = useDemoState();
  const staff = useStaff();
  const { nowMs } = useLogicalNow();
  const openWith = useAssistant((s) => s.openWith);
  const openDock = useAssistant((s) => s.openDock);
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
  usePageAnchor(q.data ? { kind: "proposal", id: q.data.proposal_id, title: q.data.title, scope: q.data.situation_type === "task_blocker" ? "blocker" : undefined } : null);

  const p = q.data;
  useEffect(() => {
    if (p && !selected) setSelected(p.approved_alternative_id ?? p.recommended_alternative_id);
  }, [p, selected]);
  useEffect(() => {
    setSelected(null);
    setEditing(false);
    setMods({});
    setIssues([]);
    setDone(null);
    setActionError(null);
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
        <Skeleton className="h-16 w-full rounded-card" />
        <div className="grid gap-5 xl:grid-cols-12">
          <CardSkeleton className="xl:col-span-8" lines={10} />
          <CardSkeleton className="xl:col-span-4" lines={6} />
        </div>
      </div>
    );
  if (q.error instanceof ApiError && q.error.status === 403) return <ForbiddenState />;
  if (q.error || !p || !alt) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;

  const decided = p.status !== "proposed";
  const settled = decided || !!done;
  const settledLabel = !settled ? null : p.status === "rejected" ? "Rejected plan" : p.status === "superseded" || p.status === "stale" ? "Replaced plan" : "Published plan";
  const actionable = alt.kind === "recommended" || alt.kind === "feasible";
  const hard = issues.filter((i) => i.severity === "hard");
  const soft = issues.filter((i) => i.severity === "soft");
  const staleFeeds = p.stale_feeds;
  const managerOnly = p.requires_store_manager && !session.can_approve_manager_only;
  const approveBlocked = decided || !actionable || staleFeeds.length > 0 || managerOnly || hard.length > 0 || (soft.length > 0 && (!acceptRisk || !riskReason.trim())) || validating;
  const blockedWhy = decided
    ? "This proposal has already been decided."
    : staleFeeds.length
      ? `Needs fresh ${staleFeeds.join(", ")} data before it can be approved.`
      : managerOnly
        ? "This plan needs the Store Manager's approval."
        : !actionable
          ? alt.kind === "baseline"
            ? "“If we do nothing” is for comparison. Choose a plan to approve."
            : "Choose a feasible plan to approve."
          : hard.length
            ? "Your changes break a rule that must always hold."
            : soft.length && (!acceptRisk || !riskReason.trim())
              ? "Accept the at-risk outcome and give a reason to continue."
              : null;
  const groups = GROUP_ORDER.map((k) => ({ k, rows: alt.diffs.filter((d) => d.change === k) })).filter((g) => g.rows.length);
  const onShift = (staff.data ?? []).filter((s) => s.on_shift_now).map((s) => ({ employee_id: s.employee_id, display_name: s.display_name }));
  const changeCount = alt.diffs.length;
  const deferred = alt.diffs.filter((d) => d.change === "deferred").length;
  const moved = changeCount - deferred;
  const nameOf = (empId: string | undefined | null, fallback?: string | null) => (empId ? (onShift.find((x) => x.employee_id === empId)?.display_name ?? fallback ?? empId) : (fallback ?? null));
  const peopleNames = [...new Set(alt.diffs.map((d) => (mods[d.task_id] ? nameOf(mods[d.task_id]) : d.person_after?.display_name)).filter((n): n is string => !!n))];
  const people = peopleNames.length;
  const baseline = p.alternatives.find((a) => a.kind === "baseline") ?? null;
  const recommendedAlt = p.alternatives.find((a) => a.alternative_id === p.recommended_alternative_id) ?? null;
  const isRecommended = alt.alternative_id === p.recommended_alternative_id;

  const selectAlt = (altId: string) => {
    setSelected(altId);
    setMods({});
    setEditing(false);
    setActionError(null);
  };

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
    <div className="space-y-5">
      <header className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1">
          <Link to={situationDiagnosisPath(p.situation_id, "why")} className="inline-flex min-h-8 items-center gap-1.5 text-[13px] font-semibold text-maroon hover:underline">
            <ArrowLeft className="size-4" /> Back to diagnosis
          </Link>
          <h1 className="text-[28px] font-light leading-9 text-ink">Review the plan</h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <SeverityBadge severity={p.severity} />
          <SolvabilityBadge solvability={p.solvability} />
          {p.original_deadline_at && <DeadlineCountdown originalAt={p.original_deadline_at} size="lg" />}
        </div>
      </header>

      {sitQ.data && (
        <Card tone="white" className="px-5 py-3">
          <JourneyRail situationId={p.situation_id} status={sitQ.data.status} proposalId={p.proposal_id} context="proposal" />
        </Card>
      )}

      <StaleBanner feeds={staleFeeds} />
      {decided && !done && (
        <div className="flex flex-wrap items-center gap-3 rounded-button border border-stone bg-sand px-4 py-3 text-[15px]">
          <Lock className="size-5 text-maroon" />
          <span className="text-ink">
            This proposal has already been decided ({p.status === "executed" ? "approved and published" : p.status.replace(/_/g, " ")}
            {p.decided_by ? ` by ${p.decided_by} at ${fmtTime(p.decided_at)}` : ""}).
          </span>
          {p.superseded_by_id && (
            <Button variant="secondary" size="sm" className="ml-auto" onClick={() => nav(`/lead/proposals/${p.superseded_by_id}`)}>
              Open the newer proposal
            </Button>
          )}
        </div>
      )}
      {done && (
        <SuccessPanel
          res={done}
          decidedBy={session.display_name}
          decidedAt={p.decided_at ?? new Date(nowMs ?? Date.now()).toISOString()}
          onTimeline={() => nav("/lead/dashboard")}
          onTrack={() => nav(situationDiagnosisPath(p.situation_id, true))}
        />
      )}

      <div className="grid gap-5 xl:grid-cols-12">
        <div className={cn("space-y-5", settled ? "xl:col-span-12" : "xl:col-span-8 xl:col-start-1")}>
          <PlanHero
            alt={alt}
            baseline={baseline}
            recommended={isRecommended}
            people={people}
            moved={moved}
            deferred={deferred}
            settledLabel={settledLabel}
            onBack={() => recommendedAlt && selectAlt(recommendedAlt.alternative_id)}
          />
          {!settled && <OptionPicker alts={p.alternatives} selected={alt.alternative_id} onSelect={selectAlt} />}
        </div>

        <aside aria-label="Your decision" className={cn("xl:sticky xl:top-20 xl:col-span-4 xl:col-start-9 xl:row-span-3 xl:row-start-1 xl:self-start", settled && "hidden")}>
          {!settled && (
            <div className="overflow-hidden rounded-card border border-stone bg-white shadow-card">
              <div className="border-b border-stone bg-sand px-5 py-3.5">
                <p className="text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted">Your decision</p>
                <p className="mt-0.5 text-[15px] font-semibold leading-5 text-ink">{alt.name}</p>
                <p className="mt-0.5 text-[13px] text-ink-muted">
                  {isRecommended ? "Recommended plan" : KIND_TAG[alt.kind]}
                  {alt.on_time.total > 0 && ` · ${alt.on_time.met} of ${alt.on_time.total} on time`}
                </p>
              </div>
              <div className="space-y-3 px-5 py-4">
                <Button variant="hero" size="xl" className="w-full" onClick={() => setConfirmOpen(true)} disabled={approveBlocked} loading={approve.isPending}>
                  <Sparkles /> {modList.length ? "Approve modified plan" : "Approve and publish"}
                </Button>
                {blockedWhy && !decided && (
                  <p role="status" className="flex items-start gap-2 rounded-button bg-amber-tint px-3 py-2 text-[13px] font-semibold leading-5 text-amber">
                    <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden /> {blockedWhy}
                  </p>
                )}
                {!blockedWhy && (
                  <p className="flex items-start gap-2 text-[13px] leading-5 text-ink-muted">
                    <Users className="mt-0.5 size-4 shrink-0 text-maroon" aria-hidden />
                    <span>
                      {peopleNames.length ? `${peopleNames.slice(0, 3).join(", ")}${peopleNames.length > 3 ? ` and ${peopleNames.length - 3} more` : ""} will be notified.` : "Nobody needs to be notified."} Original deadlines never change.
                    </span>
                  </p>
                )}
                {actionError && (
                  <p role="alert" className="rounded-button bg-red-tint px-3 py-2 text-[13px] font-semibold text-red">
                    {actionError}
                  </p>
                )}
                <div className="grid grid-cols-2 gap-2">
                  <Button variant="secondary" onClick={() => setEditing((e) => !e)} disabled={decided || !actionable} aria-pressed={editing}>
                    <PencilLine /> {editing ? "Stop editing" : "Modify plan"}
                  </Button>
                  <Button variant="secondary" onClick={() => setAltOpen(true)} disabled={decided}>
                    <RefreshCcw /> Other options
                  </Button>
                </div>
                <div className="flex items-center justify-between border-t border-stone pt-3">
                  <Button variant="tertiary" onClick={() => openWith({ kind: "proposal", id: p.proposal_id, title: p.title, scope: p.situation_type === "task_blocker" ? "blocker" : undefined }, true)}>
                    <MessageCircle className="size-4" /> Ask LumiX about this plan
                  </Button>
                  <Button variant="destructive" size="sm" onClick={() => setRejectOpen(true)} disabled={decided}>
                    Reject
                  </Button>
                </div>
              </div>
              <div className="border-t border-stone bg-canvas px-5 py-3">
                <p className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted">Quick questions</p>
                <div className="flex flex-wrap gap-1.5">
                  {ASK_PROMPTS.map((t) => (
                    <button key={t} type="button" onClick={() => openDock({ question: t })} className="rounded-chip border border-stone bg-white px-2.5 py-1 text-[12.5px] font-semibold text-ink hover:border-maroon hover:text-maroon">
                      {t}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </aside>

        <div className={cn("space-y-5", settled ? "xl:col-span-12" : "xl:col-span-8 xl:col-start-1")}>
          <section aria-label="What changes" className="rounded-card border border-stone bg-white shadow-card">
            <div className="flex flex-wrap items-center gap-3 border-b border-stone px-5 py-4">
              <div className="min-w-0 flex-1">
                <h2 className="text-[18px] font-semibold text-maroon">What will change</h2>
                <p className="text-[13px] text-ink-muted">{alt.kind === "baseline" ? "Nothing changes in this option." : changeCount === 0 ? "No task changes in this option." : `${plural(changeCount, "task change")} · original deadlines locked`}</p>
              </div>
              <div className="inline-flex rounded-button border border-stone bg-white p-0.5" role="group" aria-label="View">
                <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")} className={cn("inline-flex h-9 items-center gap-1 rounded-[10px] px-3 text-[13px] font-semibold", view === "list" ? "bg-maroon text-white" : "text-ink")}>
                  <List className="size-4" /> List
                </button>
                <button type="button" aria-pressed={view === "timeline"} onClick={() => setView("timeline")} className={cn("inline-flex h-9 items-center gap-1 rounded-[10px] px-3 text-[13px] font-semibold", view === "timeline" ? "bg-maroon text-white" : "text-ink")}>
                  <Rows3 className="size-4" /> Timeline
                </button>
              </div>
            </div>
            <div className="space-y-5 p-5">
              {editing && (
                <div className="flex items-start gap-2 rounded-button border border-info/30 bg-info-tint px-3.5 py-2.5 text-[14px] text-info">
                  <PencilLine className="mt-0.5 size-4 shrink-0" />
                  Change who does a task. Each change is re-checked against the rules as you make it.
                </div>
              )}
              {view === "list" ? (
                alt.diffs.length === 0 ? (
                  <div className="rounded-button border border-dashed border-stone bg-canvas p-6 text-center">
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

              {alt.impact.length > 0 && (
                <div>
                  <p className="mb-1 text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">Impact</p>
                  <ImpactPanel rows={alt.impact} />
                </div>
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
            </div>
          </section>

          <WhyItsSafe p={p} degraded={!!demo.data?.lumix_degraded} settled={settled} />
        </div>
      </div>

      <Dialog open={confirmOpen} onOpenChange={(o) => !approve.isPending && setConfirmOpen(o)}>
        <DialogContent size="md" hideClose={approve.isPending}>
          <DialogHeader>
            <DialogTitle>Publish this plan?</DialogTitle>
            <DialogDescription>
              {plural(people, "associate")} will see updated tasks. {moved} task{moved === 1 ? "" : "s"} move, {deferred} {deferred === 1 ? "is" : "are"} deferred. Original deadlines stay unchanged.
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
                      {CHANGE_LABELS[d.change]} · {(mods[d.task_id] ? nameOf(mods[d.task_id]) : d.person_after?.display_name) ?? "—"} · {fmtTime(d.start_after)}–{fmtTime(d.end_after)} · due {fmtTime(d.original_due_at)}
                    </span>
                  </span>
                </li>
              ))}
              {alt.diffs.length === 0 && <li className="rounded-button bg-sand px-3 py-2 text-[14px] text-ink-muted">{alt.summary}</li>}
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
            <Textarea id="alt-note" value={note} onChange={(e) => setNote(e.target.value)} placeholder={proposal.alternative_note_hint ?? undefined} />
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
