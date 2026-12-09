// Simulates the demo path through the walkthrough and screenshots each stop.
import { issues, launch, log, login, SARAH, shot, watch } from "./e2e_lib.mjs";

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
process.env.BASE_URL = BASE;
const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "sim");
let stage = "start"; page.on("request", (r) => { if (r.url().includes("logout") || r.url().includes("/proposals/")) console.log("REQ", stage, r.method(), r.url().replace(/^https?:\/\/[^/]+/, "")); });
page.on("response", async (r) => { if (r.status() >= 400) console.log("RESP", stage, r.status(), r.url().replace(/^https?:\/\/[^/]+/, ""), (await r.text().catch(() => "")).slice(0, 200)); });
page.on("response", (r) => { if (stage === "s6" && r.url().includes("/api/")) console.log("S6", r.status(), r.url().replace(/^https?:\/\/[^/]+/, "")); });
page.on("framenavigated", (f) => { if (f === page.mainFrame()) console.log("NAV", stage, f.url()); });
try {
  await login(page, SARAH);
  await page.waitForURL(/\/lead\//);
  await page.goto(`${BASE}/lead/inbound`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  stage = "s1"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s1-inbound", true);

  await page.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);
  await page.locator("tbody tr").first().click();
  await page.waitForURL(/situations\/.+/);
  await page.waitForTimeout(1500);
  stage = "s2"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s2-step1", true);

  await page.getByRole("button", { name: /Pickups at risk/ }).click();
  await page.waitForTimeout(700);
  stage = "s3"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s3-sheet-risk");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /Orders exposed/ }).click();
  await page.waitForTimeout(700);
  stage = "s4"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s4-sheet-money");
  await page.getByRole("link").filter({ hasText: /Order #/ }).first().click();
  await page.waitForURL(/inventory\?pickup=/);
  await page.waitForTimeout(2000);
  stage = "s5"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s5-pickup-open");
  log("pickup page 404?", await page.getByText("This page does not exist").count());

  await page.goBack();
  await page.waitForTimeout(800);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForTimeout(800);
  stage = "s6"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s6-step2", true);
  log("scrollY after step change", await page.evaluate(() => window.scrollY));
  await page.getByRole("button", { name: /See recommended plan/ }).click();
  await page.waitForURL(/proposals\/.+/);
  await page.waitForTimeout(2000);
  stage = "s7"; console.log("ME", stage, await page.evaluate(async () => (await fetch("/api/v1/auth/me")).status));
  await shot(page, "s7-proposal");
} catch (e) {
  console.error("FAILED:", e.message);
  await shot(page, "s-fail", true).catch(() => {});
}
console.log(issues.join("\n") || "no issues");
await browser.close();




