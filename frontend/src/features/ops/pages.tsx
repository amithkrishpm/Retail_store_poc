import { ArrowRight, CheckCircle2, CircleAlert, Lightbulb, Lock, ShieldCheck, Truck, Users } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { DataTable } from "@/components/domain/data-table";
import { PageHeader } from "@/components/domain/states";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/misc";
import { Sheet } from "@/components/ui/sheet";
import { useAssistant } from "@/features/assistant/store";
import { useAudit, useInventory, usePickups, useRuleExecutions, useRules, useShipments, useStaff, useTasks } from "@/lib/api/queries";
import type { PickupView, ShipmentView, StaffView, TaskView } from "@/lib/api/types";
import { useLogicalNow } from "@/lib/clock";
import { situationDiagnosisPath } from "@/lib/links";
import { fmtDateTime, fmtDuration, fmtMoney, fmtTime } from "@/lib/format";
import { useSituations } from "@/lib/api/queries";
import { cn } from "@/lib/utils";

const TASK_STATUS: Record<TaskView["status"], { label: string; tone: "risk" | "warn" | "ok" | "info" | "neutral" }> = {
  not_started: { label: "Not started", tone: "neutral" },
  in_progress: { label: "In progress", tone: "info" },
  completed: { label: "Done", tone: "ok" },
  blocked: { label: "Blocked", tone: "risk" },
  deferred: { label: "Deferred", tone: "warn" },
  cancelled: { label: "Cancelled", tone: "neutral" },
};

// ---------------------------------------------------------------- Tasks
export function TasksPage() {
  const q = useTasks();
  const [params] = useSearchParams();
  const [sel, setSel] = useState<TaskView | null>(null);
  const openId = params.get("open");
  useEffect(() => {
    if (!openId || !q.data) return;
    const t = q.data.find((x) => x.task_id === openId);
    if (t) setSel(t);
  }, [openId, q.data]);
  const openDock = useAssistant((s) => s.openDock);
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Store", "Tasks"]} title="Tasks" subtitle="Every task on today's plan, with its original deadline." />
      <DataTable
        label="Tasks"
        rows={q.data}
        loading={q.isLoading}
        error={q.error}
        onRetry={() => void q.refetch()}
        rowKey={(t) => t.task_id}
        search={(t) => `${t.title} ${t.assignees.map((a) => a.display_name).join(" ")} ${t.zone_label}`}
        empty={{ title: "No tasks", hint: "Tasks from the task board appear here." }}
        onRowClick={setSel}
        columns={[
          { key: "title", header: "Task", sort: (t) => t.title, cell: (t) => <span className="font-semibold">{t.title}</span> },
          { key: "who", header: "Assigned", cell: (t) => t.assignees.map((a) => a.display_name).join(", ") || "—" },
          { key: "zone", header: "Zone", hideBelow: "lg", cell: (t) => t.zone_label },
          { key: "when", header: "Planned", sort: (t) => t.planned_start_at ?? "", cell: (t) => <span className="tabular">{t.planned_start_at ? `${fmtTime(t.planned_start_at)}–${fmtTime(t.planned_end_at)}` : "—"}</span> },
          {
            key: "due",
            header: "Original deadline",
            sort: (t) => t.original_due_at,
            cell: (t) => (
              <span className="inline-flex items-center gap-1 tabular">
                <Lock className="size-3 text-ink-muted" aria-hidden /> {fmtTime(t.original_due_at)}
              </span>
            ),
          },
          {
            key: "status",
            header: "Status",
            cell: (t) => (
              <span className="flex flex-wrap gap-1">
                <Chip tone={TASK_STATUS[t.status].tone}>{TASK_STATUS[t.status].label}</Chip>
                {t.has_blocker && (
                  <Chip tone="risk" icon={CircleAlert}>
                    Blocker
                  </Chip>
                )}
              </span>
            ),
          },
          { key: "rev", header: "Rev", hideBelow: "md", cell: (t) => <span className="tabular text-ink-muted">{t.plan_revision}</span> },
        ]}
      />
      <Sheet open={!!sel} onOpenChange={(o) => !o && setSel(null)} title={sel?.title ?? ""} description={sel ? `${sel.zone_label} · ${sel.bucket_label}` : undefined}>
        {sel && (
          <div className="space-y-4 p-5">
            <div className="grid grid-cols-2 gap-3 text-[14px]">
              <Fact label="Original deadline" value={fmtTime(sel.original_due_at)} />
              <Fact label="Planned" value={sel.planned_start_at ? `${fmtTime(sel.planned_start_at)}–${fmtTime(sel.planned_end_at)}` : "—"} />
              <Fact label="Assigned" value={sel.assignees.map((a) => a.display_name).join(", ") || "—"} />
              <Fact label="Plan revision" value={String(sel.plan_revision)} />
            </div>
            {sel.description && <p className="text-[15px] text-ink">{sel.description}</p>}
            {sel.change_note && (
              <div className="rounded-button border border-maroon/20 bg-sand px-3.5 py-3 text-[14px]">
                <p className="font-bold text-maroon">Changed in revision {sel.change_note.revision}</p>
                <p className="text-ink">{sel.change_note.what}</p>
                <p className="text-ink-muted">Why: {sel.change_note.why}</p>
              </div>
            )}
            {sel.blocker_reason && <Chip tone="risk" icon={CircleAlert}>{sel.blocker_reason}</Chip>}
            <Button
              variant="secondary"
              className="w-full"
              onClick={() => {
                const t = sel;
                setSel(null);
                openDock({ question: `What should I know about task ${t.title}?` });
              }}
            >
              <Lightbulb className="text-orange" /> Ask LumiX about this task
            </Button>
          </div>
        )}
      </Sheet>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-button bg-sand px-3 py-2">
      <p className="text-[11px] font-bold uppercase tracking-[0.05em] text-ink-muted">{label}</p>
      <p className="font-semibold text-ink tabular">{value}</p>
    </div>
  );
}

