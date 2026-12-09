/** Mock state -> /api/v1 view models (the same shapes the backend will return). */
import type {
  BlockerView,
  DashboardSummary,
  FeedEvent,
  FreshnessView,
  LifecycleStep,
  NextStep,
  PlanChangeBanner,
  ProposalView,
  Session,
  SituationStatus,
  SituationView,
  StaffView,
  TaskView,
  TimelineLane,
  TimelineView,
  Tone,
} from "@/lib/api/types";
import { fmtDuration, fmtTime } from "@/lib/format";
import type { SituationDiagnosis, SituationTracking } from "@/lib/api/types";
import { type MockState, SCENARIOS, type SnapTask, type StoredSituation, logicalMs, logicalNow } from "./db";
import {
  MIN,
  buildAlternatives,
  citation,
  employee,
  evidenceRefs,
  feedLabel,
  isOpenStatus,
  iso,
  ms,
  onShiftAt,
  person,
  rosterOf,
  situationAnalysis,
  solvabilityChecks,
  staleFeeds,
  task,
  taskAssignees,
  zoneLabel,
} from "./engine";

const ROLE_LABELS: Record<string, string> = {
  store_manager: "Store Manager",
  shift_lead: "Store Manager",
  associate: "Associate",
  specialist: "Specialist",
  seasonal: "Seasonal Associate",
};

export function roleLabel(role: string) {
  return ROLE_LABELS[role] ?? role;
}

export function sessionView(s: MockState, employeeId: string): Session {
  const u = s.snapshot.users.find((x) => x.employee_id === employeeId)!;
  const e = employee(s, employeeId)!;
  return {
    user_id: u.user_id,
    employee_id: employeeId,
    display_name: e.display_name,
    role: u.app_role as Session["role"],
    role_label: roleLabel(e.role),
    roster_role: e.role,
    store_id: s.snapshot.store.store_id,
    store_name: s.snapshot.store.store_name,
    is_demo_admin: u.is_demo_admin,
    can_approve_manager_only: e.role === "store_manager",
  };
}

export function freshnessView(s: MockState): FreshnessView {
  const now = logicalMs(s);
  const feeds = s.heartbeats.map((h) => ({
    source_system: h.source_system,
    label: feedLabel(h.source_system),
    last_observed_at: h.last_observed_at,
    threshold_minutes: h.freshness_threshold_minutes,
    is_stale: now - ms(h.last_observed_at) > h.freshness_threshold_minutes * MIN,
  }));
  return { all_fresh: feeds.every((f) => !f.is_stale), feeds };
}

const STEP_BY_STATUS: Record<SituationStatus, LifecycleStep> = {
  detected: "identify",
  understanding: "understand",
  gathering: "gather",
  needs_info: "gather",
  escalated: "solvability",
  analysing: "solve",
  proposed: "approve",
  approved: "execute",
  approved_modified: "execute",
  rejected: "approve",
  alternative_requested: "solve",
  executing: "execute",
  monitoring: "monitor",
  resolved: "monitor",
  failed: "execute",
  replanning: "solve",
  dismissed: "identify",
};

function nextStep(sit: StoredSituation, currentProposal: string | null, blockerId: string | null): NextStep {
  switch (sit.status) {
    case "proposed":
      return { label: "See recommended plan", description: "A plan is ready. Nothing changes until you approve it.", action: "review_proposal", target_id: currentProposal };
    case "monitoring":
      return { label: "View on timeline", description: "The plan is published. The system is watching the deadlines.", action: "view_monitoring", target_id: null };
    case "needs_info":
      return { label: "Answer request", description: "More information is needed before a plan can be made.", action: "answer_info", target_id: null };
    case "analysing":
    case "replanning":
      return blockerId
        ? { label: "Acknowledge blocker", description: "An associate is blocked. Acknowledge it so they know you have seen it.", action: "acknowledge_blocker", target_id: blockerId }
        : { label: "Working on it", description: "Alternatives are being computed.", action: "none", target_id: null };
    default:
      return { label: "Nothing needed", description: "No action is needed from you right now.", action: "none", target_id: null };
  }
}

