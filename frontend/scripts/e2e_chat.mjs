// Opens the proposal as the lead, then drives the LumiX chat dock and screenshots each state.
import { BASE, JAMES, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "lead");
try {
  await login(page, JAMES);
  await page.waitForURL(/\/lead\//);
  await page.goto(`${BASE}/lead/console`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /Replay to the event/ }).click();
  await page.waitForTimeout(2500);
  await page.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(3500);
  await shot(page, "10-dashboard-timeline");
  await page.getByRole("button", { name: /Skip to the plan|See recommended plan/ }).first().click();
  await page.waitForURL(/proposals\/.+/);
  await page.waitForTimeout(2000);
  log("open chat from proposal");
  await page.getByRole("button", { name: /Ask LumiX/i }).first().click().catch(async () => {
    await page.getByRole("button", { name: "Open LumiX store chat" }).click();
  });
  await page.waitForTimeout(1200);
  await shot(page, "11-chat-welcome");
  const dock = page.getByRole("complementary", { name: "LumiX store chat" });
  const top = () => dock.locator(".overflow-y-auto").evaluate((e) => { e.scrollTop = 0; });
  await top();
  await shot(page, "12-chat-why-top");
  await dock.getByRole("button", { name: "What happens if I do nothing?" }).last().click();
  await page.waitForTimeout(6000);
  await shot(page, "13-chat-nothing");
  await dock.getByRole("textbox", { name: "Message LumiX" }).fill("Who is on shift, and who called out?");
  await page.keyboard.press("Enter");
  await page.waitForTimeout(6000);
  await shot(page, "14-chat-shift");
  await dock.locator(".overflow-y-auto").evaluate((e) => { e.scrollTop = e.scrollHeight; });
  await shot(page, "14b-chat-shift-end");} catch (e) {
  console.error("FAILED:", e.message);
  await page.screenshot({ path: `${new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")}zz-fail-chat.png` }).catch(() => {});
}
summary();
await browser.close();
