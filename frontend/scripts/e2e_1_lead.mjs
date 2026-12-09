// Phase 1: lead resets the demo, truck arrives late, lead reviews the proposal and asks LumiX.
import { api, JAMES, launch, log, login, shot, summary, watch, BASE } from "./e2e_lib.mjs";

const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "lead");
try {
  await login(page, JAMES);
  await page.waitForURL(/\/lead\//);
  log("1. reset + calm moment");
  await page.goto(`${BASE}/lead/console`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /Reset demo/ }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Reset demo" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached", timeout: 120000 });
  await page.getByRole("button", { name: /Replay to calm moment/ }).click();
  await page.waitForTimeout(1500);
  await page.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(4500);
  await shot(page, "01-dashboard-calm", true);

  log("2. late truck arrives");
  await page.goto(`${BASE}/lead/console`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /Replay to the event/ }).click();
  await page.waitForTimeout(2000);
  await page.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(4500);
  await shot(page, "02-dashboard-event", true);

  log("3. situations + detail");
  await page.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);
  await shot(page, "03-situations");
  await page.locator("tbody tr").first().click();
  await page.waitForURL(/situations\/.+/);
  await page.waitForTimeout(1500);
  await shot(page, "04-situation-detail", true);

  log("4. proposal review");
  await page.getByRole("button", { name: /Skip to the plan|See recommended plan/ }).first().click();
  await page.waitForURL(/proposals\/.+/);
  await page.waitForTimeout(2500);
  await shot(page, "05-proposal-top");
  await shot(page, "05b-proposal-full", true);
} catch (e) {
  console.error("FAILED:", e.message);
  await page.screenshot({ path: `${new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")}zz-fail-1.png` }).catch(() => {});
}
summary();
await browser.close();
