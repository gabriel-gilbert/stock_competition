import "server-only";
import { cache } from "react";
import { BENCH_COOKIE, benchName, inBenchOrder, parseBenchmarks } from "@/lib/benchmarks";
import { cookies } from "next/headers";
import { supabaseServer } from "@/lib/supabase/server";
import type { Database } from "@/lib/database.types";

// Every read the website makes, in one place. All of them run as the logged-in user, so
// row-level security filters the results: a student can only ever receive their own rows.

type T = Database["public"]["Tables"];
type V = Database["public"]["Views"];
export type Settings = V["current_settings"]["Row"];
export type TradingWindow = T["trading_windows"]["Row"];
export type Order = T["orders"]["Row"];
export type Execution = T["executions"]["Row"];
export type Security = T["securities"]["Row"];
export type LeaderRow = T["leaderboard_snapshots"]["Row"];
export type Stats = T["stats_snapshots"]["Row"];

export const COMP_COOKIE = "competition";

export type Holding = {
  security_id: string;
  shares: string;
  price_local: string;
  price_date: string;
  currency: string;
  fx_usd_per_unit: string;
  fx_date: string;
  value_usd: string;
  price_source: string;
};

export type CompetitionRef = {
  id: string;
  slug: string;
  name: string;
  dataset: string;
  participant: { id: string; status: string; display_name: string } | null;
  isAdmin: boolean;
};

/** Read every row of a query, page by page (the API returns at most 1,000 rows at a time). */
async function all<R>(page: (from: number, to: number) => PromiseLike<{ data: R[] | null; error: unknown }>) {
  const out: R[] = [];
  const size = 1000;
  for (let from = 0; ; from += size) {
    const { data, error } = await page(from, from + size - 1);
    if (error) throw error;
    out.push(...(data ?? []));
    if (!data || data.length < size) return out;
  }
}

export type SessionUser = { id: string; email: string | undefined };

/** The logged-in user, from their login token. getClaims checks the token's signature here with the
 *  project's public key (cached for 10 minutes) instead of asking the login server on every page.
 *  The database still checks the same token itself before returning any row. */
export const getUser = cache(async (): Promise<SessionUser | null> => {
  const sb = await supabaseServer();
  const { data } = await sb.auth.getClaims();
  const claims = data?.claims;
  if (!claims?.sub || claims.role !== "authenticated") return null;
  return { id: claims.sub, email: typeof claims.email === "string" ? claims.email : undefined };
});

/** The competitions this user takes part in or organizes. */
export const getCompetitions = cache(async (): Promise<CompetitionRef[]> => {
  const user = await getUser();
  if (!user) return [];
  const sb = await supabaseServer();
  const [parts, admins] = await Promise.all([
    sb.from("participants").select("id, status, display_name, competition_id, competitions!participants_competition_id_fkey(id, slug, name, dataset)")
      .eq("user_id", user.id),
    sb.from("competition_admins").select("competition_id, competitions(id, slug, name, dataset)").eq("user_id", user.id),
  ]);
  if (parts.error) throw parts.error;
  if (admins.error) throw admins.error;
  const map = new Map<string, CompetitionRef>();
  for (const p of parts.data ?? []) {
    const c = p.competitions;
    if (!c) continue;
    map.set(c.id, { ...c, participant: { id: p.id, status: p.status, display_name: p.display_name }, isAdmin: false });
  }
  for (const a of admins.data ?? []) {
    const c = a.competitions;
    if (!c) continue;
    const prev = map.get(c.id);
    map.set(c.id, prev ? { ...prev, isAdmin: true } : { ...c, participant: null, isAdmin: true });
  }
  // Real competitions first, then practice and demo ones.
  const order = (c: CompetitionRef) => (c.dataset === "REAL" ? 0 : 1);
  return [...map.values()].sort((a, b) => order(a) - order(b) || a.name.localeCompare(b.name));
});

/** The competition currently shown: the one remembered in a cookie, else the first. */
export const getCurrent = cache(async (): Promise<CompetitionRef | null> => {
  const comps = await getCompetitions();
  if (comps.length === 0) return null;
  const chosen = (await cookies()).get(COMP_COOKIE)?.value;
  return comps.find((c) => c.id === chosen) ?? comps[0];
});

