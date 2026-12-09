/**
 * /api/v1 contract types (Plan §22). Hand-written until the FastAPI OpenAPI schema exists;
 * then replaced by the generated client (P1.W4.T06) with the same names.
 */

export type ISODateTime = string;

export type AppRole = "lead" | "associate";

export interface Session {
  user_id: string;
  employee_id: string;
  display_name: string;
  role: AppRole;
  role_label: string;
  roster_role: string;
  store_id: string;
  store_name: string;
  is_demo_admin: boolean;
  can_approve_manager_only: boolean;
}

export interface DemoAccount {
  email: string;
  display_name: string;
  role_label: string;
  role: AppRole;
}

export interface AuthConfig {
  demo_mode: boolean;
  demo_accounts: DemoAccount[];
  /** Shared synthetic demo password; only sent when DEMO_MODE is on. */
  demo_password: string | null;
}

export type ClockMode = "paused" | "running" | "replay";

export interface ClockView {
  logical_now: ISODateTime;
  mode: ClockMode;
  snapshot_version: number;
  timezone: string;
  demo_mode: boolean;
}

export interface FeedFreshness {
  source_system: string;
  label: string;
  last_observed_at: ISODateTime;
  threshold_minutes: number;
  is_stale: boolean;
}

export interface FreshnessView {
  all_fresh: boolean;
  feeds: FeedFreshness[];
}

export type SituationStatus =
  | "detected"
  | "understanding"
  | "gathering"
  | "needs_info"
  | "escalated"
  | "analysing"
  | "proposed"
  | "approved"
  | "approved_modified"
  | "rejected"
  | "alternative_requested"
  | "executing"
  | "monitoring"
  | "resolved"
  | "failed"
  | "replanning"
  | "dismissed";

export type Severity = "critical" | "high" | "medium" | "low";

export type Tone = "risk" | "warn" | "ok" | "info" | "neutral";

export interface PresentationFact {
  label: string;
  value: string;
  tone?: Tone;
  evidence_ref?: string;
}

export interface PresentationDeadline {
  label: string;
  original_at: ISODateTime;
  revised_at: ISODateTime | null;
  at_risk: boolean;
}

export interface EntityRef {
  kind: "task" | "employee" | "shipment" | "order" | "zone" | "sku";
  id: string;
  label: string;
}

export interface Presentation {
  card_type: string;
  headline: string;
  facts: PresentationFact[];
  deadlines: PresentationDeadline[];
  entities: EntityRef[];
  actions_hint: string[];
}

export interface DiagnosisSection {
  id: string;
  title: string;
  narrative?: string;
  facts?: PresentationFact[];
  entities?: EntityRef[];
}

export interface OnTimeFigure {
  met: number;
  total: number;
}

export interface WalkthroughSteps {
  what: {
    headline: string;
    sentence: string;
    late_minutes: number | null;
    kpis: { label: string; value: string; tone: Tone }[];
    timeline: { kind: "expected" | "arrived" | "unload_end" | "deadline"; label: string; at: ISODateTime | null }[];
    shipment: { id: string | null; vendor: string | null; dock: string | null; units: number | null } | null;
    other_shipments: { id: string; status: "on_time" | "late" }[];
  };
  why: {
    narrative: string;
    crew: { employee_id: string; name: string; locked_until: ISODateTime | null }[];
    conflict_employee_id: string | null;
    rules: { title: string; summary: string }[];
    if_nothing: OnTimeFigure | null;
  };
  impact: {
    at_risk: number;
    total: number;
    exposure: number;
    pickups: {
      task_id: string;
      order_id: string;
      label: string;
      product_line: string | null;
      due_at: ISODateTime | null;
      value: number;
      at_risk: boolean;
      assignee: string | null;
    }[];
  };
  plan: {
    alternative_id: string;
    name: string;
    summary: string;
    before: OnTimeFigure | null;
    after: OnTimeFigure | null;
    people: { employee_id: string; name: string }[];
    tasks_changed: number;
    tasks_deferred: number;
    proposal_id: string | null;
  } | null;
}

export interface SituationDiagnosis {
  headline: string;
  card_type: string;
  sections: DiagnosisSection[];
  lumix_prompts: string[];
  steps?: WalkthroughSteps;
}

export interface TrackingTaskRow {
  task_id: string;
  title: string;
  assignee_name: string;
  status: string;
  tone: Tone;
  acknowledged: boolean;
}

