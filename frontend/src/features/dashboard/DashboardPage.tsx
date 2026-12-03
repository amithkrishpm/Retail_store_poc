import { AnimatePresence, motion } from "framer-motion";
import { Activity, ArrowRight, CheckCircle2, ClipboardCheck, Database, Lightbulb, ShieldCheck, Target, Users } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CardSkeleton, EmptyState, ErrorState, PageHeader, StaleBanner } from "@/components/domain/states";
import { DeadlineCountdown, EvidenceGauge, SeverityBar, StatusChip } from "@/components/domain/status";
import { ShiftTimeline } from "@/components/domain/timeline";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";
import { useAssistant } from "@/features/assistant/store";
import { useDashboard, useFeed, useFreshness, usePendingProposals, useSituations, useTimeline } from "@/lib/api/queries";
import type { ProposalView, SituationView } from "@/lib/api/types";
import { useLogicalNow } from "@/lib/clock";
import { fmtTime, plural } from "@/lib/format";
import { SEVERITY_META } from "@/lib/status";
import { onStreamEvent } from "@/lib/stream";
import { cn } from "@/lib/utils";

function useRecentlyChanged() {
  const [ids, setIds] = useState<Set<string>>(new Set());
  useEffect(
    () =>
      onStreamEvent((e) => {
        const id = (e.payload.situation_id as string | undefined) ?? "";
        if (!id) return;
        setIds((s) => new Set(s).add(id));
        setTimeout(() => setIds((s) => {
          const n = new Set(s);
          n.delete(id);
          return n;
        }), 1800);
      }),
    [],
  );
  return ids;
}

function SituationBanner({ situation }: { situation: SituationView }) {
  const nav = useNavigate();
  const Icon = SEVERITY_META[situation.severity].icon;
  const gradient = situation.severity === "critical" ? "bg-gradient-red-maroon" : "bg-gradient-orange-red";
  const target =
    situation.next_step.action === "review_proposal" && situation.next_step.target_id
      ? `/lead/proposals/${situation.next_step.target_id}`
      : situation.next_step.action === "acknowledge_blocker"
        ? "/lead/blockers"
        : `/lead/situations/${situation.situation_id}`;
  return (
    <motion.div
      key={situation.situation_id}
      initial={{ opacity: 0, y: -8, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.25, ease: [0.2, 0, 0, 1] }}
      role="alert"
      aria-live="assertive"
      className={cn("relative flex min-h-[72px] flex-wrap items-center gap-x-6 gap-y-3 overflow-hidden rounded-card px-5 py-3 text-white shadow-raised", gradient)}
    >
      <span className="pointer-events-none absolute -right-10 -top-16 size-48 rounded-full border-[28px] border-white/10" aria-hidden />
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-white/15">
          <Icon className="size-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-[12px] font-bold uppercase tracking-[0.06em] text-white/85">
            {SEVERITY_META[situation.severity].label} · {situation.type_label}
          </p>
          <p className="text-[20px] font-semibold leading-7">{situation.presentation.headline}</p>
        </div>
      </div>
      {situation.original_deadline_at && <DeadlineCountdown originalAt={situation.original_deadline_at} inverse size="md" />}
      <Button variant="inverse" size="lg" onClick={() => nav(target)} className="relative">
        {situation.next_step.label} <ArrowRight />
      </Button>
    </motion.div>
  );
}

function CalmCard({ published }: { published: { revision: number; associates_notified: number } | null }) {
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex min-h-[72px] items-center gap-3 rounded-card border border-stone bg-sand px-5 py-3">
      <span className="grid size-10 place-items-center rounded-full bg-success-tint">
        <CheckCircle2 className="size-5 text-success" aria-hidden />
      </span>
      <div>
        <p className="text-[17px] font-semibold text-ink">Shift is on track. Nothing needs your decision.</p>
        {published && (
          <p className="text-[14px] text-success-ink">
            Revision {published.revision} published · {plural(published.associates_notified, "associate")} notified
          </p>
        )}
      </div>
    </motion.div>
  );
}