export const getSettings = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("current_settings").select("*").eq("competition_id", competitionId).maybeSingle();
  return data;
});

export const getWindows = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("trading_windows").select("*").eq("competition_id", competitionId)
    .order("opens_at");
  return data ?? [];
});

export const getLatestNav = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("nav_snapshots").select("*").eq("participant_id", participantId)
    .order("date", { ascending: false }).limit(1).maybeSingle();
  if (!data) return null;
  return { ...data, holdings: (data.holdings ?? []) as unknown as Holding[] };
});

/** The two most recent valuations (to show each holding's price change on the day). */
export const getRecentNavs = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("nav_snapshots").select("date, holdings").eq("participant_id", participantId)
    .order("date", { ascending: false }).limit(2);
  return (data ?? []).map((r) => ({ date: r.date, holdings: (r.holdings ?? []) as unknown as Holding[] }));
});

export const getNavSeries = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  return all((from, to) => sb.from("nav_snapshots").select("date, nav, cumulative_return, status")
    .eq("participant_id", participantId).order("date").range(from, to));
});

export type SeriesPoint = { date: string; nav: string; cumulative_return: string | null; status: string };

/** Everyone's value history in this competition (performance only, never holdings).
 *  `benchmarksOnly`: just the market benchmarks' lines, for pages that don't chart classmates
 *  (the full history grows by one row per student per day). */
export const getCompetitionSeries = cache(async (competitionId: string, benchmarksOnly = false) => {
  const sb = await supabaseServer();
  const rows = await all((from, to) => {
    let q = sb.from("public_nav_series")
      .select("participant_id, display_name, is_benchmark, date, nav, cumulative_return, status")
      .eq("competition_id", competitionId);
    if (benchmarksOnly) q = q.eq("is_benchmark", true);
    return q.order("date").order("participant_id").range(from, to);
  });
  const by = new Map<string, { id: string; name: string; isBenchmark: boolean; points: SeriesPoint[] }>();
  for (const r of rows) {
    if (!r.participant_id || !r.date) continue;
    const s = by.get(r.participant_id) ?? { id: r.participant_id, name: r.display_name ?? "", isBenchmark: !!r.is_benchmark, points: [] };
    s.points.push({ date: r.date, nav: String(r.nav), cumulative_return: r.cumulative_return === null ? null : String(r.cumulative_return), status: String(r.status) });
    by.set(r.participant_id, s);
  }
  return [...by.values()];
});

export const getLatestStats = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("stats_snapshots").select("*").eq("participant_id", participantId)
    .order("as_of", { ascending: false }).limit(1).maybeSingle();
  return data;
});

export const getLeaderboard = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data: last } = await sb.from("leaderboard_snapshots").select("as_of").eq("competition_id", competitionId)
    .order("as_of", { ascending: false }).limit(1).maybeSingle();
  if (!last) return { asOf: null as string | null, rows: [] as LeaderRow[], previous: [] as LeaderRow[] };
  const [{ data }, { data: prevDay }] = await Promise.all([
    sb.from("leaderboard_snapshots").select("*").eq("competition_id", competitionId).eq("as_of", last.as_of).order("rank_return"),
    sb.from("leaderboard_snapshots").select("as_of").eq("competition_id", competitionId).lt("as_of", last.as_of)
      .order("as_of", { ascending: false }).limit(1).maybeSingle(),
  ]);
  const { data: previous } = prevDay
    ? await sb.from("leaderboard_snapshots").select("*").eq("competition_id", competitionId).eq("as_of", prevDay.as_of)
    : { data: [] as LeaderRow[] };
  return { asOf: last.as_of, rows: data ?? [], previous: previous ?? [] };
});

export type OrderWithFill = Order & { executions: Execution | null; securities: Pick<Security, "name" | "currency" | "symbol" | "mic"> | null };

export const getOrders = cache(async (participantId: string): Promise<OrderWithFill[]> => {
  const sb = await supabaseServer();
  const { data } = await sb.from("orders").select("*, executions(*), securities(name, currency, symbol, mic)")
    .eq("participant_id", participantId).order("submitted_at", { ascending: false }).limit(500);
  return (data ?? []) as unknown as OrderWithFill[];
});

