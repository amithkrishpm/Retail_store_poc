import { ArrowRight, Link2 } from "lucide-react";
import { Link } from "react-router-dom";
import type { DiagnosisSection, SituationDiagnosis, Tone } from "@/lib/api/types";
import { linkFor } from "@/lib/links";
import { cn } from "@/lib/utils";

const FACT_TONE: Record<Tone, string> = {
  risk: "text-red",
  warn: "text-amber",
  ok: "text-success-ink",
  info: "text-info",
  neutral: "text-ink",
};

function EntityLinks({ entities }: { entities: NonNullable<DiagnosisSection["entities"]> }) {
  if (!entities.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {entities.map((e) => (
        <Link
          key={`${e.kind}-${e.id}`}
          to={linkFor(e.kind, e.id)}
          className="inline-flex h-7 items-center gap-1 rounded-chip border border-stone bg-white px-2.5 text-[13px] font-semibold text-maroon hover:border-maroon/30 hover:bg-sand"
        >
          <Link2 className="size-3 text-ink-muted" aria-hidden />
          {e.label}
        </Link>
      ))}
    </div>
  );
}

function CardSection({ sec }: { sec: DiagnosisSection }) {
  return (
    <div className="rounded-card border border-stone bg-white p-4 shadow-card">
      <h3 className="text-[13px] font-bold uppercase tracking-[0.06em] text-maroon">{sec.title}</h3>
      {sec.narrative && <p className="mt-2 text-[15px] leading-6 text-ink">{sec.narrative}</p>}
      {sec.facts && sec.facts.length > 0 && (
        <dl className={cn("mt-3 grid gap-2", sec.facts.length > 2 ? "sm:grid-cols-2" : "grid-cols-1")}>
          {sec.facts.map((f) => (
            <div key={`${sec.id}-${f.label}`} className="rounded-button border border-stone/80 bg-sand/50 px-3 py-2">
              <dt className="text-[11px] font-bold uppercase tracking-[0.05em] text-ink-muted">{f.label}</dt>
              <dd className={cn("mt-0.5 text-[14px] font-semibold", FACT_TONE[f.tone ?? "neutral"])}>{f.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {sec.entities && sec.entities.length > 0 && (
        <div className="mt-3">
          <EntityLinks entities={sec.entities} />
        </div>
      )}
    </div>
  );
}

export function DiagnosisBrief({ diagnosis }: { diagnosis: SituationDiagnosis }) {
  return (
    <section aria-label="Diagnosis" className="space-y-4">
      <p className="text-[18px] font-semibold leading-7 text-ink">{diagnosis.headline}</p>
      {diagnosis.sections.map((sec) => (
        <CardSection key={sec.id} sec={sec} />
      ))}
    </section>
  );
}

export function DiagnosisCta({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <div className="flex justify-end pt-2">
      <button
        type="button"
        onClick={onClick}
        className="inline-flex min-h-11 items-center gap-2 rounded-button bg-gradient-red-maroon px-5 text-[15px] font-semibold text-white shadow-raised hover:opacity-95"
      >
        {label} <ArrowRight className="size-4" aria-hidden />
      </button>
    </div>
  );
}