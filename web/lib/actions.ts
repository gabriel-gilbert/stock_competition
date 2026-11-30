"use server";

import { BENCH_COOKIE, serializeBenchmarks } from "@/lib/benchmarks";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { supabaseServer } from "@/lib/supabase/server";
import { COMP_COOKIE, getCurrent, getSettings, searchSecurities } from "@/lib/data";
import { plainError, plainReason } from "@/lib/errors";
import { UPDOWN_COOKIE, parseUpDown } from "@/lib/updown";

// Every change goes through the database's own secure functions, called as the logged-in user.
// The website adds no rules of its own: the database decides what is allowed.

export type ActionState = { ok: boolean; message: string; at?: number } | null;

const YEAR = 60 * 60 * 24 * 365;

function str(fd: FormData, k: string) {
  const v = fd.get(k);
  return typeof v === "string" ? v.trim() : "";
}

function fail(message: string): ActionState {
  return { ok: false, message, at: Date.now() };
}

function done(message: string): ActionState {
  return { ok: true, message, at: Date.now() };
}

/** Safe redirect targets only (no open redirect to another site). */
function safeNext(v: string) {
  return v.startsWith("/") && !v.startsWith("//") ? v : "/dashboard";
}

// ---- account --------------------------------------------------------------------------------

export async function login(_: ActionState, fd: FormData): Promise<ActionState> {
  const sb = await supabaseServer();
  const { error } = await sb.auth.signInWithPassword({ email: str(fd, "email"), password: String(fd.get("password") ?? "") });
  if (error) return fail(error.message === "Invalid login credentials" ? "Wrong email or password." : error.message);
  redirect(safeNext(str(fd, "next")));
}

export async function signup(_: ActionState, fd: FormData): Promise<ActionState> {
  const password = String(fd.get("password") ?? "");
  if (password.length < 8) return fail("Use a password of at least 8 characters.");
  const sb = await supabaseServer();
  const { data, error } = await sb.auth.signUp({ email: str(fd, "email"), password });
  if (error) return fail(error.message);
  if (!data.session) return done("Account created. Check your email to confirm it, then log in.");
  redirect("/join");
}

export async function logout() {
  const sb = await supabaseServer();
  await sb.auth.signOut();
  redirect("/login");
}

export async function joinCompetition(_: ActionState, fd: FormData): Promise<ActionState> {
  const sb = await supabaseServer();
  const { data, error } = await sb.rpc("join_competition", {
    p_invite_code: str(fd, "code"), p_display_name: str(fd, "name"),
  });
  if (error) return fail(plainError(error.message));
  (await cookies()).set(COMP_COOKIE, data.competition_id, { path: "/", maxAge: YEAR, sameSite: "lax" });
  revalidatePath("/", "layout");
  return done("Request sent. An organizer will approve you; your USD 1,000,000 is credited on approval.");
}

// ---- preferences ----------------------------------------------------------------------------

export async function chooseCompetition(fd: FormData) {
  (await cookies()).set(COMP_COOKIE, str(fd, "competition"), { path: "/", maxAge: YEAR, sameSite: "lax" });
  revalidatePath("/", "layout");
}

export async function chooseBenchmarks(fd: FormData) {
  const names = fd.getAll("benchmark").map(String);
  (await cookies()).set(BENCH_COOKIE, serializeBenchmarks(names), { path: "/", maxAge: YEAR, sameSite: "lax" });
  revalidatePath("/", "layout");
}

export async function setUpDown(fd: FormData) {
  (await cookies()).set(UPDOWN_COOKIE, parseUpDown(str(fd, "updown")), { path: "/", maxAge: YEAR, sameSite: "lax" });
  revalidatePath("/", "layout");
}

// ---- orders ---------------------------------------------------------------------------------

async function currentCompetitionId() {
  const c = await getCurrent();
  if (!c) throw new Error("No competition selected.");
  return c.id;
}

function money(v: string): number | null {
  const n = Number(v.replace(/[,\s$]/g, ""));
  return Number.isFinite(n) ? n : null;
}