export function situationView(s: MockState, sit: StoredSituation): SituationView {
  const a = sit.type === "inbound_delay" ? situationAnalysis(s, sit.situation_id) : null;
  const current = [...s.proposals].reverse().find((p) => p.situation_id === sit.situation_id && p.status !== "superseded") ?? null;
  const blocker = s.blockers.find((b) => b.situation_id === sit.situation_id) ?? null;
  const published = s.publications.some((p) => s.proposals.find((x) => x.proposal_id === p.proposal_id)?.situation_id === sit.situation_id);
  let presentation: SituationView["presentation"];
  let deadline: string | null = null;
  let affected = 0;
  if (a) {
    const shipment = s.shipments.find((x) => x.shipment_nbr === a.scenario.trigger.shipment_id);
    deadline = a.dueAt;
    affected = a.pickups.length;
    const atRiskNow = published ? 0 : a.atRisk.length;
    presentation = {
      card_type: "capacity_at_risk",
      headline: sit.title,
      facts: [
        { label: "Truck expected", value: fmtTime(shipment?.expected_receipt_date), tone: "neutral", evidence_ref: "EV-wms_oracle" },
        { label: "Checked in", value: `${fmtTime(shipment?.actual_arrival_date)} · ${a.lateMinutes} min late`, tone: "risk", evidence_ref: "EV-wms_oracle" },
        { label: "Unloading crew protected", value: `${fmtTime(a.dock.planned_start_at)}–${fmtTime(a.dock.planned_end_at)} · ${a.crew.length} people`, tone: "warn", evidence_ref: "EV-roster" },
        { label: `Pickups due ${fmtTime(a.dueAt)}`, value: `${a.pickups.length - atRiskNow} of ${a.pickups.length} covered`, tone: atRiskNow ? "risk" : "ok", evidence_ref: "EV-oms_shopify" },
      ],
      deadlines: [{ label: `${a.pickups.length} customer pickups`, original_at: a.dueAt, revised_at: null, at_risk: atRiskNow > 0 }],
      entities: [
        { kind: "shipment", id: a.scenario.trigger.shipment_id, label: a.scenario.trigger.shipment_id },
        { kind: "task", id: a.dock.task_id, label: a.dock.title },
        ...a.crew.map((c) => ({ kind: "employee" as const, id: c, label: employee(s, c)?.display_name ?? c })),
        ...(a.conflictTask ? [{ kind: "task" as const, id: a.conflictTask.task_id, label: a.conflictTask.title }] : []),
      ],
      actions_hint: ["review_proposal"],
    };
  } else {
    const d = sit.data as { task_id?: string; reason_label?: string; reporter?: string; note?: string };
    const t = d.task_id ? task(s, d.task_id) : undefined;
    deadline = t?.original_due_at ?? null;
    affected = 1;
    presentation = {
      card_type: sit.type,
      headline: sit.title,
      facts: [
        { label: "Task", value: t?.title ?? "—" },
        { label: "Reported by", value: d.reporter ?? "—" },
        { label: "Reason", value: d.reason_label ?? "—", tone: "risk" },
        ...(d.note ? [{ label: "Note", value: d.note }] : []),
      ],
      deadlines: t ? [{ label: "Original deadline", original_at: t.original_due_at, revised_at: t.due_at !== t.original_due_at ? t.due_at : null, at_risk: true }] : [],
      entities: t ? [{ kind: "task", id: t.task_id, label: t.title }] : [],
      actions_hint: ["acknowledge_blocker"],
    };
  }
  const cites = (a ? ["SOP-RCV-001@v2.0#S03", "SOP-PU-001@v1.2#S01"] : ["SOP-PU-002@v2.1#S03", "SOP-PU-002@v2.1#S04"])
    .map((id) => citation(s, id))
    .filter((c): c is NonNullable<typeof c> => !!c);
  const atRiskRank = a && !published ? a.atRisk.length * 10 : 0;
  const sevRank = { critical: 300, high: 200, medium: 100, low: 0 }[sit.severity];
  const tracking = mockTracking(s, sit, a);
  const diagnosis =
    tracking && ["approved", "approved_modified", "executing", "monitoring", "resolved"].includes(sit.status)
      ? null
      : mockDiagnosis(s, sit, presentation, a, published);
  return {
    situation_id: sit.situation_id,
    type: sit.type,
    type_label: sit.type === "inbound_delay" ? "Inbound delay" : "Task blocker",
    severity: sit.severity,
    status: sit.status as SituationStatus,
    title: sit.title,
    summary: sit.summary,
    detected_at: sit.detected_at,
    updated_at: sit.updated_at,
    impact_rank: isOpenStatus(sit.status) ? sevRank + atRiskRank + (sit.status === "proposed" ? 50 : 0) : -1,
    affected_count: affected,
    original_deadline_at: deadline,
    presentation,
    solvability: solvabilityChecks(s, a),
    current_proposal_id: current?.proposal_id ?? null,
    proposal_ids: sit.proposal_ids,
    lifecycle_step: STEP_BY_STATUS[sit.status as SituationStatus] ?? "identify",
    lifecycle_failed_reason: sit.status === "failed" || sit.status === "escalated" ? "Cannot solve reliably" : null,
    next_step: nextStep(sit, current?.proposal_id ?? null, blocker && blocker.status === "open" ? blocker.blocker_id : null),
    evidence_refs: evidenceRefs(s),
    sop_citations: cites,
    escalation: null,
    diagnosis,
    tracking,
  };
}