function Kpi({ to, icon: Icon, label, value, sub, tone = "neutral" }: { to: string; icon: typeof Users; label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: "risk" | "ok" | "neutral" | "warn" }) {
  return (
    <Link to={to} className="group rounded-card border border-stone bg-sand p-4 shadow-card transition-[transform,box-shadow] hover:-translate-y-0.5 hover:shadow-raised">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold text-ink-muted">{label}</span>
        <Icon className="size-4 text-maroon opacity-70 group-hover:opacity-100" aria-hidden />
      </div>
      <div className={cn("mt-1.5 text-[28px] font-bold leading-9 tabular", tone === "risk" ? "text-red" : tone === "ok" ? "text-success-ink" : tone === "warn" ? "text-amber" : "text-ink")}>{value}</div>
      {sub && <div className="mt-0.5 text-[13px] text-ink-muted">{sub}</div>}
    </Link>
  );
}

function SituationsPanel({ situations, changed }: { situations: SituationView[]; changed: Set<string> }) {
  const open = situations.filter((s) => s.impact_rank >= 0);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Situations</CardTitle>
        <Link to="/lead/situations" className="text-[13px] font-semibold text-info hover:underline">
          View all
        </Link>
      </CardHeader>
      <CardBody className="space-y-2">
        {open.length === 0 && <p className="py-6 text-center text-[14px] text-ink-muted">Nothing needs attention.</p>}
        <AnimatePresence initial={false}>
          {open.slice(0, 5).map((s) => (
            <motion.div key={s.situation_id} layout initial={{ opacity: 0, x: 8 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }}>
              <Link
                to={`/lead/situations/${s.situation_id}`}
                className={cn("flex gap-3 rounded-button border border-stone bg-white p-3 transition-colors hover:border-stone-deep", changed.has(s.situation_id) && "ring-2 ring-orange/60")}
              >
                <SeverityBar severity={s.severity} />
                <div className="min-w-0 flex-1">
                  <p className="text-[15px] font-semibold leading-5 text-ink">{s.title}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <StatusChip status={s.status} />
                    <span className="text-[12px] font-semibold text-ink-muted tabular">
                      Evidence {s.solvability.checks_passed}/{s.solvability.checks_total}
                    </span>
                  </div>
                </div>
                {s.original_deadline_at && <DeadlineCountdown originalAt={s.original_deadline_at} size="sm" label="Due" className="items-end text-right" />}
              </Link>
            </motion.div>
          ))}
        </AnimatePresence>
      </CardBody>
    </Card>
  );
}

function EventFeed() {
  const { data, isLoading } = useFeed();
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Activity className="size-4 text-red" aria-hidden /> Live events
        </CardTitle>
      </CardHeader>
      <CardBody>
        {isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
          </div>
        ) : !data?.length ? (
          <p className="py-4 text-center text-[14px] text-ink-muted">No events yet. The feed updates live.</p>
        ) : (
          <ol className="scrollbar-thin max-h-[280px] space-y-0 overflow-y-auto" aria-live="polite">
            <AnimatePresence initial={false}>
              {data.slice(0, 12).map((e) => (
                <motion.li key={e.event_id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2 }} className="flash-new flex gap-3 rounded-[8px] px-1.5 py-2">
                  <span className="w-11 shrink-0 text-[12px] font-bold text-maroon tabular">{fmtTime(e.at)}</span>
                  <span className="text-[13px] leading-5 text-ink">{e.text}</span>
                </motion.li>
              ))}
            </AnimatePresence>
          </ol>
        )}
      </CardBody>
    </Card>
  );
}

