import { expect, test } from "@playwright/test";
import { login, switchCompetition } from "./helpers";

// Practice competition: all 8 benchmarks exist; the default choice is S&P 500 + Nasdaq 100.

test("benchmarks take a row on the leaderboard but no rank, and several can be chosen", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/leaderboard");
  const table = page.locator("table");
  const benchRows = table.getByTestId("bench-row");
  await expect(benchRows).toHaveCount(2);
  await expect(benchRows.filter({ hasText: "S&P 500" })).toHaveCount(1);
  await expect(benchRows.filter({ hasText: "Nasdaq 100" })).toHaveCount(1);
  // the students keep ranks 1..4; benchmark rows have no number
  const ranks = await table.locator("tbody tr:not([data-testid=bench-row]) td:first-child").allTextContents();
  expect(ranks.map((r) => r.trim())).toEqual(["1", "2", "3", "4"]);
  await expect(benchRows.first().locator("td").first()).toHaveText("");

  // add Hang Seng: one more row and one more chart line
  await page.locator("label", { hasText: "Hang Seng" }).click();
  await expect(benchRows).toHaveCount(3);
  await expect(benchRows.filter({ hasText: "Hang Seng" })).toHaveCount(1);
  // remove it again
  await page.locator("label", { hasText: "Hang Seng" }).click();
  await expect(benchRows).toHaveCount(2);
  await expect(page.getByText("Classmates see performance only")).toHaveCount(0);
});

test("the dashboard compares you with each chosen benchmark", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/dashboard");
  const versus = page.getByRole("list", { name: "Your return compared with each benchmark" });
  await expect(versus.getByText(/(ahead of|behind) S&P 500/)).toBeVisible();
  await expect(versus.getByText(/(ahead of|behind) Nasdaq 100/)).toBeVisible();
});

test("no initial-portfolio phase or old texts in trading-any-time competitions", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/orders");
  await expect(page.getByText("The trade will appear about an hour after that close.")).toBeVisible();
  await expect(page.getByText("Every order fills at its market's next official close.")).toHaveCount(0);
  await expect(page.getByText(/You choose what and how much/)).toHaveCount(0);
  await page.goto("/schedule");
  await expect(page.getByText("Initial portfolio deadline")).toHaveCount(0);
  await page.goto("/class");
  await expect(page.getByText(/holdings are private/)).toHaveCount(0);
  await expect(page.getByText(/class holdings are shown 7 days later/)).toBeVisible();
});