// ---------------------------------------------------------------- Staff
function AvailabilityBar({ s }: { s: StaffView }) {
  const pct = s.available_minutes ? Math.min(100, Math.round((s.booked_minutes / s.available_minutes) * 100)) : 0;
  const over = s.booked_minutes > s.available_minutes;
  return (
    <div className="min-w-[140px]">
      <div className="h-2 overflow-hidden rounded-chip bg-sand-deep" role="meter" aria-valuemin={0} aria-valuemax={s.available_minutes} aria-valuenow={s.booked_minutes} aria-label={`${s.booked_minutes} of ${s.available_minutes} minutes booked`}>
        <div className={cn("h-full rounded-chip", over ? "bg-red" : pct > 85 ? "bg-orange" : "bg-success")} style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-1 text-[12px] text-ink-muted tabular">
        {s.booked_minutes} / {s.available_minutes} min booked
      </p>
    </div>
  );
}

export function StaffPage() {
  const q = useStaff();
  const [params] = useSearchParams();
  const [sel, setSel] = useState<StaffView | null>(null);
  const openId = params.get("open");
  useEffect(() => {
    if (!openId || !q.data) return;
    const row = q.data.find((x) => x.employee_id === openId);
    if (row) setSel(row);
  }, [openId, q.data]);
  const { nowMs } = useLogicalNow();
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Store", "Staff"]} title="Staff" subtitle="Who is on shift, their skills and how much of their time is booked." />
      <DataTable
        label="Staff"
        rows={q.data}
        loading={q.isLoading}
        error={q.error}
        onRetry={() => void q.refetch()}
        rowKey={(s) => s.employee_id}
        search={(s) => `${s.display_name} ${s.role_label} ${s.skills.map((k) => k.name).join(" ")}`}
        empty={{ title: "No one on the roster", hint: "Roster data appears here." }}
        onRowClick={setSel}
        columns={[
          {
            key: "name",
            header: "Person",
            sort: (s) => s.display_name,
            cell: (s) => (
              <span>
                <span className="block font-semibold">{s.display_name}</span>
                <span className="text-[12px] font-bold uppercase tracking-[0.04em] text-maroon">{s.role_label}</span>
              </span>
            ),
          },
          {
            key: "shift",
            header: "Shift",
            cell: (s) => (
              <span className="tabular">
                {fmtTime(s.shift_start)}–{fmtTime(s.shift_end)}
                {s.break_start && <span className="block text-[12px] text-ink-muted">Break {fmtTime(s.break_start)}–{fmtTime(s.break_end)}</span>}
              </span>
            ),
          },
          {
            key: "now",
            header: "Now",
            cell: (s) =>
              s.called_out ? (
                <Chip tone="warn">Called out</Chip>
              ) : s.on_shift_now ? (
                <Chip tone="ok">On shift</Chip>
              ) : (
                <Chip tone="neutral">Off shift</Chip>
              ),
          },
          {
            key: "skills",
            header: "Skills",
            hideBelow: "lg",
            cell: (s) => (
              <span className="flex flex-wrap gap-1">
                {s.skills.map((k) => {
                  const expired = k.cert_expires && nowMs !== null && new Date(k.cert_expires).getTime() < nowMs;
                  return (
                    <Chip key={k.code} tone={expired ? "risk" : "neutral"} title={k.cert_expires ? `Certification ${expired ? "expired" : "expires"} ${k.cert_expires.slice(0, 10)}` : undefined}>
                      {k.name} · {k.proficiency}
                      {expired ? " · expired" : ""}
                    </Chip>
                  );
                })}
              </span>
            ),
          },
          { key: "booked", header: "Time booked", sort: (s) => s.booked_minutes / Math.max(1, s.available_minutes), cell: (s) => <AvailabilityBar s={s} /> },
          { key: "task", header: "Current / next task", hideBelow: "md", cell: (s) => s.current_task ?? <span className="text-ink-muted">—</span> },
        ]}
      />
      <Sheet open={!!sel} onOpenChange={(o) => !o && setSel(null)} title={sel?.display_name ?? ""} description={sel?.role_label}>
        {sel && (
          <div className="space-y-3 p-5 text-[14px]">
            <Fact label="Shift" value={`${fmtTime(sel.shift_start)}–${fmtTime(sel.shift_end)}`} />
            <Fact label="Current task" value={sel.current_task ?? "—"} />
            <Button variant="secondary" className="w-full" asChild>
              <Link to="/lead/tasks">View tasks</Link>
            </Button>
          </div>
        )}
      </Sheet>
    </div>
  );
}