/** What each of my holdings cost in USD (average-cost method, computed by the database from my own ledger). */
export const getHoldingCosts = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.rpc("holding_costs", { p_participant: participantId });
  return new Map((data ?? []).map((r) => [r.security_id, Number(r.cost_usd)]));
});

/** Each security's change between its last two stored closes (split-adjusted), with the latest close's date. */
export const getPriceChanges = cache(async (ids: string[]) => {
  if (ids.length === 0) return new Map<string, { change: number; date: string }>();
  const sb = await supabaseServer();
  const { data } = await sb.rpc("price_changes", { p_ids: [...new Set(ids)] });
  return new Map((data ?? []).map((r) => [r.security_id, { change: Number(r.change), date: r.last_date }]));
});

/** My dividend choice per security (latest one; no entry = REINVEST). Private: only the student and organizers can read it. */
export const getDividendChoices = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("dividend_choices").select("security_id, mode, chosen_at, id")
    .eq("participant_id", participantId).order("chosen_at").order("id");
  return new Map((data ?? []).map((r) => [r.security_id, r.mode as string]));
});

export const getCorporateEntries = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("ledger_entries").select("*")
    .eq("participant_id", participantId)
    .in("kind", ["DIVIDEND_REINVEST", "DIVIDEND_RESIDUAL_CASH", "DIVIDEND_CASH", "SPLIT", "FEE"])
    .order("effective_at", { ascending: false });
  return data ?? [];
});

export const getCash = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("cash_balances").select("*").eq("participant_id", participantId).maybeSingle();
  return data;
});

export const getPositions = cache(async (participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("positions").select("security_id, shares").eq("participant_id", participantId);
  return (data ?? []).filter((p) => p.security_id && Number(p.shares) > 0) as { security_id: string; shares: number }[];
});

/** Which price feed belongs to a competition's data set: demo competitions only see demo securities. */
export function feedFor(dataset: string) {
  return dataset === "SYNTHETIC" ? "SYNTHETIC" : dataset === "TEST" ? "TEST" : "YAHOO";
}

export type Quote = { market_cap_usd: number | null; last_price: number | null; price_currency: string | null; price_at: string | null;
  avg_daily_value_usd?: number | null };
export type SecurityRow = Security & { exchanges: { name: string } | null; security_quotes: Quote | null };

const SECURITY_COLUMNS = "*, exchanges(name), security_quotes(market_cap_usd, last_price, price_currency, price_at, avg_daily_value_usd)";

/** Search the catalog (~30,000 securities) in the database, ranked: exact symbol first, then bigger
 *  companies first, each company's home market before its second listings. One page at a time. */
export const searchSecurities = cache(async (opts: {
  dataset: string; q?: string; kind?: string; mic?: string; page?: number; pageSize?: number;
  tradableOnly?: { kinds: string[]; minDailyValue?: number };
}) => {
  const sb = await supabaseServer();
  const size = opts.pageSize ?? 25;
  const page = Math.max(1, opts.page ?? 1);
  const { data } = await sb.rpc("search_securities", {
    p_q: (opts.q ?? "").slice(0, 60), p_feed: feedFor(opts.dataset), p_kind: opts.kind || undefined,
    p_mic: opts.mic || undefined, p_tradable_kinds: opts.tradableOnly?.kinds, p_min_daily_value: opts.tradableOnly?.minDailyValue,
    p_limit: size, p_offset: (page - 1) * size,
  });
  const rows: SecurityRow[] = (data ?? []).map((r) => ({
    id: r.id, symbol: r.symbol, mic: r.mic, currency: r.currency, name: r.name, kind: r.kind as Security["kind"],
    eligible: r.eligible, exchanges: r.exchange_name ? { name: r.exchange_name } : null,
    security_quotes: r.last_price !== null || r.market_cap_usd !== null || r.avg_daily_value_usd !== null
      ? { market_cap_usd: r.market_cap_usd, last_price: r.last_price, price_currency: r.price_currency, price_at: r.price_at,
          avg_daily_value_usd: r.avg_daily_value_usd }
      : null,
  }) as SecurityRow);
  return { rows, total: Number(data?.[0]?.total ?? 0), page, pageSize: size };
});

