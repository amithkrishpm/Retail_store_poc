import { CheckCircle2, Circle, Clock3, ExternalLink, FastForward, Pause, Play, RotateCcw, Smartphone, Sparkles, WifiOff, Zap } from "lucide-react";
import { useState } from "react";
import { ForbiddenState, PageHeader } from "@/components/domain/states";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input, Label, Select } from "@/components/ui/misc";
import { toast } from "@/components/ui/toast";
import { useDemoAction, useDemoState, useFreshness } from "@/lib/api/queries";
import type { PresenterStep } from "@/lib/api/types";
import { useSessionValue } from "@/lib/auth";
import { useLogicalNow } from "@/lib/clock";
import { STORE_TZ, fmtTime } from "@/lib/format";
import { errorMessage } from "@/lib/messages";
import { cn } from "@/lib/utils";

/** Converts a store-local "HH:MM" on the same day as baseIso into an ISO instant. */
function storeTimeToIso(baseIso: string, hhmm: string): string | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(hhmm.trim());
  if (!m) return null;
  const base = new Date(baseIso);
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: STORE_TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(base);
  const bh = Number(parts.find((p) => p.type === "hour")?.value);
  const bm = Number(parts.find((p) => p.type === "minute")?.value);
  const delta = (Number(m[1]) * 60 + Number(m[2]) - (bh * 60 + bm)) * 60_000;
  return new Date(base.getTime() + delta).toISOString();
}

const GROUPS: PresenterStep["group"][] = ["Setup", "Detect", "Decide", "Execute", "Associate", "Close"];

