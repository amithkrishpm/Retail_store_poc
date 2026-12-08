/**
 * Stand-in for the backend engine (P1.W3/W5/W6) so the UI can be demonstrated end to end.
 * It derives the situation and the alternatives from the snapshot data; nothing here is used by
 * the live backend. Golden-case semantics follow the plan: a double-booked assignee's pickups
 * are counted as not covered in the do-nothing baseline (6 of 8).
 */
import type {
  Alternative,
  Citation,
  DiffRow,
  EvidenceRef,
  ImpactRow,
  Modification,
  PersonRef,
  ValidationIssue,
} from "@/lib/api/types";
import { fmtMoney, fmtTime } from "@/lib/format";
import { type MockState, type Scenario, SCENARIOS, type SnapTask, logicalMs, logicalNow, nextId } from "./db";

const MIN = 60_000;
const ms = (iso: string | null | undefined) => (iso ? new Date(iso).getTime() : 0);
const iso = (t: number) => new Date(t).toISOString();

export const scenarioById = (id: string): Scenario | undefined => SCENARIOS.scenarios.find((x) => x.scenario_id === id);

export function employee(s: MockState, id: string) {
  return s.snapshot.employees.find((e) => e.employee_id === id);
}
export function person(s: MockState, id: string | null | undefined): PersonRef | null {
  if (!id) return null;
  return { employee_id: id, display_name: employee(s, id)?.display_name ?? id };
}
export function zoneLabel(s: MockState, id: string | null | undefined) {
  return s.snapshot.zones.find((z) => z.zone_id === id)?.zone_name ?? id ?? "—";
}
export function rosterOf(s: MockState, id: string) {
  return s.snapshot.roster.find((r) => r.employee_id === id);
}
export function hasSkill(s: MockState, id: string, code: string, min = 3) {
  return s.snapshot.skills.some((k) => k.employee_id === id && k.skill_code === code && k.proficiency >= min);
}
export function task(s: MockState, id: string): SnapTask | undefined {
  return s.tasks.find((t) => t.task_id === id);
}
export function taskAssignees(s: MockState, t: SnapTask): string[] {
  const extra = s.snapshot.task_assignments.filter((a) => a.task_id === t.task_id).map((a) => a.employee_id);
  return Array.from(new Set([t.assigned_to, ...extra].filter((x): x is string => !!x)));
}
function assigneeWindow(s: MockState, t: SnapTask, eid: string): [number, number] {
  const row = s.snapshot.task_assignments.find((a) => a.task_id === t.task_id && a.employee_id === eid);
  if (row?.planned_start_at && row.planned_end_at) return [ms(row.planned_start_at), ms(row.planned_end_at)];
  return [ms(t.planned_start_at), ms(t.planned_end_at)];
}
export function onShiftAt(s: MockState, id: string, at: number) {
  const r = rosterOf(s, id);
  if (!r || r.status === "called_out") return false;
  return ms(r.planned_start) <= at && at < ms(r.planned_end);
}
const overlaps = (a0: number, a1: number, b0: number, b1: number) => a0 < b1 && b0 < a1;

function syncAssignmentWindow(s: MockState, taskId: string, employeeId: string | null, start: string, end: string) {
  if (!employeeId) return;
  const row = s.snapshot.task_assignments.find((a) => a.task_id === taskId && a.employee_id === employeeId);
  if (row) {
    row.planned_start_at = start;
    row.planned_end_at = end;
  }
}

export function anchorDockToLateArrival(s: MockState, dock: SnapTask, arrivedAt: string) {
  let duration = ms(dock.planned_end_at) - ms(dock.planned_start_at);
  if (duration <= 0) duration = 30 * MIN;
  const start = ms(arrivedAt);
  const end = start + duration;
  dock.planned_start_at = iso(start);
  dock.planned_end_at = iso(end);
  dock.status = "in_progress";
  for (const eid of taskAssignees(s, dock)) syncAssignmentWindow(s, dock.task_id, eid, dock.planned_start_at, dock.planned_end_at);
}

function isDockTask(sc: Scenario, t: SnapTask | null | undefined) {
  return !!t && t.task_id === sc.trigger.task_id;
}

function employeeBusyDuring(s: MockState, eid: string, windowStart: number, windowEnd: number, ignoreTaskId?: string) {
  for (const t of s.tasks) {
    if (t.status === "completed" || t.task_id === ignoreTaskId) continue;
    if (!taskAssignees(s, t).includes(eid)) continue;
    const [a0, a1] = assigneeWindow(s, t, eid);
    if (a1 > a0 && overlaps(windowStart, windowEnd, a0, a1)) return true;
  }
  return false;
}

function backupPickerForAtRisk(s: MockState, a: Analysis, atMs: number): string | null {
  for (const e of s.snapshot.employees) {
    const eid = e.employee_id;
    if (a.crew.includes(eid) || e.role === "store_manager" || e.role === "shift_lead") continue;
    if (!onShiftAt(s, eid, atMs) || !hasSkill(s, eid, "PICKUP")) continue;
    let blocked = false;
    for (const p of a.atRisk) {
      let [w0, w1] = assigneeWindow(s, p, a.conflictPerson ?? p.assigned_to ?? "");
      if (w1 <= w0) [w0, w1] = assigneeWindow(s, p, p.assigned_to ?? "");
      if (employeeBusyDuring(s, eid, w0, w1)) {
        blocked = true;
        break;
      }
    }
    if (!blocked) return eid;
  }
  return null;
}

export function ruleName(s: MockState, id: string) {
  return s.snapshot.rules.find((r) => r.rule_id === id)?.rule_name ?? id;
}

