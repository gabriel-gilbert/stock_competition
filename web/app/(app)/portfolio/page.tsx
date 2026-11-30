import Link from "next/link";
import { getCorporateEntries, getCurrent, getDividendChoices, getLatestNav, getNavSeries, getRecentNavs, getSecuritiesByIds, getSettings } from "@/lib/data";
import { DividendChoice } from "@/components/dividend-choice";
import { day, pct, price, shares, usd } from "@/lib/format";
import { Badge, Card, Change, Empty, Notice, PageHeader, Table, btn, td, tdr, th, thr } from "@/components/ui";

export const metadata = { title: "Portfolio" };

const ACTION_LABEL: Record<string, string> = {
  DIVIDEND_REINVEST: "Dividend reinvested",
  DIVIDEND_RESIDUAL_CASH: "Dividend remainder in cash",
  DIVIDEND_CASH: "Dividend paid in cash",
  SPLIT: "Stock split",
  FEE: "Transaction cost",
};

/** Engine notes carry exact decimals ("0.27000000 USD/share"): drop the trailing zeros for reading. */
function tidy(note: string) {
  return note.replace(/(\d+\.\d*?[1-9])0+(?!\d)/g, "$1").replace(/(\d+)\.0+(?!\d)/g, "$1");
}

export default async function Portfolio({ searchParams }: { searchParams: Promise<{ history?: string }> }) {
  const comp = (await getCurrent())!;
  const me = comp.participant;
  if (!me || me.status !== "APPROVED") {
    return (
      <>
        <PageHeader title="Portfolio" />
        <Card><Empty title="No portfolio here">Only approved participants hold a portfolio in this competition.</Empty></Card>
      </>
    );
  }
  const { history } = await searchParams;
  const [nav, navs, actions, recent, choices, settings] = await Promise.all([
    getLatestNav(me.id), getNavSeries(me.id), getCorporateEntries(me.id), getRecentNavs(me.id),
    getDividendChoices(me.id), getSettings(comp.id),
  ]);
  const tax = Number(settings?.dividend_tax_rate ?? 0);
  const taxText = tax > 0 ? `${pct(tax, 0)} tax is withheld from every dividend; you receive the rest. ` : "";
  const secs = await getSecuritiesByIds((nav?.holdings ?? []).map((h) => h.security_id));
  const before = new Map((recent[1]?.holdings ?? []).map((h) => [h.security_id, h]));
  /** Price change since the previous valuation, only when the share count didn't change (a split would fake a move). */
  const dayChange = (id: string, sharesNow: string, priceNow: string) => {
    const b = before.get(id);
    return b && Number(b.shares) === Number(sharesNow) && Number(b.price_local) > 0 ? Number(priceNow) / Number(b.price_local) - 1 : null;
  };
  const holdings = [...(nav?.holdings ?? [])].sort((a, b) => Number(b.value_usd) - Number(a.value_usd));
  const total = Number(nav?.nav ?? 0);
  const days = [...navs].reverse();
  const shown = history === "all" ? days : days.slice(0, 20);
  const problems = (nav?.problems ?? []) as unknown as { message?: string; security_id?: string }[];

  return (
    <>
      <PageHeader title="Portfolio"
        sub={nav ? <>Valued at the {day(nav.date)} close{nav.status === "PROVISIONAL" && " · provisional"}. Prices are as traded, converted to USD at ECB reference rates.</> : "Not valued yet."} />

      {problems.length > 0 && (
        <div className="mb-4">
          <Notice tone="warn" title="Some prices are missing for this day">
            The value uses the last known close for: {problems.map((p) => p.security_id ?? p.message).filter(Boolean).join(", ")}.
            The value is marked provisional until the data arrives.
          </Notice>
        </div>
      )}

      <Card title="Holdings" pad>
        {holdings.length === 0 ? (
          <Empty title="No holdings yet" action={<Link href="/orders" className={btn.primary}>Go to orders</Link>}>
            Your securities appear here once a buy order has filled at a market close.
          </Empty>
        ) : (
          <>
          <ul className="-mx-5 divide-y divide-line/70 sm:hidden">
            {holdings.map((h) => {
              const s = secs.get(h.security_id);
              return (
                <li key={h.security_id} className="flex items-start justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-ink">{s?.name ?? h.security_id}</p>
                    <p className="num text-[13px] text-muted">{shares(h.shares)} sh × {price(h.price_local, h.currency)}</p>
                    <div className="mt-1.5 flex items-center gap-2 text-[12px] text-muted">
                      Dividends <DividendChoice securityId={h.security_id} name={s?.name ?? h.security_id} mode={choices.get(h.security_id) ?? "REINVEST"} />
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="num font-semibold text-ink">{usd(h.value_usd)}</p>
                    {(() => { const dc = dayChange(h.security_id, h.shares, h.price_local); return dc === null ? null : (
                      <p className="text-[13px] whitespace-nowrap"><Change value={dc} /> <span className="text-muted">day</span></p>
                    ); })()}
                    <p className="num text-[13px] whitespace-nowrap text-muted">{pct(Number(h.value_usd) / total, 1)} of value</p>
                  </div>
                </li>
              );
            })}
            <li className="flex justify-between px-5 py-3"><span className="font-semibold text-ink">Cash</span><span className="num font-semibold text-ink">{usd(nav?.cash)}</span></li>
            <li className="flex justify-between px-5 pt-3"><span className="font-bold text-ink">Total value</span><span className="num font-bold text-ink">{usd(nav?.nav)}</span></li>
          </ul>
          <div className="hidden sm:block">
          <Table className="min-w-[940px]">
            <thead>
              <tr>
                <th className={th}>Security</th>
                <th className={thr}>Shares</th>
                <th className={thr}>Close</th>
                <th className={thr}>Day</th>
                <th className={thr}>FX to USD</th>
                <th className={thr}>Value (USD)</th>
                <th className={thr}>Weight</th>
                <th className={thr}>Dividends</th>
              </tr>
            </thead>
            <tbody>
              {holdings.map((h) => {
                const s = secs.get(h.security_id);
                return (
                  <tr key={h.security_id}>
                    <td className={td}>
                      <p className="font-semibold text-ink">{s?.name ?? h.security_id}</p>
                      <p className="text-[13px] text-muted">{h.security_id}{s?.exchanges?.name ? ` · ${s.exchanges.name}` : ""}</p>
                    </td>
                    <td className={tdr}>{shares(h.shares)}</td>
                    <td className={tdr}>
                      {price(h.price_local, h.currency)}
                      {h.price_date !== nav?.date && <p className="text-[12px] text-warn">close of {day(h.price_date, { year: false })}</p>}
                    </td>
                    <td className={tdr}>{(() => { const dc = dayChange(h.security_id, h.shares, h.price_local); return dc === null ? "—" : <Change value={dc} />; })()}</td>
                    <td className={tdr}>{h.currency === "USD" ? "—" : Number(h.fx_usd_per_unit).toPrecision(5)}</td>
                    <td className={tdr + " font-semibold text-ink"}>{usd(h.value_usd)}</td>
                    <td className={tdr}>{pct(Number(h.value_usd) / total, 1)}</td>
                    <td className={tdr}>
                      <DividendChoice securityId={h.security_id} name={s?.name ?? h.security_id} mode={choices.get(h.security_id) ?? "REINVEST"} />
                    </td>
                  </tr>
                );
              })}
              <tr>
                <td className={td}><p className="font-semibold text-ink">Cash</p><p className="text-[13px] text-muted">USD</p></td>
                <td className={tdr} colSpan={4} />
                <td className={tdr + " font-semibold text-ink"}>{usd(nav?.cash)}</td>
                <td className={tdr}>{pct(Number(nav?.cash ?? 0) / total, 1)}</td>
                <td className={tdr} />
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <td className="pt-3 font-bold text-ink" colSpan={5}>Total value</td>
                <td className="num pt-3 text-right font-bold text-ink">{usd(nav?.nav)}</td>
                <td className="num pt-3 text-right text-muted">100%</td>
                <td />
              </tr>
            </tfoot>
          </Table>
          </div>
          </>
        )}
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-5">
        <Card title="Daily value" className="lg:col-span-3"
          action={days.length > 20 && (
            <Link href={history === "all" ? "/portfolio" : "/portfolio?history=all"} className="text-sm font-medium text-accent hover:underline">
              {history === "all" ? "Show recent" : `Show all ${days.length} days`}
            </Link>
          )}>
          {days.length === 0 ? <Empty title="No valuations yet" /> : (
            <Table className="min-w-0 sm:min-w-[480px]">
              <thead><tr><th className={th}>Day</th><th className={thr}>Value</th><th className={thr}>Day change</th><th className={thr + " hidden sm:table-cell"}>Since launch</th><th className={thr + " hidden sm:table-cell"}>Status</th></tr></thead>
              <tbody>
                {shown.map((d, i) => {
                  const prev = days[days.indexOf(d) + 1];
                  const dayChange = prev ? Number(d.nav) / Number(prev.nav) - 1 : null;
                  return (
                    <tr key={d.date + i}>
                      <td className={td}>{day(d.date)}</td>
                      <td className={tdr}>{usd(d.nav)}</td>
                      <td className={tdr}>{dayChange === null ? "—" : <Change value={dayChange} />}</td>
                      <td className={tdr + " hidden sm:table-cell"}><Change value={d.cumulative_return} /></td>
                      <td className={td + " hidden text-right sm:table-cell"}>
                        <Badge tone={d.status === "FINAL" ? "neutral" : "info"}>{d.status === "FINAL" ? "Final" : "Provisional"}</Badge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
          )}
          <p className="mt-3 text-[13px] text-muted">
            Provisional values use a missing close carried forward; they become final once all prices for the day are in.
          </p>
        </Card>

        <Card title="Dividends and splits" className="lg:col-span-2">
          {actions.length === 0 ? (
            <Empty title="None received yet">
              Splits adjust your shares; your value doesn&apos;t change.
            </Empty>
          ) : (
            <ul className="-mx-5 divide-y divide-line/70">
              {actions.map((a) => (
                <li key={a.id} className="flex items-start justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-ink">{ACTION_LABEL[a.kind] ?? a.kind}</p>
                    <p className="text-[13px] text-muted">{a.security_id ?? "Cash"} · {day(a.effective_date)}{a.note ? ` · ${tidy(a.note)}` : ""}</p>
                  </div>
                  <div className="num shrink-0 text-right text-sm whitespace-nowrap">
                    {Number(a.share_delta) !== 0 && <p className="text-ink">{Number(a.share_delta) > 0 ? "+" : "−"}{shares(Math.abs(Number(a.share_delta)))} sh</p>}
                    {Number(a.cash_delta_usd) !== 0 && <p className="text-ink-2">{usd(a.cash_delta_usd)}</p>}
                  </div>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-[13px] text-muted" data-testid="dividend-policy">
            {taxText}For each holding you choose in the table above: dividends reinvested at the ex-date close (the default) or paid as cash.
          </p>
        </Card>
      </div>
    </>
  );
}
