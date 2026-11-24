import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import {
  getClassmateHoldings, getClassmateTrades, getCompetitionSeries, getCurrent, getLeaderboard, getSecuritiesByIds,
  getSettings, visibilityNote,
} from "@/lib/data";
import { day, pct, price, ratio, shares, usd } from "@/lib/format";
import { ReturnsChart, type Line } from "@/components/charts";
import { Badge, Card, Change, Empty, Kpi, Notice, PageHeader, Table, td, tdr, th, thr } from "@/components/ui";

export const metadata = { title: "Classmate" };

export default async function Classmate({ params }: { params: Promise<{ participant: string }> }) {
  const { participant } = await params;
  const comp = (await getCurrent())!;
  const [settings, lb, series] = await Promise.all([getSettings(comp.id), getLeaderboard(comp.id), getCompetitionSeries(comp.id)]);
  const row = lb.rows.find((r) => r.participant_id === participant);
  const line = series.find((s) => s.id === participant && !s.isBenchmark);
  if (!row && !line) notFound();
  const name = row?.display_name ?? line?.name ?? "Classmate";
  const isMe = comp.participant?.id === participant;
  const note = visibilityNote(settings);
  const [portfolio, trades] = note
    ? await Promise.all([getClassmateHoldings(comp.id, participant), getClassmateTrades(comp.id, participant)])
    : [[], []];
  const p = portfolio[0];
  const secs = await getSecuritiesByIds([...(p?.holdings ?? []).map((h) => h.security_id), ...trades.map((t) => t.security_id)]);
  const holdings = [...(p?.holdings ?? [])].sort((a, b) => Number(b.value_usd) - Number(a.value_usd));
  const bench = series.find((s) => s.isBenchmark);
  const lines: Line[] = [
    ...(line ? [{ id: line.id, name, emphasis: "me" as const, points: line.points.map((x) => ({ date: x.date, value: Number(x.cumulative_return ?? 0) })) }] : []),
    ...(bench ? [{ id: bench.id, name: "S&P 500", emphasis: "bench" as const, points: bench.points.map((x) => ({ date: x.date, value: Number(x.cumulative_return ?? 0) })) }] : []),
  ];

  return (
    <>
      <Link href="/leaderboard" className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline">
        <ArrowLeft aria-hidden className="size-4" /> Leaderboard
      </Link>
      <PageHeader title={name} sub={isMe ? "This is how classmates see your page." : `Performance is live. ${note ?? "Holdings and trades are private in this competition."}`} />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Kpi label="Value" value={usd(row?.nav, { decimals: 0 })} sub={row ? <Change value={row.total_return} /> : undefined} />
        <Kpi label="Rank by return" value={row ? `${row.rank_return} of ${lb.rows.length}` : "n/a"} />
        <Kpi label="Risk-adjusted rank" value={row?.rank_risk_adjusted ?? "n/a"} />
        <Kpi label="Volatility" value={pct(row?.annual_volatility, 1)} sub="annualised" />
        <Kpi label="Sharpe ratio" value={ratio(row?.sharpe)} />
      </div>

      {lines.length > 0 && <Card title="Return since launch · live" className="mt-4"><ReturnsChart lines={lines} height={240} /></Card>}

      <div className="mt-4 grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3" title={p ? `Holdings · as of ${day(p.as_of)}` : "Holdings"}>
          {!note ? <Notice>In this competition, classmates&apos; holdings are private.</Notice>
            : !p ? <Empty title="Not visible yet">{note}</Empty>
            : (
              <ul className="-mx-5 divide-y divide-line/70">
                {holdings.map((h) => {
                  const s = secs.get(h.security_id);
                  return (
                    <li key={h.security_id} className="flex items-center justify-between gap-3 px-5 py-3">
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-ink">{s?.name ?? h.security_id}</p>
                        <p className="num text-[13px] text-muted">{s?.symbol ?? h.security_id} · {shares(h.shares)} shares</p>
                      </div>
                      <div className="num shrink-0 text-right">
                        <p className="font-semibold text-ink">{pct(Number(h.value_usd) / p.nav, 1)}</p>
                        <p className="text-[13px] text-muted">{usd(h.value_usd, { decimals: 0 })}</p>
                      </div>
                    </li>
                  );
                })}
                <li className="flex justify-between px-5 py-3 text-sm"><span className="font-semibold text-ink">Cash</span>
                  <span className="num font-semibold text-ink">{pct(p.cash / p.nav, 1)}</span></li>
              </ul>
            )}
        </Card>

        <Card className="lg:col-span-2" title="Trades">
          {!note ? <Notice>Private in this competition.</Notice>
            : trades.length === 0 ? <Empty title="None visible yet">{note}</Empty>
            : (
              <>
                <ul className="-mx-5 divide-y divide-line/70 lg:hidden">
                  {trades.map((t, i) => (
                    <li key={i} className="px-5 py-2.5 text-sm">
                      <p className="flex items-center justify-between gap-2"><span className="truncate font-semibold text-ink">{t.security_name}</span>
                        <Badge tone={t.side === "BUY" ? "info" : "neutral"}>{t.side === "BUY" ? "Buy" : "Sell"}</Badge></p>
                      <p className="num text-[13px] text-muted">{day(t.fill_date)} · {shares(t.quantity)} sh at {price(t.price_local, t.currency)} · {usd(t.gross_usd, { decimals: 0 })}</p>
                    </li>
                  ))}
                </ul>
                <div className="hidden lg:block">
                  <Table className="min-w-0">
                    <thead><tr><th className={th}>Trade</th><th className={thr}>Amount</th></tr></thead>
                    <tbody>
                      {trades.map((t, i) => (
                        <tr key={i}>
                          <td className={td}><p className="font-semibold text-ink">{t.side === "BUY" ? "Buy" : "Sell"} {t.security_name}</p>
                            <p className="num text-[13px] text-muted">{day(t.fill_date)} · {shares(t.quantity)} sh at {price(t.price_local, t.currency)}</p></td>
                          <td className={tdr}>{usd(t.gross_usd, { decimals: 0 })}</td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </div>
              </>
            )}
        </Card>
      </div>
    </>
  );
}