export async function submitOrder(_: ActionState, fd: FormData): Promise<ActionState> {
  const side = str(fd, "side") === "SELL" ? "SELL" : "BUY";
  const security = str(fd, "security");
  if (!security) return fail("Choose a security.");
  const sellAll = side === "SELL" && str(fd, "sell_all") === "on";
  const amount = side === "BUY" ? money(str(fd, "amount")) : null;
  const quantity = side === "SELL" && !sellAll ? money(str(fd, "quantity")) : null;
  if (side === "BUY" && amount === null) return fail("Enter the amount to invest in USD.");
  if (side === "SELL" && !sellAll && quantity === null) return fail("Enter how many shares to sell, or tick 'Sell all'.");

  const sb = await supabaseServer();
  const { data, error } = await sb.rpc("submit_order", {
    p_competition_id: await currentCompetitionId(),
    p_security_id: security,
    p_side: side,
    p_amount_usd: amount ?? undefined,
    p_quantity: quantity ?? undefined,
    p_sell_all: sellAll,
    p_idempotency_key: str(fd, "idempotency_key") || undefined,
  });
  if (error) return fail(plainError(error.message));
  revalidatePath("/", "layout");
  if (data.status === "REJECTED") return fail(`Order rejected. ${plainReason(data.reason)}`);
  return done("Order accepted. It will fill at the first market close after now.");
}

export async function submitInitialPortfolio(_: ActionState, fd: FormData): Promise<ActionState> {
  const ids = fd.getAll("security").map(String);
  const weights = fd.getAll("weight").map(String);
  const allocations: { security_id: string; weight: number }[] = [];
  ids.forEach((id, i) => {
    const w = money(weights[i] ?? "");
    if (id && w !== null && w > 0) allocations.push({ security_id: id, weight: Math.round(w * 100) / 10000 });
  });
  if (allocations.length === 0) return fail("Add at least one security with a weight.");
  const sb = await supabaseServer();
  const { data, error } = await sb.rpc("submit_initial_portfolio", {
    p_competition_id: await currentCompetitionId(), p_allocations: allocations,
  });
  if (error) return fail(plainError(error.message));
  revalidatePath("/", "layout");
  const rejected = (data ?? []).filter((o) => o.status === "REJECTED");
  if (rejected.length) {
    return fail(`${rejected.length} of ${data.length} orders were rejected: ${rejected.map((o) => `${o.security_id}: ${plainReason(o.reason)}`).join(" ")}`);
  }
  return done(`Initial portfolio submitted: ${data.length} buy order${data.length === 1 ? "" : "s"}.`);
}

export async function cancelOrder(fd: FormData) {
  const sb = await supabaseServer();
  const { error } = await sb.rpc("cancel_order", { p_order_id: str(fd, "order") });
  revalidatePath("/", "layout");
  if (error) redirect(`/orders?error=${encodeURIComponent(plainError(error.message))}`);
  redirect("/orders?cancelled=1");
}

/** Reinvest or cash, per holding. On success the message is the mode now in force (the switch shows it). */
export async function setDividendChoice(_: ActionState, fd: FormData): Promise<ActionState> {
  const mode = str(fd, "mode");
  if (mode !== "REINVEST" && mode !== "CASH") return fail("Choose Reinvest or Cash.");
  const sb = await supabaseServer();
  const { error } = await sb.rpc("set_dividend_choice", {
    p_competition_id: await currentCompetitionId(), p_security_id: str(fd, "security"), p_mode: mode,
  });
  if (error) return fail(plainError(error.message));
  revalidatePath("/portfolio");
  return done(mode);
}

// ---- organizers -----------------------------------------------------------------------------

async function adminRpc(fn: () => PromiseLike<{ error: { message: string } | null }>, ok: string): Promise<ActionState> {
  const { error } = await fn();
  revalidatePath("/admin", "layout");
  return error ? fail(plainError(error.message)) : done(ok);
}