export interface SituationTracking {
  progress_done: number;
  progress_total: number;
  tasks: TrackingTaskRow[];
  resolved: boolean;
  resolved_at: ISODateTime | null;
}

export interface SolvabilityCheck {
  code: string;
  label: string;
  passed: boolean;
  reason: string;
}

export interface RuleCheckedRow {
  rule_id: string;
  rule_name: string;
  passed: boolean;
  hard: boolean;
  summary: string;
}

export interface Solvability {
  passed: boolean;
  checks_passed: number;
  checks_total: number;
  checks: SolvabilityCheck[];
}

export interface Citation {
  section_id: string;
  version_id: string;
  sop_title: string;
  version_label: string;
  section_anchor: string;
  section_title: string;
  excerpt: string;
}

export interface EvidenceRef {
  ref_id: string;
  label: string;
  source_system: string;
  source_label: string;
  observed_at: ISODateTime;
}

export type LifecycleStep =
  | "identify"
  | "understand"
  | "gather"
  | "solvability"
  | "solve"
  | "propose"
  | "approve"
  | "execute"
  | "monitor";

export interface NextStep {
  label: string;
  description: string;
  action: "review_proposal" | "acknowledge_blocker" | "answer_info" | "view_monitoring" | "none";
  target_id: string | null;
}

export interface SituationView {
  situation_id: string;
  type: string;
  type_label: string;
  severity: Severity;
  status: SituationStatus;
  title: string;
  summary: string;
  detected_at: ISODateTime;
  updated_at: ISODateTime;
  impact_rank: number;
  affected_count: number;
  original_deadline_at: ISODateTime | null;
  presentation: Presentation;
  solvability: Solvability;
  current_proposal_id: string | null;
  proposal_ids: string[];
  lifecycle_step: LifecycleStep;
  lifecycle_failed_reason: string | null;
  next_step: NextStep;
  evidence_refs: EvidenceRef[];
  sop_citations: Citation[];
  escalation: { missing_facts: string[]; manual_steps: Citation[] } | null;
  diagnosis?: SituationDiagnosis | null;
  tracking?: SituationTracking | null;
}

export interface SituationEvent {
  event_id: string;
  situation_id: string;
  at: ISODateTime;
  kind: string;
  label: string;
  detail: string;
  actor: string;
}

export type ChangeKind = "moved_up" | "reassigned" | "deferred" | "created" | "cancelled";

export interface PersonRef {
  employee_id: string;
  display_name: string;
}

export interface DiffRow {
  task_id: string;
  task_title: string;
  change: ChangeKind;
  person_before: PersonRef | null;
  person_after: PersonRef | null;
  start_before: ISODateTime | null;
  start_after: ISODateTime | null;
  end_before: ISODateTime | null;
  end_after: ISODateTime | null;
  original_due_at: ISODateTime;
  reason: string;
  editable: boolean;
}

export interface ImpactRow {
  key: string;
  label: string;
  before: string | null;
  after: string | null;
  detail: string;
  gap: string | null;
  tone: Tone;
}

export interface ImpactChip {
  label: string;
  tone: Tone;
}

export type Method = "rules" | "optimisation" | "sop";

export interface Alternative {
  alternative_id: string;
  kind: "recommended" | "baseline" | "feasible" | "infeasible";
  name: string;
  summary: string;
  impact_chips: ImpactChip[];
  methods: Method[];
  diffs: DiffRow[];
  impact: ImpactRow[];
  reason_codes: { code: string; text: string }[];
  on_time: { met: number; total: number };
}

export interface MethodTrace {
  methods_run: { method: Method; status: "ran" | "skipped"; detail: string }[];
  rules: { rule_id: string; rule_name: string; fired: boolean; outcome: string; hard: boolean }[];
  solver: { status: string; objective: string; solve_ms: number };
  sop_citations: Citation[];
}

export type ProposalStatus =
  | "proposed"
  | "approved"
  | "approved_modified"
  | "rejected"
  | "alternative_requested"
  | "stale"
  | "superseded"
  | "expired"
  | "executing"
  | "executed"
  | "execution_failed";

