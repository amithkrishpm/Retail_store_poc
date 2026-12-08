// Ask LumiX a list of questions through the real API as a given user and write the answers to a file.
// usage: node scripts/e2e_qa.mjs <lead|david|emily> <tag> [anchor:proposal|none]
import { writeFileSync } from "node:fs";
import { api, DAVID, EMILY, JAMES, launch, login, OUT } from "./e2e_lib.mjs";

const [who = "lead", tag = "qa", anchorKind = "none"] = process.argv.slice(2);
const email = { lead: JAMES, david: DAVID, emily: EMILY }[who];

const LEAD_Q = [
  "What is the situation right now?",
  "Why is the truck a problem?",
  "What is the recommended plan?",
  "Why this plan?",
  "What happens if I do nothing?",
  "What other options do I have?",
  "Who is affected by the recommended plan?",
  "Which tasks get deferred and until when?",
  "Which pickups are at risk and when are they due?",
  "Can Sarah cover the pickups instead?",
  "What does the truck contain?",
  "Is this vendor usually late?",
  "Who is on shift right now?",
  "Who is on break?",
  "Is anyone called out today?",
  "What is David Kim working on?",
  "Who can cover pickups if David is busy?",
  "How are sales today versus the target?",
  "Do we have any blockers right now?",
  "What is the SOP for unloading a late truck?",
  "Who approved the plan?",
  "What happened so far today?",
  "Do we have iPhone 15 in stock?",
  "Can Marcus Johnson do the pickups?",
  "What time is it?",
  "What is the capital of France?",
];
const ASSOC_Q = [
  "What should I do next?",
  "What are my tasks right now?",
  "Why did my task change?",
  "What changed in my plan?",
  "Which task is most urgent?",
  "When is my pickup due?",
  "What is the plan for the late truck?",
  "Who is helping me?",
  "I can't find the item for order #10047. What can I do?",
  "What is the SOP for a BOPIS pick?",
  "Is my break still on schedule?",
  "What was deferred and why?",
  "Who should I call if I'm stuck?",
  "Can I approve a plan?",
  "What is the capital of France?",
];

const { browser, ctx } = await launch();
const page = await ctx.newPage();
await login(page, email);
await page.waitForURL(/\/(lead|associate)\//);

let anchor = null;
if (anchorKind === "proposal") {
  const sits = (await api(page, "GET", "/situations")).data;
  const list = sits.items ?? sits;
  const s = list.find((x) => x.status === "proposed") ?? list[0];
  const det = (await api(page, "GET", `/situations/${s.situation_id}`)).data;
  anchor = { kind: "proposal", id: det.current_proposal_id, title: s.title };
}

const flat = (a) =>
  a.blocks
    .map((b) => (b.items ? `${b.text ? b.text + ": " : ""}\n   - ${b.items.join("\n   - ")}` : (b.kind === "heading" ? "## " : "") + (b.text ?? "")))
    .join("\n  ");

let md = `# LumiX Q&A (${tag}) as ${who}${anchor ? ` anchored to ${anchor.id}` : ""}\n\n`;
const CUSTOM = process.env.QS ? process.env.QS.split("|") : null;
for (const q of CUSTOM ?? (who === "lead" ? LEAD_Q : ASSOC_Q)) {
  const t0 = Date.now();
  const r = await api(page, "POST", "/assistant/chat", { message: q, anchor, history: [] });
  const ms = Date.now() - t0;
  if (r.status !== 200) {
    md += `## Q: ${q}\nHTTP ${r.status} ${JSON.stringify(r.data).slice(0, 200)}\n\n`;
    continue;
  }
  const a = r.data;
  md += `## Q: ${q}\n_status=${a.status} degraded=${a.degraded} ${ms}ms cites=${a.citations.length} evidence=${a.evidence_refs.length}_\n  ${flat(a)}\n\n`;
  console.log(`${a.status.padEnd(18)} ${String(ms).padStart(5)}ms  ${q}`);
}
writeFileSync(`${OUT}qa-${tag}.md`, md);
console.log("wrote", `${OUT}qa-${tag}.md`);
await browser.close();
