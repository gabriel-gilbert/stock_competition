import { expect, test } from "@playwright/test";
import { login, switchCompetition } from "./helpers";

// Practice competition: launched 3 weeks ago; classmates visible after 14 days, the class composition after 7 (defaults).

/** Whole calendar days between the "as of" date and today in Beijing (the rule works in Beijing dates). */
function daysAgo(text: string) {
  const m = text.match(/as of (\d+ \w+ \d{4})/);
  expect(m, `no date in "${text}"`).toBeTruthy();
  const todayBeijing = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai" }).format(new Date()); // YYYY-MM-DD
  const asOf = new Date(`${m![1]} 00:00 UTC`).getTime();
  return Math.round((new Date(`${todayBeijing}T00:00:00Z`).getTime() - asOf) / 86400000);
}

test("clicking a competitor opens their page: live performance, holdings and trades at least 14 days old", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/leaderboard");
  await page.locator("table").getByRole("link", { name: "Ben", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Ben" })).toBeVisible();
  await expect(page.getByText(/shown 14 days later/)).toBeVisible();
  const holdingsTitle = await page.getByRole("heading", { name: /Holdings · as of/ }).textContent();
  expect(daysAgo(holdingsTitle!)).toBeGreaterThanOrEqual(14);
  await expect(page.getByRole("heading", { name: "Trades" })).toBeVisible();
  await expect(page.getByText(/Buy Microsoft Corporation|Microsoft Corporation/).first()).toBeVisible(); // Ben bought MSFT at launch
});

test("the class page shows the live class return and the class holdings with the delay", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/class");
  await expect(page.getByText("Class portfolio return · live")).toBeVisible();
  const title = await page.getByRole("heading", { name: /Class portfolio holdings · as of/ }).textContent();
  expect(daysAgo(title!)).toBeGreaterThanOrEqual(7);
  expect(daysAgo(title!)).toBeLessThan(14); // the class composition uses its own, shorter delay
  await expect(page.getByText(/class holdings are shown 7 days later/)).toBeVisible();
  await expect(page.getByText(/The first holdings appear/)).toHaveCount(0);
  await expect(page.getByRole("cell", { name: /^\d of 4$/ }).first()).toBeVisible(); // "held by 2 of 4" students
  await expect(page.getByText("Class portfolio", { exact: true }).first()).toBeVisible(); // chart legend
});

test("the leaderboard chart includes the live class portfolio line", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/leaderboard");
  await expect(page.getByText("Class portfolio", { exact: true })).toBeVisible();
});

test("the rules are one page with the two delays and without the removed sentences", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/rules");
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(["Your portfolio", "When you can trade", "Valuation", "The three leaderboards"]);
  await expect(page.getByText(/holdings and trades once they are 14 days old/)).toBeVisible();
  await expect(page.getByText(/composition after 7 days/)).toBeVisible();
  await expect(page.getByText(/Settings version/)).toHaveCount(0);
  await expect(page.getByText(/You never type a price/)).toHaveCount(0);
  await page.goto("/leaderboard");
  await expect(page.getByText(/Holdings and trades are shown 14 days later/)).toBeVisible();
});
