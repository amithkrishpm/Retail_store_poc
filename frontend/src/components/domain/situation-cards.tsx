import { Link2 } from "lucide-react";
import type { ComponentType } from "react";
import { Link } from "react-router-dom";
import type { EntityRef, SituationView, Tone } from "@/lib/api/types";
import { linkFor } from "@/lib/links";
import { cn } from "@/lib/utils";
import { DeadlineCountdown } from "./status";

/**
 * Server-driven presentation (Plan §21.2): the registry is keyed by presentation.card_type and
 * falls back to GenericCard, so new situation types render with no UI change.
 */
export type SituationCardProps = { situation: SituationView; compact?: boolean };

const FACT_TONE: Record<Tone, string> = {
  risk: "text-red",
  warn: "text-amber",
  ok: "text-success-ink",
  info: "text-info",
  neutral: "text-ink",
};

function EntityChip({ e }: { e: EntityRef }) {
  return (
    <Link
      to={linkFor(e.kind, e.id)}
      className="inline-flex h-7 items-center gap-1 rounded-chip border border-stone bg-white px-2.5 text-[13px] font-semibold text-maroon hover:border-maroon/30"
    >
      <Link2 className="size-3 text-ink-muted" aria-hidden />
      {e.label}
    </Link>
  );
}

export function GenericCard({ situation, compact }: SituationCardProps) {
  const p = situation.presentation;
  return (
    <div data-card="generic" className="space-y-4">
      <dl className={cn("grid gap-3", compact ? "grid-cols-1" : "sm:grid-cols-2")}>
        {p.facts.map((f) => (
          <div key={f.label} className="rounded-button border border-stone bg-white px-3.5 py-2.5">
            <dt className="text-[12px] font-semibold uppercase tracking-[0.04em] text-ink-muted">{f.label}</dt>
            <dd className={cn("mt-0.5 text-[15px] font-semibold", FACT_TONE[f.tone ?? "neutral"])}>{f.value}</dd>
          </div>
        ))}
      </dl>
      {p.deadlines.length > 0 && (
        <div className="flex flex-wrap gap-6">
          {p.deadlines.map((d) => (
            <DeadlineCountdown key={d.label} originalAt={d.original_at} revisedAt={d.revised_at} label={d.label} size="sm" />
          ))}
        </div>
      )}
      {!compact && p.entities.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {p.entities.map((e) => (
            <EntityChip key={`${e.kind}-${e.id}`} e={e} />
          ))}
        </div>
      )}
    </div>
  );
}

/** Capacity-at-risk card: a coverage meter on top of the generic facts. */
export function CapacityAtRiskCard({ situation, compact }: SituationCardProps) {
  const p = situation.presentation;
  const coverage = p.facts.find((f) => /covered/.test(f.value));
  const m = coverage?.value.match(/(\d+) of (\d+)/);
  const covered = m ? Number(m[1]) : null;
  const total = m ? Number(m[2]) : null;
  return (
    <div data-card="capacity_at_risk" className="space-y-4">
      {covered !== null && total !== null && (
        <div className="rounded-button border border-stone bg-white p-3.5">
          <div className="flex items-baseline justify-between">
            <span className="text-[13px] font-semibold text-ink-muted">{coverage?.label}</span>
            <span className={cn("text-[15px] font-bold tabular", covered < total ? "text-red" : "text-success-ink")}>
              {covered} of {total} covered
            </span>
          </div>
          <div className="mt-2 flex gap-1" role="img" aria-label={`${covered} of ${total} covered`}>
            {Array.from({ length: total }).map((_, i) => (
              <span key={i} className={cn("h-2.5 flex-1 rounded-chip", i < covered ? "bg-success" : "bg-red")} />
            ))}
          </div>
        </div>
      )}
      <GenericCard situation={{ ...situation, presentation: { ...p, facts: p.facts.filter((f) => f !== coverage) } }} compact={compact} />
    </div>
  );
}

export const SITUATION_CARD_REGISTRY: Record<string, ComponentType<SituationCardProps>> = {
  capacity_at_risk: CapacityAtRiskCard,
};

export function SituationCard(props: SituationCardProps) {
  const Comp = SITUATION_CARD_REGISTRY[props.situation.presentation.card_type] ?? GenericCard;
  return (
    <div className="space-y-3">
      {!props.compact && props.situation.presentation.headline && <p className="text-[17px] font-semibold leading-6 text-maroon">{props.situation.presentation.headline}</p>}
      <Comp {...props} />
    </div>
  );
}
