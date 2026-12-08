/** MSW handlers implementing the /api/v1 contract (Plan §22) against the mock state. */
import { HttpResponse, delay, http } from "msw";
import type { ApproveRequest, Modification, PresenterStep } from "@/lib/api/types";
import { type MockState, SCENARIOS, freshState, loadState, logicalMs, logicalNow, nextId, saveState, transact } from "./db";
import { addEvent, applyApproval, createProposal, detect, employee, iso, ms, notify, scenarioById, situationAnalysis, staleFeeds, task, taskAssignees, validate } from "./engine";
import { explainProposal, explainSituation, taskHelp } from "./lumix";
import {
  blockerView,
  dashboardSummary,
  feedView,
  freshnessView,
  planBanner,
  proposalView,
  sessionView,
  situationView,
  staffView,
  taskView,
  timelineView,
} from "./views";

const B = "/api/v1";
const rid = () => `req_${Math.random().toString(36).slice(2, 10)}`;

function ok(body: unknown, status = 200) {
  return HttpResponse.json(body as Record<string, unknown>, { status, headers: { "X-Request-ID": rid() } });
}

function problem(status: number, code: string, detail: string, extra?: Record<string, unknown>) {
  const request_id = rid();
  return HttpResponse.json(
    { code, title: code.replace(/_/g, " ").toLowerCase(), detail, request_id, extra },
    { status, headers: { "Content-Type": "application/problem+json", "X-Request-ID": request_id } },
  );
}

function who(request: Request, s: MockState): string | null {
  const token = request.headers.get("X-Mock-Session");
  return token ? (s.sessions[token] ?? null) : null;
}

function roleOf(s: MockState, emp: string) {
  return s.snapshot.users.find((u) => u.employee_id === emp)?.app_role ?? "associate";
}

const think = (min = 180, max = 480) => delay(min + Math.random() * (max - min));

function tick(s: MockState) {
  const now = logicalMs(s);
  for (const sit of s.situations) {
    if (sit.type !== "inbound_delay" || sit.status !== "monitoring") continue;
    const a = situationAnalysis(s, sit.situation_id);
    if (a && now >= ms(a.dueAt)) {
      sit.status = "resolved";
      sit.updated_at = a.dueAt;
      addEvent(s, sit.situation_id, "resolved", "Resolved", `All ${a.pickups.length} pickups were planned to finish before ${new Date(a.dueAt).toISOString()}`, "Monitor", a.dueAt);
    }
  }
}

function presenterSteps(s: MockState): PresenterStep[] {
  const f = s.flags;
  const sc = SCENARIOS.scenarios[0]!;
  const rows: [PresenterStep["group"], string, boolean][] = [
    ["Setup", "Reset the scenario", !!f.reset],
    ["Setup", "Lead signs in", !!f.lead_login],
    ["Setup", "Associate signs in on a phone", !!f.associate_login],
    ["Detect", "Calm shift on the dashboard", logicalMs(s) >= ms(sc.calm_at)],
    ["Detect", "Truck checks in at the dock", !!f.truck_checked_in],
    ["Detect", "Situation detected and ranked", !!f.situation_detected],
    ["Decide", "Proposal ready with alternatives", !!f.proposal_ready],
    ["Decide", "Lead opens the proposal", !!f.proposal_viewed],
    ["Decide", "Lead asks LumiX why", !!f.explained],
    ["Decide", "Lead approves and publishes", !!f.approved],
    ["Execute", "Revision published and audited", !!f.published],
    ["Associate", "Associate sees the plan-change banner", !!f.associate_saw_banner],
    ["Associate", "Associate acknowledges the change", !!f.associate_ack],
    ["Associate", "Associate asks for SOP help", !!f.associate_help],
    ["Associate", "Associate reports a blocker", !!f.blocker_reported],
    ["Close", "Lead sees the blocker against the original deadline", !!f.blocker_seen],
    ["Close", "Lead opens the audit trail", !!f.audit_viewed],
  ];
  return rows.map(([group, label, done], i) => ({ step: i + 1, group, label, done }));
}

function idem<T>(s: MockState, request: Request, make: () => T): T {
  const key = request.headers.get("Idempotency-Key");
  if (key && s.idempotency[key]) return JSON.parse(s.idempotency[key]!) as T;
  const out = make();
  if (key) s.idempotency[key] = JSON.stringify(out ?? null);
  return out;
}