/** Only the securities a page needs (e.g. the ones in a portfolio). */
export const getSecuritiesByIds = cache(async (ids: string[]) => {
  if (ids.length === 0) return new Map<string, SecurityRow>();
  const sb = await supabaseServer();
  const { data } = await sb.from("securities").select(SECURITY_COLUMNS).in("id", [...new Set(ids)]);
  return new Map(((data ?? []) as unknown as SecurityRow[]).map((s) => [s.id, s]));
});

export const getExchanges = cache(async () => {
  const sb = await supabaseServer();
  const { data } = await sb.from("exchanges").select("mic, name").order("name");
  return data ?? [];
});

export type SecurityRequest = { id: number; symbol: string; note: string; status: string; reason: string | null;
  created_at: string; decided_at: string | null; processed_at: string | null; security_id: string | null; requested_by: string };

/** A student's own requests (row-level security), or every request for an organizer. */
export const getSecurityRequests = cache(async (mineOnly: boolean) => {
  const sb = await supabaseServer();
  const user = await getUser();
  let q = sb.from("security_requests").select("*").order("created_at", { ascending: false }).limit(200);
  if (mineOnly && user) q = q.eq("requested_by", user.id);
  const { data } = await q;
  return (data ?? []) as SecurityRequest[];
});

/** The latest close of each security (logged-in users only: data licensing). */
export const getLastCloses = cache(async (securityIds: string[]) => {
  if (securityIds.length === 0) return new Map<string, { close: string; date: string }>();
  const sb = await supabaseServer();
  const since = new Date(Date.now() - 1000 * 60 * 60 * 24 * 400).toISOString().slice(0, 10);
  const rows = await all((from, to) => sb.from("prices").select("security_id, date, close")
    .in("security_id", securityIds).gte("date", since).order("date", { ascending: false }).range(from, to));
  const out = new Map<string, { close: string; date: string }>();
  for (const r of rows) if (!out.has(r.security_id)) out.set(r.security_id, { close: String(r.close), date: r.date });
  return out;
});



// ---- organizers ----------------------------------------------------------------------------

export const getParticipants = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("participants").select("*").eq("competition_id", competitionId)
    .eq("is_benchmark", false).order("joined_at");
  return data ?? [];
});

export const getInvites = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("invite_codes").select("*").eq("competition_id", competitionId)
    .order("created_at", { ascending: false });
  return data ?? [];
});

export const getExceptions = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("data_exceptions").select("*")
    .or(`competition_id.eq.${competitionId},competition_id.is.null`)
    .order("status").order("last_seen", { ascending: false }).limit(200);
  return data ?? [];
});

export const getJobRuns = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("job_runs").select("*").eq("competition_id", competitionId)
    .order("started_at", { ascending: false }).limit(60);
  return data ?? [];
});

export const getAudit = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("audit_log").select("*").eq("competition_id", competitionId)
    .order("at", { ascending: false }).limit(200);
  return data ?? [];
});

export const getRecomputes = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("recompute_requests").select("*").eq("competition_id", competitionId)
    .order("requested_at", { ascending: false }).limit(50);
  return data ?? [];
});

export const getSettingsHistory = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.from("competition_settings").select("*").eq("competition_id", competitionId)
    .order("version", { ascending: false });
  return data ?? [];
});

// ---- public (logged out) --------------------------------------------------------------------

/** The landing page: real competitions' public facts (name, rules, schedule). */
export const getPublicCompetitions = cache(async () => {
  const sb = await supabaseServer();
  const { data } = await sb.from("competitions").select("id, slug, name, dataset").order("created_at");
  return data ?? [];
});

// ---- trading calendar (continuous trading) ---------------------------------------------------

export type NextClose = { mic: string; name: string; tz: string; close_time: string; next_close: string };

/** Every exchange's next official close from now (holidays and early closes included). */
export const getNextCloses = cache(async () => {
  const sb = await supabaseServer();
  const { data } = await sb.rpc("next_closes");
  return new Map(((data ?? []) as NextClose[]).map((r) => [r.mic, r]));
});

