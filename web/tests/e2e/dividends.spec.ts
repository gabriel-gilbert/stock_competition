import { expect, test } from "@playwright/test";
import { login, supabaseAs, switchCompetition, trackErrors } from "./helpers";

// Practice competition: Alice holds AAPL, NVDA and SPY.

test("a student chooses cash or reinvest per holding, and it stays private", async ({ page }) => {
  const errors = trackErrors(page);
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/portfolio");
  const spy = page.getByTestId("dividend-ARCX:SPY").last();  // the desktop table (the phone list is hidden)
  const reinvest = spy.getByRole("button", { name: "Reinvest" });
  if (await reinvest.getAttribute("aria-pressed") !== "true") await reinvest.click();  // start from the default
  await expect(reinvest).toHaveAttribute("aria-pressed", "true");

  await spy.getByRole("button", { name: "Cash" }).click();
  await expect(spy.getByRole("button", { name: "Cash" })).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  const again = page.getByTestId("dividend-ARCX:SPY").last();
  await expect(again.getByRole("button", { name: "Cash" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("dividend-XNAS:AAPL").last().getByRole("button", { name: "Reinvest" }))
    .toHaveAttribute("aria-pressed", "true");  // per stock: the others are unchanged
  await expect(page.getByTestId("dividend-policy")).toContainText("15% tax is withheld from every dividend");

  // private: a classmate reading the table directly gets nothing
  const ben = await supabaseAs("ben@demo.local");
  const { data } = await ben.from("dividend_choices").select("*");
  expect(data).toEqual([]);

  await again.getByRole("button", { name: "Reinvest" }).click();  // back to the default
  await expect(again.getByRole("button", { name: "Reinvest" })).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});