export const handlers = [
  // ---------------------------------------------------------------- auth
  http.get(`${B}/auth/config`, async () => {
    const s = loadState();
    const accounts = s.snapshot.users
      .filter((u) => ["EMP-04-001", "EMP-04-005", "EMP-04-006"].includes(u.employee_id))
      .map((u) => {
        const v = sessionView(s, u.employee_id);
        return { email: s.snapshot.employees.find((e) => e.employee_id === u.employee_id)!.email, display_name: v.display_name, role_label: v.role_label, role: v.role };
      });
    return ok({ demo_mode: true, demo_accounts: accounts, demo_password: SCENARIOS.demo_password });
  }),

  http.post(`${B}/auth/login`, async ({ request }) => {
    await think(350, 700);
    const body = (await request.json()) as { email?: string; password?: string };
    const email = (body.email ?? "").trim().toLowerCase();
    return transact((s) => {
      const fl = s.failed_logins[email] ?? { count: 0, locked_until: null };
      if (fl.locked_until && fl.locked_until > Date.now()) {
        return problem(423, "ACCOUNT_LOCKED", "Too many attempts.", { retry_after_seconds: Math.ceil((fl.locked_until - Date.now()) / 1000) });
      }
      const emp = s.snapshot.employees.find((e) => e.email.toLowerCase() === email);
      const user = emp && s.snapshot.users.find((u) => u.employee_id === emp.employee_id);
      if (!user || body.password !== SCENARIOS.demo_password) {
        fl.count += 1;
        if (fl.count >= 5) {
          fl.locked_until = Date.now() + 5 * 60_000;
          fl.count = 0;
        }
        s.failed_logins[email] = fl;
        if (fl.locked_until) return problem(423, "ACCOUNT_LOCKED", "Too many attempts.", { retry_after_seconds: 300 });
        return problem(401, "INVALID_CREDENTIALS", "Email or password is incorrect.");
      }
      delete s.failed_logins[email];
      const token = crypto.randomUUID();
      s.sessions[token] = user.employee_id;
      if (user.app_role === "lead") s.flags.lead_login = true;
      else s.flags.associate_login = true;
      return ok({ token, session: sessionView(s, user.employee_id) });
    });
  }),

  http.post(`${B}/auth/logout`, async ({ request }) =>
    transact((s) => {
      const token = request.headers.get("X-Mock-Session");
      if (token) delete s.sessions[token];
      return new HttpResponse(null, { status: 204 });
    }),
  ),

  http.get(`${B}/auth/me`, async ({ request }) => {
    const s = loadState();
    const emp = who(request, s);
    if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
    return ok(sessionView(s, emp));
  }),

  // ---------------------------------------------------------------- clock / freshness / dashboard
  http.get(`${B}/clock`, async () => {
    const s = loadState();
    return ok({ logical_now: logicalNow(s), mode: s.clock.mode, snapshot_version: s.clock.snapshot_version, timezone: s.snapshot.store.timezone, demo_mode: true });
  }),
  http.get(`${B}/freshness`, async () => ok(freshnessView(loadState()))),
  http.get(`${B}/dashboard/summary`, async () => {
    await think(80, 200);
    return transact((s) => {
      tick(s);
      return ok(dashboardSummary(s));
    });
  }),
  http.get(`${B}/events/feed`, async () => ok(feedView(loadState()))),
  http.get(`${B}/timeline`, async ({ request }) => {
    await think(80, 220);
    const u = new URL(request.url);
    const view = (u.searchParams.get("view") || "current") as "current" | "before" | "after";
    return ok(timelineView(loadState(), u.searchParams.get("proposal_id"), view));
  }),

  // ---------------------------------------------------------------- situations
  http.get(`${B}/situations`, async ({ request }) => {
    await think();
    return transact((s) => {
      tick(s);
      const emp = who(request, s);
      if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
      const list = s.situations.map((x) => situationView(s, x)).sort((a, b) => b.impact_rank - a.impact_rank || ms(b.updated_at) - ms(a.updated_at));
      return ok(list);
    });
  }),
  http.get(`${B}/situations/:id`, async ({ params }) => {
    await think();
    const s = loadState();
    const sit = s.situations.find((x) => x.situation_id === params.id);
    return sit ? ok(situationView(s, sit)) : problem(404, "NOT_FOUND", "Situation not found.");
  }),
  http.get(`${B}/situations/:id/events`, async ({ params }) => {
    const s = loadState();
    return ok(s.events.filter((e) => e.situation_id === params.id).sort((a, b) => ms(a.at) - ms(b.at)));
  }),
  http.post(`${B}/situations/:id/:action`, async ({ params, request }) => {
    await think();
    const action = String(params.action);
    if (action === "explain") {
      await think(600, 1200);
      return transact((s) => ok(explainSituation(s, String(params.id))));
    }
    const body = (await request.json().catch(() => ({}))) as { reason?: string | null };
    return transact((s, emit) => {
      const sit = s.situations.find((x) => x.situation_id === params.id);
      if (!sit) return problem(404, "NOT_FOUND", "Situation not found.");
      const emp = who(request, s);
      if (!emp || roleOf(s, emp) !== "lead") return problem(403, "FORBIDDEN_ROLE", "Only a Shift Lead or Store Manager can do this.");
      if (action === "dismiss") {
        if (!body.reason) return problem(422, "VALIDATION_FAILED", "A reason is required.");
        sit.status = "dismissed";
        sit.dismiss_reason = body.reason;
        addEvent(s, sit.situation_id, "dismissed", "Dismissed", body.reason, emp);
      } else if (action === "reopen") {
        sit.status = "analysing";
        addEvent(s, sit.situation_id, "reopened", "Reopened", "Reopened by the lead", emp);
      }
      sit.updated_at = logicalNow(s);
      emit("situation_updated", { situation_id: sit.situation_id });
      return ok(situationView(s, sit));
    });
  }),

  // ---------------------------------------------------------------- proposals
  http.get(`${B}/proposals`, async () => {
    const s = loadState();
    return ok(s.proposals.filter((p) => p.status === "proposed").map((p) => proposalView(s, p.proposal_id)).filter(Boolean));
  }),
  http.get(`${B}/proposals/:id`, async ({ params, request }) => {
    await think(250, 550);
    return transact((s) => {
      const emp = who(request, s);
      if (!emp || roleOf(s, emp) !== "lead") return problem(403, "FORBIDDEN_ROLE", "Only a Shift Lead or Store Manager can do this.");
      const p = s.proposals.find((x) => x.proposal_id === params.id);
      if (!p) return problem(404, "NOT_FOUND", "Proposal not found.");
      p.viewed = true;
      s.flags.proposal_viewed = true;
      return ok(proposalView(s, p.proposal_id));
    });
  }),
  http.post(`${B}/proposals/:id/validate`, async ({ params, request }) => {
    await think(150, 300);
    const body = (await request.json()) as { alternative_id: string; modifications: Modification[] };
    const s = loadState();
    const pv = proposalView(s, String(params.id));
    const a = pv && situationAnalysis(s, pv.situation_id);
    const alt = pv?.alternatives.find((x) => x.alternative_id === body.alternative_id);
    if (!pv || !a || !alt) return problem(404, "NOT_FOUND", "Proposal not found.");
    const issues = validate(s, a, alt, body.modifications);
    return ok({ feasible: !issues.some((i) => i.severity === "hard"), issues });
  }),
  http.post(`${B}/proposals/:id/approve`, async ({ params, request }) => {
    await think(900, 1400);
    const body = (await request.json()) as ApproveRequest;
    return transact((s, emit) => {
      const emp = who(request, s);
      if (!emp || roleOf(s, emp) !== "lead") return problem(403, "FORBIDDEN_ROLE", "Only a Shift Lead or Store Manager can do this.");
      const key = request.headers.get("Idempotency-Key");
      if (key && s.idempotency[key]) return ok(JSON.parse(s.idempotency[key]!));
      const p = s.proposals.find((x) => x.proposal_id === params.id);
      if (!p) return problem(404, "NOT_FOUND", "Proposal not found.");
      if (p.status !== "proposed") return problem(409, "PROPOSAL_NOT_ACTIVE", "This proposal has already been decided.");
      if (body.expected_revision !== s.plan_revision || body.expected_snapshot_version !== s.clock.snapshot_version) {
        p.status = "stale";
        const newId = createProposal(s, p.situation_id, p.constraints, p.proposal_id);
        p.status = "superseded";
        emit("proposal_ready", { proposal_id: newId });
        return problem(409, "STALE_PROPOSAL", "This plan changed while you were reviewing.", {
          refreshed_proposal_id: newId,
          changes: ["The published plan revision moved on since this proposal was computed."],
        });
      }
      const stale = staleFeeds(s);
      if (stale.length) return problem(422, "EVIDENCE_INCOMPLETE", `${stale.join(", ")} data is stale.`, { stale_feeds: stale });
      const pv = proposalView(s, p.proposal_id)!;
      const alt = pv.alternatives.find((x) => x.alternative_id === body.alternative_id);
      if (!alt || alt.kind === "infeasible" || alt.kind === "baseline") return problem(422, "VALIDATION_FAILED", "Choose a feasible plan.");
      const mods = body.modifications ?? [];
      if (mods.length) {
        const issues = validate(s, situationAnalysis(s, p.situation_id)!, alt, mods);
        if (issues.some((i) => i.severity === "hard") || (issues.length && !body.accept_at_risk) || (issues.length && !body.reason))
          return problem(422, "MODIFIED_PROPOSAL_INFEASIBLE", "Your changes break a rule.", { issues });
      }
      const reqId = rid();
      const res = applyApproval(s, p.proposal_id, alt, mods, emp, reqId, emit);
      if (key) s.idempotency[key] = JSON.stringify(res);
      return ok(res);
    });
  }),
  http.post(`${B}/proposals/:id/reject`, async ({ params, request }) => {
    await think(500, 800);
    const body = (await request.json()) as { reason?: string };
    return transact((s, emit) => {
      const emp = who(request, s);
      if (!emp || roleOf(s, emp) !== "lead") return problem(403, "FORBIDDEN_ROLE", "Only a Shift Lead or Store Manager can do this.");
      if (!body.reason) return problem(422, "VALIDATION_FAILED", "A reason is required.");
      const p = s.proposals.find((x) => x.proposal_id === params.id);
      if (!p) return problem(404, "NOT_FOUND", "Proposal not found.");
      return idem(s, request, () => {
        if (p.status !== "proposed") return problem(409, "PROPOSAL_NOT_ACTIVE", "This proposal has already been decided.");
        p.status = "rejected";
        p.decided_by = emp;
        p.decided_at = logicalNow(s);
        p.decision_reason = body.reason!;
        const sit = s.situations.find((x) => x.situation_id === p.situation_id)!;
        sit.status = "rejected";
        sit.updated_at = logicalNow(s);
        addEvent(s, sit.situation_id, "rejected", "Proposal rejected", body.reason!, emp);
        s.audit.push({ audit_id: nextId(s, "AUD"), at: logicalNow(s), wall_at: new Date().toISOString(), actor: emp, action: "reject", entity: "proposal", entity_id: p.proposal_id, request_id: rid(), before: { status: "proposed" }, after: { status: "rejected", reason: body.reason } });
        emit("situation_updated", { situation_id: sit.situation_id });
        return new HttpResponse(null, { status: 204 });
      });
    });
  }),
  http.post(`${B}/proposals/:id/request-alternative`, async ({ params, request }) => {
    await think(1200, 1800);
    const body = (await request.json()) as { constraints?: string[]; note?: string };
    return transact((s, emit) => {
      const emp = who(request, s);
      if (!emp || roleOf(s, emp) !== "lead") return problem(403, "FORBIDDEN_ROLE", "Only a Shift Lead or Store Manager can do this.");
      const p = s.proposals.find((x) => x.proposal_id === params.id);
      if (!p) return problem(404, "NOT_FOUND", "Proposal not found.");
      if (p.status !== "proposed") return problem(409, "PROPOSAL_NOT_ACTIVE", "This proposal has already been decided.");
      const sit = s.situations.find((x) => x.situation_id === p.situation_id)!;
      addEvent(s, sit.situation_id, "alternative_requested", "Another solution requested", [...(body.constraints ?? []).map((c) => SCENARIOS.constraint_options.find((o) => o.code === c)?.label ?? c), body.note].filter(Boolean).join(" · ") || "No constraints", emp);
      const newId = createProposal(s, sit.situation_id, body.constraints ?? [], p.proposal_id);
      addEvent(s, sit.situation_id, "proposed", "Refreshed proposal ready", "Computed with your constraints", "System");
      sit.status = "proposed";
      sit.updated_at = logicalNow(s);
      emit("proposal_ready", { proposal_id: newId, situation_id: sit.situation_id });
      return ok({ proposal_id: newId });
    });
  }),
  http.post(`${B}/proposals/:id/explain`, async ({ params }) => {
    await think(900, 1600);
    return transact((s) => {
      const p = s.proposals.find((x) => x.proposal_id === params.id);
      if (p) p.explained = true;
      s.flags.explained = true;
      return ok(explainProposal(s, String(params.id)));
    });
  }),

  // ---------------------------------------------------------------- tasks
  http.get(`${B}/tasks/plan-change`, async ({ request }) => {
    return transact((s) => {
      const emp = who(request, s);
      if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
      const b = planBanner(s, emp);
      if (b && roleOf(s, emp) === "associate") s.flags.associate_saw_banner = true;
      return ok(b);
    });
  }),
  http.post(`${B}/tasks/plan-change/ack`, async ({ request }) => {
    const body = (await request.json()) as { revision: number };
    return transact((s) => {
      const emp = who(request, s);
      if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
      s.plan_acks[emp] = body.revision;
      s.flags.associate_ack = true;
      s.tasks.filter((t) => taskAssignees(s, t).includes(emp)).forEach((t) => (t.acknowledged_by = [...new Set([...(t.acknowledged_by ?? []), emp])]));
      addEvent(s, null, "ack", "Plan change acknowledged", `${s.snapshot.employees.find((e) => e.employee_id === emp)?.display_name} acknowledged revision ${body.revision}`, emp);
      return new HttpResponse(null, { status: 204 });
    });
  }),
  http.get(`${B}/tasks`, async ({ request }) => {
    await think();
    const s = loadState();
    const emp = who(request, s);
    if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
    const lead = roleOf(s, emp) === "lead";
    const list = s.tasks
      .filter((t) => (lead ? true : taskAssignees(s, t).includes(emp) && t.status !== "completed"))
      .sort((a, b) => ms(a.planned_start_at) - ms(b.planned_start_at) || a.priority - b.priority)
      .map((t) => taskView(s, t, emp));
    return ok(list);
  }),
  http.get(`${B}/tasks/:id`, async ({ params, request }) => {
    await think();
    const s = loadState();
    const emp = who(request, s);
    const t = task(s, String(params.id));
    if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
    if (!t) return problem(404, "NOT_FOUND", "Task not found.");
    if (roleOf(s, emp) !== "lead" && !taskAssignees(s, t).includes(emp)) return problem(403, "FORBIDDEN_TASK", "This task is not assigned to you.");
    return ok(taskView(s, t, emp));
  }),
  http.post(`${B}/tasks/:id/help`, async ({ params, request }) => {
    await think(900, 1700);
    const body = (await request.json()) as { question: string; on_behalf_of?: string | null };
    return transact((s) => {
      const emp = who(request, s);
      if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
      if (roleOf(s, emp) === "associate") s.flags.associate_help = true;
      const ans = taskHelp(s, String(params.id), body.question ?? "");
      if (ans.status === "no_guidance") {
        for (const l of s.snapshot.users.filter((u) => u.app_role === "lead")) {
          notify(s, l.employee_id, { kind: "general", title: "SOP gap reported", body: `No approved guidance for: “${body.question}”`, task_id: String(params.id), situation_id: null });
        }
      }
      return ok(ans);
    });
  }),
  http.post(`${B}/tasks/:id/blockers`, async ({ params, request }) => {
    await think(500, 900);
    const body = (await request.json()) as { reason_code?: string; note?: string };
    return transact((s, emit) => {
      const emp = who(request, s);
      const t = task(s, String(params.id));
      if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
      if (!t) return problem(404, "NOT_FOUND", "Task not found.");
      if (!taskAssignees(s, t).includes(emp)) return problem(403, "FORBIDDEN_TASK", "This task is not assigned to you.");
      if (!body.reason_code) return problem(422, "VALIDATION_FAILED", "Choose what is blocking you.");
      return idem(s, request, () => {
        const reason = SCENARIOS.blocker_reasons.find((r) => r.code === body.reason_code);
        const name = s.snapshot.employees.find((e) => e.employee_id === emp)?.display_name ?? emp;
        const sid = nextId(s, "SIT");
        const bid = nextId(s, "BLK");
        s.situations.push({
          situation_id: sid,
          type: "task_blocker",
          severity: "high",
          status: "analysing",
          title: `${reason?.label ?? "Blocker"}: ${t.title}`,
          summary: `${name} reported “${reason?.label ?? body.reason_code}” on ${t.title}. Original deadline ${new Date(t.original_due_at).toLocaleTimeString("en-GB", { timeZone: "America/New_York", hour: "2-digit", minute: "2-digit" })}.`,
          detected_at: logicalNow(s),
          updated_at: logicalNow(s),
          proposal_ids: [],
          data: { task_id: t.task_id, reason_label: reason?.label, reporter: name, note: body.note ?? "" },
        });
        s.blockers.push({ blocker_id: bid, task_id: t.task_id, reported_by: emp, reason_code: body.reason_code!, note: body.note ?? "", reported_at: logicalNow(s), status: "open", situation_id: sid });
        addEvent(s, sid, "detected", "Blocker reported", `${name}: ${reason?.label}`, name);
        for (const l of s.snapshot.users.filter((u) => u.app_role === "lead")) {
          notify(s, l.employee_id, { kind: "blocker", title: "Blocker reported", body: `${name}: ${reason?.label} on ${t.title}`, task_id: t.task_id, situation_id: sid });
        }
        s.flags.blocker_reported = true;
        emit("blocker_raised", { blocker_id: bid, situation_id: sid });
        return ok(blockerView(s, s.blockers.at(-1)!));
      });
    });
  }),
  http.post(`${B}/tasks/:id/:action`, async ({ params, request }) =>
    transact((s, emit) => {
      const emp = who(request, s);
      const t = task(s, String(params.id));
      if (!emp || !t) return problem(404, "NOT_FOUND", "Task not found.");
      if (roleOf(s, emp) !== "lead" && !taskAssignees(s, t).includes(emp)) return problem(403, "FORBIDDEN_TASK", "This task is not assigned to you.");
      if (params.action === "complete") {
        t.status = "completed";
        t.remaining_duration_minutes = 0;
        t.percent_complete = 100;
        addEvent(s, null, "task", "Task completed", `${t.title}`, s.snapshot.employees.find((e) => e.employee_id === emp)?.display_name ?? emp);
      } else if (params.action === "ack") {
        t.acknowledged_by = [...new Set([...(t.acknowledged_by ?? []), emp])];
      }
      emit("situation_updated", {});
      return ok(taskView(s, t, emp));
    }),
  ),

  // ---------------------------------------------------------------- blockers
  http.get(`${B}/blockers/reasons`, async () => ok(SCENARIOS.blocker_reasons)),
  http.get(`${B}/blockers`, async () => {
    await think();
    const s = loadState();
    return ok(s.blockers.map((b) => blockerView(s, b)).reverse());
  }),
  http.post(`${B}/blockers/:id/:action`, async ({ params, request }) => {
    await think(300, 600);
    const body = (await request.json().catch(() => ({}))) as { constraints?: string[]; note?: string };
    return transact((s, emit) => {
      const emp = who(request, s);
      if (!emp || roleOf(s, emp) !== "lead") return problem(403, "FORBIDDEN_ROLE", "Only a Shift Lead or Store Manager can do this.");
      const b = s.blockers.find((x) => x.blocker_id === params.id);
      if (!b) return problem(404, "NOT_FOUND", "Blocker not found.");
      const sit = s.situations.find((x) => x.situation_id === b.situation_id);
      const lead = s.snapshot.employees.find((e) => e.employee_id === emp)?.display_name ?? emp;
      if (params.action === "ack") {
        b.status = "acknowledged";
        s.flags.blocker_seen = true;
        if (sit) addEvent(s, sit.situation_id, "acknowledged", "Blocker acknowledged", `By ${lead}`, lead);
        notify(s, b.reported_by, { kind: "blocker", title: "Your lead has seen your blocker", body: `${lead} acknowledged it.`, task_id: b.task_id, situation_id: b.situation_id });
      } else if (params.action === "resolve") {
        b.status = "resolved";
        if (sit) {
          sit.status = "resolved";
          addEvent(s, sit.situation_id, "resolved", "Blocker resolved", `By ${lead}`, lead);
        }
      } else if (params.action === "replan") {
        s.flags.blocker_seen = true;
        if (b.status === "open") b.status = "acknowledged";
        if (sit) {
          const pid = createProposal(s, sit.situation_id, body.constraints ?? [], null);
          sit.status = "proposed";
          addEvent(s, sit.situation_id, "proposed", "Replan requested", body.note || "Plan options built", lead);
          emit("proposal_ready", { situation_id: sit.situation_id, proposal_id: pid, blocker_id: b.blocker_id });
          return ok({ ...blockerView(s, b), proposal_id: pid });
        }
      }
      if (sit) sit.updated_at = logicalNow(s);
      emit("blocker_raised", { blocker_id: b.blocker_id });
      return ok(blockerView(s, b));
    });
  }),

  // ---------------------------------------------------------------- notifications
  http.get(`${B}/notifications`, async ({ request }) => {
    const s = loadState();
    const emp = who(request, s);
    if (!emp) return problem(401, "UNAUTHENTICATED", "Sign in to continue.");
    return ok(s.notifications.filter((n) => n.recipient === emp).reverse());
  }),
  http.post(`${B}/notifications/:id/read`, async ({ params }) =>
    transact((s) => {
      const n = s.notifications.find((x) => x.notification_id === params.id);
      if (n) n.read = true;
      return new HttpResponse(null, { status: 204 });
    }),
  ),

  // ---------------------------------------------------------------- reference views
  http.get(`${B}/staff`, async () => {
    await think();
    return ok(staffView(loadState()));
  }),
  http.get(`${B}/shipments`, async () => {
    await think();
    const s = loadState();
    return ok(
      s.shipments.map((x) => ({
        shipment_id: x.shipment_nbr,
        vendor: x.vendor_name,
        carrier: x.carrier_code,
        status: x.status,
        expected_at: x.expected_receipt_date,
        arrived_at: x.actual_arrival_date,
        dock: x.dock_door,
        processing_status: x.processing_status,
        cases: x.total_cases,
        units: x.total_units,
      })),
    );
  }),
  http.get(`${B}/pickups`, async () => {
    await think();
    const s = loadState();
    const inbound = s.situations.find((x) => x.type === "inbound_delay");
    const analysis = inbound && !s.publications.length ? situationAnalysis(s, inbound.situation_id) : null;
    const risk = new Set(analysis?.atRisk.map((t) => t.source_reference_id) ?? []);
    const conflictName = analysis?.conflictPerson ? employee(s, analysis.conflictPerson)?.display_name : null;
    const dockEnd = analysis?.dock.planned_end_at;
    type InvRow = (typeof s.snapshot.inventory)[0] & { brand_name?: string; retail_price?: number };
    const pickupLine = (fid: string | number) =>
      (s.snapshot as { pickup_lines?: { fulfillment_order_id: number; sku: string; product_title: string; variant_title?: string }[] }).pickup_lines?.find(
        (ln) => String(ln.fulfillment_order_id) === String(fid),
      );
    const pickupTask = (orderName: string, fid: string | number) => {
      const id = String(fid);
      let t = s.tasks.find((x) => x.source_reference_id === id);
      if (!t) {
        const hint = orderName.replace(/^#/, "");
        t = s.tasks.find((x) => hint && (x.title ?? "").includes(hint));
      }
      return t;
    };
    const productFromTask = (t: (typeof s.tasks)[0] | undefined) => {
      const desc = t?.description ?? "";
      let m = /Pick\s+\d+x\s+(.+?)\s+\(/i.exec(desc);
      if (m) return m[1].trim();
      m = /Pick\s+\d+x\s+(.+?)\s+and\s+stage/i.exec(desc);
      if (m) return m[1].trim();
      return t?.title?.replace("BOPIS Pick & Stage ", "") ?? null;
    };
    const substituteSkus = (sku: string) => {
      const ref = s.snapshot.inventory.find((i) => i.sku === sku) as InvRow | undefined;
      if (!ref?.parent_style) return [];
      const { parent_style: style, brand_name: brand, department: dept, retail_price: price } = ref;
      return s.snapshot.inventory
        .filter((i) => {
          const r = i as InvRow;
          if (r.sku === sku) return false;
          if (r.parent_style !== style) return false;
          if (brand && r.brand_name !== brand) return false;
          if (dept && r.department !== dept) return false;
          if (price != null && r.retail_price !== price) return false;
          return (r.available_to_promise ?? r.sellable_on_hand ?? 0) >= 1;
        })
        .map((i) => i.sku);
    };
    const rows = s.snapshot.pickups.map((o) => {
      const t = pickupTask(o.order_name, o.fulfillment_order_id);
      const line = pickupLine(o.fulfillment_order_id);
      const atRisk = risk.has(String(o.fulfillment_order_id));
      const assigneeId = t?.assigned_to ?? (t ? taskAssignees(s, t)[0] : undefined);
      const assigneeName = assigneeId ? employee(s, assigneeId)?.display_name : null;
      let sku = line?.sku ?? null;
      if (!sku && t?.description) {
        const sm = /\(([A-Z0-9-]+)\)/.exec(t.description);
        if (sm) sku = sm[1];
      }
      const product_line = line?.product_title ?? productFromTask(t);
      const subs = sku ? substituteSkus(sku) : [];
      const substitute_sku = subs[0] ?? null;
      const substitute_product_line = substitute_sku ? s.snapshot.inventory.find((i) => i.sku === substitute_sku)?.title ?? null : null;
      const riskReason =
        atRisk && conflictName
          ? `${assigneeName ?? conflictName} is on the protected unloading crew through ${dockEnd ?? "the late truck window"}; this order may miss the promise time unless the plan is approved.`
          : null;
      return {
        order_id: String(o.fulfillment_order_id),
        order_name: o.order_name,
        status: o.status,
        promise_at: o.fulfill_by,
        exposure: o.order_total,
        task_id: t?.task_id ?? null,
        at_risk: atRisk,
        sku,
        product_line,
        variant_line: line?.variant_title ?? null,
        substitute_sku,
        substitute_product_line,
        assignee_name: assigneeName,
        task_description: t?.description ?? null,
        risk_reason: riskReason,
      };
    });
    rows.sort((a, b) => (a.at_risk === b.at_risk ? 0 : a.at_risk ? -1 : 1) || a.promise_at.localeCompare(b.promise_at));
    return ok(rows);
  }),
  http.get(`${B}/inventory`, async () => {
    await think();
    const s = loadState();
    return ok(
      s.snapshot.inventory.map((i) => ({
        sku: i.sku,
        title: i.title,
        department: i.department,
        zone_label: s.snapshot.zones.find((z) => z.zone_id === i.zone_id)?.zone_name ?? i.zone_id,
        on_hand: i.sellable_on_hand,
        reserved: i.active_reserved_sellable,
        available: i.available_to_promise,
      })),
    );
  }),
  http.get(`${B}/rules`, async () => {
    const s = loadState();
    return ok(s.snapshot.rules.map((r) => ({ rule_id: r.rule_id, rule_name: r.rule_name, description: r.rule_description, rule_type: r.rule_type, hard: r.is_hard_constraint, policy_version: r.policy_version })));
  }),
  http.get(`${B}/rules/executions`, async () => ok([...loadState().rule_executions].reverse())),
  http.get(`${B}/audit`, async () =>
    transact((s) => {
      s.flags.audit_viewed = true;
      return ok(
        [...s.audit].reverse().map((a) => ({ ...a, actor: s.snapshot.employees.find((e) => e.employee_id === a.actor)?.display_name ?? a.actor })),
      );
    }),
  ),
  http.get(`${B}/executed`, async () => ok([...loadState().executed].reverse())),
  http.get(`${B}/sop`, async () => {
    const s = loadState();
    return ok(
      s.snapshot.sop_documents
        .filter((d) => d.document_status === "approved")
        .map((d) => ({
          sop_id: d.sop_id,
          version_id: d.version_id,
          sop_title: d.title,
          version_label: d.version_id.split("@")[1] ?? "",
          process_area: d.process_area,
          sections: s.snapshot.sop_sections
            .filter((x) => x.version_id === d.version_id)
            .map((x) => ({ section_id: x.section_id, section_anchor: x.section_anchor, section_title: x.section_title })),
        })),
    );
  }),
  http.get(`${B}/sop/:version/sections/:section`, async ({ params }) => {
    const s = loadState();
    const sec = s.snapshot.sop_sections.find((x) => x.section_id === params.section && x.version_id === params.version);
    if (!sec) return problem(404, "NOT_FOUND", "Section not found.");
    const doc = s.snapshot.sop_documents.find((d) => d.version_id === sec.version_id);
    return ok({
      section_id: sec.section_id,
      version_id: sec.version_id,
      sop_title: doc?.title ?? sec.sop_id,
      version_label: sec.version_id.split("@")[1] ?? "",
      section_anchor: sec.section_anchor,
      section_title: sec.section_title,
      excerpt: sec.body_text,
      body_text: sec.body_text,
    });
  }),
  http.post(`${B}/assistant/feedback`, async () => new HttpResponse(null, { status: 204 })),
  http.get(`${B}/assistant/briefing`, () =>
    HttpResponse.json({
      status: "answered",
      blocks: [
        {
          kind: "paragraph",
          text: "Good morning — the store is on plan; nothing needs your decision right now. Here is the numbered rundown.",
        },
        {
          kind: "steps",
          items: [
            "Situations & decisions: There are no open situations or pending plans.",
            "Staffing: 12 associates on shift now; 1 call-out: Sofia Martinez.",
            "Customer pickups: Tracked customer pickups: 8 orders (0 completed, 8 open), due at 2:20 PM; none at risk.",
            "Inbound: ASN-2026-11-27-003 from Regional Electronics: at_dock, checked in at 1:55 PM (25 minutes late).",
            "Sales: Today so far: $24,000 net sales from 340 transactions. That is 26% of the $92,000 Black Friday target.",
            "All source data feeds are fresh.",
          ],
        },
      ],
      briefing: {
        headline: "Store is on plan — nothing needs your decision.",
        tone: "ok",
        as_of: "9:00 AM",
        tiles: [
          { key: "pickups", label: "Customer pickups", value: "8 of 8 on track", detail: "due 2:20 PM", tone: "ok" },
          { key: "inbound", label: "Inbound truck", value: "Due 12:30 PM", detail: "Regional Electronics Logistics · 96 units", tone: "neutral" },
          { key: "team", label: "Team on shift", value: "12 working", detail: "1 called out: Sofia Martinez", tone: "warn" },
          { key: "sales", label: "Sales today", value: "$24,000", detail: "26% of $92,000 target · 340 sales", tone: "neutral" },
        ],
        fresh: { ok: true, stale: [] },
        open_situation_id: null,
      },
      citations: [],
      evidence_refs: [],
      trace_id: "mock-brief",
      degraded: false,
      answered_at: new Date().toISOString(),
      clarification_question: null,
    }),
  ),
  http.post(`${B}/assistant/chat`, async ({ request }) => {
    const body = (await request.json()) as { message?: string };
    return HttpResponse.json({
      status: "answered",
      blocks: [{ kind: "paragraph", text: `Mock LumiX: you asked "${body.message ?? ""}". Connect the real API for DB-grounded answers.` }],
      citations: [],
      evidence_refs: [],
      trace_id: "mock-chat",
      degraded: false,
      answered_at: new Date().toISOString(),
      clarification_question: null,
    });
  }),

  // ---------------------------------------------------------------- demo controls
  http.get(`${B}/demo/state`, async () => {
    const s = loadState();
    return ok({
      scenarios: SCENARIOS.scenarios.map(({ scenario_id, name, description, calm_at, event_at }) => ({ scenario_id, name, description, calm_at, event_at })),
      steps: presenterSteps(s),
      lumix_degraded: s.lumix_degraded,
      stale_feed: s.stale_feed,
      database_is_demo: true,
    });
  }),
  http.post(`${B}/demo/:action`, async ({ params, request }) => {
    await think(250, 500);
    const body = (await request.json().catch(() => ({}))) as { until?: string; scenario_id?: string; degraded?: boolean; feed?: string | null; mode?: "paused" | "running" };
    const s0 = loadState();
    const emp = who(request, s0);
    if (!emp || !s0.snapshot.users.find((u) => u.employee_id === emp)?.is_demo_admin) return problem(403, "FORBIDDEN_ROLE", "Demo controls need a demo admin.");
    if (params.action === "reset") {
      const fresh = freshState();
      fresh.sessions = s0.sessions;
      fresh.flags = { reset: true, lead_login: !!s0.flags.lead_login, associate_login: !!s0.flags.associate_login };
      saveState(fresh);
      const ch = new BroadcastChannel("g10x-mock-stream");
      ch.postMessage({ kind: "reset", at: logicalNow(fresh), payload: {} });
      ch.close();
      return ok({ ok: true });
    }
    return transact((s, emit) => {
      const setClock = (at: string, mode: "paused" | "running") => {
        s.clock = { ...s.clock, anchor_logical: at, anchor_wall: Date.now(), mode };
        s.heartbeats.forEach((h) => (h.last_observed_at = h.source_system === s.stale_feed ? iso(ms(at) - 60 * 60_000) : at));
      };
      switch (params.action) {
        case "replay": {
          const until = body.until ?? logicalNow(s);
          setClock(until, "running");
          for (const sc of SCENARIOS.scenarios) if (ms(until) >= ms(sc.event_at)) detect(s, sc, emit);
          emit("clock", {});
          break;
        }
        case "inject": {
          const sc = scenarioById(body.scenario_id ?? "");
          if (!sc) return problem(404, "NOT_FOUND", "Unknown scenario.");
          if (logicalMs(s) < ms(sc.event_at)) setClock(sc.event_at, "running");
          detect(s, sc, emit);
          emit("clock", {});
          break;
        }
        case "clock":
          setClock(logicalNow(s), body.mode ?? "paused");
          emit("clock", {});
          break;
        case "lumix":
          s.lumix_degraded = !!body.degraded;
          break;
        case "stale":
          s.stale_feed = body.feed ?? null;
          setClock(logicalNow(s), s.clock.mode === "replay" ? "running" : s.clock.mode);
          emit("freshness", {});
          break;
        default:
          return problem(404, "NOT_FOUND", "Unknown demo action.");
      }
      return ok({ ok: true });
    });
  }),
];