function mockDiagnosis(s: MockState, sit: StoredSituation, presentation: SituationView["presentation"], a: ReturnType<typeof situationAnalysis>, published: boolean): SituationDiagnosis {
  if (a) {
    const shipment = s.shipments.find((x) => x.shipment_nbr === a.scenario.trigger.shipment_id);
    const atRiskNow = published ? 0 : a.atRisk.length;
    return {
      headline: sit.summary,
      card_type: "inbound_delay",
      sections: [
        {
          id: "truck",
          title: "Which shipment",
          facts: [
            { label: "Late shipment", value: `${shipment?.shipment_nbr ?? "—"} · ${fmtDuration(a.lateMinutes)} late`, tone: "risk" },
            { label: "Expected", value: fmtTime(shipment?.expected_receipt_date), tone: "neutral" },
            { label: "Checked in", value: fmtTime(shipment?.actual_arrival_date), tone: "risk" },
          ],
          entities: shipment ? [{ kind: "shipment", id: shipment.shipment_nbr, label: shipment.shipment_nbr }] : [],
        },
        {
          id: "affected",
          title: "What is affected",
          facts: [
            { label: "Customer pickups", value: `${a.pickups.length - atRiskNow} of ${a.pickups.length} covered`, tone: atRiskNow ? "risk" : "ok" },
            ...a.atRisk.slice(0, 6).map((p) => ({
              label: p.title,
              value: `Due ${fmtTime(p.due_at)} · at risk`,
              tone: "risk" as Tone,
            })),
          ],
          entities: a.pickups.map((p) => ({ kind: "order" as const, id: p.task_id, label: p.title })),
        },
        {
          id: "conflict",
          title: "Why it conflicts",
          narrative: `Protected unloading through ${fmtTime(a.dock.planned_end_at)} overlaps with pickups due ${fmtTime(a.dueAt)}.`,
        },
        { id: "urgency", title: "Why it needs you now", facts: [{ label: "Next deadline", value: fmtTime(a.dueAt), tone: "risk" }] },
      ],
      lumix_prompts: ["Which shipment is late?", "Who else is free?", "What happens if we wait?"],
    };
  }
  return {
    headline: sit.summary || presentation.headline,
    card_type: presentation.card_type,
    sections: [{ id: "facts", title: "What we know", facts: presentation.facts, entities: presentation.entities }],
    lumix_prompts: ["What is the issue?", "Who else is free?"],
  };
}