export function citation(s: MockState, sectionId: string, excerptChars = 160): Citation | null {
  const sec = s.snapshot.sop_sections.find((x) => x.section_id === sectionId);
  if (!sec) return null;
  const doc = s.snapshot.sop_documents.find((d) => d.version_id === sec.version_id);
  return {
    section_id: sec.section_id,
    version_id: sec.version_id,
    sop_title: doc?.title ?? sec.sop_id,
    version_label: sec.version_id.split("@")[1] ?? "",
    section_anchor: sec.section_anchor,
    section_title: sec.section_title,
    excerpt: sec.body_text.length > excerptChars ? `${sec.body_text.slice(0, excerptChars).trim()}…` : sec.body_text,
  };
}

export function feedLabel(source: string) {
  return (SCENARIOS.feed_labels as Record<string, string>)[source] ?? source;
}

export function evidenceRefs(s: MockState): EvidenceRef[] {
  return s.heartbeats.map((h) => ({
    ref_id: `EV-${h.source_system}`,
    label: `${feedLabel(h.source_system)} snapshot`,
    source_system: h.source_system,
    source_label: feedLabel(h.source_system),
    observed_at: h.last_observed_at,
  }));
}

export function staleFeeds(s: MockState): string[] {
  const now = logicalMs(s);
  return s.heartbeats
    .filter((h) => now - ms(h.last_observed_at) > h.freshness_threshold_minutes * MIN)
    .map((h) => feedLabel(h.source_system));
}

// ---------------------------------------------------------------------------------------------
// Analysis of the inbound-delay scenario from data
// ---------------------------------------------------------------------------------------------

export interface Analysis {
  scenario: Scenario;
  dock: SnapTask;
  crew: string[];
  pickups: SnapTask[];
  atRisk: SnapTask[];
  conflictTask: SnapTask | null;
  conflictPerson: string | null;
  manager: string | null;
  protectedHelper: string | null;
  exposure: number;
  dueAt: string;
  lateMinutes: number;
}

export function analyse(s: MockState, sc: Scenario): Analysis | null {
  const dock = task(s, sc.trigger.task_id);
  if (!dock) return null;
  const crew = taskAssignees(s, dock);
  const pickups = s.tasks.filter((t) => t.bucket_id === sc.pickup_bucket && t.status !== "completed");
  const atRisk: SnapTask[] = [];
  const seenRisk = new Set<string>();
  let conflictTask: SnapTask | null = null;
  for (const p of pickups) {
    for (const who of taskAssignees(s, p)) {
      const [p0, p1] = assigneeWindow(s, p, who);
      if (p1 <= p0) continue;
      const clashes = s.tasks.filter(
        (o) =>
          o.task_id !== p.task_id &&
          o.bucket_id !== sc.pickup_bucket &&
          o.status !== "completed" &&
          taskAssignees(s, o).includes(who) &&
          overlaps(p0, p1, ...assigneeWindow(s, o, who)),
      );
      const clash = clashes.find((o) => o.task_id === sc.trigger.task_id) ?? clashes[0];
      if (clash && !seenRisk.has(p.task_id)) {
        atRisk.push(p);
        seenRisk.add(p.task_id);
        conflictTask = clash;
      }
    }
  }
  const at = ms(sc.event_at);
  const manager =
    s.snapshot.employees.find((e) => e.role === "store_manager" && onShiftAt(s, e.employee_id, at) && hasSkill(s, e.employee_id, "PICKUP"))
      ?.employee_id ?? null;
  const protectedHelper = crew.find((c) => hasSkill(s, c, "PICKUP")) ?? null;
  const exposure = atRisk.reduce((sum, p) => {
    const order = s.snapshot.pickups.find((o) => String(o.fulfillment_order_id) === p.source_reference_id);
    return sum + (order?.order_total ?? 0);
  }, 0);
  const shipment = s.shipments.find((x) => x.shipment_nbr === sc.trigger.shipment_id);
  const lateMinutes = shipment ? Math.round((at - ms(shipment.expected_receipt_date)) / MIN) : 0;
  return {
    scenario: sc,
    dock,
    crew,
    pickups,
    atRisk,
    conflictTask,
    conflictPerson: atRisk[0]?.assigned_to ?? null,
    manager,
    protectedHelper,
    exposure,
    dueAt: pickups[0]?.due_at ?? sc.event_at,
    lateMinutes,
  };
}

// ---------------------------------------------------------------------------------------------
// Alternatives
// ---------------------------------------------------------------------------------------------

function diff(
  s: MockState,
  t: SnapTask,
  change: DiffRow["change"],
  after: { who?: string | null; start?: number; end?: number },
  reason: string,
  editable = false,
): DiffRow {
  return {
    task_id: t.task_id,
    task_title: t.title,
    change,
    person_before: person(s, t.assigned_to),
    person_after: person(s, after.who === undefined ? t.assigned_to : after.who),
    start_before: t.planned_start_at,
    start_after: after.start !== undefined ? iso(after.start) : t.planned_start_at,
    end_before: t.planned_end_at,
    end_after: after.end !== undefined ? iso(after.end) : t.planned_end_at,
    original_due_at: t.original_due_at,
    reason,
    editable,
  };
}

