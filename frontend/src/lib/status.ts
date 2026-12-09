import {
  AlertCircle,
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  CircleDot,
  Clock,
  Eye,
  Info,
  Loader2,
  type LucideIcon,
  MessageCircleQuestion,
  RefreshCcw,
  Send,
  XCircle,
} from "lucide-react";
import type { LifecycleStep, Severity, SituationStatus, Tone } from "./api/types";

export interface StatusMeta {
  group: string;
  label: string;
  tone: Tone;
  icon: LucideIcon;
}

/** All 17 lifecycle states mapped to plain-language chips (design plan §4). */
export const STATUS_META: Record<SituationStatus, StatusMeta> = {
  detected: { group: "Working", label: "Working on it", tone: "info", icon: Loader2 },
  understanding: { group: "Working", label: "Working on it", tone: "info", icon: Loader2 },
  gathering: { group: "Working", label: "Working on it", tone: "info", icon: Loader2 },
  analysing: { group: "Working", label: "Working on it", tone: "info", icon: Loader2 },
  needs_info: { group: "Needs you", label: "Needs information", tone: "warn", icon: MessageCircleQuestion },
  proposed: { group: "Decision", label: "Waiting for your decision", tone: "risk", icon: CircleDot },
  approved: { group: "Acting", label: "Publishing", tone: "info", icon: Send },
  approved_modified: { group: "Acting", label: "Publishing", tone: "info", icon: Send },
  executing: { group: "Acting", label: "Publishing", tone: "info", icon: Send },
  monitoring: { group: "Watching", label: "Monitoring", tone: "ok", icon: Eye },
  replanning: { group: "Replan", label: "Replanning", tone: "warn", icon: RefreshCcw },
  alternative_requested: { group: "Replan", label: "Replanning", tone: "warn", icon: RefreshCcw },
  escalated: { group: "Stopped", label: "Escalated", tone: "risk", icon: AlertOctagon },
  failed: { group: "Stopped", label: "Failed", tone: "risk", icon: XCircle },
  resolved: { group: "Closed", label: "Resolved", tone: "ok", icon: CheckCircle2 },
  rejected: { group: "Closed", label: "Rejected", tone: "neutral", icon: XCircle },
  dismissed: { group: "Closed", label: "Dismissed", tone: "neutral", icon: XCircle },
};

export const STATUS_GROUPS = ["Working", "Needs you", "Decision", "Acting", "Watching", "Replan", "Stopped", "Closed"] as const;

export const OPEN_GROUPS = new Set(["Working", "Needs you", "Decision", "Acting", "Watching", "Replan", "Stopped"]);

export interface SeverityMeta {
  label: string;
  icon: LucideIcon;
  rank: number;
}

export const SEVERITY_META: Record<Severity, SeverityMeta> = {
  critical: { label: "Critical", icon: AlertOctagon, rank: 0 },
  high: { label: "High", icon: AlertTriangle, rank: 1 },
  medium: { label: "Medium", icon: AlertCircle, rank: 2 },
  low: { label: "Low", icon: Info, rank: 3 },
};

export const LIFECYCLE_STEPS: { step: LifecycleStep; label: string }[] = [
  { step: "identify", label: "Identify" },
  { step: "understand", label: "Understand" },
  { step: "gather", label: "Gather" },
  { step: "solvability", label: "Solvability" },
  { step: "solve", label: "Solve and impact" },
  { step: "propose", label: "Propose" },
  { step: "approve", label: "Approve" },
  { step: "execute", label: "Execute" },
  { step: "monitor", label: "Monitor" },
];

export const STALE_ICON = Clock;

/** Traffic-light labels for task / commitment chips (guided flow). */
export const STATUS_LIGHT: Record<Tone, { label: string; chip: Tone }> = {
  risk: { label: "Needs action", chip: "risk" },
  warn: { label: "Pending", chip: "warn" },
  info: { label: "In progress", chip: "info" },
  ok: { label: "Complete", chip: "ok" },
  neutral: { label: "Not started", chip: "neutral" },
};