function mockTracking(s: MockState, sit: StoredSituation, a: ReturnType<typeof situationAnalysis>): SituationTracking | null {
  if (!["approved", "approved_modified", "executing", "monitoring", "resolved"].includes(sit.status)) return null;
  const tasks =
    a?.pickups.map((p) => {
      const t = task(s, p.task_id)!;
      const tone: Tone = t.status === "completed" ? "ok" : t.status === "in_progress" ? "info" : t.status === "blocked" ? "risk" : "warn";
      return {
        task_id: t.task_id,
        title: t.title,
        assignee_name: taskAssignees(s, t).map((id: string) => employee(s, id)?.display_name ?? id).join(", ") || "—",
        status: t.status,
        tone,
        acknowledged: t.status === "in_progress" || t.status === "completed",
      };
    }) ?? [];
  if (!tasks.length) return null;
  const done = tasks.filter((t) => t.status === "completed").length;
  return {
    progress_done: done,
    progress_total: tasks.length,
    tasks,
    resolved: sit.status === "resolved",
    resolved_at: sit.status === "resolved" ? sit.updated_at : null,
  };
}

export function proposalView(s: MockState, proposalId: string): ProposalView | null {
  const p = s.proposals.find((x) => x.proposal_id === proposalId);
  if (!p) return null;
  const sit = s.situations.find((x) => x.situation_id === p.situation_id)!;
  let frozen = p.frozen;
  if (!frozen) {
    if (sit.type === "task_blocker") return null;
    const a = situationAnalysis(s, sit.situation_id);
    if (!a) return null;
    const built = buildAlternatives(s, a, p.constraints);
    frozen = { alternatives: built.list, recommended: built.recommended, solvability: solvabilityChecks(s, a), original_deadline_at: a.dueAt };
  }
  const { alternatives: list, recommended } = frozen;
  const stale = staleFeeds(s);
  return {
    proposal_id: p.proposal_id,
    situation_id: p.situation_id,
    situation_title: sit.title,
    severity: sit.severity,
    status: p.status as ProposalView["status"],
    proposal_revision: p.proposal_revision,
    plan_revision: p.plan_revision,
    snapshot_version: p.snapshot_version,
    created_at: p.created_at,
    title: list.find((x) => x.alternative_id === recommended)?.name ?? "Proposal",
    recommended_alternative_id: recommended,
    alternatives: list,
    trace: {
      methods_run: [
        { method: "rules", status: "ran", detail: `${s.snapshot.rules.length} rules evaluated, 2 fired` },
        { method: "optimisation", status: "ran", detail: `CP-SAT · ${list.filter((x) => x.kind !== "infeasible").length} feasible plans compared` },
        { method: "sop", status: "ran", detail: "Approved receiving and pickup procedures applied" },
      ],
      rules: s.rule_executions
        .filter((r) => r.proposal_id === p.proposal_id || (p.supersedes_id && r.proposal_id === p.supersedes_id))
        .slice(0, 6)
        .map((r) => ({
          rule_id: r.rule_id,
          rule_name: r.rule_name,
          fired: r.fired,
          outcome: r.outcome,
          hard: s.snapshot.rules.find((x) => x.rule_id === r.rule_id)?.is_hard_constraint ?? false,
        })),
      solver: { status: "OPTIMAL", objective: "Maximise on-time pickups, then minimise people moved", solve_ms: 184 },
      sop_citations: ["SOP-RCV-001@v2.0#S03", "SOP-PU-001@v1.2#S01"].map((id) => citation(s, id)).filter((c): c is NonNullable<typeof c> => !!c),
    },
    assumptions: [
      "Each pickup takes its recorded 4 minutes.",
      "A person booked on two tasks at once is counted as unavailable for the pickups (golden-case rule).",
    ],
    gaps: [
      "Walking time between zones is not recorded; assumed 0 minutes.",
      "Customer arrival times are not in the data; assumed at the promise time.",
    ],
    evidence_refs: evidenceRefs(s),
    solvability: frozen.solvability,
    original_deadline_at: frozen.original_deadline_at,
    requires_store_manager: false,
    stale_feeds: stale,
    situation_type: sit.type,
    constraint_options:
      (SCENARIOS.constraint_options_by_situation as Record<string, { code: string; label: string }[]> | undefined)?.[
        sit.type
      ] ?? SCENARIOS.constraint_options,
    alternative_note_hint: (SCENARIOS.alternative_note_hints as Record<string, string> | undefined)?.[sit.type] ?? null,
    reject_reasons: SCENARIOS.reject_reasons,
    supersedes_id: p.supersedes_id,
    superseded_by_id: p.superseded_by_id,
    decided_by: p.decided_by ? (employee(s, p.decided_by)?.display_name ?? p.decided_by) : null,
    decided_at: p.decided_at,
  };
}

