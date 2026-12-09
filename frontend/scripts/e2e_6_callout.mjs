// Story 2: an associate calls out. Reset, start the story from the presenter console, review, approve, check the result.
import { api, BASE, JAMES, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "lead");
try {
  await login(page, JAMES);
  await page.waitForURL(/\/lead\//);
  await page.goto(`${BASE}/lead/console`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /Reset demo/ }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Reset demo" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached", timeout: 120000 });
  await page.getByRole("button", { name: /Replay to the event/ }).click();
  await page.waitForTimeout(1500);
  await shot(page, "60-console-more-stories", true);

  log("A. start the call-out story");
  await page.getByRole("button", { name: /Start this story/ }).click();
  await page.waitForTimeout(2500);
  const sits = (await api(page, "GET", "/situations")).data;
  const list = sits.data ?? sits;
  log("   situations:", JSON.stringify(list.map((s) => [s.type, s.status, s.title])));

  await page.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);
  await shot(page, "61-situations", true);
  await page.getByText(/called out/).first().click();
  await page.waitForURL(/situations\/.+/);
  await page.waitForTimeout(1500);
  await shot(page, "62-situation-detail", true);
  await page.getByRole("button", { name: /Skip to the plan|See recommended plan/ }).first().click();
  await page.waitForURL(/proposals\/.+/);
  await page.waitForTimeout(2500);
  await shot(page, "63-proposal", true);

  log("B. approve + publish");
  await page.getByRole("button", { name: /Approve (modified plan|and publish)/ }).click();
  await page.waitForTimeout(800);
  await page.getByRole("button", { name: "Publish now" }).click();
  await page.waitForTimeout(3000);
  await shot(page, "64-approved", true);

  const tasks = (await api(page, "GET", "/tasks")).data;
  const pk = (tasks.data ?? tasks).filter((t) => /#1004[1-6]/.test(t.title));
  log("   pickups #10041-#10046 now with:", JSON.stringify(pk.map((t) => [t.title.slice(-6), t.assignees?.map((a) => a.display_name).join("+")])));
  await page.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(4500);
  await shot(page, "65-dashboard-after", true);
  await page.goto(`${BASE}/lead/staff`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2000);
  await shot(page, "66-staff", true);
} catch (e) {
  console.error("FAILED:", e.message);
  await page.screenshot({ path: `${new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")}zz-fail-6.png` }).catch(() => {});
}
summary();
await browser.close();
