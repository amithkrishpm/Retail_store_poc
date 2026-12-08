import { ChevronDown, ChevronRight, Database, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { CitationCard } from "@/components/domain/evidence";
import type { AnswerBlock, AssistantAnswer } from "@/lib/api/types";
import { cn } from "@/lib/utils";

/** "Truck: Regional ..." -> label + text. Short Capitalised labels only, so ordinary sentences are left alone. */
const LABEL_RE = /^([A-Z][A-Za-z0-9' &/-]{1,26}):\s+([\s\S]+)$/;

function Fact({ text, large }: { text: string; large?: boolean }) {
  const m = LABEL_RE.exec(text);
  return (
    <li className={cn("flex gap-2.5", large ? "text-[17px] leading-7" : "text-[14px] leading-[22px]")}>
      <span className="mt-[9px] size-1.5 shrink-0 rounded-full bg-orange" aria-hidden />
      <span className="min-w-0 text-ink">
        {m ? (
          <>
            <span className="font-semibold text-maroon">{m[1]}</span>
            <span className="text-ink-muted"> · </span>
            {m[2]}
          </>
        ) : (
          text
        )}
      </span>
    </li>
  );
}

function Block({ block, large, lead }: { block: AnswerBlock; large?: boolean; lead?: boolean }) {
  if (block.kind === "heading" && block.text) {
    return <p className={cn("pt-1 text-[11.5px] font-bold uppercase tracking-[0.08em] text-maroon", large && "text-[13px]")}>{block.text}</p>;
  }
  if (block.kind === "paragraph" && block.text) {
    return <p className={cn("text-ink", lead ? (large ? "text-[19px] font-semibold leading-8" : "text-[15.5px] font-semibold leading-6") : large ? "text-[17px] leading-7" : "text-[14.5px] leading-6")}>{block.text}</p>;
  }
  if (block.kind === "callout" && block.text) {
    const warn = block.tone === "warn";
    return (
      <p className={cn("flex items-start gap-2 rounded-button border px-3.5 py-2.5 text-[14px] font-semibold leading-6", warn ? "border-amber/40 bg-amber-tint text-amber" : "border-stone bg-sand text-ink")}>
        {warn && <TriangleAlert className="mt-1 size-4 shrink-0" aria-hidden />}
        {block.text}
      </p>
    );
  }
  if (block.kind === "bullets" && block.items?.length) {
    return (
      <ul className="space-y-2 rounded-button bg-sand/70 px-3.5 py-3">
        {block.items.map((it, j) => (
          <Fact key={j} text={it} large={large} />
        ))}
      </ul>
    );
  }
  if (block.kind === "steps" && block.items?.length) {
    return (
      <ol className="space-y-2">
        {block.items.map((it, j) => (
          <li key={j} className={cn("flex gap-3 rounded-button border border-stone/80 bg-white p-3", large ? "text-[17px] leading-7" : "text-[14px] leading-[22px]")}>
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-gradient-red-maroon text-[12px] font-bold text-white tabular">{j + 1}</span>
            <span className="min-w-0 text-ink">{it}</span>
          </li>
        ))}
      </ol>
    );
  }
  return null;
}

/** The content of one LumiX answer: a bold lead line, tidy fact rows, steps, sources and what it was based on. */
export function AnswerView({ answer, large }: { answer: AssistantAnswer; large?: boolean }) {
  const [techOpen, setTechOpen] = useState(false);
  if (answer.status === "no_guidance") {
    return <p className={cn("rounded-button bg-amber-tint px-4 py-3 font-semibold text-amber", large ? "text-[18px]" : "text-[15px]")}>No approved guidance found. Your lead has been notified.</p>;
  }
  if (answer.status === "refused" && answer.blocks.length === 0) {
    return <p className="text-[15px] text-ink">LumiX cannot help with that here.</p>;
  }
  const firstParagraph = answer.blocks.findIndex((b) => b.kind === "paragraph");
  const basedOn = [...new Set(answer.evidence_refs.map((e) => e.label.replace(/ snapshot$/i, "")))].slice(0, 5);
  return (
    <div className="space-y-2.5" aria-live="polite">
      {answer.blocks.map((b, i) => (
        <Block key={i} block={b} large={large} lead={i === firstParagraph && i === 0} />
      ))}
      {answer.citations.length > 0 && (
        <div className="space-y-2 pt-1">
          <p className="text-[11.5px] font-bold uppercase tracking-[0.08em] text-maroon">Procedures to follow</p>
          {answer.citations.map((c) => (
            <CitationCard key={c.section_id} citation={c} large={large} compact={!large} />
          ))}
        </div>
      )}
      {(basedOn.length > 0 || (answer.trace_id && answer.trace_id !== "timeout")) && (
        <div className="border-t border-stone/70 pt-2">
          <button type="button" className="inline-flex min-h-8 items-center gap-1.5 text-[12px] font-semibold text-ink-muted hover:text-ink" onClick={() => setTechOpen((o) => !o)} aria-expanded={techOpen}>
            <Database className="size-3.5" aria-hidden />
            {basedOn.length ? `Based on ${basedOn.length} source${basedOn.length === 1 ? "" : "s"}` : "Details"}
            {techOpen ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
          </button>
          {techOpen && (
            <div className="mt-1.5 space-y-1.5">
              {basedOn.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {basedOn.map((l) => (
                    <span key={l} className="rounded-chip border border-stone bg-white px-2 py-0.5 text-[12px] font-semibold text-ink-muted">
                      {l}
                    </span>
                  ))}
                </div>
              )}
              {answer.trace_id && answer.trace_id !== "timeout" && <p className="font-mono text-[11px] text-ink-muted">Trace {answer.trace_id}</p>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
