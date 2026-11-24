import { expect, test } from "@playwright/test";
import { login, optionValue, supabaseAs, trackErrors, switchCompetition } from "./helpers";

const PAGES = ["/dashboard", "/portfolio", "/orders", "/leaderboard", "/leaderboard?board=risk", "/securities", "/schedule", "/rules", "/settings"];

test("logged-out visitors are sent to the login page", async ({ page }) => {
  for (const p of ["/dashboard", "/orders", "/admin"]) {
    await page.goto(p);
    await expect(page).toHaveURL(/\/login\?next=/);
  }
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("wrong password shows a plain message", async ({ page }) => {
  await page.goto("/login");
  await page.fill("#email", "alice@demo.local");
  await page.fill("#password", "not-the-password");
  await page.click("button[type=submit]");
  await expect(page.getByTestId("form-result")).toHaveText("Wrong email or password.");
});

test("every page loads for Alice without errors, in both competitions", async ({ page }) => {
  const errors = trackErrors(page);
  await login(page, "alice@demo.local");
  for (const comp of [/DEMO/, /Practice/]) {
    await switchCompetition(page, comp);
    for (const p of PAGES) {
      const res = await page.goto(p);
      expect(res?.status(), p).toBe(200);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    }
  }
  expect(errors).toEqual([]);
});

test("the dashboard value equals the database value", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /DEMO/);
  const sb = await supabaseAs("alice@demo.local");
  const { data: part } = await sb.from("participants").select("id, competitions!participants_competition_id_fkey(slug)")
    .eq("competitions.slug", "demo").not("competitions", "is", null).single();
  const { data: nav } = await sb.from("nav_snapshots").select("nav").eq("participant_id", part!.id)
    .order("date", { ascending: false }).limit(1).single();
  const expected = "$" + Number(nav!.nav).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  await page.goto("/dashboard");
  await expect(page.getByText(expected, { exact: true }).first()).toBeVisible();
});

test("the leaderboard order equals the database, and shows no holdings of classmates", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /DEMO/);
  const sb = await supabaseAs("alice@demo.local");
  const { data: comp } = await sb.from("competitions").select("id").eq("slug", "demo").single();
  const { data: last } = await sb.from("leaderboard_snapshots").select("as_of, competition_id").eq("competition_id", comp!.id)
    .order("as_of", { ascending: false }).limit(1).single();
  const { data: rows } = await sb.from("leaderboard_snapshots").select("display_name").eq("competition_id", last!.competition_id)
    .eq("as_of", last!.as_of).order("rank_return");
  await page.goto("/leaderboard");
  const names = await page.locator("tbody tr td:nth-child(2) span:first-child").allTextContents();
  expect(names).toEqual(rows!.map((r) => r.display_name));
  // Row-level security: Alice cannot read Ben's holdings at all
  const { data: others } = await sb.from("nav_snapshots").select("participant_id").neq("participant_id", "00000000-0000-0000-0000-000000000000");
  const own = new Set(others!.map((o) => o.participant_id));
  const { data: mine } = await sb.from("participants").select("id");
  expect([...own].every((id) => mine!.some((m) => m.id === id))).toBe(true);
});

test("a student is not an organizer", async ({ page }) => {
  await login(page, "alice@demo.local");
  await page.goto("/admin");
  await expect(page.getByText("You are not an organizer of this competition")).toBeVisible();
});

test("practice window: buy is accepted, too-big buy is rejected with a reason, cancel works", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/orders");
  await expect(page.getByText("Trading is open", { exact: true })).toBeVisible();

  await page.selectOption("#security", await optionValue(page, "#security", "ARCX:SPY"));
  await page.fill("#amount", "10000");
  // before submitting: when it fills and what it costs (0.05%, max $10)
  await expect(page.getByTestId("fills-at")).toContainText(/Fills at the NYSE Arca \(ETFs\) close, \w{3} \d+ \w{3} \d{4}, \d\d:\d\d Beijing/);
  await expect(page.getByText(/Fee about \$5\.00/)).toBeVisible();
  await page.click("button:has-text('Place buy order')");
  await expect(page.getByTestId("form-result")).toContainText("Order accepted");
  const row = page.locator("tbody tr", { hasText: "Buy ARCX:SPY" }).filter({ hasText: "$10,000.00" }).first();
  await expect(row.getByText("Waiting for close")).toBeVisible();
  await expect(row.getByText(/Fills at the NYSE Arca \(ETFs\) close/)).toBeVisible();

  await page.selectOption("#security", await optionValue(page, "#security", "XNAS:AAPL"));
  await page.fill("#amount", "99999999");
  await page.click("button:has-text('Place buy order')");
  await expect(page.getByTestId("form-result")).toContainText(/Order rejected\. You have \$[\d,]+\.\d\d available, but your buys in this window would total \$100,009,999\.00\./);

  await row.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByText("Order cancelled.")).toBeVisible();
});

test("selling a fraction of a share is accepted", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/orders");
  await page.getByRole("radio", { name: "Sell" }).click();
  await page.fill("#quantity", "0.25");
  await expect(page.getByTestId("fills-at")).toBeVisible();
  await page.click("button:has-text('Place sell order')");
  await expect(page.getByTestId("form-result")).toContainText("Order accepted");
  const row = page.locator("tbody tr").filter({ hasText: "0.25 shares" }).first();
  await row.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByText("Order cancelled.")).toBeVisible();
});

test("selling more shares than held is rejected", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /Practice/);
  await page.goto("/orders");
  await page.getByRole("radio", { name: "Sell" }).click();
  await page.fill("#quantity", "1000000");
  await page.click("button:has-text('Place sell order')");
  await expect(page.getByTestId("form-result")).toContainText(/Order rejected\. You hold [\d,.]+ shares; your sell orders would sell 1,000,000\./);
});

test("the red/green setting changes gain colours and survives a reload", async ({ page }) => {
  await login(page, "alice@demo.local");
  await switchCompetition(page, /DEMO/);
  const colour = async () => {
    await page.goto("/leaderboard");
    const up = page.locator("[data-dir=up]").first();
    await expect(up).toHaveText(/^\+/); // the sign is always there
    return up.evaluate((el) => getComputedStyle(el).color);
  };
  const choose = async (v: string) => {
    await page.goto("/settings");
    if (await page.isChecked(`input[value=${v}]`)) return;
    await page.check(`input[value=${v}]`);
    await expect(page.getByTestId("updown-status")).toHaveText("Saved.");
  };
  await choose("cn");
  const red = await colour();
  await choose("west");
  const green = await colour();
  expect(red).not.toBe(green);
  await page.reload();
  expect(await page.locator("[data-dir=up]").first().evaluate((el) => getComputedStyle(el).color)).toBe(green);
  expect(await page.locator("html").getAttribute("data-updown")).toBe("west");
  await choose("cn"); // restore the default
});

test.describe("phone width", () => {
  test.use({ viewport: { width: 375, height: 812 } });
  test("no page scrolls sideways", async ({ page }) => {
    await login(page, "alice@demo.local");
    for (const comp of [/DEMO/, /Practice/]) {
      await switchCompetition(page, comp);
      for (const p of PAGES) {
        await page.goto(p);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow, `${p} overflows`).toBeLessThanOrEqual(0);
      }
    }
  });
});
