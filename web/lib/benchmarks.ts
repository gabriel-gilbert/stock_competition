// Market benchmarks: system participants holding one index ETF each (engine/db/benchmarks.py).
// Students choose which ones they see; the choice is stored in a cookie (like the up/down colours).

export const BENCH_COOKIE = "benchmarks";

/** In display order, with the colour of each one's dashed line. No blue ("you"), no pure red/green (gain/loss). */
export const BENCHMARKS: { name: string; colour: string }[] = [
  { name: "S&P 500", colour: "var(--chart-bench)" },
  { name: "Nasdaq 100", colour: "#8b5cf6" },
  { name: "MSCI World", colour: "#0d9488" },
  { name: "CSI 300", colour: "#d97706" },
  { name: "Hang Seng", colour: "#db2777" },
  { name: "MSCI Emerging Markets", colour: "#a16207" },
  { name: "Euro Stoxx 50", colour: "#64748b" },
  { name: "ASX 200", colour: "#c026d3" },
  // Not a market: all students' portfolios added together (live), as on the Class page.
  { name: "Class", colour: "var(--ink-2)" },
];
export const CLASS_LINE = "Class";
export const DEFAULT_BENCHMARKS = ["S&P 500", "Nasdaq 100"];

/** "Nasdaq 100 benchmark" (stored name) -> "Nasdaq 100". */
export function benchName(displayName: string | null | undefined) {
  return (displayName ?? "").replace(/ benchmark$/, "");
}

export function benchColour(name: string) {
  return BENCHMARKS.find((b) => b.name === name)?.colour ?? "var(--chart-bench)";
}

/** The cookie holds the chosen names joined by "|"; "-" means none chosen. Missing: the default pair. */
export function parseBenchmarks(v: string | undefined | null): string[] {
  if (v === undefined || v === null || v === "") return DEFAULT_BENCHMARKS;
  if (v === "-") return [];
  const known = new Set(BENCHMARKS.map((b) => b.name));
  return v.split("|").filter((n) => known.has(n));
}

export function serializeBenchmarks(names: string[]) {
  const known = BENCHMARKS.map((b) => b.name).filter((n) => names.includes(n));
  return known.length ? known.join("|") : "-";
}

/** Sort names in the fixed display order. */
export function inBenchOrder<T>(items: T[], name: (t: T) => string): T[] {
  const order = new Map(BENCHMARKS.map((b, i) => [b.name, i]));
  return [...items].sort((a, b) => (order.get(name(a)) ?? 99) - (order.get(name(b)) ?? 99));
}

type SeriesLike = { id: string; name: string; isBenchmark: boolean; points: { date: string; cumulative_return: string | null }[] };

/** The chosen benchmarks' return series, ready for the charts (dashed lines, one colour each). */
export function chosenBenchLines(series: SeriesLike[], chosen: string[]) {
  const lines = series.filter((s) => s.isBenchmark && chosen.includes(benchName(s.name))).map((s) => ({
    id: s.id, name: benchName(s.name), colour: benchColour(benchName(s.name)), emphasis: "bench" as const,
    points: s.points.map((p) => ({ date: p.date, value: Number(p.cumulative_return ?? 0) })),
  }));
  return inBenchOrder(lines, (l) => l.name);
}

/** Benchmarks present in this competition, in display order. */
export function availableBenchmarks(series: SeriesLike[]) {
  return inBenchOrder(series.filter((s) => s.isBenchmark).map((s) => benchName(s.name)), (n) => n);
}
