import Link from "next/link";
import {
  getChosenBenchmarks, getClassHoldings, getClassPerformance, getCompetitionSeries, getCurrent, getLeaderboard, getSettings,
} from "@/lib/data";
import { chosenBenchLines } from "@/lib/benchmarks";
import { day, pct, usd } from "@/lib/format";
import { ReturnsChart, type Line } from "@/components/charts";
import { Card, Change, Empty, PageHeader, Table, td, tdr, th, thr } from "@/components/ui";

export const metadata = { title: "Class" };

const KIND: Record<string, string> = { EQUITY: "Stock", ETF: "ETF", LEVERAGED_ETF: "Leveraged ETF", FUND: "Fund" };

function daysAgo(d: string) {
  const ms = Date.now() - new Date(`${d}T12:00:00Z`).getTime();
  return Math.max(0, Math.round(ms / 86400000));
}

export default async function ClassPage() {
  const comp = (await getCurrent())!;
  const [settings, perf, holdings, lb, series, chosen] = await Promise.all([
    getSettings(comp.id), getClassPerformance(comp.id), getClassHoldings(comp.id), getLeaderboard(comp.id),
    getCompetitionSeries(comp.id), getChosenBenchmarks(),
  ]);
  // The class total is anonymous, so its holdings are always shown, with the delay (none if PUBLIC).
  const delay = settings?.holdings_visibility === "PUBLIC" ? 0 : settings?.holdings_delay_days ?? 7;
  const note = delay > 0
    ? `The class holdings are shown ${delay} days later, so nobody can copy in real time. The return above is live.`
    : "The class holdings are shown as soon as they are valued.";
  const last = perf[perf.length - 1];
  const meId = comp.participant?.id;
  const mine = series.find((s) => s.id === meId);
  const lines: Line[] = [
    { id: "class", name: "Class portfolio", emphasis: "class", points: perf.map((p) => ({ date: p.date, value: Number(p.cumulative_return) })) },
    ...(mine ? [{ id: mine.id, name: "You", emphasis: "me" as const, points: mine.points.map((p) => ({ date: p.date, value: Number(p.cumulative_return ?? 0) })) }] : []),
    ...chosenBenchLines(series, chosen),
  ];
  const ranked = [...lb.rows].sort((a, b) => a.rank_return - b.rank_return);

  return (
    <>
      <PageHeader title="Class" sub="The class portfolio is every student's portfolio added together." />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          {last ? (
            <>
              <p className="text-[13px] text-muted">Class portfolio return · live</p>
              <p className="mt-0.5 text-[34px] leading-tight font-bold tracking-[-0.02em] sm:text-[40px]">
                <Change value={last.cumulative_return} className="font-bold" />
              </p>
              <p className="num mt-1 text-sm text-muted">
                {last.students} student{last.students === 1 ? "" : "s"} · together {usd(last.total_nav, { decimals: 0 })} · valued at the {day(last.date)} close
              </p>
              <div className="mt-4"><ReturnsChart lines={lines} height={260} /></div>
            </>
          ) : (
            <Empty title="No valuation yet">The class return appears after the first daily valuation.</Empty>
          )}
        </Card>

        <Card title="Classmates">
          {ranked.length === 0 ? <Empty title="No rankings yet" /> : (
            <ul className="-mx-5 divide-y divide-line/70">
              {ranked.map((r) => (
                <li key={r.participant_id}>
                  <Link href={`/class/${r.participant_id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-surface-2">
                    <span className="num w-6 text-sm font-bold text-ink">{r.rank_return}</span>
                    <span className="min-w-0 flex-1 truncate text-sm font-semibold text-ink">
                      {r.display_name}{r.participant_id === meId && <span className="ml-1.5 text-[12px] font-medium text-accent-ink">You</span>}
                    </span>
                    <Change value={r.total_return} className="text-sm" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card className="mt-4" title={holdings ? `Class portfolio holdings · as of ${day(holdings.as_of)} (${daysAgo(holdings.as_of)} days ago)` : "Class portfolio holdings"}>
        {!holdings ? (
          <Empty title="Not visible yet">{note} The first holdings appear once a valuation is old enough.</Empty>
        ) : (
          <>
            <p className="-mt-1 mb-3 text-sm text-muted">{note}</p>
            <ul className="-mx-5 divide-y divide-line/70 sm:hidden">
              {holdings.holdings.map((h) => (
                <li key={h.security_id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-ink">{h.name ?? h.security_id}</p>
                    <p className="text-[13px] text-muted">{h.security_id} · {h.holders} of {holdings.students} students</p>
                  </div>
                  <div className="num shrink-0 text-right">
                    <p className="font-semibold text-ink">{pct(h.value_usd / holdings.total_nav, 1)}</p>
                    <p className="text-[13px] text-muted">{usd(h.value_usd, { decimals: 0 })}</p>
                  </div>
                </li>
              ))}
              <li className="flex justify-between px-5 py-3 text-sm"><span className="font-semibold text-ink">Cash</span>
                <span className="num font-semibold text-ink">{pct(holdings.cash / holdings.total_nav, 1)}</span></li>
            </ul>
            <div className="hidden sm:block">
              <Table className="min-w-[620px]">
                <thead><tr><th className={th}>Security</th><th className={thr}>Held by</th><th className={thr}>Value (USD)</th><th className={thr}>Weight</th></tr></thead>
                <tbody>
                  {holdings.holdings.map((h) => (
                    <tr key={h.security_id}>
                      <td className={td}><p className="font-semibold text-ink">{h.name ?? h.security_id}</p>
                        <p className="text-[13px] text-muted">{h.security_id}{h.kind ? ` · ${KIND[h.kind] ?? h.kind}` : ""}</p></td>
                      <td className={tdr}>{h.holders} of {holdings.students}</td>
                      <td className={tdr}>{usd(h.value_usd, { decimals: 0 })}</td>
                      <td className={tdr + " font-semibold text-ink"}>{pct(h.value_usd / holdings.total_nav, 1)}</td>
                    </tr>
                  ))}
                  <tr><td className={td + " font-semibold text-ink"}>Cash</td><td className={tdr} />
                    <td className={tdr}>{usd(holdings.cash, { decimals: 0 })}</td>
                    <td className={tdr + " font-semibold text-ink"}>{pct(holdings.cash / holdings.total_nav, 1)}</td></tr>
                </tbody>
              </Table>
            </div>
          </>
        )}
      </Card>
    </>
  );
}
