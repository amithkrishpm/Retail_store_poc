/**
 * Mock LumiX (D-09: mock-first). Read-only: it only reads approved SOP sections and the proposal's
 * reason codes, and never changes state. The real lumi-core adapter replaces this behind the same API.
 */
import type { AssistantAnswer, Citation } from "@/lib/api/types";
import { type MockState, logicalNow, nextId } from "./db";
import { citation, evidenceRefs, task } from "./engine";
import { proposalView, situationView } from "./views";

const STOP = new Set("a an and are as at be by can do does for from how i if in is it me my of on or should the to was what when where which who why with you your this that".split(" "));
const REFUSE = /\b(approve|publish|cancel (the )?order|refund|write ?off|change the plan|override)\b/i;

function tokens(text: string) {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length > 2 && !STOP.has(w));
}

function sentences(body: string) {
  return body
    .split(/(?<=\.)\s+(?=[A-Z])/)
    .map((x) => x.trim())
    .filter(Boolean);
}

function base(s: MockState, status: AssistantAnswer["status"]): AssistantAnswer {
  return {
    status,
    blocks: [],
    citations: [],
    evidence_refs: [],
    trace_id: nextId(s, "TRC"),
    degraded: status === "degraded",
    answered_at: logicalNow(s),
    clarification_question: null,
  };
}

export function explainProposal(s: MockState, proposalId: string): AssistantAnswer {
  const pv = proposalView(s, proposalId);
  if (!pv) return { ...base(s, "refused"), blocks: [{ kind: "paragraph", text: "LumiX can’t help with that here." }] };
  const rec = pv.alternatives.find((a) => a.alternative_id === pv.recommended_alternative_id)!;
  const baseline = pv.alternatives.find((a) => a.kind === "baseline");
  const infeasible = pv.alternatives.filter((a) => a.kind === "infeasible");
  if (s.lumix_degraded) {
    return {
      ...base(s, "degraded"),
      blocks: [
        { kind: "paragraph", text: `Recommended: ${rec.name}.` },
        { kind: "steps", items: rec.reason_codes.map((r) => `${r.code}: ${r.text}`) },
      ],
      citations: pv.trace.sop_citations,
      evidence_refs: pv.evidence_refs,
    };
  }
  const blocks: AssistantAnswer["blocks"] = [
    {
      kind: "paragraph",
      text: `The rules engine and optimiser chose “${rec.name}” because it keeps ${rec.on_time.met} of ${rec.on_time.total} pickups on time while the unloading crew stays at the dock.`,
    },
    { kind: "steps", items: rec.reason_codes.map((r) => r.text) },
  ];
  if (baseline) blocks.push({ kind: "paragraph", text: `If nothing changes: ${baseline.summary}` });
  if (infeasible.length)
    blocks.push({ kind: "paragraph", text: `Ruled out: ${infeasible.map((a) => `${a.name} (${a.reason_codes[0]?.text ?? "breaks a rule"})`).join("; ")}` });
  blocks.push({ kind: "paragraph", text: "This is an explanation only. Nothing changes until you approve the plan." });
  return { ...base(s, "answered"), blocks, citations: pv.trace.sop_citations, evidence_refs: pv.evidence_refs };
}

export function explainSituation(s: MockState, situationId: string): AssistantAnswer {
  const sit = s.situations.find((x) => x.situation_id === situationId);
  if (!sit) return { ...base(s, "refused"), blocks: [{ kind: "paragraph", text: "LumiX can’t help with that here." }] };
  const v = situationView(s, sit);
  if (s.lumix_degraded) {
    return { ...base(s, "degraded"), blocks: [{ kind: "steps", items: v.presentation.facts.map((f) => `${f.label}: ${f.value}`) }], citations: v.sop_citations };
  }
  return {
    ...base(s, "answered"),
    blocks: [
      { kind: "paragraph", text: v.summary },
      { kind: "steps", items: v.presentation.facts.map((f) => `${f.label}: ${f.value}`) },
      { kind: "paragraph", text: v.next_step.description },
    ],
    citations: v.sop_citations,
    evidence_refs: v.evidence_refs.slice(0, 3),
  };
}

export function taskHelp(s: MockState, taskId: string, question: string): AssistantAnswer {
  const t = task(s, taskId);
  if (!t) return { ...base(s, "refused"), blocks: [{ kind: "paragraph", text: "LumiX can’t help with that here." }] };
  if (REFUSE.test(question)) {
    return {
      ...base(s, "refused"),
      blocks: [{ kind: "paragraph", text: "LumiX can’t help with that here. Decisions like this need your lead." }],
    };
  }
  const q = tokens(question);
  if (q.length === 0) {
    return { ...base(s, "needs_clarification"), clarification_question: "What part of this task do you need help with?" };
  }
  const doc = s.snapshot.sop_documents.find((d) => d.version_id === t.sop_version_id);
  const area = doc?.process_area;
  const candidates = s.snapshot.sop_sections.filter((sec) => {
    const d = s.snapshot.sop_documents.find((x) => x.version_id === sec.version_id);
    return d && d.document_status === "approved" && (sec.version_id === t.sop_version_id || (area && d.process_area === area));
  });
  const scored = candidates
    .map((sec) => {
      const hay = new Set(tokens(`${sec.section_title} ${sec.body_text}`));
      const score = q.reduce((n, w) => n + (hay.has(w) || [...hay].some((h) => h.startsWith(w.slice(0, 5))) ? 1 : 0), 0);
      return { sec, score: score + (sec.version_id === t.sop_version_id ? 0.25 : 0) };
    })
    .filter((x) => x.score >= 1)
    .sort((a, b) => b.score - a.score)
    .slice(0, 2);
  if (scored.length === 0) {
    return {
      ...base(s, "no_guidance"),
      blocks: [{ kind: "paragraph", text: "No approved guidance found. Your lead has been notified." }],
    };
  }
  if (s.lumix_degraded) {
    return {
      ...base(s, "degraded"),
      blocks: [{ kind: "steps", items: scored.map((x) => `${x.sec.section_title}: ${x.sec.body_text}`) }],
      citations: scored.map((x) => citation(s, x.sec.section_id)).filter((c): c is Citation => !!c),
    };
  }
  const items = scored.flatMap((x) => sentences(x.sec.body_text));
  return {
    ...base(s, "answered"),
    blocks: [
      { kind: "paragraph", text: `From ${scored.map((x) => `“${x.sec.section_title}”`).join(" and ")}:` },
      { kind: "steps", items },
    ],
    citations: scored.map((x) => citation(s, x.sec.section_id)).filter((c): c is Citation => !!c),
    evidence_refs: evidenceRefs(s).filter((e) => e.source_system === "planner"),
  };
}
