// Resets the demo database and replays to the calm moment (used before running the backend test suite).
import { JAMES, launch, log, login, BASE } from "./e2e_lib.mjs";

const { browser, ctx } = await launch();
const page = await ctx.newPage();
await login(page, JAMES);
await page.waitForURL(/\/lead\//);
await page.goto(`${BASE}/lead/console`, { waitUntil: "domcontentloaded" });
await page.getByRole("button", { name: /Reset demo/ }).first().click();
await page.getByRole("dialog").getByRole("button", { name: "Reset demo" }).click();
await page.getByRole("dialog").waitFor({ state: "detached", timeout: 120000 });
await page.getByRole("button", { name: /Replay to calm moment/ }).click();
await page.waitForTimeout(1500);
log("demo reset to calm moment");
await browser.close();
