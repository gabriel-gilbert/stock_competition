import { expect, test } from "@playwright/test";
import { login, switchCompetition, trackErrors } from "./helpers";

// Practice competition: Alice holds AAPL, NVDA and SPY, plus some cash.

test("dashboard: portfolio pie, gain since purchase (% <-> $) and the class as a comparison", async ({ page }) => {
  const errors = trackErrors(page);
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/dashboard");

  const legend = page.getByTestId("pie-legend");
  await expect(legend).toContainText("AAPL");
  await expect(legend).toContainText("NVDA");
  await expect(legend).toContainText("Cash");

  const gain = page.getByTestId("gain").first();
  await expect(gain).toHaveText(/^[+−]?\d+\.\d{2}%$/);
  await gain.click();
  await expect(gain).toHaveText(/^[+−]?\$[\d,]+$/);          // now in dollars
  await expect(page.getByTestId("gain").nth(1)).toHaveText(/\$/);  // the whole list switches together

  const chip = page.locator("label", { hasText: /^Class$/ });
  const versus = page.getByLabel("Your return compared with each benchmark");
  if (await chip.locator("input").isChecked()) { await chip.click(); await expect(versus).not.toContainText("Class"); }
  await chip.click();
  await expect(versus).toContainText("Class");
  await chip.click();  // back to the default
  await expect(versus).not.toContainText("Class");
  expect(errors).toEqual([]);
});

test("portfolio: gain since purchase and the stock's change between its last two closes", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/portfolio");
  const row = page.locator("tbody tr", { hasText: "XNAS:NVDA" });
  await expect(page.getByRole("columnheader", { name: "Last close" })).toBeVisible();
  await expect(row.locator("td").nth(3)).toHaveText(/[+−]?\d+\.\d{2}%\s*\d+ \w{3}/);  // change, then its date
  const gain = row.getByTestId("gain");
  await expect(gain).toHaveText(/%$/);
  await page.getByRole("button", { name: "Since purchase", exact: true }).click();  // the header switches too
  await expect(gain).toHaveText(/\$/);
});