export interface ProposalView {
  proposal_id: string;
  situation_id: string;
  situation_title: string;
  situation_type?: string;
  severity: Severity;
  status: ProposalStatus;
  proposal_revision: number;
  plan_revision: number;
  snapshot_version: number;
  created_at: ISODateTime;
  title: string;
  recommended_alternative_id: string;
  /** Set once a plan was approved: the option that was actually published (with any manual changes). */
  approved_alternative_id?: string | null;
  alternatives: Alternative[];
  trace: MethodTrace;
  assumptions: string[];
  gaps: string[];
  evidence_refs: EvidenceRef[];
  solvability: Solvability;
  rules_checked?: RuleCheckedRow[];
  original_deadline_at: ISODateTime | null;
  requires_store_manager: boolean;
  stale_feeds: string[];
  constraint_options: { code: string; label: string }[];
  alternative_note_hint?: string | null;
  reject_reasons: { code: string; label: string }[];
  supersedes_id: string | null;
  superseded_by_id: string | null;
  decided_by: string | null;
  decided_at: ISODateTime | null;
}

export interface Modification {
  task_id: string;
  employee_id: string;
}

export interface ValidationIssue {
  severity: "hard" | "soft";
  rule_id: string;
  message: string;
  task_id: string | null;
}

export interface ValidateResponse {
  feasible: boolean;
  issues: ValidationIssue[];
}

export interface ApproveRequest {
  expected_revision: number;
  expected_snapshot_version: number;
  alternative_id: string;
  modifications?: Modification[];
  accept_at_risk?: boolean;
  reason?: string;
}

export interface ApproveResponse {
  publication_id: string;
  revision: number;
  associates_notified: number;
  tasks_moved: number;
  tasks_deferred: number;
}

export interface TaskView {
  task_id: string;
  title: string;
  description: string;
  status: "not_started" | "in_progress" | "completed" | "blocked" | "deferred" | "cancelled";
  priority: number;
  zone_id: string;
  zone_label: string;
  bucket_label: string;
  assignees: (PersonRef & { assignment_role: string })[];
  original_due_at: ISODateTime;
  due_at: ISODateTime;
  planned_start_at: ISODateTime | null;
  planned_end_at: ISODateTime | null;
  plan_revision: number;
  has_blocker: boolean;
  blocker_reason: string | null;
  sop_version_id: string | null;
  steps: string[];
  acknowledged: boolean;
  change_note: { revision: number; what: string; why: string } | null;
}

export interface PlanChangeBanner {
  revision: number;
  published_at: ISODateTime;
  changes: { task_id: string; what: string; why: string }[];
}

export interface BlockerReason {
  code: string;
  label: string;
}

export interface BlockerView {
  blocker_id: string;
  task_id: string;
  task_title: string;
  reported_by: PersonRef;
  reason_code: string;
  reason_label: string;
  note: string;
  reported_at: ISODateTime;
  original_due_at: ISODateTime;
  status: "open" | "acknowledged" | "in_progress" | "escalated" | "resolved";
  situation_id: string | null;
  proposal_id?: string;
}

export type AnswerStatus = "answered" | "no_guidance" | "needs_clarification" | "degraded" | "refused";

export interface AnswerBlock {
  kind: "paragraph" | "steps" | "heading" | "bullets" | "callout";
  text?: string;
  items?: string[];
  tone?: "neutral" | "warn";
}

export interface BriefingTile {
  key: "pickups" | "inbound" | "team" | "sales" | string;
  label: string;
  value: string;
  detail: string;
  tone: Tone;
  status_label?: string;
  start_here?: boolean;
  link?: string;
}

/** Structured morning briefing (headline + at-a-glance tiles). */
export interface BriefingCard {
  headline: string;
  tone: Tone;
  as_of: string;
  tiles: BriefingTile[];
  fresh: { ok: boolean; stale: string[] };
  open_situation_id: string | null;
}

export interface AssistantAnswer {
  briefing?: BriefingCard;
  status: AnswerStatus;
  blocks: AnswerBlock[];
  citations: Citation[];
  evidence_refs: EvidenceRef[];
  trace_id: string;
  degraded: boolean;
  answered_at: ISODateTime;
  clarification_question: string | null;
}

export interface SopSectionView extends Citation {
  body_text: string;
}

export interface SopDocumentView {
  sop_id: string;
  version_id: string;
  sop_title: string;
  version_label: string;
  process_area: string;
  sections: { section_id: string; section_anchor: string; section_title: string }[];
}

export interface NotificationView {
  notification_id: string;
  kind: "plan_change" | "blocker" | "info_request" | "proposal_ready" | "general";
  title: string;
  body: string;
  created_at: ISODateTime;
  read: boolean;
  task_id: string | null;
  situation_id: string | null;
}

