import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useConnection } from "../stream";
import { ApiError, api, clearTabAuthenticated, ensureDevSignedOutUnlessTabAuth, newIdempotencyKey } from "./client";
import type {
  ApproveRequest,
  ApproveResponse,
  AssistantAnswer,
  AuditEntry,
  AuthConfig,
  BlockerReason,
  BlockerView,
  ClockView,
  DashboardSummary,
  DemoState,
  ExecutedAction,
  FeedEvent,
  FreshnessView,
  InventoryView,
  Modification,
  NotificationView,
  PickupView,
  PlanChangeBanner,
  ProposalView,
  RuleExecution,
  RuleView,
  Session,
  ShipmentView,
  SituationEvent,
  SituationView,
  SopDocumentView,
  SopSectionView,
  StaffView,
  TaskView,
  TimelineView,
  ValidateResponse,
} from "./types";

export const qk = {
  session: ["session"] as const,
  authConfig: ["auth-config"] as const,
  clock: ["clock"] as const,
  freshness: ["freshness"] as const,
  dashboard: ["dashboard"] as const,
  situations: ["situations"] as const,
  situation: (id: string) => ["situations", id] as const,
  situationEvents: (id: string) => ["situations", id, "events"] as const,
  proposal: (id: string) => ["proposals", id] as const,
  proposals: ["proposals"] as const,
  timeline: (proposalId: string | null, view: string) => ["timeline", proposalId, view] as const,
  feed: ["feed"] as const,
  tasks: ["tasks"] as const,
  task: (id: string) => ["tasks", id] as const,
  planBanner: ["plan-banner"] as const,
  blockers: ["blockers"] as const,
  blockerReasons: ["blocker-reasons"] as const,
  notifications: ["notifications"] as const,
  staff: ["staff"] as const,
  shipments: ["shipments"] as const,
  pickups: ["pickups"] as const,
  inventory: ["inventory"] as const,
  rules: ["rules"] as const,
  ruleExecutions: ["rule-executions"] as const,
  audit: ["audit"] as const,
  executed: ["executed"] as const,
  demo: ["demo"] as const,
};

/** Poll every 15 s only while the live stream is down (Plan §21.4). */
function usePollingFallback() {
  const status = useConnection((s) => s.status);
  return status === "live" ? false : 15_000;
}

export const useAuthConfig = () => useQuery({ queryKey: qk.authConfig, queryFn: () => api<AuthConfig>("/auth/config") });
/** `null` means "signed out" (a 401 is an answer, not a failure) so guards redirect instead of retrying. */
async function fetchSession(): Promise<Session | null> {
  await ensureDevSignedOutUnlessTabAuth();
  try {
    return await api<Session>("/auth/me");
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) {
      clearTabAuthenticated();
      return null;
    }
    throw e;
  }
}
export const useSession = () => useQuery({ queryKey: qk.session, queryFn: fetchSession, retry: false, staleTime: 60_000 });

export function useClockQuery() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.clock, queryFn: () => api<ClockView>("/clock"), refetchInterval });
}

export function useFreshness() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.freshness, queryFn: () => api<FreshnessView>("/freshness"), refetchInterval });
}

export function useDashboard() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.dashboard, queryFn: () => api<DashboardSummary>("/dashboard/summary"), refetchInterval });
}

export function useSituations() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.situations, queryFn: () => api<SituationView[]>("/situations"), refetchInterval });
}

export const useSituation = (id: string) =>
  useQuery({ queryKey: qk.situation(id), queryFn: () => api<SituationView>(`/situations/${id}`), enabled: !!id });
export const useSituationEvents = (id: string) =>
  useQuery({ queryKey: qk.situationEvents(id), queryFn: () => api<SituationEvent[]>(`/situations/${id}/events`), enabled: !!id });
export const useProposal = (id: string) =>
  useQuery({ queryKey: qk.proposal(id), queryFn: () => api<ProposalView>(`/proposals/${id}`) });
