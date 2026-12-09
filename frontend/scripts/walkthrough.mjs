// End-to-end demo walkthrough against the dev server (mock API). Usage: node scripts/walkthrough.mjs
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const OUT = new URL("../walkthrough-shots/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1");
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ channel: "msedge", headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
ctx.setDefaultNavigationTimeout(120_000);
ctx.setDefaultTimeout(30_000);
const errors = [];
const watch = (page, who) => {
  page.on("console", (m) => m.type() === "error" && errors.push(`${who}: ${m.text()}`));
  page.on("pageerror", (e) => errors.push(`${who} pageerror: ${e.message}`));
};
const shot = async (page, name) => {
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${OUT}${name}.png` });
  console.log("shot", name);
};
const login = async (page, email) => {
  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("g10x-demo-only");
  await page.getByRole("button", { name: "Sign in" }).click();
};

process.on("unhandledRejection", async (e) => {
  console.error("FAILED:", e?.message ?? e);
  for (const [i, p] of ctx.pages().entries()) await p.screenshot({ path: `${OUT}zz-failure-${i}.png` }).catch(() => {});
  console.log("\nCONSOLE ERRORS:", errors.length ? `\n${errors.join("\n")}` : "none");
  await browser.close();
  process.exit(1);
});

const lead = await ctx.newPage();
watch(lead, "lead");
await lead.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await lead.getByRole("button", { name: "Sign in" }).waitFor();
await shot(lead, "01-login");
await login(lead, "james.rodriguez@example.invalid");
await lead.waitForURL(/\/lead\/dashboard/);

// Reset and set the calm moment
await lead.goto(`${BASE}/lead/demo`, { waitUntil: "domcontentloaded" });
await lead.getByRole("button", { name: /Reset demo/ }).click();
await lead.getByRole("dialog").getByRole("button", { name: "Reset demo" }).click();
await lead.getByRole("dialog").waitFor({ state: "detached" });
await lead.getByRole("button", { name: /Replay to calm moment/ }).click();
await lead.waitForTimeout(1200);
await lead.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1500);
await shot(lead, "02-dashboard-calm");

// The event
await lead.goto(`${BASE}/lead/demo`, { waitUntil: "domcontentloaded" });
await lead.getByRole("button", { name: /Replay to the event/ }).click();
await lead.waitForTimeout(1500);
await shot(lead, "03-demo-console");
await lead.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
await lead.getByRole("button", { name: /See (recommended plan|what is wrong)/ }).first().waitFor({ timeout: 15000 });
await shot(lead, "04-dashboard-event");

// Situation detail
await lead.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1200);
await shot(lead, "05-situations");
await lead.locator("tbody tr").first().click();
await lead.waitForURL(/situations\/.+/);
await lead.waitForTimeout(1200);
await shot(lead, "06-situation-detail");

// Proposal review
  await lead.getByRole("button", { name: /Skip to the plan|See recommended plan/ }).first().click();
await lead.waitForURL(/proposals\/.+/);
await lead.getByRole("button", { name: /Approve and publish/ }).waitFor();
await lead.waitForTimeout(1000);
await shot(lead, "07-proposal-review");
await lead.getByRole("button", { name: /Why this plan\?/ }).click();
await lead.waitForTimeout(3500);
await shot(lead, "08-lumix-why");
await lead.keyboard.press("Escape");
await lead.waitForTimeout(400);

// Modify mode: pick a protected person to show the hard-rule block
await lead.getByRole("button", { name: /Modify plan/ }).click();
await lead.waitForTimeout(600);
await shot(lead, "09-modify-mode");
await lead.getByRole("button", { name: /Stop modifying/ }).click();

// Approve
await lead.getByRole("button", { name: /Approve and publish/ }).click();
await lead.getByRole("dialog").waitFor();
await shot(lead, "10-approve-confirm");
await lead.getByRole("button", { name: "Publish now" }).click();
try {
  await lead.getByText(/published\./).waitFor({ timeout: 15000 });
} catch (e) {
  await lead.screenshot({ path: `${OUT}zz-failure-approve.png` });
  console.log("body text:", (await lead.locator("body").innerText()).slice(0, 1500));
  console.log("CONSOLE ERRORS:", errors.join("\n") || "none");
  throw e;
}
await shot(lead, "11-approved");

// Associate (David) in a phone-sized tab of the same browser
const assoc = await ctx.newPage();
watch(assoc, "associate");
await assoc.setViewportSize({ width: 390, height: 844 });
await login(assoc, "david.kim@example.invalid");
await assoc.waitForURL(/\/associate\/tasks/);
await assoc.getByText("Your plan changed").waitFor({ timeout: 15000 });
await shot(assoc, "12-associate-banner");
await assoc.getByRole("button", { name: "Got it" }).click();
await assoc.waitForTimeout(800);
await assoc.getByText("Up next").waitFor();
await assoc.locator('a[href^="/associate/tasks/"]').first().click();
await assoc.waitForURL(/associate\/tasks\/.+/);
await assoc.waitForTimeout(800);
await shot(assoc, "13-associate-task");
await assoc.getByRole("button", { name: "Get help" }).click();
await assoc.getByLabel("What do you need help with?").fill("Customer is not here yet, what do I do with the order?");
await assoc.getByRole("button", { name: "Send" }).click();
await assoc.waitForTimeout(3000);
await shot(assoc, "14-associate-help");
await assoc.keyboard.press("Escape");
await assoc.waitForTimeout(400);
await assoc.getByRole("button", { name: "Report blocker" }).click();
await assoc.getByRole("radio").first().click();
await assoc.getByRole("button", { name: "Next" }).click();
await assoc.getByRole("button", { name: /Send blocker/ }).click();
await assoc.getByText("Sent. Your lead can see this now.").waitFor({ timeout: 10000 });
await shot(assoc, "15-associate-blocker-sent");

// Back to the lead
await lead.bringToFront();
await lead.goto(`${BASE}/lead/blockers`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1500);
await shot(lead, "16-lead-blockers");
await lead.goto(`${BASE}/lead/executed`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1200);
await shot(lead, "17-executed");
await lead.goto(`${BASE}/lead/audit`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1200);
await shot(lead, "18-audit");
await lead.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1500);
await shot(lead, "19-dashboard-after");
await lead.goto(`${BASE}/lead/demo`, { waitUntil: "domcontentloaded" });
await lead.waitForTimeout(1200);
await shot(lead, "20-presenter-checklist");

console.log("\nCONSOLE ERRORS:", errors.length ? `\n${errors.join("\n")}` : "none");
await browser.close();
