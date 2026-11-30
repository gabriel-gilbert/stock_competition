/** Gain since purchase of one holding: today's value minus what it cost (both in USD; the cost comes from the
 *  database's holding_costs, average-cost method). null when the cost is unknown or zero. */
export function gainSincePurchase(valueUsd: number | string | null | undefined, costUsd: number | string | null | undefined) {
  if (valueUsd == null || costUsd == null) return null;
  const value = Number(valueUsd), cost = Number(costUsd);
  if (!Number.isFinite(value) || !Number.isFinite(cost) || cost <= 0) return null;
  return { usd: value - cost, pct: value / cost - 1 };
}

/** The short ticker shown in charts: "005930.KS" -> "005930", "XNAS:NVDA" -> "NVDA". */
export function ticker(symbol: string | null | undefined, id: string) {
  const s = symbol || id.split(":").pop() || id;
  return s.split(".")[0];
}

export type Slice = { key: string; label: string; name: string; value: number; tone: number | "other" | "cash" };

/** Pie slices: the 4 largest holdings by value, the rest folded into "Other", then cash (at most 6 slices). */
export function pieSlices(holdings: { id: string; label: string; name: string; value: number }[], cash: number): Slice[] {
  const sorted = [...holdings].filter((h) => h.value > 0).sort((a, b) => b.value - a.value);
  const top = sorted.slice(0, 4);  // only 4 hues pass the colour checks next to each other in a ring
  const rest = sorted.slice(top.length);
  const out: Slice[] = top.map((h, i) => ({ key: h.id, label: h.label, name: h.name, value: h.value, tone: i }));
  if (rest.length) {
    out.push({ key: "other", label: "Other", name: rest.length === 1 ? rest[0].label : `${rest.length} more holdings`, value: rest.reduce((s, h) => s + h.value, 0), tone: "other" });
  }
  if (cash > 0) out.push({ key: "cash", label: "Cash", name: "USD cash", value: cash, tone: "cash" });
  return out;
}