/** When each still-open order fills: its market's first close after the order was submitted. */
export const getExpectedFills = cache(async (orders: { id: string; status: string; submitted_at: string; mic: string }[]) => {
  const sb = await supabaseServer();
  const open = orders.filter((o) => o.status === "ACCEPTED");
  const rows = await Promise.all(open.map(async (o) => {
    const { data } = await sb.rpc("next_close", { p_mic: o.mic, p_at: o.submitted_at });
    return [o.id, (data as string | null) ?? null] as const;
  }));
  return new Map(rows);
});

// ---- seeing classmates (holdings and trades only once they are old enough; class return live) ----

export type ClassPoint = { date: string; total_nav: number; students: number; cumulative_return: number };

/** The class portfolio's return, live: all students' values added together. */
export const getClassPerformance = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.rpc("class_performance", { p_competition: competitionId });
  return (data ?? []) as ClassPoint[];
});

export type ClassHoldings = {
  as_of: string; students: number; total_nav: number; cash: number;
  holdings: { security_id: string; name: string | null; kind: string | null; value_usd: number; holders: number }[];
} | null;

/** The class portfolio's holdings, as of the latest valuation old enough to be shown (null: nothing yet / private). */
export const getClassHoldings = cache(async (competitionId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.rpc("class_holdings", { p_competition: competitionId });
  return (data ?? null) as ClassHoldings;
});

export type ClassmateHolding = { security_id: string; shares: string; value_usd: string; currency?: string; price_local?: string };
export type ClassmatePortfolio = { participant_id: string; display_name: string; as_of: string; nav: number; cash: number; holdings: ClassmateHolding[] };

export const getClassmateHoldings = cache(async (competitionId: string, participantId?: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.rpc("classmate_holdings", { p_competition: competitionId, p_participant: participantId });
  return (data ?? []) as unknown as ClassmatePortfolio[];
});

export const getClassmateTrades = cache(async (competitionId: string, participantId: string) => {
  const sb = await supabaseServer();
  const { data } = await sb.rpc("classmate_trades", { p_competition: competitionId, p_participant: participantId });
  return data ?? [];
});

/** "Holdings and trades are shown 7 days later" / null when classmates' holdings are private. */
export function visibilityNote(s: { holdings_visibility: string | null; holdings_delay_days?: number | null } | null) {
  if (!s) return null;
  switch (s.holdings_visibility) {
    case "DELAYED": return `Holdings and trades are shown ${s.holdings_delay_days ?? 7} days later, so nobody can copy in real time.`;
    case "PUBLIC": return "Holdings and trades are shown as soon as they are valued.";
    case "AFTER_WINDOW": return "Holdings are shown as they were when the last trading window closed.";
    default: return null;
  }
}

// ---- market benchmarks (unranked rows and chart lines) ------------------------------------------

/** The benchmarks this student chose to see (cookie), default S&P 500 + Nasdaq 100. */
export async function getChosenBenchmarks() {
  return parseBenchmarks((await cookies()).get(BENCH_COOKIE)?.value);
}

export type BenchRow = {
  participant_id: string; name: string; nav: number; total_return: number; annual_volatility: number | null;
  sharpe: number | null; risk_adjusted_score: number | null; n_observations: number;
};

/** Each benchmark's statistics on the leaderboard's date, in display order. */
export const getBenchmarkRows = cache(async (competitionId: string, asOf: string | null) => {
  if (!asOf) return [] as BenchRow[];
  const sb = await supabaseServer();
  const { data } = await sb.from("public_performance")
    .select("participant_id, display_name, nav, cumulative_return, annual_volatility, sharpe, risk_adjusted_score, n_observations")
    .eq("competition_id", competitionId).eq("is_benchmark", true).eq("as_of", asOf);
  const rows = (data ?? []).map((r) => ({
    participant_id: r.participant_id!, name: benchName(r.display_name), nav: Number(r.nav),
    total_return: Number(r.cumulative_return ?? 0),
    annual_volatility: r.annual_volatility === null ? null : Number(r.annual_volatility),
    sharpe: r.sharpe === null ? null : Number(r.sharpe),
    risk_adjusted_score: r.risk_adjusted_score === null ? null : Number(r.risk_adjusted_score),
    n_observations: Number(r.n_observations ?? 0),
  }));
  return inBenchOrder(rows, (r) => r.name);
});
