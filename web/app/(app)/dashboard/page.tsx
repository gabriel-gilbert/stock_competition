import Link from "next/link";
import { ArrowDown, ArrowRight, ArrowUp, Clock } from "lucide-react";
import {
  getChosenBenchmarks, getClassPerformance, getCompetitionSeries, getCurrent, getHoldingCosts, getLatestNav, getLatestStats,
  getLeaderboard, getNavSeries, getOrders, getRecentNavs, getNextCloses, getSecuritiesByIds, getSettings, getWindows,
} from "@/lib/data";
import { beijing, beijingDate, day, integer, pct, ratio, shares, usd, until } from "@/lib/format";
import { initialOpen, nextWindow, openWindow } from "@/lib/windows";
import { PerformanceHero } from "@/components/charts";
import { BenchmarkPicker } from "@/components/benchmark-picker";
import { CLASS_LINE, availableBenchmarks, benchColour, chosenBenchLines } from "@/lib/benchmarks";
import { gainSincePurchase, pieSlices, ticker } from "@/lib/gains";
import { GainProvider, GainValue } from "@/components/gain";
import { PortfolioPie } from "@/components/portfolio-pie";
import { Badge, Card, Change, Empty, Kpi, OrderStatus, PageHeader, btn } from "@/components/ui";

export const metadata = { title: "Dashboard" };

