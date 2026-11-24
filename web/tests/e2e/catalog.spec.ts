import { expect, test } from "@playwright/test";
import { login, results, switchCompetition } from "./helpers";

// Uses the practice competition. Works with only its securities, or with the full catalog
// (`python -m engine.db.catalog refresh`).

test("search ranks the company first, and Buy opens the order form with it chosen", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/securities?q=samsung");
  const first = page.locator("tbody tr").first();
  await expect(first).toContainText("Samsung Electronics");
  await expect(first).toContainText("005930.KS");
  await first.getByRole("link", { name: "Buy" }).click();
  await expect(page.locator("#security")).toHaveValue(/Samsung Electronics/);
  await expect(page.getByTestId("fills-at")).toContainText("Korea Exchange");
});

test("the search box only offers what can be bought, with keyboard support", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/orders");
  await page.fill("#security", "nvidia");
  await expect(results(page).getByRole("option").first()).toContainText("NVIDIA Corporation");
  await page.keyboard.press("Enter");
  await expect(page.locator("#security")).toHaveValue(/NVIDIA Corporation · NVDA/);
  await expect(page.getByTestId("fills-at")).toContainText("Nasdaq");
});

test("a student requests a security, an organizer approves it, the student sees the status", async ({ page, browser }) => {
  const symbol = `ZQ${Date.now() % 100000}`;
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/securities");
  await page.fill("#symbol", symbol);
  await page.click("button:has-text('Send request')");
  await expect(page.getByTestId("form-result")).toContainText(`Request for ${symbol} sent`);
  await expect(page.getByText(symbol, { exact: true })).toBeVisible();
  await expect(page.getByText("Waiting for an organizer").first()).toBeVisible();

  const admin = await browser.newPage();
  await login(admin, "admin1@demo.local");
  await switchCompetition(admin, /Practice/);
  await admin.goto("/admin?tab=requests");
  const row = admin.locator("li", { hasText: symbol });
  await row.getByPlaceholder("Note to the student (optional)").fill("ok for the class");
  await row.getByRole("button", { name: "Approve" }).click();
  await expect(admin.getByText(`${symbol} approved.`)).toBeVisible();
  await admin.close();

  await page.reload();
  const mine = page.locator("li", { hasText: symbol });
  await expect(mine).toContainText("Approved: added tomorrow morning");
  await expect(mine).toContainText("ok for the class");
});

test("an organizer's block stops new buys, but holders can still sell", async ({ page, browser }) => {
  const admin = await browser.newPage();
  await login(admin, "admin1@demo.local");
  await switchCompetition(admin, /Practice/);
  const toggle = async (want: "Block" | "Allow") => {
    await admin.goto("/admin?tab=securities&q=AAPL");
    const row = admin.locator("tr", { hasText: "AAPL · equity" }).filter({ hasText: "Nasdaq" }).first();
    await row.getByRole("button", { name: want }).click();
    await expect(admin.getByTestId("form-result").first()).toContainText(want === "Block" ? "not allowed" : "now allowed");
  };
  await toggle("Block");
  try {
    await login(page, "alice@demo.local");
    await switchCompetition(page, /Practice/);
    await page.goto("/orders");
    await page.fill("#security", "AAPL");
    await expect(results(page).getByRole("option").first()).toBeVisible();
    await expect(results(page).getByRole("option", { name: /AAPL · Nasdaq/ })).toHaveCount(0); // not offered any more
    await page.getByRole("radio", { name: "Sell" }).click();
    const v = await page.locator("#security-sell option", { hasText: "Apple" }).first().getAttribute("value");
    await page.selectOption("#security-sell", v!);
    await page.fill("#quantity", "1");
    await page.click("button:has-text('Place sell order')");
    await expect(page.getByTestId("form-result")).toContainText("Order accepted");
    await page.locator("tbody tr").filter({ hasText: "Sell XNAS:AAPL" }).filter({ hasText: "1 shares" }).first()
      .getByRole("button", { name: "Cancel" }).click();
  } finally {
    await toggle("Allow");
    await admin.close();
  }
});
