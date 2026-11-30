// The database explains every refusal with a code and often a detail
// ("INSUFFICIENT_SHARES: you do not hold this security (short selling is not allowed)").
// Turn that into plain sentences a student can act on. Several reasons are joined by "; ".

const PLAIN: Record<string, string> = {
  NOT_AUTHENTICATED: "Please log in again.",
  NOT_A_PARTICIPANT: "You are not an approved participant of this competition yet.",
  NOT_ADMIN: "Only the organizers can do this.",
  NOT_YOUR_ORDER: "This order is not yours.",
  CANNOT_CANCEL: "This order can no longer be cancelled.",
  SUBMISSION_CLOSED: "The submission period for this order is over.",
  WINDOW_CLOSED: "Trading is only allowed while a trading window is open.",
  DEADLINE_PASSED: "The initial portfolio deadline has passed.",
  TRADING_NOT_STARTED: "Trading hasn't started yet: it opens on launch day.",
  NO_INITIAL_PORTFOLIO: "There is no separate initial portfolio: place normal orders from launch day on.",
  COMPETITION_ENDED: "The competition has ended.",
  INELIGIBLE_SECURITY: "This security is not allowed in this competition.",
  UNKNOWN_SECURITY: "Unknown security.",
  INVALID_INVITE: "This invite code is not valid. Check it with the organizers.",
  INVITE_EXPIRED: "This invite code has expired.",
  INVITE_USED_UP: "This invite code has been used the maximum number of times.",
  INVALID_NAME: "Your display name must be 1 to 40 characters.",
  ALREADY_JOINED: "You have already joined this competition.",
  INVALID_ALLOCATION: "The initial portfolio is not valid.",
  WINDOW_IN_PAST: "A trading window must open in the future.",
  WINDOW_STARTED: "A window that has already opened can't be changed.",
  UNKNOWN_WINDOW: "Unknown trading window.",
  LOCKED_AFTER_LAUNCH: "This setting is locked because the competition has started.",
  UNKNOWN_SETTING: "Unknown setting.",
  UNKNOWN_EXCEPTION: "Unknown data issue.",
  MAX_HOLDINGS: "This would take you over the maximum number of holdings.",
  INSUFFICIENT_CASH: "Not enough cash for this buy, counting your other pending buys.",
  INSUFFICIENT_SHARES: "You don't hold enough shares for this sell.",
  DUPLICATE_SELL: "A 'sell all' order already covers this security.",
  POSITION_LIMIT: "This exceeds the maximum weight for one position.",
  INVALID_MODE: "Choose Reinvest or Cash.",
  LOW_VOLUME: "This security trades too little each day to be bought in this competition. You can still sell it.",
};

function sentence(s: string): string {
  const t = s.trim().replace(/^./, (c) => c.toUpperCase());
  return /[.!?)]$/.test(t) ? t : t + ".";
}

const money = (v: string) => "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const qty = (v: string) => Number(v).toLocaleString("en-US", { maximumFractionDigits: 4 });

/** Reasons that carry numbers: rewrite them with formatted figures. */
const NUMERIC: [RegExp, (...m: string[]) => string][] = [
  [/^INSUFFICIENT_CASH: buys ([\d.]+) exceed available ([\d.-]+)$/,
    (total, avail) => `You have ${money(avail)} available, but your buys in this window would total ${money(total)}.`],
  [/^INSUFFICIENT_SHARES: selling ([\d.]+), holding ([\d.]+)$/,
    (sell, hold) => `You hold ${qty(hold)} shares; your sell orders would sell ${qty(sell)}.`],
  [/^LOW_VOLUME: trades about USD ([\d,]+) a day, the minimum is USD ([\d,]+)$/,
    (v, min) => `This security trades only about $${v} a day; you can only buy securities that trade at least $${min} a day. You can still sell it.`],
  [/^MAX_HOLDINGS: would hold (\d+) securities \(max (\d+)\)$/,
    (n, max) => `This would give you ${n} holdings; the maximum is ${max}.`],
];

function one(part: string): string {
  for (const [re, fmt] of NUMERIC) {
    const n = part.trim().match(re);
    if (n) return fmt(...n.slice(1));
  }
  const m = part.trim().match(/^([A-Z][A-Z_]{2,})(?::\s*([\s\S]*))?$/);
  if (!m) return sentence(part);
  const [, code, detail] = m;
  if (detail && detail.trim()) {
    // The database's own words are already plain English; keep them, they are more specific.
    return sentence(detail);
  }
  return PLAIN[code] ?? sentence(code.replace(/_/g, " ").toLowerCase());
}

/** A raised database error, e.g. from a refused admin action. */
export function plainError(raw: string | null | undefined): string {
  if (!raw) return "Something went wrong. Please try again.";
  return raw.split(/;\s+/).map(one).join(" ");
}

/** An order's stored rejection reason(s). */
export function plainReason(reason: string | null | undefined): string {
  return reason ? plainError(reason) : "";
}
