import { AnimatePresence, motion } from "framer-motion";
import { Activity, ArrowRight, CheckCircle2, ClipboardCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { JourneyRail } from "@/components/domain/journey-rail";
import { PageHeader, StaleBanner } from "@/components/domain/states";
import { DeadlineCountdown } from "@/components/domain/status";
import { ShiftTimeline } from "@/components/domain/timeline";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/misc";
import { MorningBriefingCard } from "@/features/assistant/MorningBriefing";
import { useDashboard, useFeed, useFreshness, usePendingProposals, useSituations, useTasks, useTimeline } from "@/lib/api/queries";
import type { ProposalView, SituationView, TaskView } from "@/lib/api/types";
import { useLogicalNow } from "@/lib/clock";
import { fmtTime } from "@/lib/format";
import { pickupsAtRiskPath, situationDiagnosisPath } from "@/lib/links";
import { SEVERITY_META } from "@/lib/status";
import { cn } from "@/lib/utils";

function SituationBanner({ situation, proposal }: { situation: SituationView; proposal: ProposalView | null }) {
  const nav = useNavigate();
  const rec = proposal?.alternatives.find((a) => a.alternative_id === proposal.recommended_alternative_id) ?? null;
  const Icon = SEVERITY_META[situation.severity].icon;
  const gradient = situation.severity === "critical" ? "bg-gradient-red-maroon" : "bg-gradient-orange-red";
  const target = situationDiagnosisPath(situation.situation_id);
  return (
    <motion.div
      key={situation.situation_id}
      initial={{ opacity: 0, y: -8, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.25, ease: [0.2, 0, 0, 1] }}
      role="alert"
      aria-live="assertive"
      className={cn("relative flex min-h-[72px] flex-wrap items-center gap-x-6 gap-y-3 overflow-hidden rounded-card px-5 py-4 text-white shadow-raised", gradient)}
    >
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-white/15">
          <Icon className="size-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-[12px] font-bold uppercase tracking-[0.06em] text-white/85">
            {SEVERITY_META[situation.severity].label} · {situation.type_label}
          </p>
          <p className="text-[20px] font-semibold leading-7">{situation.presentation.headline}</p>
          {rec && (
            <p className="mt-0.5 text-[14px] leading-5 text-white/90">
              Recommended: {rec.name}
              {rec.on_time.total > 0 && ` · ${rec.on_time.met} of ${rec.on_time.total} pickups on time`}
            </p>
          )}
          <div className="mt-2 max-w-full overflow-x-auto">
            <JourneyRail situationId={situation.situation_id} status={situation.status} proposalId={proposal?.proposal_id ?? situation.current_proposal_id} context="dashboard" compact />
          </div>
        </div>
      </div>
      {situation.original_deadline_at && <DeadlineCountdown originalAt={situation.original_deadline_at} inverse size="md" />}
      <Button variant="inverse" size="lg" onClick={() => nav(target)}>
        See what is wrong <ArrowRight />
      </Button>
    </motion.div>
  );
}

function CalmCard({ resolved }: { resolved: SituationView | null }) {
  if (resolved?.tracking?.resolved) {
    return (
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex min-h-[72px] flex-wrap items-center justify-between gap-3 rounded-card border border-success/30 bg-success-tint px-5 py-3">
        <div className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-full bg-success text-white">
            <CheckCircle2 className="size-5" aria-hidden />
          </span>
          <p className="text-[17px] font-semibold text-success-ink">
            Store is on plan. Resolved {resolved.tracking.resolved_at ? fmtTime(resolved.tracking.resolved_at) : ""}
          </p>
        </div>
        <Button variant="secondary" asChild>
          <Link to={situationDiagnosisPath(resolved.situation_id, true)}>View what was done</Link>
        </Button>
      </motion.div>
    );
  }
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex min-h-[72px] items-center gap-3 rounded-card border border-stone bg-sand px-5 py-3">
      <span className="grid size-10 place-items-center rounded-full bg-success-tint">
        <CheckCircle2 className="size-5 text-success" aria-hidden />
      </span>
      <p className="text-[17px] font-semibold text-ink">Store is on plan. Nothing needs your decision.</p>
    </motion.div>
  );
}