export const usePendingProposals = () =>
  useQuery({ queryKey: qk.proposals, queryFn: () => api<ProposalView[]>("/proposals?status=proposed") });

export function useTimeline(proposalId: string | null, view: "current" | "before" | "after") {
  const params = new URLSearchParams({ view });
  if (proposalId) params.set("proposal_id", proposalId);
  return useQuery({
    queryKey: qk.timeline(proposalId, view),
    queryFn: () => api<TimelineView>(`/timeline?${params.toString()}`),
  });
}

export function useFeed() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.feed, queryFn: () => api<FeedEvent[]>("/events/feed"), refetchInterval });
}

export function useTasks() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.tasks, queryFn: () => api<TaskView[]>("/tasks"), refetchInterval });
}
export const useTask = (id: string) => useQuery({ queryKey: qk.task(id), queryFn: () => api<TaskView>(`/tasks/${id}`) });
export const usePlanBanner = () =>
  useQuery({ queryKey: qk.planBanner, queryFn: () => api<PlanChangeBanner | null>("/tasks/plan-change") });

export function useBlockers() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.blockers, queryFn: () => api<BlockerView[]>("/blockers"), refetchInterval });
}
export const useBlockerReasons = () =>
  useQuery({ queryKey: qk.blockerReasons, queryFn: () => api<BlockerReason[]>("/blockers/reasons"), staleTime: Infinity });

export function useNotifications() {
  const refetchInterval = usePollingFallback();
  return useQuery({ queryKey: qk.notifications, queryFn: () => api<NotificationView[]>("/notifications"), refetchInterval });
}

export const useStaff = () => useQuery({ queryKey: qk.staff, queryFn: () => api<StaffView[]>("/staff") });
export const useShipments = () => useQuery({ queryKey: qk.shipments, queryFn: () => api<ShipmentView[]>("/shipments") });
export const usePickups = () => useQuery({ queryKey: qk.pickups, queryFn: () => api<PickupView[]>("/pickups") });
export const useInventory = () => useQuery({ queryKey: qk.inventory, queryFn: () => api<InventoryView[]>("/inventory") });
export const useRules = () => useQuery({ queryKey: qk.rules, queryFn: () => api<RuleView[]>("/rules") });
export const useRuleExecutions = () =>
  useQuery({ queryKey: qk.ruleExecutions, queryFn: () => api<RuleExecution[]>("/rules/executions") });
export const useAudit = () => useQuery({ queryKey: qk.audit, queryFn: () => api<AuditEntry[]>("/audit") });
export const useExecuted = () => useQuery({ queryKey: qk.executed, queryFn: () => api<ExecutedAction[]>("/executed") });
export const useDemoState = () => useQuery({ queryKey: qk.demo, queryFn: () => api<DemoState>("/demo/state") });

export const useSopDocuments = () => useQuery({ queryKey: ["sop"], queryFn: () => api<SopDocumentView[]>("/sop"), staleTime: Infinity });

export const fetchSopSection = (versionId: string, sectionId: string) =>
  api<SopSectionView>(`/sop/${encodeURIComponent(versionId)}/sections/${encodeURIComponent(sectionId)}`);

/** Mutations: never optimistic; each logical action carries one Idempotency-Key. */
function useInvalidateAll() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "session" && q.queryKey[0] !== "auth-config" });
}

export function useApprove(proposalId: string) {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ body, key }: { body: ApproveRequest; key: string }) =>
      api<ApproveResponse>(`/proposals/${proposalId}/approve`, { method: "POST", body, idempotencyKey: key }),
    onSuccess: invalidate,
  });
}

export function useReject(proposalId: string) {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ reason, key }: { reason: string; key: string }) =>
      api<void>(`/proposals/${proposalId}/reject`, { method: "POST", body: { reason }, idempotencyKey: key }),
    onSuccess: invalidate,
  });
}

