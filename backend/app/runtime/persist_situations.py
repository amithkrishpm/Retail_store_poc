"""Write-through persistence for situations and proposals (store_app)."""

from __future__ import annotations

import json
from typing import Any

from backend.app.database import get_conn

PLAYBOOK = ("PB-INBOUND-LATE", "1.0")


def upsert_situation(store_id: str, sit: dict[str, Any]) -> None:
    status = sit.get("status", "detected")
    if status == "proposed":
        db_status = "proposed"
    elif status == "monitoring":
        db_status = "monitoring"
    elif status == "resolved":
        db_status = "resolved"
    else:
        db_status = status if status in ("detected", "executing") else "proposed"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO situations (
                    situation_id, store_id, playbook_id, playbook_version, situation_type, category,
                    severity, status, source_kind, dedup_key, title, summary, detected_at, presentation
                ) VALUES (%s,%s,%s,%s,%s,'inbound',%s,%s,'system',%s,%s,%s,%s,'{}'::jsonb)
                ON CONFLICT (situation_id) DO UPDATE SET
                    status = EXCLUDED.status, title = EXCLUDED.title, summary = EXCLUDED.summary,
                    severity = EXCLUDED.severity, row_version = situations.row_version + 1
                """,
                (
                    sit["situation_id"],
                    store_id,
                    PLAYBOOK[0],
                    PLAYBOOK[1],
                    sit.get("type", "inbound_delay"),
                    sit.get("severity", "high"),
                    db_status,
                    f"dedup-{sit['situation_id']}",
                    sit.get("title", ""),
                    sit.get("summary", ""),
                    sit.get("detected_at"),
                ),
            )


def upsert_proposal(store_id: str, prop: dict[str, Any], sit: dict[str, Any]) -> None:
    frozen = prop.get("frozen") or {}
    alts = frozen.get("alternatives") or []
    rec = frozen.get("recommended")
    lifecycle = "proposed"
    if prop.get("status") == "executed":
        lifecycle = "approved"
    elif prop.get("status") == "superseded":
        lifecycle = "superseded"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO decision_proposals (
                    proposal_id, store_id, trigger_event_id, snapshot_version, policy_version,
                    generated_at, is_feasible, baseline_metrics, alternatives, recommended_changes,
                    assumptions, evidence_refs, lifecycle_status, situation_id, impact, solvability, method_trace
                ) VALUES (
                    %s,%s,%s,%s,'1.0.0',%s,true,%s::jsonb,%s::jsonb,%s::jsonb,'[]'::jsonb,'[]'::jsonb,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb
                )
                ON CONFLICT (proposal_id) DO UPDATE SET
                    lifecycle_status = EXCLUDED.lifecycle_status,
                    alternatives = EXCLUDED.alternatives,
                    situation_id = EXCLUDED.situation_id
                """,
                (
                    prop["proposal_id"],
                    store_id,
                    prop.get("supersedes_id") or prop["proposal_id"],
                    prop.get("snapshot_version", 1),
                    prop.get("created_at"),
                    json.dumps({"recommended_alternative": rec}),
                    json.dumps(alts),
                    json.dumps([]),
                    lifecycle,
                    sit["situation_id"],
                    json.dumps({}),
                    json.dumps(frozen.get("solvability") or {}),
                    json.dumps({"recommended": rec}),
                ),
            )
            cur.execute(
                "UPDATE situations SET current_proposal_id = %s WHERE situation_id = %s",
                (prop["proposal_id"], sit["situation_id"]),
            )