function impact(
  s: MockState,
  a: Analysis,
  o: { people: string[]; moved: number; reassigned: number; deferred: number; met: number; extraRisk?: string; deadlines: string },
): ImpactRow[] {
  const total = a.pickups.length;
  const baselineMet = total - a.atRisk.length;
  const missing = total - o.met;
  const zones = `Dock ${a.crew.length} of 2 required`;
  return [
    {
      key: "affected_people",
      label: "Affected people",
      before: null,
      after: o.people.length ? `${o.people.length} · ${o.people.map((p) => employee(s, p)?.display_name ?? p).join(", ")}` : "None",
      detail: "People whose published tasks change.",
      gap: null,
      tone: "neutral",
    },
    {
      key: "tasks_changed",
      label: "Tasks moved, deferred, created or cancelled",
      before: null,
      after: `${o.moved} moved up · ${o.reassigned} reassigned · ${o.deferred} deferred · 0 created · 0 cancelled`,
      detail: "Counted from the plan diff.",
      gap: null,
      tone: "neutral",
    },
    {
      key: "deadlines",
      label: "Original vs revised deadlines",
      before: `Pickups ${fmtTime(a.dueAt)}`,
      after: o.deadlines,
      detail: "Original deadlines never change; only planned times move.",
      gap: null,
      tone: "neutral",
    },
    {
      key: "at_risk",
      label: "Deadlines at risk",
      before: String(a.atRisk.length),
      after: String(missing),
      detail: `Pickups that would finish after ${fmtTime(a.dueAt)}.`,
      gap: null,
      tone: missing === 0 ? "ok" : "risk",
    },
    {
      key: "zone_coverage",
      label: "Zone coverage",
      before: zones,
      after: zones,
      detail: "Unloading crew stays protected (RULE-001). Floor coverage minimum met (RULE-003).",
      gap: null,
      tone: "ok",
    },
    {
      key: "dependencies",
      label: "Dependencies",
      before: null,
      after: "None affected",
      detail: "No task dependencies are recorded for these tasks.",
      gap: null,
      tone: "neutral",
    },
    {
      key: "customer_commitments",
      label: "Customer commitments",
      before: `${baselineMet} of ${total} on time`,
      after: `${o.met} of ${total} on time`,
      detail: "Customer pickups promised for today.",
      gap: null,
      tone: o.met === total ? "ok" : "risk",
    },
    {
      key: "breaks_overtime",
      label: "Breaks and overtime",
      before: null,
      after: o.extraRisk ?? "No breaks moved · No overtime",
      detail: "Checked against the roster and RULE-004 / RULE-010.",
      gap: null,
      tone: o.extraRisk ? "warn" : "ok",
    },
    {
      key: "exposure",
      label: "Value at risk (exposure)",
      before: fmtMoney(a.exposure),
      after: fmtMoney(missing === 0 ? 0 : a.exposure),
      detail: "Order value of pickups at risk. This is exposure, not a loss or a saving.",
      gap: null,
      tone: missing === 0 ? "ok" : "risk",
    },
    {
      key: "do_nothing",
      label: "Do-nothing consequence",
      before: null,
      after: `${a.atRisk.length} customers wait past ${fmtTime(a.dueAt)}`,
      detail: `${a.atRisk.length} pickups have no free picker before the deadline.`,
      gap: null,
      tone: "risk",
    },
  ];
}