export async function approveParticipant(fd: FormData) {
  const sb = await supabaseServer();
  const { error } = await sb.rpc("admin_approve_participant", { p_participant_id: str(fd, "participant") });
  revalidatePath("/", "layout");
  const msg = error ? plainError(error.message) : `${str(fd, "name") || "Participant"} approved; starting capital credited.`;
  redirect(`/admin?tab=participants&${error ? "error" : "done"}=${encodeURIComponent(msg)}`);
}

export async function createInvite(_: ActionState, fd: FormData): Promise<ActionState> {
  const code = str(fd, "code");
  const uses = Number(str(fd, "max_uses"));
  if (code.length < 6) return fail("Invite codes need at least 6 characters.");
  if (!Number.isInteger(uses) || uses < 1) return fail("Maximum uses must be a whole number of at least 1.");
  const expires = str(fd, "expires");
  const sb = await supabaseServer();
  return adminRpc(() => sb.rpc("admin_create_invite", {
    p_competition_id: str(fd, "competition"), p_code: code, p_max_uses: uses,
    p_expires_at: expires ? new Date(`${expires}T23:59:00+08:00`).toISOString() : undefined,
  }), `Invite code ${code} created.`);
}

const SETTING_KINDS: Record<string, "number" | "boolean" | "text" | "kinds" | "datetime"> = {
  end_date: "text", max_holdings: "number", max_position_weight: "number", fractional_shares: "boolean",
  transaction_cost_bps: "number", transaction_cost_cap_usd: "number", trading_mode: "text", window_price_mode: "text", allow_historical_prices: "boolean",
  max_stale_days: "number", max_fill_delay_days: "number", risk_penalty_lambda: "number",
  min_risk_observations: "number", annualization_days: "number", holdings_visibility: "text", holdings_delay_days: "number", class_delay_days: "number",
  leaderboard_public: "boolean", launch_date: "text", initial_deadline: "datetime", starting_capital: "number",
  initial_price_mode: "text", allowed_kinds: "kinds", min_daily_value_usd: "number", dividend_tax_rate: "number",
};

export async function updateSettings(_: ActionState, fd: FormData): Promise<ActionState> {
  const changes: Record<string, unknown> = {};
  const original = JSON.parse(str(fd, "__original") || "{}") as Record<string, unknown>;
  for (const [key, kind] of Object.entries(SETTING_KINDS)) {
    if (!fd.has(key) && kind !== "boolean" && kind !== "kinds") continue;
    if (!(key in original)) continue;
    let v: unknown;
    if (kind === "boolean") v = fd.get(key) === "on";
    else if (kind === "kinds") v = fd.getAll(key).map(String);
    else if (kind === "number") v = str(fd, key) === "" ? null : Number(str(fd, key));
    else if (kind === "datetime") v = str(fd, key) ? new Date(`${str(fd, key)}:00+08:00`).toISOString() : null;
    else v = str(fd, key) === "" ? null : str(fd, key);
    const before = original[key];
    const same = kind === "kinds"
      ? JSON.stringify([...(v as string[])].sort()) === JSON.stringify([...((before as string[]) ?? [])].sort())
      : kind === "datetime"
        ? before && v && new Date(String(before)).getTime() === new Date(String(v)).getTime()
        : kind === "number"
          ? (before === null && v === null) || Number(before) === v
          : (before ?? null) === v;
    if (!same) changes[key] = v;
  }
  if (Object.keys(changes).length === 0) return done("Nothing changed.");
  const sb = await supabaseServer();
  const { data, error } = await sb.rpc("admin_update_settings", {
    p_competition_id: str(fd, "competition"), p_changes: changes as never,
  });
  revalidatePath("/", "layout");
  if (error) return fail(plainError(error.message));
  const res = data as { version: number; warnings: string[] | null };
  const warn = res.warnings?.length ? ` Warning: ${res.warnings.join(" ")}` : "";
  return { ok: !warn, message: `Saved as settings version ${res.version}.${warn}`, at: Date.now() };
}

