// Phase 3: David (associate, phone-sized) sees the published plan, asks for help, then reports a blocker.
import { api, BASE, DAVID, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const { browser, ctx } = await launch(true);
const page = await ctx.newPage();
watch(page, "david");
try {
  await login(page, DAVID);
  await page.waitForURL(/\/associate\//);
  await page.waitForTimeout(2500);
  log("1. home with plan-change banner");
  await shot(page, "40-assoc-home", true);
  const ackBtn = page.locator("button", { hasText: /got it|understood|acknowledge|ok/i }).first();
  if (await ackBtn.count()) {
    await ackBtn.click();
    await page.waitForTimeout(1200);
    await shot(page, "41-assoc-after-ack", true);
  }
  log("2. tasks");
  await page.goto(`${BASE}/associate/tasks`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2000);
  await shot(page, "42-assoc-tasks", true);
  log("3. open #10048");
  await page.getByText(/#10048/).first().click();
  await page.waitForURL(/associate\/tasks\/.+/);
  await page.waitForTimeout(1500);
  await shot(page, "43-assoc-task", true);
  log("4. get help");
  await page.getByRole("button", { name: "Get help" }).click();
  await page.waitForTimeout(1500);
  await shot(page, "44-assoc-help-empty");
  await page.getByRole("button", { name: "What changed for me?" }).click();
  await page.waitForTimeout(6000);
  await shot(page, "44-assoc-help");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(500);
  log("5. report blocker");
  await page.getByRole("button", { name: "Report blocker" }).click();
  await page.waitForTimeout(800);
  await shot(page, "45-assoc-blocker-1");
  await page.getByRole("radio").first().click();
  await page.getByLabel(/Anything else/).fill("Shelf B4 is empty, checked backroom bin 2 too.");
  await page.getByRole("button", { name: "Next" }).click();
  await page.waitForTimeout(600);
  await shot(page, "46-assoc-blocker-2");
  await page.getByRole("button", { name: /Send blocker/ }).click();
  await page.waitForTimeout(2500);
  await shot(page, "47-assoc-blocker-sent");
  await page.getByRole("button", { name: "Done" }).click();
  await page.waitForTimeout(1500);
  await shot(page, "48-assoc-task-blocked", true);
} catch (e) {
  console.error("FAILED:", e.message);
  await page.screenshot({ path: `${new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")}zz-fail-3.png` }).catch(() => {});
}
summary();
await browser.close();