// ---------------------------------------------------------------- Inbound
export function InboundPage() {
  const q = useShipments();
  const sits = useSituations();
  const [params] = useSearchParams();
  const [sel, setSel] = useState<ShipmentView | null>(null);
  const openDock = useAssistant((s) => s.openDock);
  const openId = params.get("open");
  const linkedSit = sits.data?.find((s) => s.impact_rank >= 0);
  const { nowMs } = useLogicalNow();
  const lateMin = (s: ShipmentView): number => {
    if (!s.expected_at) return 0;
    const exp = new Date(s.expected_at).getTime();
    const ref = s.arrived_at ? new Date(s.arrived_at).getTime() : nowMs;
    return ref === null ? 0 : Math.max(0, Math.round((ref - exp) / 60000));
  };
  const lateRows = (q.data ?? []).filter((s) => lateMin(s) > 0 && s.processing_status !== "complete").sort((a, b) => lateMin(b) - lateMin(a));
  const worst = lateRows[0];
  useEffect(() => {
    if (!openId || !q.data) return;
    const row = q.data.find((x) => x.shipment_id === openId);
    if (row) setSel(row);
  }, [openId, q.data]);
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Store", "Inbound"]} title="Inbound" subtitle="Expected and arrived shipments from the receiving system." />
      {worst && (
        <div className="relative overflow-hidden rounded-card bg-gradient-red-maroon p-5 text-white shadow-raised" role="status">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex min-w-0 items-center gap-4">
              <span className="relative grid size-12 shrink-0 place-items-center rounded-full bg-white/15">
                {!worst.arrived_at && <span className="absolute inset-0 animate-ping rounded-full bg-white/20 motion-reduce:hidden" aria-hidden />}
                <Truck className="relative size-6" aria-hidden />
              </span>
              <div className="min-w-0">
                <p className="text-[13px] font-semibold uppercase tracking-wide text-white/80">{worst.arrived_at ? "Late truck" : "Truck overdue, not arrived yet"}</p>
                <p className="text-[24px] font-semibold leading-8">
                  {worst.carrier} is {fmtDuration(lateMin(worst))} late
                </p>
                <p className="text-[14px] text-white/85">
                  {worst.shipment_id} · expected {fmtTime(worst.expected_at)}
                  {worst.arrived_at ? ` · arrived ${fmtTime(worst.arrived_at)}` : ""}
                </p>
              </div>
            </div>
            {linkedSit ? (
              <Button variant="inverse" size="lg" asChild>
                <Link to={situationDiagnosisPath(linkedSit.situation_id)}>
                  See what is wrong <ArrowRight />
                </Link>
              </Button>
            ) : (
              <Button variant="inverse" size="lg" onClick={() => openDock({ question: `Which shipment is late and what could it affect?` })}>
                <Lightbulb className="text-orange" /> Ask LumiX what this means
              </Button>
            )}
          </div>
        </div>
      )}
      <DataTable
        rowClassName={(s) => (lateMin(s) > 0 && s.processing_status !== "complete" ? "bg-red-tint/70" : undefined)}
        label="Shipments"
        rows={q.data}
        loading={q.isLoading}
        error={q.error}
        onRetry={() => void q.refetch()}
        rowKey={(s) => s.shipment_id}
        search={(s) => `${s.shipment_id} ${s.carrier} ${s.status}`}
        empty={{ title: "No shipments", hint: "Shipments from the receiving system appear here." }}
        onRowClick={setSel}
        columns={[
          { key: "id", header: "Shipment", sort: (s) => s.shipment_id, cell: (s) => <span className="font-semibold tabular">{s.shipment_id}</span> },
          { key: "carrier", header: "Carrier", hideBelow: "md", cell: (s) => s.carrier },
          { key: "exp", header: "Expected", sort: (s) => s.expected_at ?? "", cell: (s) => <span className="tabular">{fmtTime(s.expected_at)}</span> },
          {
            key: "arr",
            header: "Arrived",
            cell: (s) => {
              const late = s.arrived_at && s.expected_at ? Math.round((new Date(s.arrived_at).getTime() - new Date(s.expected_at).getTime()) / 60000) : null;
              return (
                <span className="tabular">
                  {fmtTime(s.arrived_at)}
                  {late !== null && late > 0 && <span className="ml-2 text-[12px] font-bold text-red">+{fmtDuration(late)}</span>}
                </span>
              );
            },
          },
          { key: "dock", header: "Dock", cell: (s) => s.dock ?? "—" },
          { key: "vol", header: "Cases / units", hideBelow: "lg", cell: (s) => <span className="tabular">{s.cases} / {s.units}</span> },
          { key: "status", header: "Status", cell: (s) => <Chip tone={s.processing_status === "complete" ? "ok" : s.processing_status === "pending" ? "warn" : lateMin(s) > 0 ? "risk" : "info"}>{s.processing_status}</Chip> },
        ]}
      />
      <Sheet open={!!sel} onOpenChange={(o) => !o && setSel(null)} title={sel?.shipment_id ?? "Shipment"} description={sel?.carrier}>
        {sel && (
          <div className="space-y-3 p-5">
            <div className="grid grid-cols-2 gap-3 text-[14px]">
              <Fact label="Expected" value={fmtTime(sel.expected_at)} />
              <Fact label="Arrived" value={fmtTime(sel.arrived_at)} />
              <Fact label="Dock" value={sel.dock ?? "—"} />
              <Fact label="Status" value={sel.processing_status} />
            </div>
            {linkedSit && (
              <Button className="w-full" asChild>
                <Link to={situationDiagnosisPath(linkedSit.situation_id)}>View situation</Link>
              </Button>
            )}
          </div>
        )}
      </Sheet>
    </div>
  );
}

