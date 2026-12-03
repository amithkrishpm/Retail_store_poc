import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SITUATION_CARD_REGISTRY, SituationCard } from "@/components/domain/situation-cards";
import type { SituationView } from "@/lib/api/types";

const base: SituationView = {
  situation_id: "S-1",
  type: "brand_new_type",
  type_label: "Brand new type",
  severity: "low",
  status: "detected",
  title: "Unregistered situation",
  summary: "",
  detected_at: "2026-01-01T12:00:00Z",
  updated_at: "2026-01-01T12:00:00Z",
  impact_rank: 1,
  affected_count: 1,
  original_deadline_at: null,
  presentation: { card_type: "never_registered", headline: "Fallback headline", facts: [{ label: "Fact label", value: "Fact value" }], deadlines: [], entities: [], actions_hint: [] },
  solvability: { passed: false, checks_passed: 0, checks_total: 8, checks: [] },
  current_proposal_id: null,
  proposal_ids: [],
  lifecycle_step: "identify",
  lifecycle_failed_reason: null,
  next_step: { label: "", description: "", action: "none", target_id: null },
  evidence_refs: [],
  sop_citations: [],
  escalation: null,
};

describe("situation card registry", () => {
  it("does not register the test card type", () => {
    expect(SITUATION_CARD_REGISTRY["never_registered"]).toBeUndefined();
  });

  it("renders the generic card for an unknown card_type", () => {
    render(<SituationCard situation={base} />);
    expect(screen.getByText("Fallback headline")).toBeInTheDocument();
    expect(screen.getByText("Fact label")).toBeInTheDocument();
    expect(screen.getByText("Fact value")).toBeInTheDocument();
  });
});
