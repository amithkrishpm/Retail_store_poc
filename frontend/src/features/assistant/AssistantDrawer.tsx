import { Ban, BookX, CheckCircle2, ClipboardList, CloudOff, Copy, FileSearch, HelpCircle, Lightbulb, MessageCircleQuestion, Send, Sparkles, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { CitationCard, EvidenceChip } from "@/components/domain/evidence";
import { Button } from "@/components/ui/button";
import { Chip } from "@/components/ui/chip";
import { Label, Select, Skeleton, Textarea } from "@/components/ui/misc";
import { Sheet } from "@/components/ui/sheet";
import { ApiError } from "@/lib/api/client";
import { useAssistantFeedback, useExplainProposal, useSituationAssist, useStaff, useTaskHelp } from "@/lib/api/queries";
import type { AnswerStatus, AssistantAnswer } from "@/lib/api/types";
import { useSessionValue } from "@/lib/auth";
import { fmtTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useAssistant } from "./store";

const TIMEOUT_MS = 8000;

const STATUS: Record<AnswerStatus, { label: string; tone: "ok" | "warn" | "risk" | "neutral" | "dashed"; icon: typeof CheckCircle2 }> = {
  answered: { label: "Answered", tone: "ok", icon: CheckCircle2 },
  no_guidance: { label: "No approved guidance", tone: "warn", icon: BookX },
  needs_clarification: { label: "Needs clarification", tone: "neutral", icon: MessageCircleQuestion },
  degraded: { label: "Degraded", tone: "dashed", icon: CloudOff },
  refused: { label: "Refused", tone: "neutral", icon: Ban },
};

function withTimeout<T>(p: Promise<T>): Promise<T> {
  return Promise.race([p, new Promise<T>((_, rej) => setTimeout(() => rej(new Error("timeout")), TIMEOUT_MS))]);
}

function timeoutAnswer(): AssistantAnswer {
  return {
    status: "degraded",
    blocks: [{ kind: "paragraph", text: "LumiX did not answer in time. The plan’s reason codes and the cited procedures are still shown on the page." }],
    citations: [],
    evidence_refs: [],
    trace_id: "timeout",
    degraded: true,
    answered_at: new Date().toISOString(),
    clarification_question: null,
  };
}

export function AnswerView({ answer, large }: { answer: AssistantAnswer; large?: boolean }) {
  const meta = STATUS[answer.status];
  const feedback = useAssistantFeedback();
  const [voted, setVoted] = useState<boolean | null>(null);
  return (
    <div className="space-y-4" aria-live="polite">
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone={meta.tone} icon={meta.icon} size="md">
          {meta.label}
        </Chip>
        {answer.citations.length > 0 && <Chip tone="neutral">{answer.citations.length} citation{answer.citations.length > 1 ? "s" : ""}</Chip>}
      </div>
      {answer.degraded && (
        <div className="rounded-button border border-dashed border-stone-deep bg-white px-3.5 py-2.5 text-[14px] font-semibold text-ink-muted">
          AI explanation unavailable. Showing the plan’s reason codes.
        </div>
      )}
      {answer.status === "no_guidance" && (
        <p className={cn("rounded-button bg-amber-tint px-4 py-3 font-semibold text-amber", large ? "text-[18px]" : "text-[15px]")}>No approved guidance found. Your lead has been notified.</p>
      )}
      {answer.status === "refused" && answer.blocks.length === 0 && <p className="text-[15px] text-ink">LumiX can’t help with that here.</p>}
      {answer.status !== "no_guidance" &&
        answer.blocks.map((b, i) =>
          b.kind === "paragraph" ? (
            <p key={i} className={cn("leading-7 text-ink", large ? "text-[18px]" : "text-[15px]")}>
              {b.text}
            </p>
          ) : (
            <ol key={i} className="space-y-2">
              {(b.items ?? []).map((it, j) => (
                <li key={j} className={cn("flex gap-3 rounded-button bg-white p-3", large ? "text-[18px] leading-7" : "text-[15px] leading-6")}>
                  <span className="grid size-7 shrink-0 place-items-center rounded-full bg-maroon text-[13px] font-bold text-white tabular">{j + 1}</span>
                  <span className="text-ink">{it}</span>
                </li>
              ))}
            </ol>
          ),
        )}
      {answer.citations.length > 0 && (
        <div className="space-y-2">
          <p className="text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">Sources</p>
          {answer.citations.map((c) => (
            <CitationCard key={c.section_id} citation={c} large={large} />
          ))}
        </div>
      )}
      {answer.evidence_refs.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {answer.evidence_refs.map((e) => (
            <EvidenceChip key={e.ref_id} evidence={e} />
          ))}
        </div>
      )}
      <div className="flex items-center gap-2 border-t border-stone/70 pt-3 text-[12px] text-ink-muted">
        <span>Was this helpful?</span>
        {[true, false].map((v) => (
          <button
            key={String(v)}
            type="button"
            aria-pressed={voted === v}
            aria-label={v ? "Helpful" : "Not helpful"}
            onClick={() => {
              setVoted(v);
              feedback.mutate({ traceId: answer.trace_id, helpful: v });
            }}
            className={cn("grid size-9 place-items-center rounded-button hover:bg-sand-deep", voted === v && "bg-sand-deep text-maroon")}
          >
            {v ? <ThumbsUp className="size-4" /> : <ThumbsDown className="size-4" />}
          </button>
        ))}
        <button
          type="button"
          className="ml-auto inline-flex min-h-9 items-center gap-1 rounded-button px-1.5 font-semibold tabular hover:bg-sand-deep"
          onClick={() => void navigator.clipboard?.writeText(answer.trace_id)}
          title="Copy trace ID"
        >
          <Copy className="size-3.5" /> {answer.trace_id}
        </button>
        <span className="tabular">{fmtTime(answer.answered_at)}</span>
      </div>
    </div>
  );
}