export default async function Dashboard() {
  const comp = (await getCurrent())!;
  const now = new Date();
  const me = comp.participant;
  const [settings, windows, board, series, chosen, klass] = await Promise.all([
    getSettings(comp.id), getWindows(comp.id), getLeaderboard(comp.id), getCompetitionSeries(comp.id, true), getChosenBenchmarks(),
    getClassPerformance(comp.id),
  ]);

  if (!me || me.status !== "APPROVED") {
    return (
      <>
        <PageHeader title="Dashboard" sub={beijing(now)} />
        <Card>
          <Empty title={comp.isAdmin && !me ? "You organize this competition" : "Waiting for approval"}
            action={comp.isAdmin ? <Link href="/admin" className={btn.primary}>Open organizer tools</Link> : undefined}>
            {comp.isAdmin && !me
              ? "You don't hold a portfolio here. The leaderboard and organizer tools are available."
              : "Once an organizer approves you, your portfolio, rank and orders appear here."}
          </Empty>
        </Card>
      </>
    );
  }

  const [nav, navs, stats, orders, recent, costs] = await Promise.all([
    getLatestNav(me.id), getNavSeries(me.id), getLatestStats(me.id), getOrders(me.id), getRecentNavs(me.id),
    getHoldingCosts(me.id),
  ]);
  const secs = await getSecuritiesByIds((nav?.holdings ?? []).map((h) => h.security_id));
  const before = new Map((recent[1]?.holdings ?? []).map((h) => [h.security_id, h]));
  /** Price change of one holding since the previous valuation (only when its share count didn't change). */
  const dayChange = (id: string, sharesNow: string, priceNow: string) => {
    const b = before.get(id);
    return b && Number(b.shares) === Number(sharesNow) && Number(b.price_local) > 0 ? Number(priceNow) / Number(b.price_local) - 1 : null;
  };
  // Market benchmarks, plus the class portfolio (all students added together) when chosen
  const benches = [
    ...chosenBenchLines(series, chosen),
    ...(chosen.includes(CLASS_LINE) && klass.length ? [{
      id: "class", name: CLASS_LINE, colour: benchColour(CLASS_LINE),
      points: klass.map((p) => ({ date: p.date, value: Number(p.cumulative_return) })),
    }] : []),
  ];
  const mine = board.rows.find((r) => r.participant_id === me.id);
  const total = board.rows.length;
  const prevRank = board.previous.find((r) => r.participant_id === me.id)?.rank_return ?? null;
  const ahead = mine ? board.rows.find((r) => r.rank_return === mine.rank_return - 1) : undefined;
  const behind = mine ? board.rows.find((r) => r.rank_return === mine.rank_return + 1) : undefined;
  const continuous = settings?.trading_mode === "CONTINUOUS";
  const open = continuous ? null : openWindow(windows, now);
  const next = continuous ? null : nextWindow(windows, now);
  // Trading any time: no separate initial portfolio, trading simply starts at launch.
  const initial = !continuous && initialOpen(settings?.initial_deadline, now);
  const notStarted = continuous && !!settings?.initial_deadline && now < new Date(settings.initial_deadline);
  const endedOn = settings?.end_date && settings.end_date < now.toISOString().slice(0, 10) ? settings.end_date : null;
  // A few of the biggest markets, in the order they close next (Beijing time)
  const closes = continuous ? [...(await getNextCloses()).values()]
    .filter((c) => ["XTKS", "XHKG", "XSHG", "XETR", "XLON", "XNYS"].includes(c.mic))
    .sort((a, b) => a.next_close.localeCompare(b.next_close)).slice(0, 4) : [];
  const pending = orders.filter((o) => o.status === "ACCEPTED");
  const holdings = [...(nav?.holdings ?? [])].sort((a, b) => Number(b.value_usd) - Number(a.value_usd));
  const minObs = settings?.min_risk_observations ?? 63;

  const tradeCta = continuous ? !notStarted && !endedOn : open || initial;
  const myReturn = navs.length ? Number(navs[navs.length - 1].cumulative_return ?? 0) : null;
  const lastDate = navs.length ? navs[navs.length - 1].date : null;
  const versus = myReturn === null ? [] : benches.flatMap((b) => {
    const p = b.points.find((x) => x.date === lastDate);
    return p ? [{ name: b.name, colour: b.colour, diff: myReturn - p.value }] : [];
  });

  return (
    <>
      <PageHeader title="Dashboard" sub={`Hi ${me.display_name} · ${beijing(now)}`}>
        {tradeCta && (
          // On laptops the open-window card carries this button; phones need it in the first screen.
          <Link href="/orders" className={btn.primary + (open || (continuous && tradeCta) ? " lg:hidden" : "")}>
            {initial && !open ? "Build initial portfolio" : "Place order"} <ArrowRight aria-hidden className="size-4" />
          </Link>
        )}
      </PageHeader>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          {navs.length > 0 ? (
            <PerformanceHero
              navs={navs.map((p) => ({ date: p.date, nav: Number(p.nav), ret: Number(p.cumulative_return ?? 0) }))}
              benches={benches}
              asOf={nav?.date ?? null} status={nav?.status ?? null} />
          ) : (
            <Empty title="No valuation yet">
              Your portfolio is valued every morning after the markets close. The first value appears after
              the first trading day.
            </Empty>
          )}
          <div className="mt-4 border-t border-line/70 pt-4">
            <BenchmarkPicker available={[...availableBenchmarks(series), ...(klass.length ? [CLASS_LINE] : [])]} chosen={chosen} />
            {versus.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px]" aria-label="Your return compared with each benchmark">
                {versus.map((v) => (
                  <li key={v.name} className="flex items-center gap-1.5 text-ink-2">
                    <i aria-hidden className="h-0 w-3 border-t-2 border-dashed" style={{ borderColor: v.colour }} />
                    <span className="num font-semibold text-ink">{(Math.abs(v.diff) * 100).toFixed(2)} pts</span>
                    {v.diff >= 0 ? "ahead of" : "behind"} {v.name}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2 lg:flex lg:flex-col">
          <WindowCard open={open} next={next} initial={initial} deadline={settings?.initial_deadline ?? null} now={now}
            startsAt={notStarted ? settings!.initial_deadline : null}
            closes={continuous && tradeCta ? closes.map((c) => ({ name: c.name, at: c.next_close })) : null}
            ended={settings?.end_date && settings.end_date < now.toISOString().slice(0, 10) ? settings.end_date : null} />
          <Link href="/leaderboard" className="group block rounded-[var(--radius-card)] bg-surface p-4 shadow-card ring-1 ring-line/60 transition-shadow duration-150 hover:shadow-pop sm:p-5 lg:flex-1">
            <p className="text-[13px] text-muted">Rank by return</p>
            <p className="num mt-1.5 flex items-baseline gap-2 text-[26px] font-bold tracking-tight text-ink">
              {mine ? <>{mine.rank_return}<span className="text-base font-semibold text-muted">of {total}</span></> : "n/a"}
              {mine && prevRank !== null && prevRank !== mine.rank_return && (
                <span className="flex items-center gap-1 text-[13px] font-semibold text-ink-2">
                  {prevRank > mine.rank_return ? <ArrowUp aria-label="up" className="size-3.5" /> : <ArrowDown aria-label="down" className="size-3.5" />}
                  {Math.abs(prevRank - mine.rank_return)} since last close
                </span>
              )}
            </p>
            {mine && (
              <ul className="num mt-2 space-y-1 text-[13px] text-ink-2">
                {ahead && <li>{gap(ahead.total_return, mine.total_return)} behind #{ahead.rank_return} {ahead.display_name}</li>}
                {behind && <li>{gap(mine.total_return, behind.total_return)} ahead of #{behind.rank_return} {behind.display_name}</li>}
                {!ahead && <li>You lead the competition.</li>}
              </ul>
            )}
            <p className="mt-2 text-[13px] text-muted">
              {mine?.rank_risk_adjusted
                ? `Risk-adjusted #${mine.rank_risk_adjusted} · Combined #${mine.rank_combined}`
                : `Risk-adjusted ranking starts after ${minObs} daily returns (${integer(stats?.n_observations ?? 0)} so far)`}
            </p>
          </Link>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Volatility" value={pct(stats?.annual_volatility, 1)} sub="annualised" />
        <Kpi label="Sharpe ratio" value={ratio(stats?.sharpe)} sub="vs 13-week T-bill" />
        <Kpi label="Cash" value={usd(nav?.cash, { decimals: 0 })} sub={nav ? `${pct(Number(nav.cash) / Number(nav.nav), 1)} of value` : undefined} />
        <Kpi label="Holdings" value={`${holdings.length} of ${settings?.max_holdings ?? 10}`} sub="maximum allowed" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="Holdings" className="lg:col-span-2"
          action={<Link href="/portfolio" className="text-sm font-medium text-accent hover:underline">Details</Link>}>
          {holdings.length === 0 ? (
            <Empty title="No holdings yet">Your securities appear here once your first buy order has filled.</Empty>
          ) : (
            <GainProvider>
            <ul className="-mx-5 divide-y divide-line/70">
              {holdings.map((h) => {
                const s = secs.get(h.security_id);
                const w = nav ? Number(h.value_usd) / Number(nav.nav) : 0;
                const dc = dayChange(h.security_id, h.shares, h.price_local);
                const gain = gainSincePurchase(h.value_usd, costs.get(h.security_id));
                return (
                  <li key={h.security_id} className="flex items-center gap-3 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-ink">{s?.name ?? h.security_id}</p>
                      <p className="num text-[13px] text-muted">{h.security_id} · {Number(h.shares).toLocaleString("en-US", { maximumFractionDigits: 4 })} shares</p>
                    </div>
                    <div className="hidden w-36 sm:block">
                      <div className="h-1.5 rounded-full bg-neutral-soft" aria-hidden><div className="h-1.5 rounded-full bg-accent" style={{ width: `${Math.min(100, w * 100)}%` }} /></div>
                      <p className="num mt-1 text-[12px] text-muted">{pct(w, 1)} of value</p>
                    </div>
                    <div className="w-24 text-right">
                      <p className="text-[12px] text-muted">since purchase</p>
                      <p className="text-[13px]"><GainValue gain={gain} label={`${s?.name ?? h.security_id} since purchase`} /></p>
                    </div>
                    <div className="text-right">
                      <p className="num font-semibold text-ink">{usd(h.value_usd, { decimals: 0 })}</p>
                      <p className="text-[13px]">{dc === null ? <span className="text-muted">{pct(w, 1)}</span> : <><Change value={dc} /> <span className="text-muted">day</span></>}</p>
                    </div>
                  </li>
                );
              })}
            </ul>
            </GainProvider>
          )}
        </Card>

        <div className="grid content-start gap-4">
        {nav && Number(nav.nav) > 0 && (
          <Card title="Portfolio mix">
            <PortfolioPie slices={pieSlices(holdings.map((h) => {
              const s = secs.get(h.security_id);
              return { id: h.security_id, label: ticker(s?.symbol, h.security_id), name: s?.name ?? h.security_id, value: Number(h.value_usd) };
            }), Number(nav.cash))} />
          </Card>
        )}
        <Card title="Your orders" action={<Link href="/orders" className="text-sm font-medium text-accent hover:underline">All orders</Link>}>
          {orders.length === 0 ? (
            <Empty title="No orders yet">{tradeCta ? "Trading is open: place your first order." : continuous ? "Trading opens on launch day." : "Orders can be placed while a trading window is open."}</Empty>
          ) : (
            <ul className="-mx-5 divide-y divide-line/70">
              {(pending.length ? pending : orders.slice(0, 4)).map((o) => (
                <li key={o.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-ink">
                      {o.side === "BUY" ? "Buy" : "Sell"} {o.security_id}
                    </p>
                    <p className="num text-[13px] text-muted">
                      {o.side === "BUY" ? usd(o.amount_usd, { decimals: 0 }) : o.sell_all ? "all shares" : `${shares(o.quantity)} shares`}
                      {" · "}{beijingDate(o.submitted_at)}
                    </p>
                  </div>
                  <OrderStatus status={o.status} />
                </li>
              ))}
            </ul>
          )}
        </Card>
        </div>
      </div>
    </>
  );
}

/** The distance between two returns in percentage points: "7.39 points". */
function gap(higher: number | string, lower: number | string) {
  return `${(Math.abs(Number(higher) - Number(lower)) * 100).toFixed(2)} points`;
}

function WindowCard({ open, next, initial, deadline, now, ended, closes, startsAt }: {
  open: { label: string; closes_at: string } | null;
  next: { label: string; opens_at: string; closes_at: string } | null;
  initial: boolean; deadline: string | null; now: Date; ended: string | null;
  closes: { name: string; at: string }[] | null;
  startsAt: string | null;
}) {
  if (startsAt) {
    return <Kpi label="Trading opens" value={beijingDate(startsAt)} sub={`${until(startsAt, now)} · ${beijing(startsAt)}. Orders fill at the next close.`} />;
  }
  if (ended && !open) {
    return <Kpi label="Competition" value="Finished" sub={`The last valuation day was ${day(ended)}. Final rankings are on the leaderboard.`} />;
  }
  if (closes) {
    return (
      <div className="rounded-[var(--radius-card)] bg-accent p-5 text-on-accent shadow-card">
        <p className="flex items-center gap-2 text-[13px] font-semibold opacity-90"><Clock aria-hidden className="size-4" />Trading is open</p>
        <p className="mt-1.5 text-[15px] font-semibold">Orders fill at each market&apos;s next close</p>
        <ul className="mt-2 space-y-0.5 text-[13px] opacity-95">
          {closes.map((c) => (
            <li key={c.name} className="flex justify-between gap-3"><span className="truncate">{c.name}</span><span className="num shrink-0">{beijing(c.at).replace(" Beijing", "")}</span></li>
          ))}
        </ul>
        <p className="mt-1 text-[12px] opacity-80">Beijing time</p>
        <Link href="/orders" className="mt-3 inline-flex h-9 items-center gap-1.5 rounded-lg bg-surface px-3 text-sm font-semibold text-accent-ink">
          Place order <ArrowRight aria-hidden className="size-4" />
        </Link>
      </div>
    );
  }
  if (open) {
    return (
      <div className="rounded-[var(--radius-card)] bg-accent p-5 text-on-accent shadow-card">
        <p className="flex items-center gap-2 text-[13px] font-semibold opacity-90"><Clock aria-hidden className="size-4" />Trading window {open.label}</p>
        <p className="mt-1.5 text-[22px] font-bold">Open now</p>
        <p className="mt-0.5 text-[13px] opacity-90">Closes {until(open.closes_at, now)} · {beijing(open.closes_at)}</p>
        <Link href="/orders" className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-lg bg-surface px-3 text-sm font-semibold text-accent-ink">
          Place order <ArrowRight aria-hidden className="size-4" />
        </Link>
      </div>
    );
  }
  if (initial && deadline) {
    return <Kpi label="Initial portfolio" value="Open" sub={`Due ${until(deadline, now)} · ${beijing(deadline)}`} />;
  }
  return (
    <Kpi label="Next trading window"
      value={next ? <span className="flex items-center gap-2">{beijingDate(next.opens_at)}<Badge>{until(next.opens_at, now)}</Badge></span> : "None scheduled"}
      sub={next ? `${beijing(next.opens_at)} to ${beijing(next.closes_at)}` : "The organizers announce windows on the Schedule page."} />
  );
}