export function buildAlternatives(s: MockState, a: Analysis, constraints: string[] = []): { list: Alternative[]; recommended: string } {
  const total = a.pickups.length;
  const due = fmtTime(a.dueAt);
  const list: Alternative[] = [];
  const dockEnd = ms(a.dock.planned_end_at);
  const atMs = ms(a.scenario.event_at);
  const backup = a.conflictTask && a.atRisk.length ? backupPickerForAtRisk(s, a, atMs) : null;

  if (a.conflictTask && a.atRisk.length && isDockTask(a.scenario, a.conflictTask) && backup) {
    const backupName = employee(s, backup)?.display_name ?? backup;
    const conflictName = a.conflictPerson ? employee(s, a.conflictPerson)?.display_name ?? a.conflictPerson : "Picker";
    let t0 = ms(a.scenario.event_at);
    const diffs = a.atRisk.map((p) => {
      const d = diff(s, p, "reassigned", { who: backup, start: t0, end: t0 + 4 * MIN }, `${backupName} covers while ${conflictName} stays on the unload crew`, true);
      t0 += 4 * MIN;
      return d;
    });
    list.push({
      alternative_id: "ALT-REASSIGN",
      kind: "recommended",
      name: `Reassign ${a.atRisk.length} pickups to ${backupName}`,
      summary: `The truck arrived ${a.lateMinutes} min late, so unloading runs through ${fmtTime(a.dock.planned_end_at)}. The optimizer keeps ${conflictName} on the unload crew in that window. ${backupName} is free and qualified for pickups.`,
      impact_chips: [
        { label: `${total} of ${total} on time`, tone: "ok" },
        { label: "Dock crew protected", tone: "ok" },
      ],
      methods: ["optimisation", "sop"],
      diffs,
      impact: [],
      reason_codes: [
        { code: "DEADLINE_MET", text: `All ${total} pickups finish before ${due}.` },
        { code: "LATE_TRUCK", text: `Inbound arrived ${a.lateMinutes} min late; unload window shifted to the pickup peak.` },
        { code: "CREW_PROTECTED", text: "Unload crew stays scheduled on the dock until unloading finishes; those hours are not available for pickups." },
      ],
      on_time: { met: total, total },
    });
  }

  if (a.conflictTask && a.conflictPerson && !isDockTask(a.scenario, a.conflictTask)) {
    const c = a.conflictTask;
    const dur = ms(c.planned_end_at) - ms(c.planned_start_at);
    const deferOk = c.is_deferrable && dockEnd + dur <= ms(c.due_at);
    if (deferOk) {
      list.push({
        alternative_id: "ALT-DEFER",
        kind: "recommended",
        name: `Defer ${c.title.toLowerCase()} until ${fmtTime(iso(dockEnd))}`,
        summary: `${employee(s, a.conflictPerson)?.display_name} picks the ${a.atRisk.length} open orders first; the deferrable task still finishes before its ${fmtTime(c.due_at)} deadline.`,
        impact_chips: [
          { label: `${total} of ${total} on time`, tone: "ok" },
          { label: "1 person affected", tone: "neutral" },
          { label: "Dock crew protected", tone: "ok" },
        ],
        methods: ["optimisation", "sop"],
        diffs: [
          ...a.atRisk.map((p) =>
            diff(s, p, "moved_up", {}, `Picked before ${c.title.toLowerCase()} instead of competing with it`, true),
          ),
          diff(s, c, "deferred", { start: dockEnd, end: dockEnd + dur }, `Deferrable; still finishes before ${fmtTime(c.due_at)}`),
        ],
        impact: [],
        reason_codes: [
          { code: "DEADLINE_MET", text: `All ${total} pickups finish before ${due}.` },
          { code: "DEFERRABLE_TASK", text: `${c.title} is marked deferrable and keeps its ${fmtTime(c.due_at)} deadline.` },
          { code: "CREW_PROTECTED", text: "Unload crew remains on the dock in the optimized schedule." },
        ],
        on_time: { met: total, total },
      });
      list[list.length - 1]!.impact = impact(s, a, {
        people: [a.conflictPerson],
        moved: a.atRisk.length,
        reassigned: 0,
        deferred: 1,
        met: total,
        deadlines: `Pickups ${due} (unchanged) · Restock ${fmtTime(c.due_at)} (unchanged)`,
      });
    }
  }

  if (a.manager && !list.some((x) => x.alternative_id === "ALT-REASSIGN" && x.kind === "recommended")) {
    const mgr = a.manager;
    let t0 = ms(a.scenario.event_at);
    const diffs = a.atRisk.map((p) => {
      const d = diff(s, p, "reassigned", { who: mgr, start: t0, end: t0 + 4 * MIN }, "The Store Manager is on shift and qualified for pickups", true);
      t0 += 4 * MIN;
      return d;
    });
    list.push({
      alternative_id: "ALT-MANAGER",
      kind: "feasible",
      name: `${employee(s, mgr)?.display_name} covers the ${a.atRisk.length} open pickups`,
      summary: "Nothing is deferred, but the Store Manager is pulled onto the floor during the 14:00 shift change.",
      impact_chips: [
        { label: `${total} of ${total} on time`, tone: "ok" },
        { label: "Uses Store Manager time", tone: "warn" },
        { label: "Nothing deferred", tone: "neutral" },
      ],
      methods: ["rules", "optimisation"],
      diffs,
      impact: impact(s, a, {
        people: [mgr, ...(a.conflictPerson ? [a.conflictPerson] : [])],
        moved: 0,
        reassigned: a.atRisk.length,
        deferred: 0,
        met: total,
        extraRisk: "Store Manager on the floor 13:55–14:03 during shift change",
        deadlines: `Pickups ${due} (unchanged)`,
      }),
      reason_codes: [
        { code: "DEADLINE_MET", text: `All ${total} pickups finish before ${due}.` },
        { code: "MANAGER_TIME", text: "Uses the Store Manager’s time during the shift change (soft)." },
      ],
      on_time: { met: total, total },
    });
  }

  list.push({
    alternative_id: "ALT-BASELINE",
    kind: "baseline",
    name: "If we do nothing",
    summary: `${a.atRisk.length} pickups have no free picker before ${due}; ${a.atRisk.length} customers wait.`,
    impact_chips: [
      { label: `${total - a.atRisk.length} of ${total} on time`, tone: "risk" },
      { label: `${fmtMoney(a.exposure)} exposure`, tone: "risk" },
    ],
    methods: ["rules"],
    diffs: [],
    impact: impact(s, a, { people: [], moved: 0, reassigned: 0, deferred: 0, met: total - a.atRisk.length, deadlines: `Pickups ${due} (unchanged)` }),
    reason_codes: [
      {
        code: "LATE_TRUCK_DOCK",
        text: `${employee(s, a.conflictPerson ?? "")?.display_name ?? "An associate"} is on the unloading crew through ${fmtTime(a.dock.planned_end_at)} while pickups are due.`,
      },
    ],
    on_time: { met: total - a.atRisk.length, total },
  });

  if (a.protectedHelper) {
    list.push({
      alternative_id: "ALT-DOCK",
      kind: "infeasible",
      name: `Borrow ${employee(s, a.protectedHelper)?.display_name} from the dock`,
      summary: "Would leave one unloader at the dock during powered unloading.",
      impact_chips: [{ label: "Breaks a hard rule", tone: "risk" }],
      methods: ["rules"],
      diffs: [],
      impact: [],
      reason_codes: [
        { code: "RULE-001", text: "Minimum unloading crew not met: two qualified unloaders must stay at the dock until unloading ends." },
      ],
      on_time: { met: total, total },
    });
  }

  let recommended = list.find((x) => x.kind === "recommended")?.alternative_id ?? "ALT-BASELINE";
  if (constraints.includes("no_defer_floor")) {
    const defer = list.find((x) => x.alternative_id === "ALT-DEFER");
    if (defer) {
      defer.kind = "infeasible";
      defer.reason_codes = [{ code: "LEAD_CONSTRAINT", text: "You asked not to defer floor tasks." }];
    }
    const reassign = list.find((x) => x.alternative_id === "ALT-REASSIGN");
    if (reassign && reassign.kind !== "infeasible") {
      reassign.kind = "recommended";
      recommended = reassign.alternative_id;
    } else {
      const mgr = list.find((x) => x.alternative_id === "ALT-MANAGER");
      if (mgr) {
        mgr.kind = "recommended";
        recommended = mgr.alternative_id;
      }
    }
  }
  if (constraints.includes("manager_off_floor")) {
    const mgr = list.find((x) => x.alternative_id === "ALT-MANAGER");
    if (mgr && mgr.kind !== "recommended") {
      mgr.kind = "infeasible";
      mgr.reason_codes = [{ code: "LEAD_CONSTRAINT", text: "You asked to keep the Store Manager off the floor." }];
    }
  }
  const order = { recommended: 0, baseline: 1, feasible: 2, infeasible: 3 } as const;
  list.sort((x, y) => order[x.kind] - order[y.kind]);
  return { list, recommended };
}