export interface DashboardSummary {
  open_by_severity: Record<Severity, number>;
  commitments: { at_risk: number; total: number };
  coverage: { now: number; required: number };
  open_blockers: number;
  pending_decisions: number;
  needs_info: number;
  latest_publication: { revision: number; associates_notified: number; published_at: ISODateTime } | null;
}

export interface TimelineBar {
  task_id: string;
  label: string;
  start: ISODateTime;
  end: ISODateTime;
  tone: Tone;
  ghost: boolean;
  changed: boolean;
}

export interface TimelineLane {
  lane_id: string;
  label: string;
  sublabel: string;
  bars: TimelineBar[];
  protected: { start: ISODateTime; end: ISODateTime; label: string }[];
  breaks: { start: ISODateTime; end: ISODateTime }[];
}

export interface TimelineView {
  window_start: ISODateTime;
  window_end: ISODateTime;
  lanes: TimelineLane[];
  deadlines: { at: ISODateTime; label: string }[];
}

export interface FeedEvent {
  event_id: string;
  at: ISODateTime;
  kind: string;
  text: string;
  situation_id: string | null;
}

export interface StaffView {
  employee_id: string;
  display_name: string;
  role_label: string;
  zone_label: string;
  shift_start: ISODateTime;
  shift_end: ISODateTime;
  break_start: ISODateTime | null;
  break_end: ISODateTime | null;
  available_minutes: number;
  booked_minutes: number;
  skills: { code: string; name: string; proficiency: number; cert_expires: string | null }[];
  current_task: string | null;
  on_shift_now: boolean;
  called_out: boolean;
}

export interface ShipmentView {
  shipment_id: string;
  vendor: string;
  carrier: string;
  status: string;
  expected_at: ISODateTime | null;
  arrived_at: ISODateTime | null;
  dock: string | null;
  processing_status: string;
  cases: number;
  units: number;
}

export interface PickupView {
  order_id: string;
  order_name: string;
  status: string;
  promise_at: ISODateTime;
  exposure: number;
  task_id: string | null;
  at_risk: boolean;
  sku?: string | null;
  product_line?: string | null;
  variant_line?: string | null;
  substitute_sku?: string | null;
  substitute_product_line?: string | null;
  assignee_name?: string | null;
  task_description?: string | null;
  risk_reason?: string | null;
}

export interface InventoryView {
  sku: string;
  title: string;
  department: string;
  zone_label: string;
  on_hand: number;
  reserved: number;
  available: number;
}

export interface RuleView {
  rule_id: string;
  rule_name: string;
  description: string;
  rule_type: string;
  hard: boolean;
  policy_version: string;
}

export interface RuleExecution {
  execution_id: string;
  rule_id: string;
  rule_name: string;
  proposal_id: string;
  fired: boolean;
  inputs: string;
  outcome: string;
  approved: boolean | null;
  at: ISODateTime;
}

export interface AuditEntry {
  audit_id: string;
  at: ISODateTime;
  wall_at: ISODateTime;
  actor: string;
  action: string;
  entity: string;
  entity_id: string;
  request_id: string;
  before: unknown;
  after: unknown;
}

export interface ExecutedAction {
  action_id: string;
  at: ISODateTime;
  action_type: string;
  description: string;
  status: "succeeded" | "failed";
  outbound: string;
  proposal_id: string;
}

export interface ScenarioView {
  scenario_id: string;
  name: string;
  description: string;
  calm_at: ISODateTime;
  event_at: ISODateTime;
  /** Extra stories start only when injected (for example "staff_callout"); the main story has no kind. */
  kind?: string | null;
}

export interface PresenterStep {
  step: number;
  group: "Setup" | "Detect" | "Decide" | "Execute" | "Associate" | "Close";
  label: string;
  done: boolean;
}

export interface DemoState {
  scenarios: ScenarioView[];
  steps: PresenterStep[];
  lumix_degraded: boolean;
  stale_feed: string | null;
  database_is_demo: boolean;
}

export interface Problem {
  code: string;
  title: string;
  detail: string;
  request_id: string;
  status: number;
  extra?: Record<string, unknown>;
}

export type StreamEventKind =
  | "situation_updated"
  | "proposal_ready"
  | "plan_published"
  | "info_requested"
  | "blocker_raised"
  | "clock"
  | "freshness"
  | "reset";

export interface StreamEvent {
  kind: StreamEventKind;
  at: ISODateTime;
  payload: Record<string, unknown>;
}
