// Checks (as the given user) that a decided plan no longer shows up as pending anywhere.
import { api, BASE, JAMES, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "lead");
await login(page, JAMES);
await page.waitForURL(/\/lead\//);
const un = (r) => r.data?.data ?? r.data;
const pend = un(await api(page, "GET", "/proposals?status=proposed"));
log("pending proposals:", pend.length);
log("dashboard:", JSON.stringify(un(await api(page, "GET", "/dashboard/summary"))).slice(0, 300));
log("situations:", JSON.stringify(un(await api(page, "GET", "/situations")).map((s) => [s.situation_id, s.status, s.impact_rank, s.next_step?.action])));
const t47 = un(await api(page, "GET", "/tasks")).find((t) => /#10047/.test(t.title));
log("#10047 assignees:", t47?.assignees?.map((a) => a.display_name).join(", "));
await page.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
await page.waitForTimeout(4500);
await shot(page, "30-dashboard-decided", true);
await page.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
await page.waitForTimeout(2000);
await shot(page, "31-situations-decided", true);
summary();
await browser.close();
