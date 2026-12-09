import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { AlertTriangle, ArrowLeft, ArrowRight, Check, ChevronRight, Lightbulb, ShieldCheck, Sparkles, Truck, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Sheet } from "@/components/ui/sheet";
import { useAssistant } from "@/features/assistant/store";
import type { SituationView, Tone, WalkthroughSteps } from "@/lib/api/types";
import { fmtDuration, fmtMoney, fmtTime } from "@/lib/format";
import { WALKTHROUGH_STEPS, linkFor, type WalkthroughStepId } from "@/lib/links";
import { cn } from "@/lib/utils";

const LABELS: Record<WalkthroughStepId, string> = {
  what: "What happened",
  why: "Why it matters",
};
const TOTAL = WALKTHROUGH_STEPS.length + 1; // the plan itself is the proposal page, the last stop on the rail

const TONE: Record<Tone, string> = {
  risk: "border-red/25 bg-red-tint text-red",
  warn: "border-orange/30 bg-sand text-maroon",
  ok: "border-success/30 bg-success-tint text-success-ink",
  info: "border-stone bg-white text-maroon",
  neutral: "border-stone bg-white text-ink",
};

function stepAt(i: number): WalkthroughStepId {
  return WALKTHROUGH_STEPS[Math.min(Math.max(i, 0), WALKTHROUGH_STEPS.length - 1)] ?? "what";
}

function minutesBetween(a: string, b: string): number {
  return (new Date(b).getTime() - new Date(a).getTime()) / 60000;
}

function StepHeading({ n, title, sentence }: { n: number; title: string; sentence?: string }) {
  return (
    <div>
      <p className="text-[13px] font-semibold uppercase tracking-wide text-maroon">
        Step {n} of {TOTAL}
      </p>
      <h2 className="mt-1 text-[32px] font-light leading-10 text-ink">{title}</h2>
      {sentence && <p className="mt-2 max-w-[60ch] text-[17px] leading-7 text-ink-muted">{sentence}</p>}
    </div>
  );
}

