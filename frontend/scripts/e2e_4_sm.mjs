// Phase 4: Sarah (store manager) sees David's blocker, replans, reviews the new proposal, approves, and we verify it is gone everywhere.
import { api, BASE, SARAH, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const un = (r) => r.data?.data ?? r.data;
const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "sarah");
try {
  await login(page, SARAH);
  await page.waitForURL(/\/lead\//);
  await page.waitForTimeout(3500);
  log("1. dashboard with an open blocker");
  await shot(page, "50-sm-dashboard", true);
  log("   dashboard:", JSON.stringify(un(await api(page, "GET", "/dashboard/summary"))).slice(0, 200));

  log("2. blockers tab");
  await page.goto(`${BASE}/lead/blockers`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  await shot(page, "51-sm-blockers", true);

  log("3. replan");
  await page.getByRole("button", { name: /Replan/ }).first().click();
  await page.waitForTimeout(700);
  await shot(page, "52-sm-replan-dialog");
  await page.getByRole("dialog").getByRole("button", { name: /Send to replanning/ }).click();
  await page.waitForURL(/proposals\/.+/, { timeout: 60000 });
  await page.waitForTimeout(3500);
  await shot(page, "53-sm-blocker-proposal-top");
  await shot(page, "54-sm-blocker-proposal-full", true);

  log("4. ask LumiX about the new plan");
  await page.getByRole("button", { name: /Ask LumiX/i }).first().click();
  await page.waitForTimeout(1200);
  const dock = page.getByRole("complementary", { name: "LumiX store chat" });
  await shot(page, "55-sm-blocker-lumix");
  await page.waitForTimeout(6000);
  for (const q of ["Is there a substitute I could offer the customer?", "What does the associate need to do?", "What happens if I do nothing?", "Is the backroom stock confirmed?"]) {
    await dock.getByRole("textbox", { name: "Message LumiX" }).fill(q);
    await page.keyboard.press("Enter");
    await page.waitForTimeout(7000);
  }
  await dock.locator(".overflow-y-auto").evaluate((e) => { e.scrollTop = e.scrollHeight; });
  await shot(page, "55b-sm-blocker-lumix-answers");
  log("   chat transcript:\n" + (await dock.innerText()).replace(/\n{2,}/g, "\n").slice(0, 3500));
  await page.keyboard.press("Escape");

  log("5. approve");
  const approveBtn = page.getByRole("button", { name: /Approve (modified plan|and publish)|Publish/ }).first();
  log("   approve button:", await approveBtn.innerText().catch(() => "n/a"), "disabled:", await approveBtn.isDisabled().catch(() => "n/a"));
  await approveBtn.click();
  await page.waitForTimeout(800);
  await shot(page, "56-sm-confirm");
  await page.getByRole("button", { name: "Publish now" }).click();
  await page.waitForTimeout(3500);
  await shot(page, "57-sm-approved", true);

  log("6. everything must be cleared");
  log("   pending proposals:", un(await api(page, "GET", "/proposals?status=proposed")).length);
  const blk = un(await api(page, "GET", "/blockers"));
  log("   blockers:", JSON.stringify(blk.map((b) => [b.blocker_id, b.status])));
  log("   dashboard:", JSON.stringify(un(await api(page, "GET", "/dashboard/summary"))).slice(0, 300));
  log("   situations:", JSON.stringify(un(await api(page, "GET", "/situations")).map((s) => [s.situation_id, s.type, s.status, s.next_step?.action])));
  for (const [name, path] of [["58-sm-dashboard-after", "dashboard"], ["59-sm-blockers-after", "blockers"], ["60-sm-situations-after", "situations"]]) {
    await page.goto(`${BASE}/lead/${path}`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(3500);
    await shot(page, name, true);
  }
} catch (e) {
  console.error("FAILED:", e.message);
  await page.screenshot({ path: `${new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")}zz-fail-4.png` }).catch(() => {});
}
summary();
await browser.close();