function steps(s: MockState, t: SnapTask): string[] {
  if (Array.isArray(t.checklist_json)) return t.checklist_json as string[];
  if (!t.sop_version_id) return t.description ? [t.description] : [];
  return s.snapshot.sop_sections
    .filter((x) => x.version_id === t.sop_version_id)
    .slice(0, 4)
    .map((x) => x.section_title);
}

export function taskView(s: MockState, t: SnapTask, viewer?: string): TaskView {
  const blocked = s.blockers.some((b) => b.task_id === t.task_id && b.status !== "resolved");
  return {
    task_id: t.task_id,
    title: t.title,
    description: t.description ?? "",
    status: blocked ? "blocked" : (t.status as TaskView["status"]),
    priority: t.priority,
    zone_id: t.zone_id,
    zone_label: zoneLabel(s, t.zone_id),
    bucket_label: s.snapshot.buckets.find((b) => b.bucket_id === t.bucket_id)?.bucket_name ?? t.bucket_id,
    assignees: taskAssignees(s, t).map((id, i) => ({ ...(person(s, id) as { employee_id: string; display_name: string }), assignment_role: i === 0 ? "primary" : "secondary" })),
    original_due_at: t.original_due_at,
    due_at: t.due_at,
    planned_start_at: t.planned_start_at,
    planned_end_at: t.planned_end_at,
    plan_revision: t.plan_revision,
    has_blocker: blocked,
    blocker_reason: s.blockers.find((b) => b.task_id === t.task_id && b.status !== "resolved")?.reason_code ?? null,
    sop_version_id: t.sop_version_id,
    steps: steps(s, t),
    acknowledged: viewer ? (t.acknowledged_by ?? []).includes(viewer) : false,
    change_note: t.change_note ?? null,
  };
}

export function planBanner(s: MockState, viewer: string): PlanChangeBanner | null {
  const pub = [...s.publications].reverse().find((p) => p.recipients.includes(viewer));
  if (!pub || (s.plan_acks[viewer] ?? 0) >= pub.revision) return null;
  const mine = pub.changes.filter((c) => {
    const t = task(s, c.task_id);
    return t && taskAssignees(s, t).includes(viewer);
  });
  return { revision: pub.revision, published_at: pub.published_at, changes: mine.length ? mine : pub.changes };
}

export function blockerView(s: MockState, b: MockState["blockers"][number]): BlockerView {
  const t = task(s, b.task_id);
  return {
    blocker_id: b.blocker_id,
    task_id: b.task_id,
    task_title: t?.title ?? b.task_id,
    reported_by: person(s, b.reported_by)!,
    reason_code: b.reason_code,
    reason_label: SCENARIOS.blocker_reasons.find((r) => r.code === b.reason_code)?.label ?? b.reason_code,
    note: b.note,
    reported_at: b.reported_at,
    original_due_at: t?.original_due_at ?? b.reported_at,
    status: b.status as BlockerView["status"],
    situation_id: b.situation_id,
    proposal_id: b.situation_id
      ? s.proposals.find((p) => p.situation_id === b.situation_id && p.status !== "superseded")?.proposal_id
      : undefined,
  };
}

