import { writeFileSync } from "node:fs";
import { api, JAMES, launch, login } from "./e2e_lib.mjs";
const { browser, ctx } = await launch();
const page = await ctx.newPage();
await login(page, JAMES);
await page.waitForURL(/\/lead\//);
const sits = await api(page, "GET", "/situations");
const list = sits.data.items ?? sits.data;
const det = (await api(page, "GET", `/situations/${list[0].situation_id}`)).data; const open = { proposal_id: det.current_proposal_id ?? det.proposal?.proposal_id ?? det.proposals?.[0]?.proposal_id ?? (det.proposal_ids ?? [])[0] }; console.log(Object.keys(det).join(","));
const out = { situations: list.map((s) => ({ id: s.situation_id, status: s.status, title: s.title, proposal_id: s.proposal_id })) };
if (open?.proposal_id) out.proposal = (await api(page, "GET", `/proposals/${open.proposal_id}`)).data;
writeFileSync(new URL("../walkthrough-shots/e2e/_proposal.json", import.meta.url), JSON.stringify(out, null, 1));
console.log(JSON.stringify(out.situations));
await browser.close();