export async function upsertWindow(_: ActionState, fd: FormData): Promise<ActionState> {
  const opens = str(fd, "opens_at");
  const closes = str(fd, "closes_at");
  if (!opens || !closes) return fail("Give an opening and a closing time.");
  const sb = await supabaseServer();
  return adminRpc(() => sb.rpc("admin_upsert_window", {
    p_competition_id: str(fd, "competition"),
    p_window_id: (str(fd, "window") || null) as string,
    p_label: str(fd, "label"),
    p_opens_at: new Date(`${opens}:00+08:00`).toISOString(),
    p_closes_at: new Date(`${closes}:00+08:00`).toISOString(),
    p_designated_date: str(fd, "designated_date") || undefined,
  }), `Window ${str(fd, "label")} saved.`);
}

export async function setEligibility(_: ActionState, fd: FormData): Promise<ActionState> {
  const sb = await supabaseServer();
  const eligible = str(fd, "eligible") === "true";
  return adminRpc(() => sb.rpc("admin_set_security_eligibility", { p_security_id: str(fd, "security"), p_eligible: eligible }),
    `${str(fd, "security")} is now ${eligible ? "allowed" : "not allowed"}.`);
}

export async function resolveException(_: ActionState, fd: FormData): Promise<ActionState> {
  const note = str(fd, "note");
  if (!note) return fail("Write a short note explaining the resolution.");
  const sb = await supabaseServer();
  return adminRpc(() => sb.rpc("admin_resolve_exception", { p_exception_id: Number(str(fd, "exception")), p_note: note }),
    "Marked as resolved.");
}

export async function requestRecompute(_: ActionState, fd: FormData): Promise<ActionState> {
  const from = str(fd, "from");
  const reason = str(fd, "reason");
  if (!from || !reason) return fail("Give a start date and a reason.");
  const sb = await supabaseServer();
  return adminRpc(() => sb.rpc("admin_request_recompute", { p_competition_id: str(fd, "competition"), p_from: from, p_reason: reason }),
    `Recalculation from ${from} requested. The next daily job will do it.`);
}

// ---- securities search and requests ---------------------------------------------------------

export type SecurityOption = {
  id: string; name: string; symbol: string; currency: string; mic: string; exchange: string;
  lastPrice: number | null; priceCurrency: string | null; priceAt: string | null;
};

/** Up to 20 securities the student may BUY in the current competition, matching `q`. */
export async function findSecurities(q: string): Promise<SecurityOption[]> {
  const comp = await getCurrent();
  if (!comp || q.trim().length < 1) return [];
  const settings = await getSettings(comp.id);
  const r = await searchSecurities({ dataset: comp.dataset, q, pageSize: 20,
    tradableOnly: { kinds: (settings?.allowed_kinds ?? []) as string[], minDailyValue: Number(settings?.min_daily_value_usd ?? 0) } });
  return r.rows.map((s) => ({
    id: s.id, name: s.name, symbol: s.symbol, currency: s.currency, mic: s.mic, exchange: s.exchanges?.name ?? s.mic,
    lastPrice: s.security_quotes?.last_price ?? null, priceCurrency: s.security_quotes?.price_currency ?? null,
    priceAt: s.security_quotes?.price_at ?? null,
  }));
}

export async function requestSecurity(_: ActionState, fd: FormData): Promise<ActionState> {
  const sb = await supabaseServer();
  const { data, error } = await sb.rpc("request_security", { p_symbol: str(fd, "symbol"), p_note: str(fd, "note") });
  revalidatePath("/securities");
  if (error) return fail(plainError(error.message));
  return done(`Request for ${data.symbol} sent. An organizer will review it; if approved it is added the next morning.`);
}

export async function decideSecurityRequest(fd: FormData) {
  const sb = await supabaseServer();
  const approve = str(fd, "decision") === "approve";
  const { data, error } = await sb.rpc("admin_decide_security_request", {
    p_id: Number(str(fd, "request")), p_approve: approve, p_note: str(fd, "note"),
  });
  revalidatePath("/admin", "layout");
  const msg = error ? plainError(error.message)
    : approve ? `${data.symbol} approved. The next morning's job checks it and adds it to the catalog.`
      : `${data.symbol} rejected.`;
  redirect(`/admin?tab=requests&${error ? "error" : "done"}=${encodeURIComponent(msg)}`);
}