export function dashboardSummary(s: MockState): DashboardSummary {
  const open = s.situations.filter((x) => isOpenStatus(x.status));
  const by = { critical: 0, high: 0, medium: 0, low: 0 };
  open.forEach((x) => (by[x.severity] += 1));
  const sc = SCENARIOS.scenarios[0]!;
  const pickups = s.tasks.filter((t) => t.bucket_id === sc.pickup_bucket && t.status !== "completed");
  const inbound = s.situations.find((x) => x.type === "inbound_delay");
  const published = s.publications.length > 0;
  const atRisk = inbound && !published ? (situationAnalysis(s, inbound.situation_id)?.atRisk.length ?? 0) : 0;
  const now = logicalMs(s);
  const onShift = s.snapshot.roster.filter((r) => ms(r.planned_start) <= now && now < ms(r.planned_end));
  const onBreak = onShift.filter((r) => r.break_start && ms(r.break_start) <= now && now < ms(r.break_end));
  const last = s.publications.at(-1);
  return {
    open_by_severity: by,
    commitments: { at_risk: atRisk, total: pickups.length },
    coverage: { now: onShift.length - onBreak.length, required: onShift.length },
    open_blockers: s.blockers.filter((b) => b.status === "open" || b.status === "acknowledged").length,
    pending_decisions: s.proposals.filter((p) => p.status === "proposed").length,
    needs_info: s.situations.filter((x) => x.status === "needs_info").length,
    latest_publication: last ? { revision: last.revision, associates_notified: last.associates_notified, published_at: last.published_at } : null,
  };
}

function toneFor(s: MockState, t: SnapTask, atRisk: Set<string>): Tone {
  if (s.blockers.some((b) => b.task_id === t.task_id && b.status !== "resolved")) return "risk";
  if (t.status === "completed") return "ok";
  if (atRisk.has(t.task_id)) return "risk";
  if (t.status === "in_progress") return "info";
  if (t.change_note) return "warn";
  return "neutral";
}

export function timelineView(s: MockState, proposalId: string | null, view: "current" | "before" | "after"): TimelineView {
  const sc = SCENARIOS.scenarios[0]!;
  const windowStart = ms(sc.event_at) - 90 * MIN;
  const windowEnd = ms(sc.event_at) + 150 * MIN;
  const inbound = s.situations.find((x) => x.type === "inbound_delay");
  const a = inbound ? situationAnalysis(s, inbound.situation_id) : null;
  const published = s.publications.length > 0;
  const atRisk = new Set(a && !published ? a.atRisk.map((t) => t.task_id) : []);

  let projected: Map<string, { who: string | null; start: string | null; end: string | null }> | null = null;
  if (proposalId && view === "after") {
    const pv = proposalView(s, proposalId);
    const alt = pv?.alternatives.find((x) => x.alternative_id === pv.recommended_alternative_id);
    projected = new Map((alt?.diffs ?? []).map((d) => [d.task_id, { who: d.person_after?.employee_id ?? null, start: d.start_after, end: d.end_after }]));
    if (projected.size) atRisk.clear();
  }

  const lanes: TimelineLane[] = [];
  const people = s.snapshot.roster.filter((r) => ms(r.planned_start) < windowEnd && ms(r.planned_end) > windowStart);
  for (const r of people) {
    const e = employee(s, r.employee_id);
    const bars: TimelineLane["bars"] = [];
    for (const t of s.tasks) {
      if (!t.planned_start_at || !t.planned_end_at) continue;
      const proj = projected?.get(t.task_id);
      const who = proj ? [proj.who] : taskAssignees(s, t);
      const mine = proj ? proj.who === r.employee_id || (taskAssignees(s, t).includes(r.employee_id) && t.task_id === a?.dock.task_id) : who.includes(r.employee_id);
      if (proj && taskAssignees(s, t).includes(r.employee_id) && (proj.who !== r.employee_id || proj.start !== t.planned_start_at)) {
        bars.push({ task_id: t.task_id, label: t.title, start: t.planned_start_at, end: t.planned_end_at, tone: "neutral", ghost: true, changed: false });
      }
      if (!mine) continue;
      const start = proj?.start ?? t.planned_start_at;
      const end = proj?.end ?? t.planned_end_at;
      if (ms(end) < windowStart || ms(start) > windowEnd) continue;
      const publishedChange = Boolean(t.change_note);
      bars.push({
        task_id: t.task_id,
        label: t.title,
        start,
        end,
        tone: proj || publishedChange ? "warn" : toneFor(s, t, atRisk),
        ghost: false,
        changed: Boolean(proj) || publishedChange,
      });
    }
    const dockProtected =
      a && a.crew.includes(r.employee_id) ? [{ start: a.dock.planned_start_at!, end: a.dock.planned_end_at!, label: "Protected unloading crew" }] : [];
    lanes.push({
      lane_id: r.employee_id,
      label: e?.display_name ?? r.employee_id,
      sublabel: `${roleLabel(e?.role ?? "")} · ${zoneLabel(s, r.zone_id)}`,
      bars,
      protected: dockProtected,
      breaks: r.break_start && r.break_end ? [{ start: r.break_start, end: r.break_end }] : [],
    });
  }
  lanes.sort((x, y) => y.bars.length - x.bars.length || x.label.localeCompare(y.label));
  const pickupDue = s.tasks.find((t) => t.bucket_id === sc.pickup_bucket)?.original_due_at;
  return {
    window_start: iso(windowStart),
    window_end: iso(windowEnd),
    lanes,
    deadlines: pickupDue ? [{ at: pickupDue, label: "Pickups due" }] : [],
  };
}