export function solvabilityChecks(s: MockState, a: Analysis | null) {
  const stale = staleFeeds(s);
  const checks = [
    { code: "facts", label: "Required facts present", passed: !!a, reason: a ? "Shipment, tasks, roster and orders found." : "Scenario data missing." },
    { code: "fresh", label: "Sources fresh", passed: stale.length === 0, reason: stale.length ? `${stale.join(", ")} data is stale.` : "All feeds inside their freshness window." },
    { code: "entities", label: "Entities resolved", passed: true, reason: "Every task, person and order maps to a known record." },
    { code: "policies", label: "Policies loaded", passed: s.snapshot.rules.length > 0, reason: `${s.snapshot.rules.length} rules active (policy ${s.snapshot.rules[0]?.policy_version ?? "?"}).` },
    { code: "roster", label: "Roster known for the window", passed: true, reason: "Everyone’s shift and break is known." },
    { code: "skills", label: "Skills and certifications known", passed: true, reason: "Skill requirements recorded for every affected task." },
    { code: "capacity", label: "Capacity computable", passed: true, reason: "Task durations and assignments are recorded." },
    { code: "sop", label: "Approved SOP available", passed: true, reason: "Approved receiving and pickup procedures apply." },
  ];
  const passed = checks.filter((c) => c.passed).length;
  return { passed: passed === checks.length, checks_passed: passed, checks_total: checks.length, checks };
}

// ---------------------------------------------------------------------------------------------
// Validation of modifications
// ---------------------------------------------------------------------------------------------

export function validate(s: MockState, a: Analysis, alt: Alternative, mods: Modification[]): ValidationIssue[] {
  const issues: ValidationIssue[] = [];
  for (const m of mods) {
    const row = alt.diffs.find((d) => d.task_id === m.task_id);
    if (!row) continue;
    const name = employee(s, m.employee_id)?.display_name ?? m.employee_id;
    const start = ms(row.start_after);
    if (a.crew.includes(m.employee_id)) {
      issues.push({ severity: "hard", rule_id: "RULE-001", message: `Minimum unloading crew not met: ${name} must stay at the dock until ${fmtTime(a.dock.planned_end_at)}.`, task_id: m.task_id });
      continue;
    }
    if (!hasSkill(s, m.employee_id, "PICKUP")) {
      issues.push({ severity: "hard", rule_id: "RULE-005", message: `${name} is not qualified for pickups.`, task_id: m.task_id });
      continue;
    }
    if (!onShiftAt(s, m.employee_id, start)) {
      issues.push({ severity: "hard", rule_id: "ROSTER", message: `${name} is not on shift at ${fmtTime(row.start_after)}.`, task_id: m.task_id });
      continue;
    }
    const r = rosterOf(s, m.employee_id);
    if (r?.break_start && overlaps(start, start + 4 * MIN, ms(r.break_start), ms(r.break_end))) {
      issues.push({ severity: "soft", rule_id: "RULE-004", message: `${name} would work into their break (${fmtTime(r.break_start)}–${fmtTime(r.break_end)}).`, task_id: m.task_id });
    }
    const queueEnd = s.tasks
      .filter((t) => t.task_id !== m.task_id && taskAssignees(s, t).includes(m.employee_id) && t.status !== "completed")
      .filter((t) => overlaps(ms(t.planned_start_at), ms(t.planned_end_at), start, ms(a.dueAt)))
      .reduce((mx, t) => Math.max(mx, ms(t.planned_end_at)), 0);
    if (queueEnd && queueEnd + 4 * MIN > ms(a.dueAt)) {
      issues.push({ severity: "soft", rule_id: "RULE-002", message: `${name} is busy until ${fmtTime(iso(queueEnd))}; this pickup would finish after ${fmtTime(a.dueAt)}.`, task_id: m.task_id });
    }
    const emp = employee(s, m.employee_id);
    if (emp?.role === "store_manager") {
      issues.push({ severity: "soft", rule_id: "MANAGER_TIME", message: `Uses the Store Manager’s time during the shift change.`, task_id: m.task_id });
    }
  }
  return issues;
}

// ---------------------------------------------------------------------------------------------
// Detection, proposals, approval
// ---------------------------------------------------------------------------------------------

type Emit = (kind: import("@/lib/api/types").StreamEventKind, payload?: Record<string, unknown>) => void;

export function addEvent(s: MockState, situationId: string | null, kind: string, label: string, detail: string, actor = "System", at?: string) {
  s.events.push({ event_id: nextId(s, "EVT"), situation_id: situationId, at: at ?? logicalNow(s), kind, label, detail, actor });
}

export function notify(s: MockState, recipient: string, n: Omit<import("./db").StoredNotification, "notification_id" | "recipient" | "created_at" | "read">) {
  s.notifications.push({ ...n, notification_id: nextId(s, "NTF"), recipient, created_at: logicalNow(s), read: false });
}