function AnswerSkeleton() {
  return (
    <div className="space-y-3" role="status">
      <p className="flex items-center gap-2 text-[14px] font-semibold text-maroon">
        <FileSearch className="size-4 animate-pulse" /> Looking up approved SOPs…
      </p>
      <Skeleton className="h-4 w-full" />
      <Skeleton className="h-4 w-11/12" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
  );
}

export function TaskHelpPanel({ taskId, large, onBehalf }: { taskId: string; large?: boolean; onBehalf?: { options: { id: string; name: string }[] } }) {
  const help = useTaskHelp();
  const [question, setQuestion] = useState("");
  const [behalf, setBehalf] = useState("");
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async () => {
    if (!question.trim()) return setErr("Type a question first.");
    if (onBehalf && !behalf) return setErr("Choose who you are asking for.");
    setErr(null);
    setLoading(true);
    try {
      setAnswer(await withTimeout(help.mutateAsync({ taskId, question, onBehalfOf: behalf || undefined })));
    } catch (e) {
      setAnswer(e instanceof ApiError ? null : timeoutAnswer());
      if (e instanceof ApiError) setErr(e.message);
    } finally {
      setLoading(false);
    }
  };
  return (
    <div className="space-y-4">
      {onBehalf && (
        <div>
          <Label htmlFor="behalf">Asking on behalf of</Label>
          <Select id="behalf" value={behalf} onChange={(e) => setBehalf(e.target.value)} required>
            <option value="">Choose an associate</option>
            {onBehalf.options.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </Select>
          <p className="mt-1 text-[12px] text-ink-muted">Logged under your name.</p>
        </div>
      )}
      <div>
        <Label htmlFor="ask">{large ? "What do you need help with?" : "Ask about this task"}</Label>
        <Textarea
          id="ask"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={large ? "What do you need help with?" : "Ask about this task"}
          className={large ? "text-[18px]" : undefined}
          invalid={!!err}
          aria-describedby={err ? "ask-err" : undefined}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void submit();
          }}
        />
        {err && (
          <p id="ask-err" className="mt-1 text-[13px] font-semibold text-red">
            {err}
          </p>
        )}
      </div>
      <Button onClick={() => void submit()} loading={loading} size={large ? "xl" : "md"} className="w-full">
        <Send /> Send
      </Button>
      {loading ? <AnswerSkeleton /> : answer && <AnswerView answer={answer} large={large} />}
    </div>
  );
}

