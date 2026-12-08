import { motion } from "framer-motion";
import { ArrowLeft, BellRing, Camera, Check, CheckCircle2, ChevronRight, CircleAlert, ClipboardList, Hand, Hourglass, Lightbulb, Lock, MapPin, MessageCircleQuestion, RefreshCcw, Send, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CardSkeleton, EmptyState, ErrorState, ForbiddenState } from "@/components/domain/states";
import { DeadlineCountdown } from "@/components/domain/status";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Label, RadioCards, Select, Textarea } from "@/components/ui/misc";
import { Sheet } from "@/components/ui/sheet";
import { TaskHelpPanel } from "@/features/assistant/AssistantDrawer";
import { ApiError, newIdempotencyKey } from "@/lib/api/client";
import { useAckPlan, useBlockerReasons, useMarkNotificationRead, useNotifications, usePlanBanner, useReportBlocker, useTask, useTaskAction, useTasks } from "@/lib/api/queries";
import type { NotificationView, TaskView } from "@/lib/api/types";
import { fmtTime, fmtMinutesAgo } from "@/lib/format";
import { useLogicalNow } from "@/lib/clock";
import { errorMessage } from "@/lib/messages";
import { cn } from "@/lib/utils";

const TASK_STATUS: Record<TaskView["status"], { label: string; tone: "risk" | "warn" | "ok" | "info" | "neutral" }> = {
  not_started: { label: "Not started", tone: "neutral" },
  in_progress: { label: "In progress", tone: "info" },
  completed: { label: "Done", tone: "ok" },
  blocked: { label: "Blocked", tone: "risk" },
  deferred: { label: "Deferred", tone: "warn" },
  cancelled: { label: "Cancelled", tone: "neutral" },
};

// ---------------------------------------------------------------- My tasks
function PlanChangeBannerCard() {
  const { data } = usePlanBanner();
  const ack = useAckPlan();
  if (!data) return null;
  return (
    <motion.section initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} role="status" aria-live="polite" className="overflow-hidden rounded-card border border-maroon/20 bg-white shadow-raised">
      <div className="flex items-center gap-2 bg-gradient-red-maroon px-4 py-3 text-white">
        <RefreshCcw className="size-5" aria-hidden />
        <p className="text-[17px] font-semibold">Your plan changed</p>
        <span className="ml-auto text-[12px] font-semibold text-white/85 tabular">Revision {data.revision} · {fmtTime(data.published_at)}</span>
      </div>
      <ul className="divide-y divide-stone/60 px-4">
        {data.changes.map((c) => (
          <li key={c.task_id} className="py-3">
            <p className="text-[16px] font-semibold text-ink">{c.what}</p>
            <p className="mt-0.5 text-[14px] text-ink-muted">Why: {c.why}</p>
          </li>
        ))}
      </ul>
      <div className="px-4 pb-4">
        <Button size="xl" className="w-full" loading={ack.isPending} onClick={() => ack.mutate(data.revision)}>
          <Check /> Got it
        </Button>
      </div>
    </motion.section>
  );
}

function TaskRow({ t }: { t: TaskView }) {
  const st = TASK_STATUS[t.status];
  return (
    <Link to={`/associate/tasks/${t.task_id}`} className="flex min-h-16 items-center gap-3 rounded-card border border-stone bg-white px-4 py-3 active:bg-sand">
      <div className="min-w-0 flex-1">
        <p className="truncate text-[16px] font-semibold text-ink">{t.title}</p>
        <p className="mt-0.5 flex items-center gap-2 text-[14px] text-ink-muted tabular">
          {t.planned_start_at ? `${fmtTime(t.planned_start_at)}–${fmtTime(t.planned_end_at)}` : "Unscheduled"}
          <span className="inline-flex items-center gap-1">
            <Lock className="size-3" aria-hidden /> due {fmtTime(t.original_due_at)}
          </span>
        </p>
      </div>
      <div className="flex flex-col items-end gap-1">
        <Chip tone={st.tone}>{st.label}</Chip>
        {t.change_note && <span className="text-[12px] font-bold text-maroon">Changed</span>}
      </div>
      <ChevronRight className="size-5 shrink-0 text-ink-muted" aria-hidden />
    </Link>
  );
}