function leads(s: MockState) {
  return s.snapshot.users.filter((u) => u.app_role === "lead").map((u) => u.employee_id);
}

function recordRules(s: MockState, proposalId: string, a: Analysis) {
  const at = logicalNow(s);
  const rows: [string, boolean, string, string][] = [
    ["RULE-001", true, `Dock task ${a.dock.task_id}, crew ${a.crew.length}, window ${fmtTime(a.dock.planned_start_at)}–${fmtTime(a.dock.planned_end_at)}`, "Crew locked to the dock"],
    ["RULE-002", true, `${a.pickups.length} pickups due ${fmtTime(a.dueAt)}, ${a.atRisk.length} uncovered`, `${a.atRisk.length} pickups at risk`],
    ["RULE-003", false, "Floor coverage after changes", "Minimum met"],
    ["RULE-004", false, "Breaks in window", "No break moved"],
    ["RULE-005", false, "Skill check of assignees", "All assignees qualified"],
    ["RULE-010", false, "Overtime check", "No overtime"],
  ];
  for (const [id, fired, inputs, outcome] of rows) {
    s.rule_executions.push({ execution_id: nextId(s, "RX"), rule_id: id, rule_name: ruleName(s, id), proposal_id: proposalId, fired, inputs, outcome, approved: null, at });
  }
}

function buildBlockerAlternatives(s: MockState, situationId: string, constraints: string[]): { list: Alternative[]; recommended: string; assumptions: string[] } {
  const sit = s.situations.find((x) => x.situation_id === situationId);
  const tid = (sit?.data as { task_id?: string })?.task_id;
  const blocked = tid ? task(s, tid) : undefined;
  const bucket = SCENARIOS.scenarios[0]?.pickup_bucket ?? "BKT-PICKUP";
  const total = s.tasks.filter((t) => t.bucket_id === bucket && t.status !== "completed").length;
  const baseline: Alternative = {
    alternative_id: "ALT-BASELINE",
    kind: "baseline",
    name: "If we do nothing",
    summary: blocked ? `${blocked.title} stays blocked.` : "No change.",
    impact_chips: [{ label: `${Math.max(0, total - 1)} of ${total} on time`, tone: "risk" }],
    methods: ["rules"],
    diffs: [],
    impact: [],
    reason_codes: [{ code: "UNRESOLVED_BLOCKER", text: "Blocker unresolved." }],
    on_time: { met: Math.max(0, total - 1), total },
  };
  if (!blocked) return { list: [baseline], recommended: "ALT-BASELINE", assumptions: [] };
  const megan = employee(s, "EMP-04-009");
  const chloe = employee(s, "EMP-04-011");
  const backroom = constraints.includes("backroom_checked")
    ? ({
        alternative_id: "ALT-BACKROOM",
        kind: "infeasible" as const,
        name: "Search the backroom, then pick",
        summary: "Backroom already checked.",
        impact_chips: [{ label: `0 of ${total} on time`, tone: "risk" }],
        methods: ["rules", "sop"],
        diffs: [],
        impact: [],
        reason_codes: [],
        on_time: { met: 0, total },
      } satisfies Alternative)
    : ({
        alternative_id: "ALT-BACKROOM",
        kind: "recommended" as const,
        name: "Search the backroom, then pick",
        summary: `${megan?.display_name ?? "Megan"} searches Z-STOCK-1, then stages the order; ${chloe?.display_name ?? "Chloe"} may cover the next pickup.`,
        impact_chips: [{ label: `${total} of ${total} on time`, tone: "ok" }],
        methods: ["rules", "sop"],
        diffs: [
          diff(s, blocked, "reassigned", { who: "EMP-04-009", start: ms(logicalNow(s)), end: ms(logicalNow(s)) + 9 * MIN }, "Backroom search then pick", true),
        ],
        impact: [],
        reason_codes: [{ code: "BACKROOM_SEARCH", text: "Book shows 1 unit in stockroom." }],
        on_time: { met: total, total },
      } satisfies Alternative);
  const truck: Alternative = {
    alternative_id: "ALT-TRUCK",
    kind: "feasible",
    name: "Pull from the inbound truck",
    summary: "Priority-scan the AirPods case on ASN-2026-11-27-003, then stage from the dock.",
    impact_chips: [{ label: `${total} of ${total} on time`, tone: "ok" }],
    methods: ["rules", "sop"],
    diffs: [],
    impact: [],
    reason_codes: [{ code: "INBOUND_SUPPLY", text: "Late electronics truck carries this SKU." }],
    on_time: { met: total, total },
  };
  const customer: Alternative = {
    alternative_id: "ALT-CUSTOMER",
    kind: "feasible",
    name: "Tell the customer now",
    summary: "Honest ready time after inbound put-away.",
    impact_chips: [{ label: `${total - 1} of ${total} on time`, tone: "warn" }],
    methods: ["rules", "sop"],
    diffs: [],
    impact: [],
    reason_codes: [],
    on_time: { met: total - 1, total },
  };
  const recommended = backroom.kind === "recommended" ? "ALT-BACKROOM" : "ALT-TRUCK";
  return { list: [backroom, truck, customer, baseline], recommended, assumptions: ["Each pickup takes 4 minutes."] };
}