function AutoExplain({ kind, id }: { kind: "proposal" | "situation"; id: string }) {
  const explainProposal = useExplainProposal();
  const explainSituation = useSituationAssist();
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [loading, setLoading] = useState(false);
  const autoRun = useAssistant((s) => s.autoRun);
  const ran = useRef<string | null>(null);
  const run = async () => {
    setLoading(true);
    try {
      const p = kind === "proposal" ? explainProposal.mutateAsync(id) : explainSituation.mutateAsync(id);
      setAnswer(await withTimeout(p));
    } catch {
      setAnswer(timeoutAnswer());
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    if (autoRun && ran.current !== id) {
      ran.current = id;
      void run();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, autoRun]);
  return (
    <div className="space-y-4">
      {!answer && !loading && (
        <Button onClick={() => void run()} className="w-full">
          <Sparkles /> {kind === "proposal" ? "Explain this plan" : "Explain this situation"}
        </Button>
      )}
      {loading ? <AnswerSkeleton /> : answer && <AnswerView answer={answer} />}
      <p className="flex items-start gap-2 rounded-button bg-sand px-3 py-2.5 text-[13px] text-ink-muted">
        <HelpCircle className="mt-0.5 size-4 shrink-0" />
        Rules decide. LumiX explains. You approve. LumiX cannot approve, publish or change anything.
      </p>
    </div>
  );
}

const KIND_ICON = { proposal: Lightbulb, task: ClipboardList, situation: MessageCircleQuestion };

export function AssistantDrawer({ side }: { side: "right" | "bottom" }) {
  const { open, anchor, close } = useAssistant();
  const session = useSessionValue();
  const staff = useStaff();
  const lead = session.role === "lead";
  const Icon = anchor ? KIND_ICON[anchor.kind] : Lightbulb;
  return (
    <Sheet
      open={open && !!anchor}
      onOpenChange={(o) => !o && close()}
      side={side}
      title={
        <span className="inline-flex items-center gap-2">
          <Lightbulb className="size-5 text-orange" aria-hidden /> LumiX
        </span>
      }
      description="Read-only assistant. Answers cite approved procedures."
      headerExtra={
        anchor && (
          <div className="mt-2.5 inline-flex max-w-full items-center gap-2 rounded-chip border border-maroon/20 bg-white py-1 pl-2 pr-3 text-[13px] font-semibold text-maroon" aria-label={`Anchored to ${anchor.kind}`}>
            <Icon className="size-3.5 shrink-0" aria-hidden />
            <span className="capitalize">{anchor.kind}</span>
            <span className="truncate font-medium text-ink">{anchor.title}</span>
          </div>
        )
      }
    >
      <div className="p-5">
        {anchor?.kind === "task" ? (
          <TaskHelpPanel
            key={anchor.id}
            taskId={anchor.id}
            large={side === "bottom"}
            onBehalf={
              lead
                ? { options: (staff.data ?? []).filter((p) => p.role_label !== "Shift Lead" && p.role_label !== "Store Manager").map((p) => ({ id: p.employee_id, name: p.display_name })) }
                : undefined
            }
          />
        ) : anchor ? (
          <AutoExplain key={anchor.id} kind={anchor.kind} id={anchor.id} />
        ) : null}
      </div>
    </Sheet>
  );
}