function CommitmentsRow({ summary }: { summary: NonNullable<ReturnType<typeof useDashboard>["data"]> }) {
  const tiles = [
    {
      label: "Pickups at risk",
      value: `${summary.commitments.at_risk} of ${summary.commitments.total}`,
      to: pickupsAtRiskPath(),
      tone: summary.commitments.at_risk > 0 ? "text-red" : "text-ink",
    },
    {
      label: "Floor coverage",
      value: `${summary.coverage.now} of ${summary.coverage.required}`,
      to: "/lead/staff",
      tone: summary.coverage.now < summary.coverage.required ? "text-amber" : "text-ink",
    },
    {
      label: "Decisions waiting",
      value: String(summary.pending_decisions),
      to: "/lead/situations",
      tone: summary.pending_decisions > 0 ? "text-red" : "text-ink",
    },
    {
      label: "Open blockers",
      value: String(summary.open_blockers),
      to: "/lead/blockers",
      tone: summary.open_blockers > 0 ? "text-amber" : "text-ink",
    },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Commitments</CardTitle>
        <p className="text-[13px] text-ink-muted">Click any tile to drill into the detail behind the number.</p>
      </CardHeader>
      <CardBody className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {tiles.map((t) => (
          <Link key={t.label} to={t.to} className="rounded-card border border-stone bg-white px-4 py-3 transition hover:border-maroon/25 hover:shadow-card">
            <p className="text-[11px] font-bold uppercase tracking-[0.06em] text-ink-muted">{t.label}</p>
            <p className={cn("mt-1 text-[22px] font-bold tabular", t.tone)}>{t.value}</p>
          </Link>
        ))}
      </CardBody>
    </Card>
  );
}

function LatestActivity() {
  const { data, isLoading } = useFeed();
  const nav = useNavigate();
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Activity className="size-4 text-red" aria-hidden /> Latest activity
        </CardTitle>
      </CardHeader>
      <CardBody>
        {isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
          </div>
        ) : !data?.length ? (
          <p className="py-4 text-center text-[14px] text-ink-muted">No activity yet.</p>
        ) : (
          <ol className="space-y-2" aria-live="polite">
            {data.slice(0, 6).map((e) => (
              <li key={e.event_id}>
                <button
                  type="button"
                  onClick={() => e.situation_id && nav(situationDiagnosisPath(e.situation_id))}
                  disabled={!e.situation_id}
                  className={cn("flex w-full gap-3 rounded-button px-1 py-0.5 text-left text-[14px] leading-5", e.situation_id && "hover:bg-sand")}
                >
                  <span className="w-16 shrink-0 font-semibold text-maroon tabular">{fmtTime(e.at)}</span>
                  <span className="text-ink">{e.text}</span>
                </button>
              </li>
            ))}
          </ol>
        )}
      </CardBody>
    </Card>
  );
}

function PendingDecisionCard({ proposal }: { proposal: ProposalView }) {
  const nav = useNavigate();
  const rec = proposal.alternatives.find((a) => a.alternative_id === proposal.recommended_alternative_id);
  const onTime = rec?.on_time;
  return (
    <Card className="overflow-hidden">
      <CardHeader className="bg-gradient-maroon-deep text-white">
        <CardTitle className="flex items-center gap-2 text-white">
          <ClipboardCheck className="size-5" aria-hidden /> Pending decision
        </CardTitle>
      </CardHeader>
      <CardBody className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-[17px] font-semibold text-ink">{rec?.summary ?? proposal.title}</p>
          {onTime && (
            <p className="mt-1 text-[14px] text-ink-muted">
              Customer pickups on track — {onTime.met} of {onTime.total}
            </p>
          )}
        </div>
        <Button onClick={() => nav(`/lead/situations/${proposal.situation_id}`)}>Understand issue first</Button>
        <Button variant="secondary" onClick={() => nav(`/lead/proposals/${proposal.proposal_id}`)}>
          Review plan <ArrowRight />
        </Button>
      </CardBody>
    </Card>
  );
}

