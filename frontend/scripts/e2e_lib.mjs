// Shared helpers for the live end-to-end demo (real backend, real browser).
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

export const BASE = process.env.BASE_URL ?? "http://localhost:5174";
export const OUT = new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1");
mkdirSync(OUT, { recursive: true });

export const issues = [];
export const log = (...a) => console.log(...a);

export async function launch(mobile = false) {
  const browser = await chromium.launch({ channel: "msedge", headless: true });
  const ctx = await browser.newContext({ viewport: mobile ? { width: 412, height: 880 } : { width: 1440, height: 900 }, deviceScaleFactor: 1, hasTouch: mobile, isMobile: mobile });
  ctx.setDefaultNavigationTimeout(90_000);
  ctx.setDefaultTimeout(20_000);
  return { browser, ctx };
}

export function watch(page, who) {
  page.on("console", (m) => {
    if (m.type() === "error") issues.push(`[${who}] console: ${m.text().slice(0, 300)}`);
  });
  page.on("pageerror", (e) => issues.push(`[${who}] PAGE ERROR: ${e.message}`));
  page.on("response", (r) => {
    const u = r.url();
    if (!u.includes("/api/")) return;
    if (r.status() >= 400 && !(r.status() === 401 && u.includes("/auth/me"))) issues.push(`[${who}] HTTP ${r.status()} ${r.request().method()} ${u.replace(/^https?:\/\/[^/]+/, "")}`);
  });
}

export async function shot(page, name, full = false) {
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${OUT}${name}.png`, fullPage: full });
  log("  shot", name);
}

export async function demoPassword() {
  const r = await fetch(`${BASE}/api/v1/auth/config`);
  return (await r.json()).demo_password;
}

export async function login(page, email) {
  const pw = await demoPassword();
  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(pw);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export const JAMES = "james.rodriguez@example.invalid";
export const SARAH = "sarah.mitchell@example.invalid";
export const DAVID = "david.kim@example.invalid";
export const EMILY = "emily.chen@example.invalid";

// ---- direct API helpers (same-origin through the Vite proxy, using the page's session) ----
export async function api(page, method, path, body) {
  return page.evaluate(
    async ({ method, path, body }) => {
      const csrf = document.cookie.split("; ").find((c) => c.startsWith("csrf_token="))?.split("=")[1] ?? "";
      const r = await fetch(`/api/v1${path}`, {
        method,
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID() },
        body: body ? JSON.stringify(body) : undefined,
      });
      let data = null;
      try {
        data = await r.json();
      } catch {}
      return { status: r.status, data };
    },
    { method, path, body },
  );
}

export function summary() {
  log("\n===== ISSUES SEEN BY THE BROWSER =====");
  if (!issues.length) log("none");
  else for (const i of [...new Set(issues)]) log(" -", i);
}