export function useRequestAlternative(proposalId: string) {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ constraints, note, key }: { constraints: string[]; note: string; key: string }) =>
      api<{ proposal_id: string }>(`/proposals/${proposalId}/request-alternative`, {
        method: "POST",
        body: { constraints, note },
        idempotencyKey: key,
      }),
    onSuccess: invalidate,
  });
}

export const validateModifications = (proposalId: string, alternativeId: string, modifications: Modification[]) =>
  api<ValidateResponse>(`/proposals/${proposalId}/validate`, {
    method: "POST",
    body: { alternative_id: alternativeId, modifications },
  });

export function useExplainProposal() {
  return useMutation({
    mutationFn: (proposalId: string) =>
      api<AssistantAnswer>(`/proposals/${proposalId}/explain`, { method: "POST", idempotencyKey: newIdempotencyKey() }),
  });
}

export function useTaskHelp() {
  return useMutation({
    mutationFn: ({ taskId, question, onBehalfOf }: { taskId: string; question: string; onBehalfOf?: string }) =>
      api<AssistantAnswer>(`/tasks/${taskId}/help`, {
        method: "POST",
        body: { question, on_behalf_of: onBehalfOf ?? null },
        idempotencyKey: newIdempotencyKey(),
      }),
  });
}

export function useSituationAssist() {
  return useMutation({
    mutationFn: (situationId: string) =>
      api<AssistantAnswer>(`/situations/${situationId}/explain`, { method: "POST", idempotencyKey: newIdempotencyKey() }),
  });
}

export function useAssistantFeedback() {
  return useMutation({
    mutationFn: ({ traceId, helpful }: { traceId: string; helpful: boolean }) =>
      api<void>("/assistant/feedback", { method: "POST", body: { trace_id: traceId, helpful } }),
  });
}

export function useLumixChat() {
  return useMutation({
    mutationFn: (body: {
      message: string;
      anchor?: { kind: string; id: string };
      /** Last few turns so follow-ups like "and which tasks does that move?" resolve correctly. */
      history?: { role: "user" | "assistant"; text: string }[];
    }) =>
      api<AssistantAnswer>("/assistant/chat", { method: "POST", body, idempotencyKey: newIdempotencyKey() }),
  });
}

export function useLumixBriefing() {
  return useQuery({
    queryKey: ["assistant", "briefing"],
    queryFn: () => api<AssistantAnswer>("/assistant/briefing"),
    staleTime: 60_000,
  });
}

export function useReportBlocker(taskId: string) {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ reason_code, note, key }: { reason_code: string; note: string; key: string }) =>
      api<BlockerView>(`/tasks/${taskId}/blockers`, { method: "POST", body: { reason_code, note }, idempotencyKey: key }),
    onSuccess: invalidate,
  });
}

export function useBlockerAction() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ blockerId, action, body }: { blockerId: string; action: "ack" | "resolve" | "replan"; body?: { constraints: string[]; note: string } }) =>
      api<BlockerView>(`/blockers/${blockerId}/${action}`, { method: "POST", body, idempotencyKey: newIdempotencyKey() }),
    onSuccess: invalidate,
  });
}

export function useTaskAction() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ taskId, action }: { taskId: string; action: "ack" | "complete" }) =>
      api<TaskView>(`/tasks/${taskId}/${action}`, { method: "POST", idempotencyKey: newIdempotencyKey() }),
    onSuccess: invalidate,
  });
}

export function useAckPlan() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (revision: number) => api<void>("/tasks/plan-change/ack", { method: "POST", body: { revision } }),
    onSuccess: invalidate,
  });
}

export function useMarkNotificationRead() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: invalidate,
  });
}

export function useSituationAction() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ id, action, reason }: { id: string; action: "dismiss" | "reopen"; reason?: string }) =>
      api<SituationView>(`/situations/${id}/${action}`, { method: "POST", body: { reason: reason ?? null } }),
    onSuccess: invalidate,
  });
}

export function useDemoAction() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => api<unknown>(`/demo/${path}`, { method: "POST", body }),
    onSuccess: invalidate,
  });
}
