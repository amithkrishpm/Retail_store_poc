import { AnimatePresence, motion } from "framer-motion";
import { Activity, ArrowRight, CheckCircle2, ClipboardCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader, StaleBanner } from "@/components/domain/states";
import { DeadlineCountdown } from "@/components/domain/status";
import { ShiftTimeline } from "@/components/domain/timeline";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";
import { MorningBriefingCard } from "@/features/assistant/MorningBriefing";
import { useDashboard, useFeed, useFreshness, usePendingProposals, useSituations, useTimeline } from "@/lib/api/queries";
import type { ProposalView, SituationView } from "@/lib/api/types";
import { useLogicalNow } from "@/lib/clock";
import { fmtTime } from "@/lib/format";
import { SEVERITY_META } from "@/lib/status";
import { cn } from "@/lib/utils";

function SituationBanner({ situation, proposal }: { situation: SituationView; proposal: ProposalView | null }) {
  const nav = useNavigate();
  const rec = proposal?.alternatives.find((a) => a.alternative_id === proposal.recommended_alternative_id) ?? null;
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
        </div>
      </div>
      {situation.original_deadline_at && <DeadlineCountdown originalAt={situation.original_deadline_at} inverse size="md" />}
      <Button variant="inverse" size="lg" onClick={() => nav(target)}>
        {situation.next_step.label} <ArrowRight />
      </Button>
    </motion.div>
  );
}

function CalmCard() {
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex min-h-[72px] items-center gap-3 rounded-card border border-stone bg-sand px-5 py-3">
      <span className="grid size-10 place-items-center rounded-full bg-success-tint">
        <CheckCircle2 className="size-5 text-success" aria-hidden />
      </span>
      <p className="text-[17px] font-semibold text-ink">Store is on plan. Nothing needs your decision.</p>
    </motion.div>
  );
}

function LatestActivity() {
  const { data, isLoading } = useFeed();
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
              <li key={e.event_id} className="flex gap-3 text-[14px] leading-5">
                <span className="w-16 shrink-0 font-semibold text-maroon tabular">{fmtTime(e.at)}</span>
                <span className="text-ink">{e.text}</span>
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
        <Button onClick={() => nav(`/lead/proposals/${proposal.proposal_id}`)}>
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
  const fresh = useFreshness();
  const { nowMs } = useLogicalNow();
  const pending = proposals.data?.[0] ?? null;
  const [tlView, setTlView] = useState<"current" | "after">("current");
  const timelineProposalId = pending && tlView === "after" ? pending.proposal_id : null;
  const timelineViewMode = pending && tlView === "after" ? "after" : "current";
  const timeline = useTimeline(timelineProposalId, timelineViewMode);
  const stale = fresh.data?.feeds.filter((f) => f.is_stale).map((f) => f.label) ?? [];

  const banner = useMemo(
    () => situations.data?.find((s) => s.impact_rank >= 0 && (s.status === "proposed" || s.next_step.action === "acknowledge_blocker")) ?? null,
    [situations.data],
  );

  useEffect(() => {
    if (!pending) setTlView("current");
  }, [pending]);

  const updated = nowMs !== null ? fmtTime(new Date(nowMs).toISOString()) : "—";

  const publishedRev = dashboard.data?.latest_publication?.revision;
  const timelineReady = Boolean(timeline.data) && !timeline.isFetching;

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
          <CalmCard />
        )}
      </AnimatePresence>

      {/* A pending plan with no banner (e.g. a situation the banner rules skip) still needs a way in. */}
      {pending && !banner && <PendingDecisionCard proposal={pending} />}

      <MorningBriefingCard />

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
              <ShiftTimeline view={timeline.data!} nowMs={nowMs} zoomHours={2} />
            )}
          </CardBody>
        </Card>
        <div className="lg:col-span-4">
          <LatestActivity />
        </div>
      </div>
    </div>
  );
}