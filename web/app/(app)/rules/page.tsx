import { getCurrent, getSettings } from "@/lib/data";
import { beijing, day, pct, usd } from "@/lib/format";
import { Card, Notice, PageHeader } from "@/components/ui";

export const metadata = { title: "Rules" };

const KIND: Record<string, string> = { EQUITY: "stocks", ETF: "ETFs", LEVERAGED_ETF: "leveraged ETFs", FUND: "funds" };

export default async function Rules() {
  const comp = (await getCurrent())!;
  const s = await getSettings(comp.id);
  if (!s) return <PageHeader title="Rules" sub="The organizers have not published settings yet." />;
  const kinds = (s.allowed_kinds ?? []).map((k: string) => KIND[k] ?? k).join(", ");
  const visibility = s.holdings_visibility === "DELAYED"
    ? `Classmates can see your holdings and trades once they are ${s.holdings_delay_days} days old, never in real time. The class portfolio (everyone added together) shows its return live and its composition after ${s.class_delay_days} days.`
    : s.holdings_visibility === "PUBLIC" ? "Classmates can see your holdings."
    : s.holdings_visibility === "AFTER_WINDOW" ? "Classmates can see your holdings after each trading window closes."
      : "Classmates see your performance (value, return, risk, rank, number of holdings) but never your holdings.";

  const continuous = s.trading_mode === "CONTINUOUS";
  const bps = Number(s.transaction_cost_bps);
  const cap = s.transaction_cost_cap_usd == null ? null : Number(s.transaction_cost_cap_usd);
  const sections: { title: string; items: React.ReactNode[] }[] = [
    {
      title: "Your portfolio",
      items: [
        <>Everyone starts with <strong>{usd(s.starting_capital, { decimals: 0 })}</strong> of virtual cash, credited when an organizer approves you.</>,
        <>You may hold at most <strong>{s.max_holdings} securities</strong> at a time{s.max_position_weight ? <>, and no more than {pct(s.max_position_weight, 0)} of your capital in one</> : ""}.</>,
        <>You can trade {kinds} listed on the allowed exchanges, from the Securities page. No crypto, futures or options; no short selling and no borrowing.</>,
        ...(Number(s.min_daily_value_usd) > 0 ? [
          <>You can only buy securities that trade at least <strong>{usd(s.min_daily_value_usd, { decimals: 0 })} a day</strong> on average, so prices stay realistic. You can always sell what you hold.</>,
        ] : []),
        <>Cash is held in US dollars only. A trade in another currency converts at that day&apos;s ECB reference rate.</>,
        s.fractional_shares
          ? <>Fractional shares are allowed: you <strong>buy an amount in USD</strong> and <strong>sell a number of shares</strong> (fractions allowed) or everything.</>
          : <>Shares are whole numbers; leftover cash from a buy stays in your account.</>,
      ],
    },
    {
      title: "When you can trade",
      items: [
        ...(continuous ? [
          <>The competition launches on {day(s.launch_date)}. From <strong>{beijing(s.initial_deadline)}</strong> you can <strong>trade at any time</strong> until the end.</>,
          <>There is no separate initial portfolio: from your first order on, every order fills at its market&apos;s next close.</>,
        ] : [
          <>Submit your initial portfolio before <strong>{beijing(s.initial_deadline)}</strong>. The competition launches on {day(s.launch_date)}.</>,
          <>{s.initial_price_mode === "PREVIOUS_FRIDAY_CLOSE"
            ? "Initial portfolios fill at the close of the Friday before launch."
            : "Initial portfolios fill at the first market close after submission."}</>,
          <>After that, you trade once a month during a <strong>trading window</strong>. The Schedule page lists them.</>,
        ]),
        <>An order fills at the <strong>first official market close after you submit it</strong>: one minute before the close counts, at or after the close it goes to the next trading day.</>,
        ...(continuous ? [
          <>The trade appears about an hour after that close. It converts to USD at the latest ECB rate already published at the close.</>,
          <>A buy can use the money from a pending sell if the sell&apos;s market closes first or at the same time (for example, sell Apple and buy NVIDIA at the same New York close). Otherwise only your current cash counts.</>,
          <>At the same close, sells go first. If a buy finds less cash than you asked for, it uses all the cash available.</>,
          <>You can cancel an order until its market closes.</>,
        ] : [
          <>Sells in a window are processed before buys at the same close; buys are capped at the cash you have.</>,
          <>You can cancel an order while its window is still open.</>,
        ]),
        s.end_date ? <>The final valuation day is {day(s.end_date)}.</> : <>The final valuation day will be announced.</>,
      ],
    },
    {
      title: "Valuation",
      items: [
        <>Every morning (Beijing time, Tuesday to Saturday) each portfolio is valued at the previous official closes.</>,
        <>{Number(s.dividend_tax_rate) > 0 ? <><strong>{pct(s.dividend_tax_rate, 0)} tax</strong> is withheld from every dividend (benchmarks included); you receive the rest. </> : null}
          For each holding you choose on the Portfolio page: dividends <strong>reinvested</strong> in the same security at the ex-date close (the default) or <strong>paid as cash</strong>. A change counts for dividends whose ex-date close comes after it. Stock splits adjust your shares; your value doesn&apos;t change.</>,
        <>If a price is missing, the last known close is used and the day is marked provisional until the data arrives.</>,
        bps > 0
          ? <>Each trade costs <strong>{(bps / 100).toFixed(2)}% of its value</strong>{cap !== null && <>, at most <strong>{usd(cap)}</strong> per trade</>}, like a real broker.</>
          : <>Trades have no transaction cost.</>,
      ],
    },
    {
      title: "The three leaderboards",
      items: [
        <><strong>Return:</strong> total return since launch.</>,
        <><strong>Risk-adjusted:</strong> return minus a volatility penalty, R − λ·σ·√(T/{s.annualization_days}), with λ = {s.risk_penalty_lambda}. It starts once you have {s.min_risk_observations} daily returns.</>,
        <><strong>Combined:</strong> the average of your two ranks.</>,
        <>Sharpe ratio and volatility are shown for information, using the US 13-week Treasury bill as the risk-free rate.</>,
        <>{visibility}</>,
      ],
    },
  ];

  return (
    <>
      <PageHeader title="Rules" />
      {!continuous && s.initial_price_mode === "PREVIOUS_FRIDAY_CLOSE" && (
        <div className="mb-4">
          <Notice title="A note on fairness">
            Initial portfolios use the previous Friday&apos;s close, which is already known when you submit. The organizers chose this
            on purpose; everyone has the same information.
          </Notice>
        </div>
      )}
      <Card className="max-w-3xl">
        <article className="divide-y divide-line/70">
          {sections.map((sec, n) => (
            <section key={sec.title} aria-labelledby={`rules-${n}`} className="py-6 first:pt-1 last:pb-1">
              <h2 id={`rules-${n}`} className="text-lg font-bold tracking-tight text-ink">{sec.title}</h2>
              <ul className="mt-3 space-y-2.5 text-[15px] leading-relaxed text-ink-2">
                {sec.items.map((it, i) => (
                  <li key={i} className="flex gap-3"><span aria-hidden className="mt-[0.6em] size-1.5 shrink-0 rounded-full bg-accent" /><span className="min-w-0">{it}</span></li>
                ))}
              </ul>
            </section>
          ))}
        </article>
      </Card>
    </>
  );
}
