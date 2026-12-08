// Phase 5: David sees the new plan for his blocker and finishes the task, Emily finishes hers, then the lead sees everything closed.
import { api, BASE, DAVID, EMILY, SARAH, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const un = (r) => r.data?.data ?? r.data;

async function complete(ctx, who, email, match, prefix) {
  const page = await ctx.newPage();
  watch(page, who);
  await login(page, email);
  await page.waitForURL(/\/associate\//);
  await page.waitForTimeout(2500);
  await shot(page, `${prefix}-home`, true);
  const ack = page.getByRole("button", { name: /Got it/ });
  if (await ack.count()) await ack.first().click().catch(() => {});
  await page.waitForTimeout(800);
  await page.getByText(match).first().click();
  await page.waitForURL(/associate\/tasks\/.+/);
  await page.waitForTimeout(1500);
  await shot(page, `${prefix}-task`, true);
  await page.getByRole("button", { name: /Mark done/ }).click();
  await page.waitForTimeout(2000);
  await shot(page, `${prefix}-after-done`, true);
  await page.close();
}

const { browser } = await (async () => {
  const { chromium } = await import("playwright-core");
  return { browser: await chromium.launch({ channel: "msedge", headless: true }) };
})();
const mk = () => browser.newContext({ viewport: { width: 412, height: 880 }, isMobile: true, hasTouch: true });
try {
  const dctx = await mk();
  log("1. David: new plan after the blocker, then finishes #10048");
  await complete(dctx, "david", DAVID, /#10048/, "70-david");
  await dctx.close();

  const ectx = await mk();
  log("2. Emily: finishes #10047");
  await complete(ectx, "emily", EMILY, /#10047/, "71-emily");
  await ectx.close();

  const lctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await lctx.newPage();
  watch(page, "sarah");
  await login(page, SARAH);
  await page.waitForURL(/\/lead\//);
  await page.waitForTimeout(3500);
  log("3. Sarah: everything should be closed");
  log("   dashboard:", JSON.stringify(un(await api(page, "GET", "/dashboard/summary"))).slice(0, 260));
  log("   blockers:", JSON.stringify(un(await api(page, "GET", "/blockers")).map((b) => [b.blocker_id, b.status])));
  log("   situations:", JSON.stringify(un(await api(page, "GET", "/situations")).map((s) => [s.situation_id, s.type, s.status, s.next_step?.action])));
  await shot(page, "72-sm-dashboard-done", true);
  for (const [name, path] of [["73-sm-blockers-done", "blockers"], ["74-sm-situations-done", "situations"]]) {
    await page.goto(`${BASE}/lead/${path}`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(3000);
    await shot(page, name, true);
  }
  await lctx.close();
} catch (e) {
  console.error("FAILED:", e.message);
}
summary();
await browser.close();
