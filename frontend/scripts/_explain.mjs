// Prints the structured "Why this plan?" answer for the open proposal (as the lead).
import { api, JAMES, launch, login } from "./e2e_lib.mjs";
const { browser, ctx } = await launch();
const page = await ctx.newPage();
await login(page, JAMES);
await page.waitForURL(/\/lead\//);
const sits = (await api(page, "GET", "/situations")).data;
const list = sits.items ?? sits;
const s = list.find((x) => x.status === "proposed") ?? list[0];
const det = (await api(page, "GET", `/situations/${s.situation_id}`)).data;
const r = await api(page, "POST", `/proposals/${det.current_proposal_id}/explain`);
for (const b of r.data.data?.blocks ?? r.data.blocks ?? []) console.log(`[${b.kind}${b.tone ? ":" + b.tone : ""}]`, b.text ?? JSON.stringify(b.items));
console.log("CITATIONS", (r.data.data?.citations ?? r.data.citations ?? []).length);
await browser.close();