export function MyTasksPage() {
  const { data, isLoading, error, refetch } = useTasks();
  const tasks = (data ?? []).filter((t) => t.status !== "completed" && t.status !== "cancelled");
  const next = tasks.find((t) => t.status !== "deferred") ?? tasks[0];
  const rest = tasks.filter((t) => t !== next);
  return (
    <div className="space-y-4">
      <h1 className="text-[26px] font-light text-ink">My tasks</h1>
      <PlanChangeBannerCard />
      {isLoading ? (
        <>
          <CardSkeleton lines={3} />
          <CardSkeleton lines={1} />
        </>
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !next ? (
        <EmptyState icon={ClipboardList} title="No tasks right now" hint="New tasks from your lead appear here." className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <>
          <section aria-label="Up next">
            <p className="mb-2 text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">Up next</p>
            <Link to={`/associate/tasks/${next.task_id}`} className="block overflow-hidden rounded-card border border-stone bg-white shadow-card active:shadow-none">
              <div className="h-1.5 bg-gradient-orange-red" aria-hidden />
              <div className="space-y-3 p-4">
                <div className="flex items-start gap-2">
                  <p className="flex-1 text-[20px] font-semibold leading-7 text-ink">{next.title}</p>
                  <Chip tone={TASK_STATUS[next.status].tone}>{TASK_STATUS[next.status].label}</Chip>
                </div>
                <DeadlineCountdown originalAt={next.original_due_at} size="lg" />
                <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px] text-ink-muted">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="size-4" /> {next.zone_label}
                  </span>
                  {next.planned_start_at && (
                    <span className="tabular">
                      {fmtTime(next.planned_start_at)}–{fmtTime(next.planned_end_at)}
                    </span>
                  )}
                </p>
                <span className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-button bg-red text-[17px] font-semibold text-white">
                  Open task <ChevronRight className="size-5" />
                </span>
              </div>
            </Link>
          </section>
          {rest.length > 0 && (
            <section aria-label="Later" className="space-y-2">
              <p className="text-[12px] font-bold uppercase tracking-[0.06em] text-ink-muted">Later</p>
              {rest.map((t) => (
                <TaskRow key={t.task_id} t={t} />
              ))}
            </section>
          )}
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Task detail
function useTickedSteps(taskId: string) {
  const key = `g10x.steps.${taskId}`;
  const [ticked, setTicked] = useState<number[]>(() => JSON.parse(sessionStorage.getItem(key) ?? "[]") as number[]);
  useEffect(() => sessionStorage.setItem(key, JSON.stringify(ticked)), [key, ticked]);
  return [ticked, (i: number) => setTicked((t) => (t.includes(i) ? t.filter((x) => x !== i) : [...t, i]))] as const;
}

function BlockerSheet({ task, open, onOpenChange }: { task: TaskView; open: boolean; onOpenChange: (o: boolean) => void }) {
  const reasons = useBlockerReasons();
  const report = useReportBlocker(task.task_id);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const key = useRef(newIdempotencyKey());
  useEffect(() => {
    if (open) {
      setStep(1);
      setCode("");
      setNote("");
      setErr(null);
      key.current = newIdempotencyKey();
    }
  }, [open]);
  const label = reasons.data?.find((r) => r.code === code)?.label;
  return (
    <Sheet open={open} onOpenChange={(o) => !report.isPending && onOpenChange(o)} side="bottom" title={step === 3 ? "Blocker sent" : "Report a blocker"} description={step === 3 ? undefined : `Step ${step} of 2 · ${task.title}`}>
      <div className="space-y-4 p-5 pb-8">
        {step === 1 && (
          <>
            <p className="text-[17px] font-semibold text-ink">What is stopping you?</p>
            <RadioCards name="Blocker reason" large value={code} onValueChange={setCode} options={(reasons.data ?? []).map((r) => ({ value: r.code, label: r.label }))} />
            <div>
              <Label htmlFor="blk-note">Anything else? (optional)</Label>
              <Textarea id="blk-note" value={note} onChange={(e) => setNote(e.target.value)} className="text-[17px]" />
            </div>
            {err && (
              <p role="alert" className="text-[15px] font-semibold text-red">
                {err}
              </p>
            )}
            <Button size="xl" className="w-full" onClick={() => (code ? (setErr(null), setStep(2)) : setErr("Choose what is blocking you."))}>
              Next
            </Button>
          </>
        )}
        {step === 2 && (
          <>
            <Card tone="white">
              <CardBody className="space-y-2 text-[16px]">
                <p>
                  <span className="text-ink-muted">Task: </span>
                  <span className="font-semibold text-ink">{task.title}</span>
                </p>
                <p>
                  <span className="text-ink-muted">Blocker: </span>
                  <span className="font-semibold text-ink">{label}</span>
                </p>
                {note && (
                  <p>
                    <span className="text-ink-muted">Note: </span>
                    {note}
                  </p>
                )}
                <p className="flex items-center gap-1.5 text-[14px] font-semibold text-maroon">
                  <Lock className="size-3.5" /> Original deadline {fmtTime(task.original_due_at)} stays the same
                </p>
              </CardBody>
            </Card>
            {err && (
              <p role="alert" className="text-[15px] font-semibold text-red">
                {err}
              </p>
            )}
            <div className="grid grid-cols-2 gap-3">
              <Button variant="secondary" size="xl" onClick={() => setStep(1)} disabled={report.isPending}>
                Back
              </Button>
              <Button
                size="xl"
                loading={report.isPending}
                onClick={async () => {
                  try {
                    await report.mutateAsync({ reason_code: code, note, key: key.current });
                    setStep(3);
                  } catch (e) {
                    setErr(errorMessage(e));
                  }
                }}
              >
                <Send /> Send blocker
              </Button>
            </div>
          </>
        )}
        {step === 3 && (
          <div className="py-4 text-center" role="status" aria-live="assertive">
            <span className="mx-auto grid size-16 place-items-center rounded-full bg-success-tint text-success-ink">
              <CheckCircle2 className="size-9" />
            </span>
            <p className="mt-4 text-[20px] font-semibold text-ink">Sent. Your lead can see this now.</p>
            <p className="mt-1 text-[15px] text-ink-muted">You will get an alert when they respond.</p>
            <Button size="xl" variant="secondary" className="mt-6 w-full" onClick={() => onOpenChange(false)}>
              Done
            </Button>
          </div>
        )}
      </div>
    </Sheet>
  );
}

export function TaskDetailPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const q = useTask(id);
  const act = useTaskAction();
  const [ticked, toggle] = useTickedSteps(id);
  const [helpOpen, setHelpOpen] = useState(false);
  const [blockOpen, setBlockOpen] = useState(false);
  if (q.isLoading)
    return (
      <div className="space-y-4">
        <CardSkeleton lines={3} />
        <CardSkeleton lines={5} />
      </div>
    );
  if (q.error instanceof ApiError && q.error.status === 403) return <ForbiddenState who="the associate it is assigned to" back="/associate/tasks" />;
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const t = q.data;
  const done = t.status === "completed";
  return (
    <div className="space-y-4 pb-24">
      <Link to="/associate/tasks" className="inline-flex min-h-12 items-center gap-1.5 text-[15px] font-semibold text-maroon">
        <ArrowLeft className="size-5" /> My tasks
      </Link>
      <section className="rounded-card border border-stone bg-white p-4 shadow-card">
        <DeadlineCountdown originalAt={t.original_due_at} revisedAt={t.due_at} size="xl" />
        <h1 className="mt-3 text-[22px] font-semibold leading-7 text-ink">{t.title}</h1>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Chip tone={TASK_STATUS[t.status].tone}>{TASK_STATUS[t.status].label}</Chip>
          {t.has_blocker && (
            <Chip tone="risk" icon={CircleAlert}>
              Blocker reported
            </Chip>
          )}
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-[15px]">
          <div>
            <dt className="text-[12px] font-bold uppercase tracking-[0.05em] text-ink-muted">Where</dt>
            <dd className="font-semibold text-ink">{t.zone_label}</dd>
          </div>
          <div>
            <dt className="text-[12px] font-bold uppercase tracking-[0.05em] text-ink-muted">When</dt>
            <dd className="font-semibold text-ink tabular">{t.planned_start_at ? `${fmtTime(t.planned_start_at)}–${fmtTime(t.planned_end_at)}` : "—"}</dd>
          </div>
          {t.assignees.length > 1 && (
            <div className="col-span-2">
              <dt className="text-[12px] font-bold uppercase tracking-[0.05em] text-ink-muted">With</dt>
              <dd className="flex items-center gap-1.5 font-semibold text-ink">
                <Users className="size-4" /> {t.assignees.map((a) => a.display_name).join(", ")}
              </dd>
            </div>
          )}
        </dl>
        {t.change_note && (
          <div className="mt-4 rounded-button border border-maroon/20 bg-sand px-3.5 py-3">
            <p className="text-[14px] font-bold text-maroon">Changed in revision {t.change_note.revision}</p>
            <p className="text-[15px] text-ink">{t.change_note.what}</p>
            <p className="text-[14px] text-ink-muted">Why: {t.change_note.why}</p>
          </div>
        )}
      </section>

      {t.has_blocker && !done && (
        <section role="status" className="flex items-start gap-3 rounded-card border border-maroon/20 bg-sand px-4 py-3.5">
          <Hourglass className="mt-0.5 size-5 shrink-0 text-maroon" aria-hidden />
          <div>
            <p className="text-[16px] font-semibold text-ink">Blocker sent. Your lead is working on a new plan.</p>
            <p className="mt-0.5 text-[14px] text-ink-muted">You will get an alert when it is ready. If you find the item, tap Mark done.</p>
          </div>
        </section>
      )}

      {t.description && <p className="px-1 text-[16px] leading-7 text-ink">{t.description}</p>}

      {t.steps.length > 0 && (
        <section aria-label="Steps" className="rounded-card border border-stone bg-white">
          <p className="border-b border-stone/60 px-4 py-3 text-[17px] font-semibold text-maroon">Steps</p>
          <ol>
            {t.steps.map((s, i) => {
              const on = ticked.includes(i);
              return (
                <li key={s} className="border-b border-stone/40 last:border-0">
                  <button type="button" onClick={() => toggle(i)} aria-pressed={on} className="flex min-h-14 w-full items-center gap-3 px-4 py-3 text-left">
                    <span className={cn("grid size-7 shrink-0 place-items-center rounded-full border-2", on ? "border-success bg-success text-white" : "border-stone-deep")}>{on && <Check className="size-4" />}</span>
                    <span className={cn("text-[16px]", on ? "text-ink-muted line-through" : "text-ink")}>{s}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </section>
      )}

      <div className="fixed inset-x-0 bottom-16 z-20 mx-auto max-w-[520px] border-t border-stone bg-white/95 px-4 py-3 backdrop-blur">
        <div className="grid grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1fr)] gap-2">
          <Button
            size="xl"
            className="px-3"
            disabled={done || t.status === "deferred"}
            loading={act.isPending}
            onClick={async () => {
              await act.mutateAsync({ taskId: t.task_id, action: "complete" });
              nav("/associate/tasks");
            }}
          >
            {done ? (
              <>
                <CheckCircle2 /> Done
              </>
            ) : (
              <>
                <Check /> Mark done
              </>
            )}
          </Button>
          <Button size="xl" variant="secondary" onClick={() => setHelpOpen(true)} aria-label="Get help" className="h-auto min-h-14 flex-col gap-0.5 px-1 py-1.5 text-[13px]">
            <Lightbulb className="text-orange" /> Help
          </Button>
          <Button size="xl" variant="secondary" onClick={() => setBlockOpen(true)} disabled={done || t.has_blocker} aria-label="Report blocker" className="h-auto min-h-14 flex-col gap-0.5 px-1 py-1.5 text-[13px]">
            <Hand className="text-red" /> {t.has_blocker ? "Reported" : "Blocked"}
          </Button>
        </div>
      </div>

      <Sheet open={helpOpen} onOpenChange={setHelpOpen} side="bottom" title="Get help" description={`LumiX · your live plan and approved procedures · ${t.title}`}>
        <div className="p-5 pb-8">
          <TaskHelpPanel taskId={t.task_id} large />
        </div>
      </Sheet>
      <BlockerSheet task={t} open={blockOpen} onOpenChange={setBlockOpen} />
    </div>
  );
}

// ---------------------------------------------------------------- Alerts
const NOTE_ICON: Record<NotificationView["kind"], typeof BellRing> = {
  plan_change: RefreshCcw,
  blocker: Hand,
  info_request: MessageCircleQuestion,
  proposal_ready: Lightbulb,
  general: BellRing,
};

export function NotificationsPage() {
  const { data, isLoading, error, refetch } = useNotifications();
  const mark = useMarkNotificationRead();
  const nav = useNavigate();
  const { nowMs } = useLogicalNow();
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const list = (data ?? []).filter((n) => filter === "all" || !n.read);
  return (
    <div className="space-y-4">
      <h1 className="text-[26px] font-light text-ink">Alerts</h1>
      <div className="inline-flex rounded-button border border-stone bg-white p-1" role="group" aria-label="Filter">
        {(["all", "unread"] as const).map((f) => (
          <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)} className={cn("h-11 rounded-[10px] px-5 text-[15px] font-semibold capitalize", filter === f ? "bg-maroon text-white" : "text-ink")}>
            {f}
          </button>
        ))}
      </div>
      {isLoading ? (
        <CardSkeleton lines={2} />
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : list.length === 0 ? (
        <EmptyState icon={BellRing} title={filter === "unread" ? "You are all caught up" : "No alerts yet"} hint="Plan changes and replies from your lead appear here." className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <ul className="space-y-2">
          {list.map((n) => {
            const Icon = NOTE_ICON[n.kind];
            return (
              <li key={n.notification_id}>
                <button
                  type="button"
                  onClick={() => {
                    if (!n.read) mark.mutate(n.notification_id);
                    if (n.task_id) nav(`/associate/tasks/${n.task_id}`);
                  }}
                  className={cn("flex min-h-16 w-full items-start gap-3 rounded-card border px-4 py-3 text-left", n.read ? "border-stone bg-white" : "border-maroon/25 bg-sand")}
                >
                  <span className="grid size-10 shrink-0 place-items-center rounded-full bg-white text-maroon ring-1 ring-stone">
                    <Icon className="size-5" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <span className="text-[16px] font-semibold text-ink">{n.title}</span>
                      {!n.read && <span className="size-2.5 rounded-full bg-red" aria-label="Unread" />}
                    </span>
                    <span className="block text-[15px] text-ink-muted">{n.body}</span>
                    <span className="mt-0.5 block text-[13px] text-ink-muted tabular">{nowMs !== null ? fmtMinutesAgo(n.created_at, nowMs) : fmtTime(n.created_at)}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Report an issue (Phase 3 guided form)
export function ReportIssuePage() {
  const tasks = useTasks();
  const [kind, setKind] = useState("");
  const [taskId, setTaskId] = useState("");
  const nav = useNavigate();
  const open = (tasks.data ?? []).filter((t) => t.status !== "completed");
  return (
    <div className="space-y-4">
      <h1 className="text-[26px] font-light text-ink">Report an issue</h1>
      <p className="text-[16px] text-ink-muted">Tell your lead what is wrong. They see it straight away.</p>
      <RadioCards
        name="Issue type"
        large
        value={kind}
        onValueChange={setKind}
        options={[
          { value: "task", label: "Something is blocking my task", hint: "Report it on the task" },
          { value: "other", label: "Something else in the store", hint: "Safety, a customer, equipment" },
        ]}
      />
      {kind === "task" && (
        <Card tone="white">
          <CardBody className="space-y-3">
            <Label htmlFor="report-task">Which task?</Label>
            <Select id="report-task" value={taskId} onChange={(e) => setTaskId(e.target.value)} className="h-14 text-[17px]">
              <option value="">Choose a task</option>
              {open.map((t) => (
                <option key={t.task_id} value={t.task_id}>
                  {t.title}
                </option>
              ))}
            </Select>
            <Button size="xl" className="w-full" disabled={!taskId} onClick={() => nav(`/associate/tasks/${taskId}`)}>
              Continue on the task
            </Button>
          </CardBody>
        </Card>
      )}
      {kind === "other" && (
        <Card tone="white">
          <CardBody className="space-y-3 text-[16px]">
            <p className="font-semibold text-ink">Tell your lead in person or on the radio for now.</p>
            <p className="text-ink-muted">Reporting store issues that are not tied to a task arrives in a later release.</p>
          </CardBody>
        </Card>
      )}
      <div className="flex items-center gap-3 rounded-card border border-dashed border-stone bg-sand px-4 py-3 text-[15px] text-ink-muted">
        <Camera className="size-5 shrink-0" aria-hidden /> Photos arrive in a later release.
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Provide info
export function ProvideInfoPage() {
  const { data, isLoading } = useNotifications();
  const asks = (data ?? []).filter((n) => n.kind === "info_request");
  return (
    <div className="space-y-4">
      <h1 className="text-[26px] font-light text-ink">Your lead needs information</h1>
      {isLoading ? (
        <CardSkeleton lines={2} />
      ) : asks.length === 0 ? (
        <EmptyState icon={MessageCircleQuestion} title="Nothing to answer" hint="When your lead needs a fact from the floor, the question appears here." className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <ul className="space-y-2">
          {asks.map((n) => (
            <li key={n.notification_id} className="rounded-card border border-stone bg-white px-4 py-3">
              <p className="text-[16px] font-semibold text-ink">{n.title}</p>
              <p className="text-[15px] text-ink-muted">{n.body}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