function ProposalCard({ proposal }: { proposal: ProposalView }) {
  const nav = useNavigate();
  const openWith = useAssistant((s) => s.openWith);
  const rec = proposal.alternatives.find((a) => a.alternative_id === proposal.recommended_alternative_id);
  const atRisk = rec?.impact.find((r) => r.key === "at_risk");
  const people = rec?.impact.find((r) => r.key === "affected_people");
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
      <Card className="overflow-hidden">
        <div className="flex items-center gap-2 bg-gradient-maroon-deep px-5 py-3 text-white">
          <ClipboardCheck className="size-5" aria-hidden />
          <p className="text-[20px] font-semibold">Recommended plan</p>
          <span className="ml-auto rounded-chip bg-white/15 px-2.5 py-0.5 text-[12px] font-semibold">Waiting for your decision</span>
        </div>
        <CardBody className="grid gap-5 lg:grid-cols-[1fr_auto] lg:items-center">
          <div>
            <p className="text-[18px] font-semibold text-ink">{rec?.name}</p>
            <p className="mt-1 text-[15px] text-ink-muted">{rec?.summary}</p>
            <div className="mt-4 grid max-w-[560px] grid-cols-3 gap-3">
              <div className="rounded-button bg-white p-3">
                <p className="text-[12px] font-semibold text-ink-muted">On time</p>
                <p className="text-[22px] font-bold text-success-ink tabular">
                  {rec?.on_time.met}/{rec?.on_time.total}
                </p>
              </div>
              <div className="rounded-button bg-white p-3">
                <p className="text-[12px] font-semibold text-ink-muted">At risk</p>
                <p className="text-[22px] font-bold tabular">
                  <span className="text-ink-muted line-through decoration-stone-deep">{atRisk?.before}</span> <span className="text-success-ink">{atRisk?.after}</span>
                </p>
              </div>
              <div className="rounded-button bg-white p-3">
                <p className="text-[12px] font-semibold text-ink-muted">People affected</p>
                <p className="text-[22px] font-bold text-ink tabular">{people?.after?.split(" · ")[0]}</p>
              </div>
            </div>
          </div>
          <EvidenceGauge passed={proposal.solvability.checks_passed} total={proposal.solvability.checks_total} />
        </CardBody>
        <div className="flex flex-wrap items-center justify-end gap-2 px-5 pb-5">
          <Button variant="secondary" onClick={() => openWith({ kind: "proposal", id: proposal.proposal_id, title: proposal.title }, true)}>
            <Lightbulb className="text-orange" /> Why this plan?
          </Button>
          <Button onClick={() => nav(`/lead/proposals/${proposal.proposal_id}`)}>
            Review proposal <ArrowRight />
          </Button>
        </div>
      </Card>
    </motion.div>
  );
}