// ---------------------------------------------------------------- Inventory + pickups
function pickupRiskSort(a: PickupView, b: PickupView) {
  if (a.at_risk !== b.at_risk) return a.at_risk ? -1 : 1;
  return 0;
}

export function InventoryPage() {
  const inv = useInventory();
  const pu = usePickups();
  const sits = useSituations();
  const [params] = useSearchParams();
  const [selPickup, setSelPickup] = useState<PickupView | null>(null);
  const riskOnly = params.get("risk") === "1";
  const pickupOpen = params.get("pickup");
  const openSit = sits.data?.find((s) => s.impact_rank >= 0);
  const pickupRows = useMemo(() => {
    const rows = pu.data ?? [];
    return riskOnly ? rows.filter((p) => p.at_risk) : rows;
  }, [pu.data, riskOnly]);
  useEffect(() => {
    if (!pickupOpen || !pu.data) return;
    const row = pu.data.find((p) => p.order_id === pickupOpen || p.task_id === pickupOpen);
    if (row) setSelPickup(row);
  }, [pickupOpen, pu.data]);
  const exposure = (pu.data ?? []).filter((p) => p.at_risk).reduce((a, p) => a + p.exposure, 0);
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Store", "Inventory"]} title="Inventory and pickups" subtitle="Stock on hand and customer pickup orders with their promise times." />
      <Tabs defaultValue="pickups">
        <TabsList>
          <TabsTrigger value="pickups">Pickups</TabsTrigger>
          <TabsTrigger value="inventory">Inventory</TabsTrigger>
        </TabsList>
        <TabsContent value="pickups" className="space-y-4 pt-5">
          {pu.isError && (
            <Card tone="white" className="border-amber/40 bg-amber-tint px-5 py-4">
              <p className="font-semibold text-ink">Could not load pickups.</p>
              <Button variant="secondary" size="sm" className="mt-2" onClick={() => void pu.refetch()}>
                Retry connection
              </Button>
            </Card>
          )}
          {riskOnly && (
            <p className="text-[14px] font-semibold text-maroon">Showing pickups at risk only. <Link to="/lead/inventory" className="underline">Show all</Link></p>
          )}
          <Card tone="white" className="flex flex-wrap items-center gap-6 px-5 py-4">
            <div>
              <p className="text-[12px] font-bold uppercase tracking-[0.05em] text-ink-muted">Exposure at risk</p>
              <p className="text-[28px] font-bold text-ink tabular">{fmtMoney(exposure)}</p>
            </div>
            <p className="max-w-md text-[13px] text-ink-muted">Order value tied to pickups that may miss their promise time. This is exposure, not lost revenue.</p>
          </Card>
          <DataTable
            label="Pickups"
            rows={pickupRows}
            loading={pu.isLoading}
            error={pu.isError ? null : pu.error}
            onRetry={() => void pu.refetch()}
            rowKey={(p) => p.order_id}
            tieBreakSort={pickupRiskSort}
            onRowClick={setSelPickup}
            search={(p) => `${p.order_name} ${p.status} ${p.product_line ?? ""}`}
            empty={{ title: "No pickup orders", hint: "Orders from the order system appear here." }}
            columns={[
              {
                key: "order",
                header: "Order",
                sort: (p) => p.order_name,
                cell: (p) => (
                  <span className={cn("font-semibold tabular", p.at_risk && "text-maroon")}>
                    {p.order_name}
                    {p.product_line && <span className="mt-0.5 block text-[12px] font-normal text-ink-muted">{p.product_line}</span>}
                  </span>
                ),
              },
              {
                key: "promise",
                header: "Promise time",
                sort: (p) => p.promise_at,
                cell: (p) => (
                  <span className="inline-flex items-center gap-1 tabular">
                    <Lock className="size-3 text-ink-muted" aria-hidden /> {fmtTime(p.promise_at)}
                  </span>
                ),
              },
              { key: "status", header: "Status", cell: (p) => p.status },
              { key: "exposure", header: "Exposure", sort: (p) => p.exposure, cell: (p) => <span className="tabular">{fmtMoney(p.exposure)}</span> },
              {
                key: "risk",
                header: "Risk",
                cell: (p) =>
                  p.at_risk ? (
                    <Chip tone="risk" icon={CircleAlert}>
                      At risk
                    </Chip>
                  ) : (
                    <Chip tone="ok" icon={CheckCircle2}>
                      On track
                    </Chip>
                  ),
              },
            ]}
          />
          <Sheet
            open={!!selPickup}
            onOpenChange={(o) => !o && setSelPickup(null)}
            title={selPickup?.order_name ?? "Pickup order"}
            description={selPickup?.product_line ?? (selPickup?.at_risk ? "At risk" : "On track")}
          >
            {selPickup && (
              <div className="space-y-4 p-5">
                {selPickup.at_risk ? (
                  <div className="rounded-button border border-maroon/25 bg-maroon/5 px-3.5 py-3 text-[14px]">
                    <p className="font-bold text-maroon">At risk — may miss promise time</p>
                    <p className="mt-1 text-ink">{selPickup.risk_reason ?? "No free picker is available before the customer promise time."}</p>
                  </div>
                ) : (
                  <Chip tone="ok" icon={CheckCircle2}>
                    On track for promise time
                  </Chip>
                )}
                <div className="grid grid-cols-2 gap-3 text-[14px]">
                  <div className="col-span-2">
                    <Fact label="Product" value={selPickup.product_line ?? "—"} />
                    {selPickup.variant_line && <p className="mt-1 text-[13px] text-ink-muted">{selPickup.variant_line}</p>}
                  </div>
                  {selPickup.substitute_product_line && (
                    <div className="col-span-2 rounded-button border border-ink/10 bg-paper-2 px-3 py-2.5">
                      <p className="text-[12px] font-semibold uppercase tracking-wide text-ink-muted">If item not found</p>
                      <p className="mt-1 text-[14px] text-ink">Offer substitute: {selPickup.substitute_product_line}</p>
                      {selPickup.substitute_sku && <p className="mt-0.5 text-[13px] text-ink-muted">SKU {selPickup.substitute_sku}</p>}
                    </div>
                  )}
                  <Fact label="Promise time" value={fmtTime(selPickup.promise_at)} />
                  <Fact label="Exposure" value={fmtMoney(selPickup.exposure)} />
                  <Fact label="Order status" value={selPickup.status} />
                  <Fact label="Assigned picker" value={selPickup.assignee_name ?? "—"} />
                </div>
                {selPickup.task_description && (
                  <p className="text-[14px] leading-relaxed text-ink-muted">{selPickup.task_description}</p>
                )}
                {openSit?.current_proposal_id && (
                  <Button variant="secondary" className="w-full" asChild>
                    <Link to={`/lead/proposals/${openSit.current_proposal_id}`} onClick={() => setSelPickup(null)}>
                      View plan
                    </Link>
                  </Button>
                )}
                {openSit && (
                  <Button className="w-full" asChild>
                    <Link to={situationDiagnosisPath(openSit.situation_id, "why")} onClick={() => setSelPickup(null)}>
                      View situation
                    </Link>
                  </Button>
                )}
              </div>
            )}
          </Sheet>
        </TabsContent>
        <TabsContent value="inventory" className="pt-5">
          <DataTable
            label="Inventory"
            rows={inv.data}
            loading={inv.isLoading}
            error={inv.error}
            onRetry={() => void inv.refetch()}
            rowKey={(i) => i.sku}
            search={(i) => `${i.sku} ${i.title} ${i.department}`}
            empty={{ title: "No inventory", hint: "Stock positions appear here." }}
            columns={[
              { key: "sku", header: "SKU", sort: (i) => i.sku, cell: (i) => <span className="tabular">{i.sku}</span> },
              { key: "title", header: "Item", sort: (i) => i.title, cell: (i) => <span className="font-semibold">{i.title}</span> },
              { key: "dept", header: "Department", hideBelow: "md", cell: (i) => i.department },
              { key: "zone", header: "Zone", hideBelow: "lg", cell: (i) => i.zone_label },
              { key: "oh", header: "On hand", sort: (i) => i.on_hand, cell: (i) => <span className="tabular">{i.on_hand}</span> },
              { key: "res", header: "Reserved", cell: (i) => <span className="tabular">{i.reserved}</span> },
              { key: "av", header: "Available", sort: (i) => i.available, cell: (i) => <span className={cn("font-semibold tabular", i.available <= 0 && "text-red")}>{i.available}</span> },
            ]}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}