export function DashboardPage() {
  const situations = useSituations();
  const proposals = usePendingProposals();
  const dashboard = useDashboard();
  const tasks = useTasks();
  const fresh = useFreshness();
  const { nowMs } = useLogicalNow();
  const nav = useNavigate();
  const pending = proposals.data?.[0] ?? null;
  const [tlView, setTlView] = useState<"current" | "after">("current");
  const [taskSheet, setTaskSheet] = useState<TaskView | null>(null);
  const timelineProposalId = pending && tlView === "after" ? pending.proposal_id : null;
  const timelineViewMode = pending && tlView === "after" ? "after" : "current";
  const timeline = useTimeline(timelineProposalId, timelineViewMode);
  const stale = fresh.data?.feeds.filter((f) => f.is_stale).map((f) => f.label) ?? [];

  const banner = useMemo(
    () => situations.data?.find((s) => s.impact_rank >= 0 && (s.status === "proposed" || s.next_step.action === "acknowledge_blocker")) ?? null,
    [situations.data],
  );

  const resolvedRecent = useMemo(
    () => situations.data?.find((s) => s.status === "resolved" && s.tracking?.resolved) ?? null,
    [situations.data],
  );

  useEffect(() => {
    if (!pending) setTlView("current");
  }, [pending]);

  const updated = nowMs !== null ? fmtTime(new Date(nowMs).toISOString()) : "—";

  const publishedRev = dashboard.data?.latest_publication?.revision;
  const timelineReady = Boolean(timeline.data) && !timeline.isFetching;

  const openTask = (taskId: string) => {
    const t = tasks.data?.find((x) => x.task_id === taskId) ?? null;
    setTaskSheet(t);
  };

  return (
    <div className="space-y-6">
      <PageHeader crumbs={["Today"]} title="Store overview" subtitle={`Updated ${updated}`} />
      <StaleBanner feeds={stale} />

      <AnimatePresence mode="wait">
        {situations.isLoading ? (
          <Skeleton className="h-[72px] w-full rounded-card" />
        ) : banner ? (
          <SituationBanner situation={banner} proposal={proposals.data?.find((p) => p.situation_id === banner.situation_id) ?? null} />
        ) : (
          <CalmCard resolved={resolvedRecent} />
        )}
      </AnimatePresence>

      {pending && !banner && <PendingDecisionCard proposal={pending} />}

      <MorningBriefingCard />

      {dashboard.data && <CommitmentsRow summary={dashboard.data} />}

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader className="flex-wrap">
            <div>
              <CardTitle>Shift plan timeline</CardTitle>
              <p className="text-[13px] text-ink-muted">
                {pending && tlView === "after"
                  ? "Preview if you approve the recommended plan"
                  : publishedRev
                    ? `Published plan (revision ${publishedRev}) — amber bars were moved by approval`
                    : "Planned work around now"}
              </p>
            </div>
            {pending && (
              <div className="inline-flex rounded-button border border-stone bg-white p-0.5" role="group" aria-label="Plan view">
                {(["current", "after"] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={tlView === v}
                    onClick={() => setTlView(v)}
                    className={cn("h-9 rounded-[10px] px-3 text-[13px] font-semibold", tlView === v ? "bg-maroon text-white" : "text-ink hover:bg-sand")}
                  >
                    {v === "current" ? "Before" : "After"}
                  </button>
                ))}
              </div>
            )}
          </CardHeader>
          <CardBody>
            {!timelineReady ? (
              <Skeleton className="h-[360px] w-full" />
            ) : (
              <ShiftTimeline
                view={timeline.data!}
                nowMs={nowMs}
                zoomHours={2}
                onBarClick={openTask}
                onLaneClick={(laneId) => nav(`/lead/staff?open=${encodeURIComponent(laneId)}`)}
                onDeadlineClick={() => nav(pickupsAtRiskPath())}
                onChangedBarClick={pending ? () => nav(`/lead/proposals/${pending.proposal_id}`) : undefined}
              />
            )}
          </CardBody>
        </Card>
        <div className="lg:col-span-4">
          <LatestActivity />
        </div>
      </div>

      <Sheet open={!!taskSheet} onOpenChange={(o) => !o && setTaskSheet(null)} title={taskSheet?.title ?? ""} description={taskSheet?.zone_label}>
        {taskSheet && (
          <div className="space-y-3 p-5 text-[14px]">
            <p>
              <span className="font-semibold text-ink-muted">Original deadline</span> · {fmtTime(taskSheet.original_due_at)}
            </p>
            <p>
              <span className="font-semibold text-ink-muted">Assigned</span> · {taskSheet.assignees.map((a) => a.display_name).join(", ") || "—"}
            </p>
            <Button variant="secondary" className="w-full" onClick={() => nav(`/lead/tasks?open=${encodeURIComponent(taskSheet.task_id)}`)}>
              Open in tasks
            </Button>
          </div>
        )}
      </Sheet>
    </div>
  );
}