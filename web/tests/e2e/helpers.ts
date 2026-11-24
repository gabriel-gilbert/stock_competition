import { expect, type Page } from "@playwright/test";
import { createClient } from "@supabase/supabase-js";
import fs from "node:fs";
import path from "node:path";

export const PASSWORD = "demo-password-123";

export async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.fill("#email", email);
  await page.fill("#password", PASSWORD);
  await page.click("button[type=submit]");
  await page.waitForURL((u) => !u.pathname.startsWith("/login"));
}

/** Switch the competition picker (stored in a cookie) to the competition with this name. */
export async function switchCompetition(page: Page, name: RegExp) {
  await page.goto("/dashboard");
  const picker = page.locator("#competition");
  if (await picker.count()) {
    const value = await picker.locator("option", { hasText: name }).getAttribute("value");
    await picker.selectOption(value!);
    await page.waitForLoadState("networkidle");
  }
}

function env() {
  const file = path.join(__dirname, "..", "..", ".env.local");
  return Object.fromEntries(fs.readFileSync(file, "utf8").trim().split("\n").map((l) => l.split("=") as [string, string]));
}

/** A Supabase client logged in as a demo user: reads exactly what that user may read (row-level security). */
export async function supabaseAs(email: string) {
  const e = env();
  const sb = createClient(e.NEXT_PUBLIC_SUPABASE_URL, e.NEXT_PUBLIC_SUPABASE_ANON_KEY, { auth: { persistSession: false } });
  const { error } = await sb.auth.signInWithPassword({ email, password: PASSWORD });
  expect(error).toBeNull();
  return sb;
}

export function trackErrors(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  return errors;
}

/** The value of the <option> whose text contains `text`. */
export async function optionValue(page: Page, select: string, text: string) {
  const v = await page.locator(`${select} option`, { hasText: text }).first().getAttribute("value");
  expect(v).toBeTruthy();
  return v!;
}

/** Type in the security search box and choose the option whose text matches. */
export async function pickSecurity(page: Page, query: string, option: RegExp, input = "#security") {
  await page.fill(input, query);
  const opt = results(page).getByRole("option", { name: option }).first();
  await expect(opt).toBeVisible({ timeout: 10_000 });
  await opt.click();
}

/** The search box's result list (not the native <option>s of other selects on the page). */
export function results(page: Page) {
  return page.getByRole("listbox", { name: /results/ });
}