export function createProposal(s: MockState, situationId: string, constraints: string[], supersedes: string | null) {
  const pid = nextId(s, "PRP");
  const prev = s.proposals.filter((p) => p.situation_id === situationId).length;
  s.proposals.push({
    proposal_id: pid,
    situation_id: situationId,
    status: "proposed",
    proposal_revision: prev + 1,
    plan_revision: s.plan_revision,
    snapshot_version: s.clock.snapshot_version,
    created_at: logicalNow(s),
    constraints,
    supersedes_id: supersedes,
    superseded_by_id: null,
    decided_by: null,
    decided_at: null,
    decision_reason: null,
    viewed: false,
    explained: false,
  });
  if (supersedes) {
    const old = s.proposals.find((p) => p.proposal_id === supersedes);
    if (old) {
      old.status = "superseded";
      old.superseded_by_id = pid;
    }
  }
  const sit = s.situations.find((x) => x.situation_id === situationId);
  sit?.proposal_ids.push(pid);
  if (sit?.type === "task_blocker") {
    const { list, recommended, assumptions } = buildBlockerAlternatives(s, situationId, constraints);
    const t = task(s, (sit.data as { task_id?: string }).task_id ?? "");
    const solv = solvabilityChecks(s, null);
    solv.checks[0] = { ...solv.checks[0]!, passed: true, reason: "Blocker task loaded." };
    solv.checks_passed = solv.checks.filter((c) => c.passed).length;
    solv.passed = solv.checks_passed === solv.checks_total;
    s.proposals.at(-1)!.frozen = {
      alternatives: list,
      recommended,
      solvability: solv,
      original_deadline_at: t?.original_due_at ?? logicalNow(s),
      assumptions,
    };
    return pid;
  }
  const a = situationAnalysis(s, situationId);
  if (a) {
    const { list, recommended } = buildAlternatives(s, a, constraints);
    s.proposals.at(-1)!.frozen = { alternatives: list, recommended, solvability: solvabilityChecks(s, a), original_deadline_at: a.dueAt };
  }
  return pid;
}

export function detect(s: MockState, sc: Scenario, emit: Emit) {
  if (s.situations.some((x) => (x.data as { scenario_id?: string }).scenario_id === sc.scenario_id)) return;
  const at = sc.event_at;
  const shipment = s.shipments.find((x) => x.shipment_nbr === sc.trigger.shipment_id);
  if (shipment) {
    shipment.status = "arrived";
    shipment.actual_arrival_date = at;
    shipment.dock_door = sc.trigger.dock;
    shipment.processing_status = "running";
  }
  const dock = task(s, sc.trigger.task_id);
  if (dock) anchorDockToLateArrival(s, dock, at);
  const a = analyse(s, sc);
  if (!a) return;
  const sid = nextId(s, "SIT");
  const t = ms(at);
  const atStep = (sec: number) => iso(t + sec * 1000);
  s.situations.push({
    situation_id: sid,
    type: "inbound_delay",
    severity: a.atRisk.length >= 2 ? "critical" : "high",
    status: "proposed",
    title: `Late truck at ${sc.trigger.dock.replace("DOCK-", "Dock ")} puts ${a.atRisk.length} of ${a.pickups.length} pickups at risk`,
    summary: `${shipment?.vendor_name ?? "An inbound truck"} arrived ${a.lateMinutes} min late. The unloading crew is protected until ${fmtTime(a.dock.planned_end_at)}, so ${a.atRisk.length} pickups due ${fmtTime(a.dueAt)} have no free picker.`,
    detected_at: at,
    updated_at: atStep(9),
    proposal_ids: [],
    data: { scenario_id: sc.scenario_id },
  });
  addEvent(s, null, "source", "Truck checked in", `${sc.trigger.shipment_id} at ${sc.trigger.dock}, ${a.lateMinutes} min late`, "Receiving system", at);
  addEvent(s, sid, "detected", "Situation detected", "Inbound delay overlaps the pickup deadline", "Detector", atStep(1));
  addEvent(s, sid, "understanding", "Understood", `${a.atRisk.length} pickups at risk; unloading crew protected`, "System", atStep(2));
  addEvent(s, sid, "gathering", "Evidence gathered", "Shipment, roster, task board and orders read", "System", atStep(4));
  addEvent(s, sid, "solvability", "Solvability gate passed", "8 of 8 checks passed", "System", atStep(5));
  addEvent(s, sid, "analysing", "Alternatives computed", "Rules, optimisation and SOP checks ran", "Solver", atStep(8));
  const pid = createProposal(s, sid, [], null);
  addEvent(s, sid, "proposed", "Proposal ready", "Recommended plan meets all deadlines", "System", atStep(9));
  recordRules(s, pid, a);
  for (const l of leads(s)) {
    notify(s, l, { kind: "proposal_ready", title: "A proposal is ready", body: "Late truck: review the recommended plan.", task_id: null, situation_id: sid });
  }
  s.flags.truck_checked_in = true;
  s.flags.situation_detected = true;
  s.flags.proposal_ready = true;
  emit("situation_updated", { situation_id: sid });
  emit("proposal_ready", { situation_id: sid, proposal_id: pid });
}

export function situationAnalysis(s: MockState, situationId: string): Analysis | null {
  const sit = s.situations.find((x) => x.situation_id === situationId);
  const scId = (sit?.data as { scenario_id?: string } | undefined)?.scenario_id;
  const sc = scId ? scenarioById(scId) : undefined;
  if (!sc) return null;
  const a = analyse(s, sc);
  const frozen = (sit?.data as { frozen_at_risk?: string[] }).frozen_at_risk;
  if (a && frozen) a.atRisk = a.pickups.filter((p) => frozen.includes(p.task_id));
  return a;
}