function Progress({ step, onGo, onPlan, planReady }: { step: WalkthroughStepId; onGo: (s: WalkthroughStepId) => void; onPlan: () => void; planReady: boolean }) {
  const idx = WALKTHROUGH_STEPS.indexOf(step);
  const items = [...WALKTHROUGH_STEPS.map((id) => ({ id: id as string, label: LABELS[id] })), { id: "plan", label: "The plan" }];
  return (
    <ol className="flex items-center" aria-label="Walkthrough progress">
      {items.map((it, i) => {
        const isPlan = it.id === "plan";
        const done = i < idx;
        const current = i === idx;
        const reachable = isPlan ? planReady : true;
        return (
          <li key={it.id} className="flex flex-1 items-center last:flex-none" aria-current={current ? "step" : undefined}>
            <button
              type="button"
              disabled={!reachable}
              onClick={() => (isPlan ? onPlan() : onGo(it.id as WalkthroughStepId))}
              className="flex min-h-11 items-center gap-2 rounded-button px-1 disabled:cursor-default"
              aria-label={`Step ${i + 1}: ${it.label}`}
            >
              <span
                className={cn(
                  "grid size-8 shrink-0 place-items-center rounded-full border-2 text-[13px] font-bold transition-colors",
                  current ? "border-red bg-red text-white" : done ? "border-success bg-success text-white" : "border-stone bg-white text-ink-muted",
                )}
              >
                {done ? <Check className="size-4" /> : i + 1}
              </span>
              <span className={cn("text-[14px] font-semibold", current ? "text-ink" : "hidden text-ink-muted md:inline")}>{it.label}</span>
            </button>
            {i < items.length - 1 && (
              <span className="relative mx-2 h-0.5 flex-1 overflow-hidden rounded-chip bg-stone" aria-hidden>
                <span className={cn("absolute inset-y-0 left-0 bg-success/70 transition-[width] duration-300", done ? "w-full" : "w-0")} />
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
/** One quiet, contextual LumiX entry point per step. */
function AskLumix({ question, label }: { question: string; label: string }) {
  const openDock = useAssistant((s) => s.openDock);
  return (
    <button
      type="button"
      onClick={() => openDock({ question })}
      className="inline-flex min-h-9 items-center gap-1.5 rounded-chip border border-stone bg-white px-3 text-[13px] font-semibold text-maroon hover:bg-sand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red"
    >
      <Lightbulb className="size-4 text-orange" aria-hidden /> {label}
    </button>
  );
}

type Pickup = WalkthroughSteps["impact"]["pickups"][number];

function PickupRow({ p }: { p: Pickup }) {
  return (
    <Link
      to={linkFor("order", p.task_id)}
      className={cn(
        "group flex items-center gap-3 rounded-card border bg-white px-4 py-3 shadow-card transition-shadow hover:shadow-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red",
        p.at_risk ? "border-red/40" : "border-stone",
      )}
    >
      <span className={cn("size-2.5 shrink-0 rounded-full", p.at_risk ? "bg-red" : "bg-success")} aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-semibold text-ink">{p.label}</span>
        <span className="block truncate text-[13px] text-ink-muted">
          {p.product_line ?? "Pickup order"} · {fmtMoney(p.value)}
          {p.assignee ? ` · ${p.assignee}` : ""}
        </span>
      </span>
      <span className="shrink-0 text-right text-[13px] font-semibold tabular text-ink-muted">Due {fmtTime(p.due_at)}</span>
      <ChevronRight className="size-4 shrink-0 text-ink-muted group-hover:text-maroon" aria-hidden />
    </Link>
  );
}

type SheetMode = "risk" | "exposure";

function OrdersSheet({ mode, onClose, impact }: { mode: SheetMode | null; onClose: () => void; impact: WalkthroughSteps["impact"] }) {
  const risk = impact.pickups.filter((p) => p.at_risk);
  const ok = impact.pickups.filter((p) => !p.at_risk);
  const okValue = ok.reduce((n, p) => n + p.value, 0);
  const top = Math.max(1, ...risk.map((p) => p.value));
  return (
    <Sheet
      open={mode !== null}
      onOpenChange={(o) => !o && onClose()}
      title={mode === "exposure" ? "Money at stake" : "Pickup orders"}
      description={mode === "exposure" ? "Value of the orders that could miss their promised time" : `${impact.at_risk} at risk · ${impact.total - impact.at_risk} on track`}
    >
      {mode === "exposure" ? (
        <div className="space-y-5 p-5">
          <div className="rounded-card border border-red/25 bg-red-tint px-5 py-4">
            <p className="text-[13px] font-semibold uppercase tracking-wide text-red">At risk</p>
            <p className="text-[32px] font-light leading-10 tabular text-red">{fmtMoney(impact.exposure)}</p>
          </div>
          <ul className="space-y-3">
            {risk.map((p) => (
              <li key={p.task_id}>
                <Link to={linkFor("order", p.task_id)} className="block rounded-card border border-stone bg-white p-3 hover:shadow-raised">
                  <span className="flex items-baseline justify-between gap-3">
                    <span className="text-[15px] font-semibold text-ink">{p.label}</span>
                    <span className="text-[15px] font-semibold tabular text-red">{fmtMoney(p.value)}</span>
                  </span>
                  <span className="mt-0.5 block truncate text-[13px] text-ink-muted">{p.product_line ?? "Pickup order"}</span>
                  <span className="mt-2 block h-1.5 rounded-chip bg-stone/50">
                    <span className="block h-full rounded-chip bg-red" style={{ width: `${(p.value / top) * 100}%` }} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <p className="flex items-center gap-2 rounded-card border border-success/30 bg-success-tint px-4 py-3 text-[14px] text-success-ink">
            <Check className="size-4 shrink-0" aria-hidden /> {fmtMoney(okValue)} across {ok.length} other orders is on track.
          </p>
        </div>
      ) : (
        <div className="space-y-5 p-5">
          {risk.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-[13px] font-bold uppercase tracking-wide text-red">At risk</h3>
              {risk.map((p) => (
                <PickupRow key={p.task_id} p={p} />
              ))}
            </section>
          )}
          {ok.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-[13px] font-bold uppercase tracking-wide text-success-ink">On track</h3>
              {ok.map((p) => (
                <PickupRow key={p.task_id} p={p} />
              ))}
            </section>
          )}
        </div>
      )}
    </Sheet>
  );
}
/* ---------- Step 1: what happened ---------- */

function WhatStep({ w, onOrders }: { w: WalkthroughSteps["what"]; onOrders: (m: SheetMode) => void }) {
  const pts = w.timeline.filter((t) => t.at);
  const exp = pts.find((t) => t.kind === "expected");
  const arr = pts.find((t) => t.kind === "arrived");
  const unl = pts.find((t) => t.kind === "unload_end");
  const due = pts.find((t) => t.kind === "deadline");
  const track = (() => {
    if (!exp?.at || !arr?.at) return null;
    const t0 = new Date(exp.at).getTime();
    const ends = [arr.at, unl?.at, due?.at].filter((x): x is string => !!x).map((x) => new Date(x).getTime());
    const span = Math.max(...ends) - t0;
    if (span <= 0) return null;
    const pct = (iso: string) => Math.min(100, Math.max(0, ((new Date(iso).getTime() - t0) / span) * 100));
    return { exp: { at: exp.at }, arr: { at: arr.at }, unl: unl?.at ? { at: unl.at } : null, due: due?.at ? { at: due.at } : null, arrPct: pct(arr.at), unlPct: unl?.at ? pct(unl.at) : 100, duePct: due?.at ? pct(due.at) : 0, lateMin: (new Date(arr.at).getTime() - t0) / 60000 };
  })();
  return (
    <div className="space-y-6">
      <StepHeading n={1} title={w.headline} sentence={w.sentence} />
      <div className="grid gap-3 sm:grid-cols-3">
        {w.kpis.map((k, i) => {
          const clickable = i > 0;
          const inner = (
            <>
              <p className="text-[13px] font-semibold uppercase tracking-wide opacity-80">{k.label}</p>
              <p className="mt-1 text-[32px] font-light leading-10 tabular">{k.value}</p>
              {clickable && (
                <p className="mt-1 inline-flex items-center gap-1 text-[13px] font-semibold">
                  {i === 1 ? "See the orders" : "See the money"} <ChevronRight className="size-3.5" aria-hidden />
                </p>
              )}
            </>
          );
          const cls = cn("rounded-card border px-5 py-4 text-left", TONE[k.tone]);
          return clickable ? (
            <button key={k.label} type="button" onClick={() => onOrders(i === 1 ? "risk" : "exposure")} className={cn(cls, "transition-shadow hover:shadow-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red")}>
              {inner}
            </button>
          ) : (
            <div key={k.label} className={cls}>
              {inner}
            </div>
          );
        })}
      </div>
      {pts.length > 0 && (
        <Card tone="white" className="p-5">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-full bg-red-tint text-red">
              <Truck className="size-5" aria-hidden />
            </span>
            <div className="min-w-0">
              <p className="text-[15px] font-semibold text-ink">
                {w.shipment?.vendor ?? "Inbound truck"}
                {w.shipment?.id ? <span className="ml-2 font-normal text-ink-muted">{w.shipment.id}</span> : null}
              </p>
              <p className="text-[13px] text-ink-muted">{[w.shipment?.dock, w.shipment?.units != null ? `${w.shipment.units} units` : null].filter(Boolean).join(" · ")}</p>
            </div>
          </div>
          {track && (
            <div className="mt-8 pb-10" role="img" aria-label={`Expected ${fmtTime(track.exp.at)}, arrived ${fmtTime(track.arr.at)}, unloading ends ${fmtTime(track.unl?.at ?? null)}, pickups due ${fmtTime(track.due?.at ?? null)}`}>
              <div className="relative h-4 rounded-chip bg-stone/50">
                <motion.div className="absolute inset-y-0 left-0 rounded-l-chip bg-red" initial={{ width: 0 }} animate={{ width: `${track.arrPct}%` }} transition={{ duration: 0.6, ease: [0.2, 0, 0, 1] }} />
                {track.unl && (
                  <motion.div
                    className="absolute inset-y-0 rounded-r-chip bg-maroon"
                    style={{ left: `${track.arrPct}%` }}
                    initial={{ width: 0 }}
                    animate={{ width: `${track.unlPct - track.arrPct}%` }}
                    transition={{ duration: 0.5, delay: 0.5, ease: [0.2, 0, 0, 1] }}
                  />
                )}
                {track.due && (
                  <span className="absolute -top-1.5 h-7 w-0.5 rounded-chip bg-ink" style={{ left: `${track.duePct}%` }} aria-hidden />
                )}
                {[{ pct: 0, label: "Expected", at: track.exp.at, tone: "text-ink-muted" }, { pct: track.arrPct, label: "Arrived", at: track.arr.at, tone: "text-red" }, ...(track.unl ? [{ pct: track.unlPct, label: "Unloading ends", at: track.unl.at, tone: "text-maroon" }] : [])].map((m, i, arr) => (
                  <span
                    key={m.label}
                    className={cn("absolute top-6 whitespace-nowrap text-[12px] font-semibold leading-4", m.tone, i === 0 ? "" : i === arr.length - 1 ? "-translate-x-full text-right" : "-translate-x-1/2 text-center")}
                    style={{ left: `${m.pct}%` }}
                  >
                    {m.label}
                    <span className="block text-[14px] font-bold tabular">{fmtTime(m.at)}</span>
                  </span>
                ))}
                {track.due && (
                  <span className="absolute -top-8 whitespace-nowrap text-[12px] font-bold leading-4 text-ink" style={{ left: `${track.duePct}%`, transform: track.duePct > 80 ? "translateX(-100%)" : "translateX(-50%)" }}>
                    Pickups due {fmtTime(track.due.at)}
                  </span>
                )}
              </div>
              <div className="mt-14 flex flex-wrap gap-4 text-[12px] text-ink-muted">
                <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-red" /> Waiting for the truck: {fmtDuration(Math.round(track.lateMin))}</span>
                {track.unl && <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-maroon" /> Unloading on the dock</span>}
              </div>
            </div>
          )}
        </Card>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex flex-wrap items-center gap-2 text-[13px] text-ink-muted">
          {w.other_shipments.length > 0 && "Other trucks:"}
          {w.other_shipments.map((o) => (
            <span key={o.id} className={cn("rounded-chip border px-2.5 py-0.5 text-[12px] font-semibold", o.status === "on_time" ? TONE.ok : TONE.risk)}>
              {o.id} · {o.status === "on_time" ? "on time" : "late"}
            </span>
          ))}
        </p>
        <AskLumix question="Which shipment is late, by how much, and what does it affect?" label="Ask LumiX about this" />
      </div>
    </div>
  );
}

/* ---------- Step 2: why it matters ---------- */

function WhyStep({ y, w, impact, onOrders }: { y: WalkthroughSteps["why"]; w: WalkthroughSteps["what"]; impact: WalkthroughSteps["impact"]; onOrders: () => void }) {
  const deadline = w.timeline.find((t) => t.kind === "deadline")?.at ?? null;
  const unload = w.timeline.find((t) => t.kind === "unload_end")?.at ?? null;
  const overlapMin = deadline && unload ? Math.max(0, minutesBetween(deadline, unload)) : 0;
  const risk = impact.pickups.filter((p) => p.at_risk);
  const rest = impact.total - risk.length;
  return (
    <div className="space-y-6">
      <StepHeading n={2} title="Why it needs you now" sentence={y.narrative} />
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-card border border-stone bg-white p-4 shadow-card">
          <p className="flex items-center gap-1.5 text-[13px] font-semibold uppercase tracking-wide text-ink-muted">
            <Users className="size-4" aria-hidden /> Protected unloading crew
          </p>
          <p className="mt-1 text-[14px] text-ink-muted">On the dock until {fmtTime(unload)}</p>
          <ul className="mt-3 flex flex-wrap gap-2">
            {y.crew.map((c) => {
              const clash = c.employee_id === y.conflict_employee_id;
              return (
                <li key={c.employee_id} className={cn("flex items-center gap-1.5 rounded-chip border px-3 py-1 text-[14px] font-semibold", clash ? "border-red bg-red-tint text-red" : "border-stone bg-canvas text-ink")}>
                  {clash && <AlertTriangle className="size-3.5" aria-hidden />}
                  {c.name}
                  {clash && <span className="text-[12px] font-bold">also holds pickups</span>}
                </li>
              );
            })}
          </ul>
        </div>
        <div className="rounded-card border border-red/25 bg-red-tint p-4">
          <p className="text-[13px] font-semibold uppercase tracking-wide text-red">Customer pickups due {fmtTime(deadline)}</p>
          {overlapMin > 0 && <p className="mt-2 text-[15px] font-semibold text-ink">The crew is still unloading {Math.round(overlapMin)} min after the promised time.</p>}
          {y.if_nothing && (
            <p className="mt-2 text-[14px] text-ink">
              Without a change, only <strong className="tabular">{y.if_nothing.met} of {y.if_nothing.total}</strong> pickups are ready on time.
            </p>
          )}
        </div>
      </div>

      <section className="space-y-2" aria-label="Orders at risk">
        <div className="flex items-center justify-between">
          <h3 className="text-[15px] font-semibold text-ink">
            {risk.length} order{risk.length === 1 ? "" : "s"} at risk <span className="font-normal text-ink-muted">· {fmtMoney(impact.exposure)}</span>
          </h3>
          <Button variant="tertiary" onClick={onOrders}>
            All {impact.total} orders
          </Button>
        </div>
        {risk.map((p) => (
          <PickupRow key={p.task_id} p={p} />
        ))}
        {rest > 0 && (
          <p className="flex items-center gap-2 text-[13px] text-ink-muted">
            <Check className="size-4 text-success" aria-hidden /> {rest} other order{rest === 1 ? " is" : "s are"} on track
          </p>
        )}
      </section>

      <div className="flex flex-wrap items-center justify-between gap-3">
        {y.rules.length > 0 ? (
          <p className="flex flex-wrap items-center gap-2 text-[13px] text-ink-muted">
            <ShieldCheck className="size-4 text-maroon" aria-hidden /> Store rules applied:
            {y.rules.map((r) => (
              <span key={r.title} title={r.summary} className="rounded-chip border border-stone bg-white px-2.5 py-0.5 text-[12px] font-semibold text-ink">
                {r.title}
              </span>
            ))}
          </p>
        ) : (
          <span />
        )}
        <AskLumix question="Why does this late truck put the pickups at risk?" label="Ask LumiX why" />
      </div>
    </div>
  );
}

/* ---------- Shell ---------- */

export function Walkthrough({
  s,
  steps,
  step,
  onStep,
  onPrimary,
  primaryDisabled,
  primaryDisabledReason,
}: {
  s: SituationView;
  steps: WalkthroughSteps;
  step: WalkthroughStepId;
  onStep: (s: WalkthroughStepId) => void;
  /** Opens the plan (the proposal page). */
  onPrimary: () => void;
  primaryDisabled: boolean;
  primaryDisabledReason?: string;
}) {
  const reduce = useReducedMotion();
  const idx = WALKTHROUGH_STEPS.indexOf(step);
  const [sheet, setSheet] = useState<SheetMode | null>(null);
  const prev = useRef(idx);
  const dir = idx >= prev.current ? 1 : -1;
  useEffect(() => {
    prev.current = idx;
  }, [idx]);

  const hasPlan = s.next_step.action === "review_proposal" && !!s.next_step.target_id;
  const last = idx === WALKTHROUGH_STEPS.length - 1;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
      if (document.querySelector("[role=dialog]")) return;
      if (e.key === "ArrowRight" && idx < WALKTHROUGH_STEPS.length - 1) onStep(stepAt(idx + 1));
      if (e.key === "ArrowLeft" && idx > 0) onStep(stepAt(idx - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [idx, onStep]);

  return (
    <div className="space-y-5">
      <Progress step={step} onGo={onStep} onPlan={onPrimary} planReady={hasPlan && !primaryDisabled} />

      {!last && hasPlan && steps.plan && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-card bg-gradient-red-maroon px-5 py-4 text-white shadow-raised">
          <div className="flex min-w-0 items-center gap-3">
            <Sparkles className="size-5 shrink-0" aria-hidden />
            <div className="min-w-0">
              <p className="text-[13px] font-semibold uppercase tracking-wide text-white/80">Recommended plan ready</p>
              <p className="truncate text-[17px] font-semibold">
                {steps.plan.name}
                {steps.plan.after ? ` · ${steps.plan.after.met} of ${steps.plan.after.total} on time` : ""}
              </p>
            </div>
          </div>
          <Button variant="inverse" size="lg" onClick={onPrimary} disabled={primaryDisabled} title={primaryDisabledReason}>
            Skip to the plan <ArrowRight />
          </Button>
        </div>
      )}

      <div className="overflow-hidden">
        <AnimatePresence mode="wait" initial={false} custom={dir}>
          <motion.div
            key={step}
            custom={dir}
            initial={reduce ? false : { opacity: 0, x: 24 * dir }}
            animate={{ opacity: 1, x: 0 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, x: -24 * dir }}
            transition={{ duration: reduce ? 0 : 0.2, ease: [0.2, 0, 0, 1] }}
          >
            {step === "what" && <WhatStep w={steps.what} onOrders={setSheet} />}
            {step === "why" && <WhyStep y={steps.why} w={steps.what} impact={steps.impact} onOrders={() => setSheet("risk")} />}
          </motion.div>
        </AnimatePresence>
      </div>

      {/* Right padding keeps the action clear of the floating LumiX button. */}
      <div className="sticky bottom-3 z-10 flex items-center justify-between gap-3 rounded-card border border-stone bg-white/95 py-3 pl-3 pr-[88px] shadow-raised backdrop-blur">
        <Button variant="secondary" onClick={() => onStep(stepAt(idx - 1))} disabled={idx === 0}>
          <ArrowLeft /> Back
        </Button>
        {last && steps.plan && hasPlan && (
          <p className="hidden min-w-0 flex-1 truncate text-center text-[14px] text-ink-muted md:block">
            Recommended: <span className="font-semibold text-ink">{steps.plan.name}</span>
            {steps.plan.after ? ` · ${steps.plan.after.met} of ${steps.plan.after.total} on time` : ""}
          </p>
        )}
        {!last ? (
          <Button onClick={() => onStep(stepAt(idx + 1))}>
            Continue <ArrowRight />
          </Button>
        ) : s.next_step.action !== "none" ? (
          <Button variant="hero" size="lg" onClick={onPrimary} disabled={primaryDisabled} title={primaryDisabledReason}>
            {s.next_step.label} <ArrowRight />
          </Button>
        ) : (
          <span />
        )}
      </div>
      <OrdersSheet mode={sheet} onClose={() => setSheet(null)} impact={steps.impact} />
    </div>
  );
}