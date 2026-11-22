import { expect, test } from "@playwright/test";
import { login, switchCompetition } from "./helpers";

test("join flow: sign up, join with a code, organizer approves, capital is credited", async ({ page, browser }) => {
  const email = `e2e-${Date.now()}@demo.local`;
  const code = `E2E-${Date.now()}`;
  const name = `E2E Student ${Date.now() % 100000}`;

  const admin = await browser.newPage();
  await login(admin, "admin1@demo.local");
  await switchCompetition(admin, /Practice/);
  await admin.goto("/admin?tab=invites");
  await admin.fill("#code", code);
  await admin.fill("#max_uses", "1");
  await admin.click("button:has-text('Create invite')");
  await expect(admin.getByText(`Invite code ${code} created.`)).toBeVisible();

  await page.goto("/signup");
  await page.fill("#email", email);
  await page.fill("#password", "e2e-password-123");
  await page.click("button[type=submit]");
  await page.waitForURL("**/join");
  await page.fill("#code", code);
  await page.fill("#name", name);
  await page.click("button:has-text('Request to join')");
  await expect(page.getByText(/Request sent/)).toBeVisible();
  await page.goto("/dashboard");
  await expect(page.getByText("Waiting for approval.")).toBeVisible();

  await admin.goto("/admin?tab=participants");
  const row = admin.locator("tr", { hasText: name });
  await row.getByRole("button", { name: "Approve" }).click();
  await expect(admin.getByText(`${name} approved; starting capital credited.`)).toBeVisible();

  await page.goto("/orders");
  await expect(page.getByText(/About \$1,000,000 available/)).toBeVisible();
  await admin.close();
});

test("organizer: settings change creates a new version and an audit entry", async ({ page }) => {
  await login(page, "admin1@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/admin?tab=settings");
  const title = await page.getByRole("heading", { name: /Settings · version/ }).textContent();
  const before = Number(title!.match(/version (\d+)/)![1]);
  const lambda = page.locator("#risk_penalty_lambda");
  const current = Number(await lambda.inputValue());
  await lambda.fill(String(current === 0.5 ? 0.6 : 0.5));
  await page.click("button:has-text('Save as new version')");
  await expect(page.getByText(`Saved as settings version ${before + 1}.`)).toBeVisible();
  await page.goto("/admin?tab=audit");
  await expect(page.locator("tbody tr").first()).toContainText("Update settings");
});

test("organizer: windows can only be created in the future", async ({ page }) => {
  await login(page, "admin1@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/admin?tab=windows");
  await page.fill("#label", `past-${Date.now()}`);
  await page.fill("#opens_at", "2020-01-01T09:00");
  await page.fill("#closes_at", "2020-01-02T09:00");
  await page.click("button:has-text('Create window')");
  await expect(page.getByTestId("form-result")).toContainText("A window must open in the future");
});
