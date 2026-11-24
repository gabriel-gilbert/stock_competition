import Link from "next/link";
import {
  getBenchmarkRows, getChosenBenchmarks, getClassPerformance, getCompetitionSeries, getCurrent, getLeaderboard, getSettings,
  visibilityNote, type BenchRow,
} from "@/lib/data";
import { availableBenchmarks, benchColour, chosenBenchLines } from "@/lib/benchmarks";
import { BenchmarkPicker } from "@/components/benchmark-picker";
import { day, integer, pct, ratio, usd } from "@/lib/format";
import { ReturnsChart, type Line } from "@/components/charts";
import { Card, Change, Empty, PageHeader, Table, cx, td, tdr, th, thr } from "@/components/ui";

export const metadata = { title: "Leaderboard" };

const BOARDS = [
  { id: "return", label: "Return", key: "rank_return" as const,
    about: "Ranked by total return since launch." },
  { id: "risk", label: "Risk-adjusted", key: "rank_risk_adjusted" as const,
    about: "Return minus a penalty for volatility over the same period: R − λ·σ·√(T/252)." },
  { id: "combined", label: "Combined", key: "rank_combined" as const,
    about: "The average of the return rank and the risk-adjusted rank." },
];

export default async function Leaderboard({ searchParams }: { searchParams: Promise<{ board?: string }> }) {
  const comp = (await getCurrent())!;
  const { board: b } = await searchParams;
  const board = BOARDS.find((x) => x.id === b) ?? BOARDS[0];
  const [lb, series, settings, klass, chosen] = await Promise.all([getLeaderboard(comp.id), getCompetitionSeries(comp.id),
    getSettings(comp.id), getClassPerformance(comp.id), getChosenBenchmarks()]);
  const benchRows = (await getBenchmarkRows(comp.id, lb.asOf)).filter((b) => chosen.includes(b.name));
  const meId = comp.participant?.id;
  const minObs = settings?.min_risk_observations ?? 63;
  const lambda = settings?.risk_penalty_lambda ?? 0.5;

  const ranked = lb.rows.filter((r) => r[board.key] !== null).sort((x, y) => (x[board.key] ?? 0) - (y[board.key] ?? 0));
  const waiting = lb.rows.filter((r) => r[board.key] === null);

  // Benchmarks take a row but no rank: placed where their figure falls among the students.
  const metricOf = (x: { total_return: number | string | null; risk_adjusted_score: number | string | null }) =>
    Number(board.id === "risk" ? x.risk_adjusted_score : x.total_return);
  const shownBench = board.id === "combined" ? [] : benchRows.filter((b) =>
    board.id === "return" || (b.risk_adjusted_score !== null && b.n_observations >= minObs));
  type Entry = { kind: "student"; r: (typeof ranked)[number] } | { kind: "bench"; b: BenchRow };
  const entries: Entry[] = [...ranked.map((r) => ({ kind: "student" as const, r }))];
  for (const b of [...shownBench].sort((x, y) => metricOf(y) - metricOf(x))) {
    const at = entries.findIndex((e) => (e.kind === "student" ? metricOf(e.r) : metricOf(e.b)) < metricOf(b));
    entries.splice(at === -1 ? entries.length : at, 0, { kind: "bench", b });
  }

  const lines: Line[] = [...series.filter((s) => !s.isBenchmark).map((s) => ({
    id: s.id,
    name: s.id === meId ? `${s.name} (you)` : s.name,
    emphasis: (s.id === meId ? "me" : "other") as Line["emphasis"],
    points: s.points.map((p) => ({ date: p.date, value: Number(p.cumulative_return ?? 0) })),
  })).sort((a, b2) => (a.emphasis === "me" ? -1 : b2.emphasis === "me" ? 1 : 0)), ...chosenBenchLines(series, chosen)];
  if (klass.length > 0) {
    // all students' portfolios added together, live
    lines.splice(1, 0, { id: "class", name: "Class portfolio", emphasis: "class",
      points: klass.map((p) => ({ date: p.date, value: Number(p.cumulative_return) })) });
  }

  return (
    <>
      <PageHeader title="Leaderboard"
        sub={lb.asOf ? `As of the ${day(lb.asOf)} close · ${lb.rows.length} participants. Click a name to see their page.`
          + (visibilityNote(settings) ? ` ${visibilityNote(settings)}` : "") : undefined} />

      <nav aria-label="Leaderboards" className="mb-4 flex w-fit max-w-full gap-1 overflow-x-auto rounded-lg bg-neutral-soft p-1">
        {BOARDS.map((x) => (
          <Link key={x.id} href={x.id === "return" ? "/leaderboard" : `/leaderboard?board=${x.id}`} aria-current={x.id === board.id ? "page" : undefined}
            className={cx("flex h-9 items-center rounded-md px-4 text-sm font-semibold whitespace-nowrap transition-colors duration-150",
              x.id === board.id ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink")}>
            {x.label}
          </Link>
        ))}
      </nav>

      <Card>
        <p className="mb-3 text-sm text-muted">
          {board.about}{board.id !== "return" && ` λ = ${lambda}. Participants appear once they have ${minObs} daily returns.`}
          {board.id === "combined" ? " Benchmarks are shown on the Return and Risk-adjusted boards." : " Benchmarks have a row but no rank."}
        </p>
        <div className="mb-4"><BenchmarkPicker available={availableBenchmarks(series)} chosen={chosen} /></div>
        {lb.rows.length === 0 ? (
          <Empty title="No rankings yet">Rankings appear after the first daily valuation.</Empty>
        ) : ranked.length === 0 ? (
          <Empty title={`Starts after ${minObs} daily returns`}>
            The risk-adjusted ranking needs about three months of data to be meaningful. Until then, see the return ranking.
          </Empty>
        ) : (
          <>
          <ol className="-mx-5 divide-y divide-line/70 sm:hidden">
            {entries.map((e) => {
              if (e.kind === "bench") {
                const b = e.b;
                return (
                  <li key={b.participant_id} data-testid="bench-row" className="flex items-center gap-3 bg-neutral-soft/50 px-5 py-2.5">
                    <span className="w-7" aria-hidden><i className="block h-0 w-4 border-t-2 border-dashed" style={{ borderColor: benchColour(b.name) }} /></span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-ink-2">{b.name}</p>
                      <p className="text-[12px] text-muted">Benchmark · not ranked</p>
                    </div>
                    <Change value={metricOf(b)} className="text-sm" />
                  </li>
                );
              }
              const r = e.r;
              const mine = r.participant_id === meId;
              const metric = board.id === "risk" ? r.risk_adjusted_score : r.total_return;
              return (
                <li key={r.participant_id} className={cx("flex items-center gap-3 px-5 py-3", mine && "bg-accent-soft/60")}>
                  <span className="num w-7 text-[17px] font-bold text-ink">{r[board.key]}</span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-ink">
                      <Link href={`/class/${r.participant_id}`} className="hover:underline">{r.display_name}</Link>
                      {mine && <span className="ml-2 text-[13px] font-medium text-accent-ink">You</span>}
                    </p>
                    <p className="num text-[13px] text-muted">Vol {pct(r.annual_volatility, 1)} · Sharpe {ratio(r.sharpe)} · {r.holdings_count} holdings</p>
                  </div>
                  <div className="text-right">
                    <Change value={metric} className="text-[15px]" />
                    <p className="num text-[13px] text-muted">{usd(r.nav, { decimals: 0 })}</p>
                  </div>
                </li>
              );
            })}
          </ol>
          <div className="hidden sm:block">
          <Table className="min-w-[720px]">
            <thead>
              <tr>
                <th className={th + " w-12"}>#</th>
                <th className={th}>Participant</th>
                <th className={thr}>Value</th>
                <th className={thr}>Return</th>
                <th className={thr}>Volatility</th>
                <th className={thr}>Sharpe</th>
                <th className={thr}>Risk-adj. score</th>
                <th className={thr}>Holdings</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => {
                if (e.kind === "bench") {
                  const b = e.b;
                  return (
                    <tr key={b.participant_id} data-testid="bench-row" className="bg-neutral-soft/50">
                      <td className={td + " pl-2"} aria-label="not ranked"><i aria-hidden className="block h-0 w-4 border-t-2 border-dashed" style={{ borderColor: benchColour(b.name) }} /></td>
                      <td className={td}><span className="font-semibold text-ink-2">{b.name}</span><span className="ml-2 text-[12px] text-muted">Benchmark</span></td>
                      <td className={tdr}>{usd(b.nav, { decimals: 0 })}</td>
                      <td className={tdr}><Change value={b.total_return} /></td>
                      <td className={tdr}>{pct(b.annual_volatility, 1)}</td>
                      <td className={tdr}>{ratio(b.sharpe)}</td>
                      <td className={tdr}>{b.risk_adjusted_score === null ? "n/a" : <Change value={b.risk_adjusted_score} />}</td>
                      <td className={tdr}>1</td>
                    </tr>
                  );
                }
                const r = e.r;
                const mine = r.participant_id === meId;
                return (
                  <tr key={r.participant_id} className={mine ? "bg-accent-soft/60" : undefined} aria-current={mine ? "true" : undefined}>
                    <td className={td + " num pl-2 text-[17px] font-bold text-ink"}>{r[board.key]}</td>
                    <td className={td}>
                      <Link href={`/class/${r.participant_id}`} className="font-semibold text-ink hover:underline">{r.display_name}</Link>
                      {mine && <span className="ml-2 text-[13px] font-medium text-accent-ink">You</span>}
                    </td>
                    <td className={tdr}>{usd(r.nav, { decimals: 0 })}</td>
                    <td className={tdr}><Change value={r.total_return} /></td>
                    <td className={tdr}>{pct(r.annual_volatility, 1)}</td>
                    <td className={tdr}>{ratio(r.sharpe)}</td>
                    <td className={tdr}>{r.risk_adjusted_score === null ? "n/a" : <Change value={r.risk_adjusted_score} />}</td>
                    <td className={tdr}>{r.holdings_count}</td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
          </div>
          </>
        )}
        {waiting.length > 0 && ranked.length > 0 && (
          <p className="mt-3 text-[13px] text-muted">
            Not ranked yet (fewer than {minObs} daily returns): {waiting.map((w) => `${w.display_name} (${integer(w.n_observations)})`).join(", ")}.
          </p>
        )}
      </Card>

      {lines.length > 0 && (
        <Card title="Return since launch" className="mt-4">
          <ReturnsChart lines={lines} />
        </Card>
      )}
    </>
  );
}
