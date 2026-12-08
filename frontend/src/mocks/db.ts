/**
 * Mock API state: a mutable copy of the DB snapshot, persisted in localStorage so every tab
 * (lead window, associate phone window) sees the same store, with events broadcast between tabs.
 */
import type { StreamEvent, StreamEventKind } from "@/lib/api/types";
import { MOCK_STREAM_CHANNEL } from "@/lib/stream";
import scenariosJson from "./data/scenarios.json";
import snapshotJson from "./data/snapshot.json";

export type Snapshot = typeof snapshotJson;
export type SnapTask = Snapshot["tasks"][number] & {
  has_blocker?: boolean;
  remaining_duration_minutes?: number;
  percent_complete?: number;
  blocker_reason?: string | null;
  acknowledged_by?: string[];
  change_note?: { revision: number; what: string; why: string } | null;
};
type RawScenario = (typeof scenariosJson)["scenarios"][number];
export type Scenario = Extract<RawScenario, { trigger: { shipment_id: string } }>;
// The offline preview only knows the late-truck story; extra stories (e.g. a call-out) run on the live backend.
export const SCENARIOS = {
  ...scenariosJson,
  scenarios: scenariosJson.scenarios.filter((x): x is Scenario => "shipment_id" in x.trigger),
};

export interface StoredSituation {
  situation_id: string;
  type: string;
  severity: "critical" | "high" | "medium" | "low";
  status: string;
  title: string;
  summary: string;
  detected_at: string;
  updated_at: string;
  proposal_ids: string[];
  data: Record<string, unknown>;
  dismiss_reason?: string | null;
}

export interface StoredEvent {
  event_id: string;
  situation_id: string | null;
  at: string;
  kind: string;
  label: string;
  detail: string;
  actor: string;
}

export interface StoredProposal {
  proposal_id: string;
  situation_id: string;
  status: string;
  proposal_revision: number;
  plan_revision: number;
  snapshot_version: number;
  created_at: string;
  constraints: string[];
  supersedes_id: string | null;
  superseded_by_id: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  viewed: boolean;
  explained: boolean;
  /** Content computed at creation; a proposal never changes after it is proposed. */
  frozen?: {
    alternatives: import("@/lib/api/types").Alternative[];
    recommended: string;
    solvability: import("@/lib/api/types").Solvability;
    original_deadline_at: string | null;
    assumptions?: string[];
  };
}

export interface StoredBlocker {
  blocker_id: string;
  task_id: string;
  reported_by: string;
  reason_code: string;
  note: string;
  reported_at: string;
  status: "open" | "acknowledged" | "in_progress" | "escalated" | "resolved";
  situation_id: string | null;
}

export interface StoredNotification {
  notification_id: string;
  recipient: string;
  kind: "plan_change" | "blocker" | "info_request" | "proposal_ready" | "general";
  title: string;
  body: string;
  created_at: string;
  read: boolean;
  task_id: string | null;
  situation_id: string | null;
}

export interface MockState {
  version: number;
  snapshot: Snapshot;
  tasks: SnapTask[];
  shipments: Snapshot["shipments"];
  heartbeats: Snapshot["heartbeats"];
  clock: { anchor_logical: string; anchor_wall: number; mode: "paused" | "running" | "replay"; snapshot_version: number };
  plan_revision: number;
  publications: { revision: number; published_at: string; proposal_id: string; associates_notified: number; changes: { task_id: string; what: string; why: string }[]; recipients: string[] }[];
  plan_acks: Record<string, number>;
  situations: StoredSituation[];
  events: StoredEvent[];
  proposals: StoredProposal[];
  blockers: StoredBlocker[];
  notifications: StoredNotification[];
  audit: { audit_id: string; at: string; wall_at: string; actor: string; action: string; entity: string; entity_id: string; request_id: string; before: unknown; after: unknown }[];
  executed: { action_id: string; at: string; action_type: string; description: string; status: "succeeded" | "failed"; outbound: string; proposal_id: string }[];
  rule_executions: { execution_id: string; rule_id: string; rule_name: string; proposal_id: string; fired: boolean; inputs: string; outcome: string; approved: boolean | null; at: string }[];
  sessions: Record<string, string>;
  failed_logins: Record<string, { count: number; locked_until: number | null }>;
  idempotency: Record<string, string>;
  flags: Record<string, boolean>;
  lumix_degraded: boolean;
  stale_feed: string | null;
  seq: number;
}

const STORAGE_KEY = "g10x.mock.state.v3";
const STATE_VERSION = 3;

export function freshState(): MockState {
  const snap = structuredClone(snapshotJson) as Snapshot;
  return {
    version: STATE_VERSION,
    snapshot: snap,
    tasks: structuredClone(snap.tasks) as SnapTask[],
    shipments: structuredClone(snap.shipments),
    heartbeats: structuredClone(snap.heartbeats),
    clock: { anchor_logical: snap.clock.logical_now, anchor_wall: Date.now(), mode: "paused", snapshot_version: snap.clock.snapshot_version },
    plan_revision: 1,
    publications: [],
    plan_acks: {},
    situations: [],
    events: [],
    proposals: [],
    blockers: [],
    notifications: [],
    audit: [],
    executed: [],
    rule_executions: [],
    sessions: {},
    failed_logins: {},
    idempotency: {},
    flags: {},
    lumix_degraded: false,
    stale_feed: null,
    seq: 1,
  };
}

export function loadState(): MockState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const s = JSON.parse(raw) as MockState;
      if (s.version === STATE_VERSION) return s;
    }
  } catch {
    /* fall through to a fresh state */
  }
  const s = freshState();
  saveState(s);
  return s;
}

export function saveState(s: MockState) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
}

/** Read, mutate, persist, then broadcast queued events (one transaction per request). */
export function transact<T>(fn: (s: MockState, emit: (kind: StreamEventKind, payload?: Record<string, unknown>) => void) => T): T {
  const s = loadState();
  const queued: StreamEvent[] = [];
  const result = fn(s, (kind, payload = {}) => queued.push({ kind, at: logicalNow(s), payload }));
  saveState(s);
  if (queued.length) {
    const ch = new BroadcastChannel(MOCK_STREAM_CHANNEL);
    queued.forEach((e) => ch.postMessage(e));
    ch.close();
  }
  return result;
}

export function nextId(s: MockState, prefix: string): string {
  s.seq += 1;
  return `${prefix}-${String(s.seq).padStart(4, "0")}`;
}

export function logicalNow(s: MockState): string {
  if (s.clock.mode !== "running") return s.clock.anchor_logical;
  const ms = new Date(s.clock.anchor_logical).getTime() + (Date.now() - s.clock.anchor_wall);
  return new Date(Math.floor(ms / 1000) * 1000).toISOString();
}

export function logicalMs(s: MockState): number {
  return new Date(logicalNow(s)).getTime();
}
