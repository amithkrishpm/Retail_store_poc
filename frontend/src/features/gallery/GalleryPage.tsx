import { Sparkles } from "lucide-react";
import { ConfidentialFooter, Logo } from "@/components/domain/brand";
import { SituationCard } from "@/components/domain/situation-cards";
import { CardSkeleton, DegradedChip, EmptyState, ErrorState, ForbiddenState, OfflineBanner, StaleBanner } from "@/components/domain/states";
import { EvidenceGauge, SeverityBadge, StatusChip } from "@/components/domain/status";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, StageHeader } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import type { Severity, SituationStatus, SituationView } from "@/lib/api/types";
import { STATUS_META } from "@/lib/status";

const SAMPLE: SituationView = {
  situation_id: "SIT-SAMPLE",
  type: "unknown_future_type",
  type_label: "New situation type",
  severity: "medium",
  status: "analysing",
  title: "A situation type the UI has never seen",
  summary: "Rendered by the generic card from its presentation block.",
  detected_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  impact_rank: 1,
  affected_count: 2,
  original_deadline_at: null,
  presentation: {
    card_type: "not_registered",
    headline: "Generic fallback card",
    facts: [
      { label: "Affected", value: "2 tasks" },
      { label: "Source", value: "Task board", tone: "info" },
    ],
    deadlines: [],
    entities: [],
    actions_hint: [],
  },
  solvability: { passed: false, checks_passed: 5, checks_total: 8, checks: [] },
  current_proposal_id: null,
  proposal_ids: [],
  lifecycle_step: "gather",
  lifecycle_failed_reason: null,
  next_step: { label: "Wait", description: "", action: "none", target_id: null },
  evidence_refs: [],
  sop_citations: [],
  escalation: null,
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardBody className="flex flex-wrap items-start gap-3">{children}</CardBody>
    </Card>
  );
}

export function GalleryPage() {
  return (
    <div className="min-h-dvh bg-canvas">
      <header className="flex h-16 items-center gap-3 border-b border-stone bg-white px-6">
        <Logo variant="mark" className="h-8" />
        <p className="text-[15px] font-bold text-maroon">Component gallery</p>
      </header>
      <main className="mx-auto max-w-6xl space-y-5 px-6 py-8">
        <StageHeader title="Stage header" />
        <Section title="Buttons">
          <Button variant="hero">
            <Sparkles /> Approve and publish
          </Button>
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="destructive">Destructive</Button>
          <Button variant="tertiary">Tertiary</Button>
          <Button loading>Loading</Button>
          <Button disabled>Disabled</Button>
        </Section>
        <Section title="Status chips (all 17)">
          {(Object.keys(STATUS_META) as SituationStatus[]).map((s) => (
            <StatusChip key={s} status={s} />
          ))}
        </Section>
        <Section title="Severity and tones">
          {(["critical", "high", "medium", "low"] as Severity[]).map((s) => (
            <SeverityBadge key={s} severity={s} />
          ))}
          {(["risk", "warn", "ok", "info", "neutral", "brand", "dashed"] as const).map((t) => (
            <Chip key={t} tone={t}>
              {t}
            </Chip>
          ))}
          <DegradedChip />
        </Section>
        <Section title="Evidence gauge">
          <EvidenceGauge passed={8} total={8} />
          <EvidenceGauge passed={5} total={8} />
        </Section>
        <Section title="Generic card fallback">
          <div className="w-full max-w-lg">
            <SituationCard situation={SAMPLE} />
          </div>
        </Section>
        <Section title="States">
          <div className="grid w-full gap-4 md:grid-cols-2">
            <CardSkeleton lines={3} />
            <EmptyState title="Nothing needs attention" hint="Empty state" className="rounded-card border border-dashed border-stone bg-white" />
            <ErrorState error={new Error("Example")} onRetry={() => undefined} />
            <ForbiddenState />
          </div>
          <div className="w-full space-y-2">
            <StaleBanner feeds={["Task board"]} />
            <OfflineBanner />
          </div>
        </Section>
      </main>
      <ConfidentialFooter demo />
    </div>
  );
}
