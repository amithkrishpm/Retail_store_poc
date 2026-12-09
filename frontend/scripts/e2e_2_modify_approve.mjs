// Phase 2: the lead modifies the plan (invalid, then valid), approves it, and we check the plan disappears everywhere.
import { api, BASE, JAMES, launch, log, login, shot, summary, watch } from "./e2e_lib.mjs";

const { browser, ctx } = await launch();
const page = await ctx.newPage();
watch(page, "lead");
try {
  await login(page, JAMES);
  await page.waitForURL(/\/lead\//);
  await page.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);
  await page.locator("tbody tr").first().click();
  await page.waitForURL(/situations\/.+/);
  await page.getByRole("button", { name: /Skip to the plan|See recommended plan/ }).first().click();
  await page.waitForURL(/proposals\/.+/);
  await page.waitForTimeout(2000);

  log("A. modify: assign a protected crew member (should be refused)");
  await page.getByRole("button", { name: "Modify plan" }).click();
  await page.waitForTimeout(500);
  const sel = page.getByLabel(/Person for BOPIS Pick & Stage Order #10047/);
  await sel.selectOption({ label: "Marcus Johnson" });
  await page.waitForTimeout(2500);
  await shot(page, "20-modify-hard-violation", true);
  const approveBtn = page.getByRole("button", { name: /Approve (modified plan|and publish)/ });
  log("   approve disabled while violating:", await approveBtn.isDisabled());

  log("B. modify: a valid change (Emily Chen takes #10047)");
  await sel.selectOption({ label: "Emily Chen" });
  await page.waitForTimeout(2500);
  await shot(page, "21-modify-valid", true);
  log("   approve disabled with valid change:", await approveBtn.isDisabled());

  log("C. approve + publish");
  await approveBtn.click();
  await page.waitForTimeout(800);
  await shot(page, "22-confirm-dialog");
  await page.getByRole("button", { name: "Publish now" }).click();
  await page.waitForTimeout(3000);
  await shot(page, "23-success", true);

  log("C2. reload the decided proposal");
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  await shot(page, "23b-proposal-decided", true);

  log("D. plan must be gone everywhere");
  const pend = (await api(page, "GET", "/proposals?status=proposed")).data;
  log("   pending proposals:", (pend.data ?? pend).length);
  const dash = (await api(page, "GET", "/dashboard/summary")).data;
  log("   dashboard:", JSON.stringify(dash.data ?? dash).slice(0, 260));
  const sits = (await api(page, "GET", "/situations")).data;
  log("   situations:", JSON.stringify((sits.data ?? sits).map((s) => [s.situation_id, s.status, s.impact_rank, s.next_step?.action])));
  const tasks = (await api(page, "GET", "/tasks")).data;
  const t47 = (tasks.data ?? tasks).find((t) => /#10047/.test(t.title));
  log("   #10047 assignees:", t47?.assignees?.map((a) => a.display_name).join(", "));
  await page.goto(`${BASE}/lead/dashboard`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(4500);
  await shot(page, "24-dashboard-after", true);
  await page.goto(`${BASE}/lead/situations`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2000);
  await shot(page, "25-situations-after", true);
  await page.goto(`${BASE}/lead/tasks`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2000);
  await shot(page, "26-tasks-after", true);
} catch (e) {
  console.error("FAILED:", e.message);
  await page.screenshot({ path: `${new URL("../walkthrough-shots/e2e/", import.meta.url).pathname.replace(/^\/(\w:)/, "$1")}zz-fail-2.png` }).catch(() => {});
}
summary();
await browser.close();