export function feedView(s: MockState): FeedEvent[] {
  return [...s.events]
    .sort((x, y) => ms(y.at) - ms(x.at) || y.event_id.localeCompare(x.event_id))
    .slice(0, 30)
    .map((e) => ({ event_id: e.event_id, at: e.at, kind: e.kind, text: `${e.label}: ${e.detail}`, situation_id: e.situation_id }));
}

export function staffView(s: MockState): StaffView[] {
  const now = logicalMs(s);
  return s.snapshot.roster.map((r) => {
    const e = employee(s, r.employee_id)!;
    const mine = s.tasks.filter((t) => taskAssignees(s, t).includes(r.employee_id) && t.status !== "completed");
    const inProg = mine.find((t) => t.status === "in_progress");
    const inWindow = mine.find((t) => ms(t.planned_start_at) <= now && now < ms(t.planned_end_at));
    const upcoming = mine.filter((t) => ms(t.planned_start_at) > now).sort((a, b) => ms(a.planned_start_at) - ms(b.planned_start_at));
    const primary = inProg ?? inWindow ?? upcoming[0];
    const taskTitle = primary ? (inProg || inWindow ? primary.title : `Next: ${primary.title}`) : null;
    return {
      employee_id: r.employee_id,
      display_name: e.display_name,
      role_label: roleLabel(e.role),
      zone_label: zoneLabel(s, r.zone_id),
      shift_start: r.planned_start,
      shift_end: r.planned_end,
      break_start: r.break_start,
      break_end: r.break_end,
      available_minutes: r.available_minutes,
      booked_minutes: mine.reduce((m, t) => m + (t.estimated_duration_minutes ?? 0), 0),
      skills: s.snapshot.skills
        .filter((k) => k.employee_id === r.employee_id)
        .map((k) => ({ code: k.skill_code, name: k.skill_name, proficiency: k.proficiency, cert_expires: k.cert_expires })),
      current_task: taskTitle,
      on_shift_now: onShiftAt(s, r.employee_id, now),
      called_out: r.status === "called_out",
    };
  });
}

export function rosterTimeFor(s: MockState, id: string) {
  return rosterOf(s, id);
}

export { logicalNow };