export function applyApproval(
  s: MockState,
  proposalId: string,
  alt: Alternative,
  mods: Modification[],
  actor: string,
  requestId: string,
  emit: Emit,
) {
  const prop = s.proposals.find((p) => p.proposal_id === proposalId)!;
  const sit = s.situations.find((x) => x.situation_id === prop.situation_id)!;
  sit.data = { ...sit.data, frozen_at_risk: situationAnalysis(s, sit.situation_id)?.atRisk.map((t) => t.task_id) ?? [] };
  const now = logicalNow(s);
  const revision = s.plan_revision + 1;
  const recipients = new Set<string>();
  const changes: { task_id: string; what: string; why: string }[] = [];
  const modified = mods.length > 0;

  for (const d of alt.diffs) {
    const t = task(s, d.task_id);
    if (!t) continue;
    const mod = mods.find((m) => m.task_id === d.task_id);
    const before = { assigned_to: t.assigned_to, planned_start_at: t.planned_start_at, planned_end_at: t.planned_end_at };
    const newWho = mod?.employee_id ?? d.person_after?.employee_id ?? t.assigned_to;
    if (t.assigned_to) recipients.add(t.assigned_to);
    if (newWho) recipients.add(newWho);
    t.assigned_to = newWho;
    t.planned_start_at = d.start_after ?? t.planned_start_at;
    t.planned_end_at = d.end_after ?? t.planned_end_at;
    t.plan_revision = revision;
    const what =
      d.change === "deferred"
        ? `${t.title} moved to ${fmtTime(d.start_after)}`
        : d.change === "reassigned" || mod
          ? `${t.title} now with ${employee(s, newWho ?? "")?.display_name ?? newWho}`
          : `${t.title} moved up to ${fmtTime(d.start_after)}`;
    t.change_note = { revision, what, why: d.reason };
    changes.push({ task_id: t.task_id, what, why: d.reason });
    s.audit.push({
      audit_id: nextId(s, "AUD"),
      at: now,
      wall_at: new Date().toISOString(),
      actor,
      action: d.change === "deferred" ? "defer_task" : mod || d.change === "reassigned" ? "reassign_task" : "reprioritize_task",
      entity: "task",
      entity_id: t.task_id,
      request_id: requestId,
      before,
      after: { assigned_to: t.assigned_to, planned_start_at: t.planned_start_at, planned_end_at: t.planned_end_at, plan_revision: revision },
    });
    s.executed.push({
      action_id: nextId(s, "ACT"),
      at: now,
      action_type: d.change === "deferred" ? "defer_task" : mod || d.change === "reassigned" ? "reassign_task" : "reprioritize_task",
      description: what,
      status: "succeeded",
      outbound: "Simulated: task board update",
      proposal_id: proposalId,
    });
  }
  const associates = [...recipients].filter((r) => s.snapshot.users.find((u) => u.employee_id === r)?.app_role === "associate" || !s.snapshot.users.find((u) => u.employee_id === r));
  for (const r of recipients) {
    const mine = changes.filter((c) => {
      const t = task(s, c.task_id);
      return t && taskAssignees(s, t).includes(r);
    });
    notify(s, r, {
      kind: "plan_change",
      title: `Your plan changed (revision ${revision})`,
      body: mine.length ? mine.map((c) => c.what).join(" · ") : "A task you were on moved to a teammate.",
      task_id: mine[0]?.task_id ?? null,
      situation_id: sit.situation_id,
    });
  }
  s.executed.push({
    action_id: nextId(s, "ACT"),
    at: now,
    action_type: "notify",
    description: `Plan change sent to ${associates.length} associate${associates.length === 1 ? "" : "s"}`,
    status: "succeeded",
    outbound: "Simulated: push notification",
    proposal_id: proposalId,
  });
  s.plan_revision = revision;
  s.publications.push({ revision, published_at: now, proposal_id: proposalId, associates_notified: associates.length, changes, recipients: [...recipients] });
  prop.status = "executed";
  prop.decided_by = actor;
  prop.decided_at = now;
  s.rule_executions.filter((r) => r.proposal_id === proposalId).forEach((r) => (r.approved = true));
  s.audit.push({
    audit_id: nextId(s, "AUD"),
    at: now,
    wall_at: new Date().toISOString(),
    actor,
    action: modified ? "approve_modified" : "approve",
    entity: "proposal",
    entity_id: proposalId,
    request_id: requestId,
    before: { status: "proposed" },
    after: { status: "executed", alternative_id: alt.alternative_id, plan_revision: revision },
  });
  addEvent(s, sit.situation_id, modified ? "approved_modified" : "approved", modified ? "Approved with changes" : "Approved", `By ${employee(s, actor)?.display_name ?? actor}`, employee(s, actor)?.display_name ?? actor);
  addEvent(s, sit.situation_id, "executing", "Executing", `${changes.length} task changes applied`, "Executor");
  addEvent(s, sit.situation_id, "published", `Revision ${revision} published`, `${associates.length} associate${associates.length === 1 ? "" : "s"} notified`, "System");
  addEvent(s, sit.situation_id, "monitoring", "Monitoring", "Watching pickups until the deadline", "Monitor");
  sit.status = "monitoring";
  sit.updated_at = now;
  s.flags.approved = true;
  s.flags.published = true;
  emit("plan_published", { revision, proposal_id: proposalId, situation_id: sit.situation_id });
  emit("situation_updated", { situation_id: sit.situation_id });
  return { publication_id: `PUB-${revision}`, revision, associates_notified: associates.length, tasks_moved: changes.filter((c) => !c.what.includes("moved to")).length, tasks_deferred: alt.diffs.filter((d) => d.change === "deferred").length };
}

export function isOpenStatus(status: string) {
  return !["resolved", "rejected", "dismissed"].includes(status);
}

export { MIN, ms, iso };
