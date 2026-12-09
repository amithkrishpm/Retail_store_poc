/** Deep-link targets for entity chips and timeline clicks. */
export type EntityKind = "task" | "employee" | "shipment" | "order" | "zone" | "sku";

export function linkFor(kind: EntityKind, id: string): string {
  switch (kind) {
    case "task":
      return `/lead/tasks?open=${encodeURIComponent(id)}`;
    case "employee":
      return `/lead/staff?open=${encodeURIComponent(id)}`;
    case "shipment":
      return `/lead/inbound?open=${encodeURIComponent(id)}`;
    case "order":
      return `/lead/inventory?pickup=${encodeURIComponent(id)}`;
    case "zone":
      return "/lead/tasks";
    case "sku":
      return "/lead/inventory";
    default:
      return "/lead/dashboard";
  }
}

export type WalkthroughStepId = "what" | "why";
export const WALKTHROUGH_STEPS: WalkthroughStepId[] = ["what", "why"];

export function situationDiagnosisPath(situationId: string, track: boolean | WalkthroughStepId | "plan" = false): string {
  if (track === true) return `/lead/situations/${situationId}?view=track`;
  if (track) return `/lead/situations/${situationId}?step=${track}`;
  return `/lead/situations/${situationId}`;
}

export function pickupsAtRiskPath(): string {
  return "/lead/inventory?risk=1";
}