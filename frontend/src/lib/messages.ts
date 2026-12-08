import { ApiError } from "./api/client";

/** Plain-language text for every API error code (design plan §8.2). */
export const ERROR_MESSAGES: Record<string, string> = {
  STALE_PROPOSAL: "This plan changed while you were reviewing. Review the refreshed proposal.",
  PROPOSAL_NOT_ACTIVE: "This proposal has already been decided.",
  MODIFIED_PROPOSAL_INFEASIBLE: "Your changes break a hard rule. See the reasons below.",
  IDEMPOTENCY_CONFLICT: "That action was already sent with different details. Refresh and try again.",
  FORBIDDEN_ROLE: "Only the store manager can do this.",
  FORBIDDEN_TASK: "This task is not assigned to you.",
  EVIDENCE_INCOMPLETE: "We do not have enough verified information yet.",
  NO_APPLICABLE_SOP: "No approved guidance found. Your lead has been notified.",
  LUMIX_DEGRADED: "AI explanation unavailable. Showing the plan’s reason codes.",
  VALIDATION_FAILED: "Some details need fixing. The fields are marked.",
  INFO_REQUEST_CLOSED: "This request has closed.",
  DEMO_DISABLED: "Demo controls are not available here.",
  DEMO_RESET_PRIVILEGE: "Reset needs the database admin account. Run python -m src.reset_demo --confirm-demo from the repo, or set PGPASSWORD for postgres and restart the backend.",
  NON_DEMO_DATABASE: "Demo controls are not available here.",
  INVALID_CREDENTIALS: "Email or password is incorrect.",
  ACCOUNT_LOCKED: "Too many attempts. Try again later.",
  UNAUTHENTICATED: "Your session has ended. Sign in again.",
  NETWORK: "We could not reach the server. Check your connection and retry.",
};

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return ERROR_MESSAGES[err.code] ?? err.problem.detail ?? "Something went wrong.";
  return "Something went wrong.";
}

export function requestId(err: unknown): string | null {
  return err instanceof ApiError ? err.problem.request_id : null;
}
