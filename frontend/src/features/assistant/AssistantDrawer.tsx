import { Send, Sparkles } from "lucide-react";
import { useState } from "react";
import { AnswerView } from "@/features/assistant/AnswerView";
import { Button } from "@/components/ui/button";
import { Label, Select, Skeleton, Textarea } from "@/components/ui/misc";
import { ApiError } from "@/lib/api/client";
import { useTaskHelp } from "@/lib/api/queries";
import type { AssistantAnswer } from "@/lib/api/types";

const TIMEOUT_MS = 20000;

function withTimeout<T>(p: Promise<T>): Promise<T> {
  return Promise.race([p, new Promise<T>((_, rej) => setTimeout(() => rej(new Error("timeout")), TIMEOUT_MS))]);
}

function timeoutAnswer(): AssistantAnswer {
  return {
    status: "degraded",
    blocks: [{ kind: "paragraph", text: "LumiX did not answer in time. Try again or report a blocker to your lead." }],
    citations: [],
    evidence_refs: [],
    trace_id: "timeout",
    degraded: true,
    answered_at: new Date().toISOString(),
    clarification_question: null,
  };
}

const QUICK_QUESTIONS = ["What do I do next?", "What changed for me?", "I can't find the item", "How do I do this task?"];

export function TaskHelpPanel({ taskId, large, onBehalf }: { taskId: string; large?: boolean; onBehalf?: { options: { id: string; name: string }[] } }) {
  const help = useTaskHelp();
  const [question, setQuestion] = useState("");
  const [behalf, setBehalf] = useState("");
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (override?: string) => {
    const q = (override ?? question).trim();
    if (!q) return setErr("Type a question first.");
    if (onBehalf && !behalf) return setErr("Choose who you are asking for.");
    setErr(null);
    setLoading(true);
    try {
      setAnswer(await withTimeout(help.mutateAsync({ taskId, question: q, onBehalfOf: behalf || undefined })));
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
        <div className="mb-2 flex flex-wrap gap-2" aria-label="Quick questions">
          {QUICK_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              disabled={loading}
              onClick={() => {
                setQuestion(q);
                void submit(q);
              }}
              className="min-h-9 rounded-chip border border-stone bg-white px-3 py-1.5 text-[14px] font-semibold text-ink active:border-maroon active:text-maroon disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
        <Textarea
          id="ask"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Or type your own question"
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
      {loading ? (
        <AnswerSkeleton />
      ) : (
        answer && (
          <div className="overflow-hidden rounded-card border border-stone bg-white shadow-card">
            <div className="flex items-center gap-2 bg-gradient-maroon-deep px-4 py-2.5 text-white">
              <Sparkles className="size-4" aria-hidden />
              <p className="text-[14px] font-semibold">LumiX</p>
            </div>
            <div className="p-4">
              <AnswerView answer={answer} large={large} />
            </div>
          </div>
        )
      )}
    </div>
  );
}

function AnswerSkeleton() {
  return (
    <div className="space-y-3" role="status">
      <Skeleton className="h-4 w-full" />
      <Skeleton className="h-4 w-11/12" />
      <Skeleton className="h-16 w-full" />
    </div>
  );
}