// ---------------------------------------------------------------- Rules
export function RulesPage() {
  const rules = useRules();
  const ex = useRuleExecutions();
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Store", "Rules"]} title="Rules" subtitle="Store policies the engine must follow. Hard rules can never be broken by a plan." />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(rules.data ?? []).map((r) => (
          <Card key={r.rule_id} tone="white">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-[16px]">
                <ShieldCheck className="size-4" aria-hidden /> {r.rule_name}
              </CardTitle>
              <Chip tone={r.hard ? "brand" : "neutral"}>{r.hard ? "Hard" : "Soft"}</Chip>
            </CardHeader>
            <CardBody className="pt-0 text-[14px] text-ink-muted">
              {r.description}
              <p className="mt-2 text-[12px] font-semibold tabular">
                {r.rule_id} · policy {r.policy_version}
              </p>
            </CardBody>
          </Card>
        ))}
      </div>
      <h2 className="pt-2 text-[22px] font-semibold text-maroon">Execution log</h2>
      <DataTable
        label="Rule executions"
        rows={ex.data}
        loading={ex.isLoading}
        error={ex.error}
        onRetry={() => void ex.refetch()}
        rowKey={(e) => e.execution_id}
        empty={{ title: "No rule checks yet", hint: "Each proposal records which rules fired and why." }}
        expand={(e) => (
          <div className="grid gap-3 rounded-button border border-stone bg-white p-4 text-[13px] md:grid-cols-2">
            <div>
              <p className="font-bold text-ink-muted">Inputs</p>
              <p className="text-ink">{e.inputs}</p>
            </div>
            <div>
              <p className="font-bold text-ink-muted">Outcome</p>
              <p className="text-ink">{e.outcome}</p>
            </div>
          </div>
        )}
        columns={[
          { key: "at", header: "Time", cell: (e) => <span className="tabular">{fmtTime(e.at)}</span> },
          { key: "rule", header: "Rule", cell: (e) => <span className="font-semibold">{e.rule_name}</span> },
          { key: "fired", header: "Result", cell: (e) => (e.fired ? <Chip tone="warn">Fired</Chip> : <Chip tone="ok">Passed</Chip>) },
          { key: "outcome", header: "Outcome", hideBelow: "lg", cell: (e) => <span className="line-clamp-1">{e.outcome}</span> },
          { key: "prop", header: "Proposal", hideBelow: "md", cell: (e) => <span className="tabular text-ink-muted">{e.proposal_id}</span> },
          { key: "appr", header: "Decision", cell: (e) => (e.approved === null ? <span className="text-ink-muted">Pending</span> : e.approved ? "Approved" : "Not approved") },
        ]}
      />
    </div>
  );
}

