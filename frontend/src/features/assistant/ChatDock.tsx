import { AnimatePresence, motion } from "framer-motion";
import { ClipboardList, Lightbulb, MessageCircle, MessageCircleQuestion, RotateCcw, Send, ShieldCheck, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { AnswerView } from "@/features/assistant/AnswerView";
import { useAssistant } from "@/features/assistant/store";
import { toast } from "@/components/ui/toast";
import { ApiError, USE_MOCK_API } from "@/lib/api/client";
import { useExplainProposal, useLumixChat, useSituationAssist } from "@/lib/api/queries";
import type { AssistantAnswer } from "@/lib/api/types";
import { useSessionValue } from "@/lib/auth";
import { fmtTime } from "@/lib/format";
import { cn } from "@/lib/utils";

export const CHAT_DOCK_WIDTH = 420;

interface Group {
  title: string;
  items: string[];
}

const PLAN_GROUP: Group = {
  title: "About this plan",
  items: ["Why this plan?", "What happens if I do nothing?", "Who is affected by this plan?", "Which tasks get deferred and until when?", "Can the store manager cover instead?"],
};
const BLOCKER_PLAN_GROUP: Group = {
  title: "About this plan",
  items: ["Why this plan?", "What happens if I do nothing?", "Is there a substitute I could offer the customer?", "What does the associate need to do?", "Is the backroom stock confirmed?"],
};
const NOW_GROUP: Group = {
  title: "Right now",
  items: ["What is the situation right now?", "Which pickups are at risk and when are they due?", "When will the truck be unloaded?", "Who is on shift, and who called out?"],
};
const STORE_GROUP: Group = {
  title: "Across the store",
  items: ["How are sales today versus the target?", "What is low on stock right now?", "What is the SOP for a late truck?"],
};

const FOLLOW_UPS_PLAN = ["What happens if I do nothing?", "Who is affected by this plan?", "What other options do I have?", "Which tasks get deferred and until when?"];
const FOLLOW_UPS_BLOCKER = ["What happens if I do nothing?", "Is there a substitute I could offer?", "What does the associate need to do?", "What other options do I have?"];
const FOLLOW_UPS = ["Who is on shift?", "Which pickups are at risk?", "Any blockers right now?"];

function answerText(a: AssistantAnswer): string {
  return a.blocks
    .map((b) => (b.text ? b.text : (b.items ?? []).join("\n")))
    .join("\n")
    .slice(0, 700);
}

const KIND_ICON = { proposal: Lightbulb, situation: MessageCircleQuestion, task: ClipboardList };

function Avatar({ className }: { className?: string }) {
  return (
    <span className={cn("grid size-8 shrink-0 place-items-center rounded-full bg-gradient-red-maroon text-white shadow-card", className)} aria-hidden>
      <Sparkles className="size-4" />
    </span>
  );
}

function Thinking() {
  return (
    <div className="flex items-start gap-2.5" role="status" aria-label="LumiX is checking store data">
      <Avatar />
      <div className="rounded-[18px] rounded-tl-md border border-stone bg-white px-4 py-3 shadow-card">
        <div className="flex items-center gap-2.5">
          <span className="flex gap-1" aria-hidden>
            {[0, 1, 2].map((i) => (
              <span key={i} className="size-1.5 animate-bounce rounded-full bg-maroon/70" style={{ animationDelay: `${i * 120}ms` }} />
            ))}
          </span>
          <span className="text-[13px] text-ink-muted">Checking store data…</span>
        </div>
      </div>
    </div>
  );
}

export function ChatDock({ className }: { className?: string }) {
  const session = useSessionValue();
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<{ q: string; a: AssistantAnswer; at: string }[]>([]);
  const chat = useLumixChat();
  const explainProposal = useExplainProposal();
  const explainSituation = useSituationAssist();
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const { pathname } = useLocation();

  const dockOpen = useAssistant((s) => s.dockOpen);
  const closeDock = useAssistant((s) => s.closeDock);
  const anchor = useAssistant((s) => s.anchor ?? s.pageAnchor);
  const consumePending = useAssistant((s) => s.consumePendingTurn);

  const busy = chat.isPending || explainProposal.isPending || explainSituation.isPending;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [history, busy]);

  useEffect(() => {
    if (!dockOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeDock();
    };
    window.addEventListener("keydown", onKey);
    inputRef.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [dockOpen, closeDock]);

  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`;
  }, [input, dockOpen]);

  const routeAnchor = (() => {
    const m = pathname.match(/\/(proposals|situations)\/([^/]+)/);
    if (!m || !m[2]) return undefined;
    return { kind: m[1] === "proposals" ? ("proposal" as const) : ("situation" as const), id: decodeURIComponent(m[2]) };
  })();

  const apiAnchor = anchor ? { kind: anchor.kind === "task" ? "situation" : anchor.kind, id: anchor.id } : routeAnchor;
  const hasPlanContext = (anchor?.kind ?? routeAnchor?.kind) === "proposal";

  const push = (q: string, a: AssistantAnswer) => setHistory((h) => [...h, { q, a, at: a.answered_at ?? new Date().toISOString() }]);

  const runExplain = async (question: string) => {
    if (!anchor || (anchor.kind !== "proposal" && anchor.kind !== "situation")) {
      return sendChat(question);
    }
    const a = await (anchor.kind === "proposal" ? explainProposal.mutateAsync(anchor.id) : explainSituation.mutateAsync(anchor.id));
    push(question, a);
  };

  const sendChat = (text: string) => {
    const q = text.trim();
    if (!q || chat.isPending) return;
    const turns = history.slice(-3).flatMap((t) => [
      { role: "user" as const, text: t.q },
      { role: "assistant" as const, text: answerText(t.a) },
    ]);
    chat.mutate(
      { message: q, anchor: apiAnchor?.kind === "proposal" || apiAnchor?.kind === "situation" ? apiAnchor : undefined, history: turns },
      {
        onSuccess: (a) => push(q, a),
        onError: (err) => {
          const detail = err instanceof ApiError ? err.problem.detail || err.message : err instanceof Error ? err.message : "Request failed";
          toast({
            title: USE_MOCK_API ? "LumiX (mock)" : "LumiX could not reach the API",
            body: `${detail}. If you just updated the code, restart the backend (Ctrl+C, then .\\scripts\\run_backend.ps1).`,
            tone: "warn",
          });
        },
      },
    );
  };

  const send = (text: string) => {
    const q = text.trim();
    if (!q || busy) return;
    setInput("");
    const explainQ = /^why this plan\??$|explain this (situation|plan)/i.test(q);
    if (explainQ && anchor && (anchor.kind === "proposal" || anchor.kind === "situation")) {
      void runExplain(q).catch((err) => {
        toast({ title: "LumiX", body: err instanceof Error ? err.message : "Explain failed", tone: "warn" });
      });
      return;
    }
    sendChat(q);
  };

  useEffect(() => {
    if (!dockOpen) return;
    const pending = consumePending();
    if (!pending) return;
    if (pending.mode === "explain") void runExplain(pending.question);
    else send(pending.question);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dockOpen]);

  const Icon = anchor ? KIND_ICON[anchor.kind] : Lightbulb;
  const isBlocker = anchor?.scope === "blocker";
  const groups = hasPlanContext ? [isBlocker ? BLOCKER_PLAN_GROUP : PLAN_GROUP, NOW_GROUP] : [NOW_GROUP, STORE_GROUP];
  const first = session.display_name.split(" ")[0];
  const lastIdx = history.length - 1;
  const asked = new Set(history.map((h) => h.q.trim().toLowerCase()));
  const followUps = (hasPlanContext ? (isBlocker ? FOLLOW_UPS_BLOCKER : FOLLOW_UPS_PLAN) : FOLLOW_UPS).filter((f) => !asked.has(f.toLowerCase())).slice(0, 3);

  return (
    <>
      {!dockOpen && (
        <button
          type="button"
          onClick={() => useAssistant.getState().openDock()}
          className={cn(
            "fixed bottom-6 right-6 z-40 grid size-14 place-items-center rounded-full bg-gradient-red-maroon text-white shadow-raised transition hover:scale-105 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-maroon",
            className,
          )}
          aria-label="Open LumiX store chat"
        >
          <MessageCircle className="size-7" />
        </button>
      )}

      <AnimatePresence>
        {dockOpen && (
          <motion.aside
            role="complementary"
            aria-label="LumiX store chat"
            initial={{ x: 40, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 40, opacity: 0 }}
            transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
            style={{ maxWidth: CHAT_DOCK_WIDTH }}
            className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-stone bg-canvas shadow-drawer"
          >
            <header className="flex items-center gap-3 bg-gradient-maroon-deep px-4 py-3.5 text-white">
              <span className="grid size-10 place-items-center rounded-full bg-white/15 ring-1 ring-white/25">
                <Sparkles className="size-5" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[17px] font-semibold leading-5">LumiX</p>
                <p className="flex items-center gap-1.5 text-[12px] text-white/80">
                  <span className={cn("size-1.5 rounded-full", USE_MOCK_API ? "bg-amber" : "bg-success")} aria-hidden />
                  {USE_MOCK_API ? "Mock data (not live)" : "Live store data · approved procedures"}
                </p>
              </div>
              {history.length > 0 && (
                <button type="button" onClick={() => setHistory([])} className="grid size-9 place-items-center rounded-full text-white/85 hover:bg-white/15" aria-label="Start a new chat" title="New chat">
                  <RotateCcw className="size-[18px]" />
                </button>
              )}
              <button type="button" onClick={() => closeDock()} className="grid size-9 place-items-center rounded-full text-white/85 hover:bg-white/15" aria-label="Close chat">
                <X className="size-5" />
              </button>
            </header>

            {anchor && (
              <div className="border-b border-stone bg-white px-4 py-2">
                <div className="inline-flex max-w-full items-center gap-2 rounded-chip border border-maroon/20 bg-sand py-1 pl-2.5 pr-3 text-[12.5px]">
                  <Icon className="size-3.5 shrink-0 text-maroon" aria-hidden />
                  <span className="shrink-0 font-semibold capitalize text-maroon">{anchor.kind}</span>
                  <span className="truncate text-ink">{anchor.title}</span>
                </div>
              </div>
            )}

            <div className="scrollbar-thin flex-1 space-y-5 overflow-y-auto px-4 py-5">
              {history.length === 0 && (
                <div className="space-y-5">
                  <div className="flex items-start gap-2.5">
                    <Avatar />
                    <div className="rounded-[18px] rounded-tl-md border border-stone bg-white px-4 py-3 shadow-card">
                      <p className="text-[15px] font-semibold leading-6 text-ink">Hi {first}, I'm LumiX.</p>
                      <p className="mt-1 text-[14px] leading-6 text-ink-muted">I answer from the live plan, the task board and the store database. Ask me about the situation, a plan, people, pickups, stock or procedures.</p>
                      <p className="mt-2 flex items-start gap-1.5 text-[12.5px] leading-5 text-ink-muted">
                        <ShieldCheck className="mt-0.5 size-3.5 shrink-0 text-maroon" aria-hidden />
                        I can explain and look things up. Approving or changing a plan stays with you.
                      </p>
                    </div>
                  </div>
                  {groups.map((g) => (
                    <div key={g.title}>
                      <p className="mb-2 text-[11.5px] font-bold uppercase tracking-[0.08em] text-maroon">{g.title}</p>
                      <div className="flex flex-col gap-1.5">
                        {g.items.map((s) => (
                          <button
                            key={s}
                            type="button"
                            onClick={() => send(s)}
                            className="group flex items-center gap-2 rounded-button border border-stone bg-white px-3.5 py-2.5 text-left text-[13.5px] font-medium text-ink transition-colors hover:border-maroon/40 hover:bg-sand"
                          >
                            <span className="min-w-0 flex-1">{s}</span>
                            <Send className="size-3.5 shrink-0 text-ink-muted opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {history.map((turn, i) => (
                <div key={i} className="space-y-3">
                  <div className="flex flex-col items-end gap-1">
                    <div className="max-w-[88%] rounded-[18px] rounded-br-md bg-gradient-red-maroon px-4 py-2.5 text-[14.5px] font-medium leading-6 text-white shadow-card">{turn.q}</div>
                  </div>
                  <div className="flex items-start gap-2.5">
                    <Avatar />
                    <div className="min-w-0 flex-1">
                      <div className="rounded-[18px] rounded-tl-md border border-stone bg-white px-4 py-3.5 shadow-card">
                        <AnswerView answer={turn.a} />
                      </div>
                      <p className="mt-1 pl-1 text-[11.5px] text-ink-muted tabular">LumiX · {fmtTime(turn.at)}</p>
                      {i === lastIdx && !busy && followUps.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {followUps.map((f) => (
                            <button key={f} type="button" onClick={() => send(f)} className="rounded-chip border border-stone bg-white px-3 py-1 text-[12.5px] font-semibold text-ink hover:border-maroon hover:text-maroon">
                              {f}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))}

              {busy && <Thinking />}
              <div ref={bottomRef} />
            </div>

            <footer className="border-t border-stone bg-white px-3 pb-3 pt-2.5">
              <div className="flex items-end gap-2 rounded-[18px] border border-stone bg-canvas py-1.5 pl-3.5 pr-1.5 focus-within:border-maroon/50 focus-within:ring-2 focus-within:ring-maroon/15">
                <textarea
                  ref={inputRef}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      send(input);
                    }
                  }}
                  rows={1}
                  placeholder={hasPlanContext ? "Ask about this plan…" : "Ask LumiX…"}
                  aria-label="Message LumiX"
                  className="max-h-[120px] min-h-[36px] flex-1 resize-none bg-transparent py-1.5 text-[14.5px] leading-6 text-ink outline-none placeholder:text-ink-muted"
                />
                <button
                  type="button"
                  onClick={() => send(input)}
                  disabled={!input.trim() || busy}
                  aria-label="Send"
                  className="grid size-9 shrink-0 place-items-center rounded-full bg-gradient-red-maroon text-white shadow-card transition disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Send className="size-4" />
                </button>
              </div>
              <p className="mt-1.5 px-1 text-[11.5px] text-ink-muted">Enter to send · Shift+Enter for a new line</p>
            </footer>
          </motion.aside>
        )}
      </AnimatePresence>
    </>
  );
}