export function DemoConsolePage() {
  const session = useSessionValue();
  const demo = useDemoState();
  const fresh = useFreshness();
  const act = useDemoAction();
  const { nowMs, mode } = useLogicalNow();
  const [until, setUntil] = useState("");
  const [resetOpen, setResetOpen] = useState(false);
  const [staleFeed, setStaleFeed] = useState("");

  if (!session.is_demo_admin) return <ForbiddenState who="the demo presenter" back="/lead/dashboard" />;
  const sc = demo.data?.scenarios[0];
  const steps = demo.data?.steps ?? [];
  const next = steps.find((s) => !s.done);
  const doneCount = steps.filter((s) => s.done).length;

  const run = async (path: string, body?: unknown, ok?: string) => {
    try {
      await act.mutateAsync({ path, body });
      if (ok) toast({ tone: "success", title: ok });
    } catch (e) {
      toast({ tone: "warn", title: "Demo action failed", body: errorMessage(e) });
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Tools", "Demo"]} title="Demo console" subtitle="Presenter controls. Synthetic demo data only. Everything here is recorded in the audit trail." />
      <div className="grid gap-5 xl:grid-cols-12">
        <div className="space-y-5 xl:col-span-7">
          <Card className="overflow-hidden">
            <div className="flex flex-wrap items-center gap-4 bg-gradient-maroon-deep px-6 py-5 text-white">
              <Clock3 className="size-7" aria-hidden />
              <div>
                <p className="text-[12px] font-bold uppercase tracking-[0.08em] text-white/80">Scenario clock · store time</p>
                <p className="text-[44px] font-bold leading-none tabular">{nowMs !== null ? fmtTime(new Date(nowMs).toISOString()) : "—"}</p>
              </div>
              <span className="ml-auto rounded-chip bg-white/15 px-3 py-1 text-[13px] font-bold capitalize">{mode ?? "—"}</span>
            </div>
            <CardBody className="space-y-5">
              {sc && (
                <div>
                  <p className="text-[13px] font-semibold text-ink-muted">Scenario</p>
                  <p className="text-[17px] font-semibold text-ink">{sc.name}</p>
                  <p className="text-[14px] text-ink-muted">{sc.description}</p>
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                {sc && (
                  <>
                    <Button variant="secondary" onClick={() => void run("replay", { until: sc.calm_at }, `Clock set to ${fmtTime(sc.calm_at)}`)} loading={act.isPending && act.variables?.path === "replay"}>
                      <RotateCcw /> Replay to calm moment ({fmtTime(sc.calm_at)})
                    </Button>
                    <Button onClick={() => void run("replay", { until: sc.event_at }, `Clock set to ${fmtTime(sc.event_at)}`)}>
                      <FastForward /> Replay to the event ({fmtTime(sc.event_at)})
                    </Button>
                    <Button variant="secondary" onClick={() => void run("inject", { scenario_id: sc.scenario_id }, "Event injected")}>
                      <Zap /> Inject event now
                    </Button>
                  </>
                )}
                {mode === "running" ? (
                  <Button variant="tertiary" onClick={() => void run("clock", { mode: "paused" })}>
                    <Pause className="size-4" /> Pause clock
                  </Button>
                ) : (
                  <Button variant="tertiary" onClick={() => void run("clock", { mode: "running" })}>
                    <Play className="size-4" /> Run clock
                  </Button>
                )}
              </div>
              <form
                className="flex flex-wrap items-end gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const at = sc ? storeTimeToIso(sc.event_at, until) : null;
                  if (!at) return toast({ tone: "warn", title: "Enter a time as HH:MM" });
                  void run("replay", { until: at }, `Clock set to ${until}`);
                }}
              >
                <div>
                  <Label htmlFor="until">Replay until (HH:MM, store time)</Label>
                  <Input id="until" value={until} onChange={(e) => setUntil(e.target.value)} placeholder="14:05" className="w-36 tabular" inputMode="numeric" />
                </div>
                <Button type="submit" variant="secondary">
                  Replay
                </Button>
              </form>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Failure drills</CardTitle>
            </CardHeader>
            <CardBody className="grid gap-4 md:grid-cols-2">
              <div className="rounded-button border border-stone bg-white p-4">
                <p className="flex items-center gap-2 text-[15px] font-semibold text-ink">
                  <Sparkles className="size-4 text-orange" aria-hidden /> LumiX degraded
                </p>
                <p className="mt-1 text-[13px] text-ink-muted">Shows how the product behaves when the assistant is unavailable. Decisions still work.</p>
                <Button className="mt-3" variant={demo.data?.lumix_degraded ? "destructive" : "secondary"} onClick={() => void run("lumix", { degraded: !demo.data?.lumix_degraded })} aria-pressed={!!demo.data?.lumix_degraded}>
                  {demo.data?.lumix_degraded ? "Restore LumiX" : "Degrade LumiX"}
                </Button>
              </div>
              <div className="rounded-button border border-stone bg-white p-4">
                <p className="flex items-center gap-2 text-[15px] font-semibold text-ink">
                  <WifiOff className="size-4 text-red" aria-hidden /> Stale source feed
                </p>
                <p className="mt-1 text-[13px] text-ink-muted">Approval is blocked while a feed the plan depends on is stale.</p>
                {demo.data?.stale_feed ? (
                  <Button className="mt-3" variant="destructive" onClick={() => void run("stale", { feed: null })}>
                    Restore feed
                  </Button>
                ) : (
                  <div className="mt-3 flex gap-2">
                    <Select value={staleFeed} onChange={(e) => setStaleFeed(e.target.value)} aria-label="Feed to make stale" className="h-11">
                      <option value="">Choose a feed</option>
                      {(fresh.data?.feeds ?? []).map((f) => (
                        <option key={f.source_system} value={f.source_system}>
                          {f.label}
                        </option>
                      ))}
                    </Select>
                    <Button variant="secondary" disabled={!staleFeed} onClick={() => void run("stale", { feed: staleFeed })}>
                      Make stale
                    </Button>
                  </div>
                )}
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardBody className="flex flex-wrap items-center gap-3">
              <Button
                variant="secondary"
                onClick={() => window.open(`${window.location.origin}/login`, "g10x-associate", "popup,width=400,height=820")}
              >
                <Smartphone /> Open associate view in a new window <ExternalLink className="size-4" />
              </Button>
              <div className="ml-auto">
                <Button variant="destructive" onClick={() => setResetOpen(true)} disabled={!demo.data?.database_is_demo}>
                  <RotateCcw className="size-4" /> Reset demo…
                </Button>
              </div>
            </CardBody>
          </Card>
        </div>

        <div className="space-y-5 xl:col-span-5">
          {next && (
            <Card className="overflow-hidden">
              <div className="bg-gradient-orange-red px-5 py-3 text-[14px] font-bold uppercase tracking-[0.06em] text-white">Next suggested action</div>
              <CardBody>
                <p className="text-[18px] font-semibold text-ink">
                  {next.step}. {next.label}
                </p>
                <p className="mt-1 text-[13px] text-ink-muted">{next.group}</p>
              </CardBody>
            </Card>
          )}
          <Card>
            <CardHeader>
              <CardTitle>Presenter checklist</CardTitle>
              <Chip tone={doneCount === steps.length && steps.length ? "ok" : "neutral"}>
                {doneCount} of {steps.length}
              </Chip>
            </CardHeader>
            <CardBody className="space-y-4">
              {GROUPS.map((g) => {
                const items = steps.filter((s) => s.group === g);
                if (!items.length) return null;
                return (
                  <div key={g}>
                    <p className="mb-1.5 text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">{g}</p>
                    <ul className="space-y-1">
                      {items.map((s) => (
                        <li key={s.step} className={cn("flex items-center gap-2.5 rounded-button px-2 py-1.5 text-[14px]", s === next && "bg-white ring-1 ring-red")}>
                          {s.done ? <CheckCircle2 className="size-5 shrink-0 text-success" aria-label="Done" /> : <Circle className="size-5 shrink-0 text-stone-deep" aria-label="Not done" />}
                          <span className={s.done ? "text-ink-muted" : "font-semibold text-ink"}>
                            {s.step}. {s.label}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </CardBody>
          </Card>
        </div>
      </div>

      <Dialog open={resetOpen} onOpenChange={(o) => !act.isPending && setResetOpen(o)}>
        <DialogContent size="sm">
          <DialogHeader>
            <DialogTitle>Reset the demo database?</DialogTitle>
            <DialogDescription>
              This clears every situation, decision, blocker, notification and audit entry from the synthetic demo database and restores the starting plan. Signed-in users stay signed in.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setResetOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              loading={act.isPending}
              onClick={async () => {
                await run("reset", undefined, "Demo reset");
                setResetOpen(false);
              }}
            >
              Reset demo
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