// ---------------------------------------------------------------- Audit
function Json({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="text-ink-muted">—</span>;
  return <pre className="scrollbar-thin max-h-64 overflow-auto whitespace-pre-wrap rounded-button bg-sand p-3 text-[12px] leading-5 text-ink">{JSON.stringify(value, null, 2)}</pre>;
}

export function AuditPage() {
  const q = useAudit();
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Store", "Audit"]} title="Audit trail" subtitle="Every decision and change, who made it and when. Append-only." />
      <DataTable
        label="Audit trail"
        rows={q.data}
        loading={q.isLoading}
        error={q.error}
        onRetry={() => void q.refetch()}
        rowKey={(a) => a.audit_id}
        search={(a) => `${a.actor} ${a.action} ${a.entity} ${a.entity_id}`}
        empty={{ title: "No audit entries yet", hint: "Approvals, rejections and plan changes are recorded here." }}
        expand={(a) => (
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <p className="mb-1 text-[12px] font-bold uppercase tracking-[0.05em] text-ink-muted">Before</p>
              <Json value={a.before} />
            </div>
            <div>
              <p className="mb-1 text-[12px] font-bold uppercase tracking-[0.05em] text-ink-muted">After</p>
              <Json value={a.after} />
            </div>
            <p className="text-[12px] text-ink-muted md:col-span-2">
              Request ID <span className="tabular">{a.request_id}</span> · recorded {fmtDateTime(a.wall_at)} (wall clock)
            </p>
          </div>
        )}
        columns={[
          { key: "at", header: "Scenario time", sort: (a) => a.at, cell: (a) => <span className="tabular">{fmtTime(a.at)}</span> },
          {
            key: "actor",
            header: "Who",
            cell: (a) => (
              <span className="inline-flex items-center gap-1.5">
                <Users className="size-3.5 text-ink-muted" aria-hidden /> {a.actor}
              </span>
            ),
          },
          { key: "action", header: "Action", cell: (a) => <span className="font-semibold">{a.action.replace(/_/g, " ")}</span> },
          { key: "entity", header: "Entity", hideBelow: "md", cell: (a) => <span className="tabular text-ink-muted">{a.entity} {a.entity_id}</span> },
        ]}
      />
    </div>
  );
}
