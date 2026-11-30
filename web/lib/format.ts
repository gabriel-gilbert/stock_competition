// Display formatting only. The website never calculates money: these functions turn the
// database's exact values (often strings) into text.

export const NA = "n/a";

type Num = number | string | null | undefined;

function toNumber(v: Num): number | null {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

const MINUS = "−"; // a real minus sign, same width as "+"

/** "$1,026,193.38" (or "−$3.20"). */
export function usd(v: Num, opts: { decimals?: number } = {}): string {
  const n = toNumber(v);
  if (n === null) return NA;
  const d = opts.decimals ?? 2;
  const s = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  return (n < 0 ? MINUS : "") + "$" + s;
}

/** A price in its own currency: "219.40 USD" style, without a symbol guess. */
export function price(v: Num, currency?: string | null): string {
  const n = toNumber(v);
  if (n === null) return NA;
  const d = Math.abs(n) >= 1000 ? 2 : Math.abs(n) >= 1 ? 2 : 4;
  const s = n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  return currency ? `${s} ${currency}` : s;
}

/** A fraction as a percentage: 0.0262 -> "2.62%". */
export function pct(v: Num, decimals = 2): string {
  const n = toNumber(v);
  if (n === null) return NA;
  const s = (Math.abs(n) * 100).toFixed(decimals);
  return (n < 0 && Number(s) !== 0 ? MINUS : "") + s + "%";
}

/** A signed change, always with "+" or "−": 0.0262 -> "+2.62%". Zero is "0.00%". */
export function signedPct(v: Num, decimals = 2): string {
  const n = toNumber(v);
  if (n === null) return NA;
  const s = (Math.abs(n) * 100).toFixed(decimals);
  if (Number(s) === 0) return s + "%";
  return (n > 0 ? "+" : MINUS) + s + "%";
}

export function signedUsd(v: Num, decimals = 2): string {
  const n = toNumber(v);
  if (n === null) return NA;
  const s = usd(Math.abs(n), { decimals });
  if (Math.abs(n) < 0.5 * 10 ** -decimals) return s;
  return (n > 0 ? "+" : MINUS) + s;
}

/** Direction of a change, used for the gain/loss colour. */
export function direction(v: Num): "up" | "down" | "flat" {
  const n = toNumber(v);
  if (n === null || n === 0) return "flat";
  return n > 0 ? "up" : "down";
}

export function ratio(v: Num, decimals = 2): string {
  const n = toNumber(v);
  if (n === null) return NA;
  return (n < 0 ? MINUS : "") + Math.abs(n).toFixed(decimals);
}

/** Shares: whole numbers without decimals, fractional shares with up to 4. */
export function shares(v: Num): string {
  const n = toNumber(v);
  if (n === null) return NA;
  return n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 4 });
}

export function integer(v: Num): string {
  const n = toNumber(v);
  return n === null ? NA : Math.round(n).toLocaleString("en-US");
}

const TZ = "Asia/Shanghai";

function parts(d: Date, timeZone: string) {
  const f = new Intl.DateTimeFormat("en-GB", {
    timeZone, day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
    weekday: "short", hourCycle: "h23",
  });
  const o: Record<string, string> = {};
  for (const p of f.formatToParts(d)) o[p.type] = p.value;
  return o;
}

/** "2 Feb 2026, 01:00 Beijing". */
export function beijing(v: string | Date | null | undefined, opts: { weekday?: boolean } = {}): string {
  if (!v) return NA;
  const d = typeof v === "string" ? new Date(v) : v;
  if (Number.isNaN(d.getTime())) return NA;
  const p = parts(d, TZ);
  const wd = opts.weekday ? `${p.weekday} ` : "";
  return `${wd}${p.day} ${p.month} ${p.year}, ${p.hour}:${p.minute} Beijing`;
}

/** The Beijing calendar date of a moment: "6 Apr 2026" (a window opening 5 Apr 16:00 UTC is 6 Apr). */
export function beijingDate(v: string | Date | null | undefined, opts: { year?: boolean } = {}): string {
  if (!v) return NA;
  const d = typeof v === "string" ? new Date(v) : v;
  if (Number.isNaN(d.getTime())) return NA;
  const p = parts(d, TZ);
  return opts.year === false ? `${p.day} ${p.month}` : `${p.day} ${p.month} ${p.year}`;
}

/** "1 Feb 2026, 16:00 UTC". */
export function utc(v: string | Date | null | undefined): string {
  if (!v) return NA;
  const d = typeof v === "string" ? new Date(v) : v;
  if (Number.isNaN(d.getTime())) return NA;
  const p = parts(d, "UTC");
  return `${p.day} ${p.month} ${p.year}, ${p.hour}:${p.minute} UTC`;
}

/** A calendar date stored as "YYYY-MM-DD" (an exchange trading date): "30 Apr 2026". */
export function day(v: string | null | undefined, opts: { year?: boolean } = {}): string {
  if (!v) return NA;
  const [y, m, d] = v.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return NA;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return opts.year === false ? `${d} ${months[m - 1]}` : `${d} ${months[m - 1]} ${y}`;
}

/** "in 3 days", "in 5 hours", "in 12 minutes". */
export function until(target: string | Date, now: Date): string {
  const t = typeof target === "string" ? new Date(target) : target;
  const ms = t.getTime() - now.getTime();
  if (ms <= 0) return "now";
  const min = Math.round(ms / 60000);
  if (min < 60) return `in ${min} minute${min === 1 ? "" : "s"}`;
  const h = Math.round(min / 60);
  if (h < 48) return `in ${h} hour${h === 1 ? "" : "s"}`;
  const d = Math.round(h / 24);
  return `in ${d} days`;
}

/** Market caps: "$1.20B", "$345M", "$2.71T". */
export function usdCompact(v: Num): string {
  const n = toNumber(v);
  if (n === null) return NA;
  const a = Math.abs(n);
  const [d, s] = a >= 1e12 ? [1e12, "T"] : a >= 1e9 ? [1e9, "B"] : a >= 1e6 ? [1e6, "M"] : a >= 1e3 ? [1e3, "K"] : [1, ""];
  const x = a / d;
  return (n < 0 ? MINUS : "") + "$" + (s ? x.toFixed(x >= 100 ? 0 : x >= 10 ? 1 : 2) : x.toFixed(0)) + s;
}