export function DashboardPage() {
  const summary = useDashboard();
  const situations = useSituations();
  const proposals = usePendingProposals();
  const fresh = useFreshness();
  const { nowMs } = useLogicalNow();
  const [zoom, setZoom] = useState<1 | 2 | 4>(2);
  const pending = proposals.data?.[0] ?? null;
  const [tlView, setTlView] = useState<"current" | "after">("current");
  const timeline = useTimeline(pending && tlView === "after" ? pending.proposal_id : null, pending ? tlView : "current");
  const changed = useRecentlyChanged();
  const stale = fresh.data?.feeds.filter((f) => f.is_stale).map((f) => f.label) ?? [];

  const banner = useMemo(
    () => situations.data?.find((s) => s.impact_rank >= 0 && (s.status === "proposed" || s.next_step.action === "acknowledge_blocker")) ?? null,
    [situations.data],
  );

  useEffect(() => {
    if (!pending) setTlView("current");
  }, [pending]);

  if (summary.error) return <ErrorState error={summary.error} onRetry={() => void summary.refetch()} />;
  const sum = summary.data;
  const openCount = sum ? Object.values(sum.open_by_severity).reduce((a, b) => a + b, 0) : 0;

  return (
    <div className="space-y-6">
      <PageHeader crumbs={["Today", "Dashboard"]} title="Command centre" subtitle={sum?.latest_publication ? `Published plan revision ${sum.latest_publication.revision}` : "Published plan revision 1"} />
      <StaleBanner feeds={stale} />

      <AnimatePresence mode="wait">
        {situations.isLoading ? (
          <Skeleton className="h-[72px] w-full rounded-card" />
        ) : banner ? (
          <SituationBanner situation={banner} />
        ) : (
          <CalmCard published={sum?.latest_publication ?? null} />
        )}
      </AnimatePresence>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
        {!sum ? (
          Array.from({ length: 5 }).map((_, i) => <CardSkeleton key={i} lines={1} />)
        ) : (
          <>
            <Kpi
              to="/lead/situations"
              icon={Target}
              label="Open situations"
              value={openCount}
              tone={sum.open_by_severity.critical ? "risk" : "neutral"}
              sub={
                <span className="flex flex-wrap gap-1">
                  {(["critical", "high", "medium", "low"] as const).map((k) =>
                    sum.open_by_severity[k] ? (
                      <span key={k} className="rounded-chip bg-white px-1.5 text-[12px] font-semibold">
                        {sum.open_by_severity[k]} {SEVERITY_META[k].label.toLowerCase()}
                      </span>
                    ) : null,
                  )}
                  {!openCount && "None open"}
                </span>
              }
            />
            <Kpi to="/lead/inventory" icon={ClipboardCheck} label="Commitments at risk" value={`${sum.commitments.at_risk} of ${sum.commitments.total}`} tone={sum.commitments.at_risk ? "risk" : "ok"} sub="Customer pickups today" />
            <Kpi to="/lead/staff" icon={Users} label="Coverage now" value={`${sum.coverage.now} / ${sum.coverage.required}`} tone={sum.coverage.now < sum.coverage.required ? "warn" : "neutral"} sub="Working vs rostered" />
            <Kpi to="/lead/blockers" icon={ShieldCheck} label="Open blockers" value={sum.open_blockers} tone={sum.open_blockers ? "risk" : "neutral"} sub={sum.open_blockers ? "Needs your attention" : "None reported"} />
            <Kpi to="/lead/rules" icon={Database} label="Source freshness" value={stale.length ? `${stale.length} stale` : "Fresh"} tone={stale.length ? "warn" : "ok"} sub={`${fresh.data?.feeds.length ?? 5} synthetic feeds`} />
          </>
        )}
      </div>

      <div className="grid gap-6 min-[1100px]:grid-cols-12">
        <Card className="min-[1100px]:col-span-8">
          <CardHeader className="flex-wrap">
            <div>
              <CardTitle>Shift timeline</CardTitle>
              <p className="text-[13px] text-ink-muted">People and their planned tasks around now</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {pending && (
                <div className="inline-flex rounded-button border border-stone bg-white p-0.5" role="group" aria-label="Plan view">
                  {(["current", "after"] as const).map((v) => (
                    <button key={v} type="button" aria-pressed={tlView === v} onClick={() => setTlView(v)} className={cn("h-9 rounded-[10px] px-3 text-[13px] font-semibold", tlView === v ? "bg-maroon text-white" : "text-ink hover:bg-sand")}>
                      {v === "current" ? "Before" : "After"}
                    </button>
                  ))}
                </div>
              )}
              <div className="inline-flex rounded-button border border-stone bg-white p-0.5" role="group" aria-label="Zoom">
                {([1, 2, 4] as const).map((z) => (
                  <button key={z} type="button" aria-pressed={zoom === z} onClick={() => setZoom(z)} className={cn("h-9 w-11 rounded-[10px] text-[13px] font-semibold tabular", zoom === z ? "bg-sand-deep text-maroon" : "text-ink hover:bg-sand")}>
                    {z}h
                  </button>
                ))}
              </div>
            </div>
          </CardHeader>
          <CardBody>
            {timeline.isLoading || !timeline.data ? <Skeleton className="h-[360px] w-full" /> : <ShiftTimeline view={timeline.data} nowMs={nowMs} zoomHours={zoom} />}
          </CardBody>
        </Card>
        <div className="space-y-6 min-[1100px]:col-span-4">
          {situations.isLoading ? <CardSkeleton lines={4} /> : situations.error ? <ErrorState error={situations.error} /> : <SituationsPanel situations={situations.data ?? []} changed={changed} />}
          <EventFeed />
        </div>
      </div>

      {pending ? (
        <ProposalCard proposal={pending} />
      ) : (
        !situations.isLoading &&
        !situations.data?.length && <EmptyState title="Waiting for the shift to unfold" hint="When something needs attention it appears here, ranked by impact." className="rounded-card border border-dashed border-stone" />
      )}
    </div>
  );
}
