import Link from "next/link";
import { CalendarClock, CircleCheck } from "lucide-react";
import {
  getCash, getCurrent, getExpectedFills, getNextCloses, getOrders, getPositions, getSecuritiesByIds, getSettings, getWindows,
} from "@/lib/data";
import { lowVolume } from "@/lib/volume";
import { beijing, day, price, shares, until, usd } from "@/lib/format";
import { plainReason } from "@/lib/errors";
import { initialOpen, nextWindow, openWindow } from "@/lib/windows";
import { cancelOrder } from "@/lib/actions";
import { InitialPortfolioForm, OrderForm } from "@/components/order-forms";
import { Card, Empty, Notice, OrderStatus, PageHeader, Table, btn, td, th } from "@/components/ui";

export const metadata = { title: "Orders" };

export default async function Orders({ searchParams }: { searchParams: Promise<{ error?: string; cancelled?: string; security?: string }> }) {
  const comp = (await getCurrent())!;
  const me = comp.participant;
  const sp = await searchParams;
  if (!me || me.status !== "APPROVED") {
    return (
      <>
        <PageHeader title="Orders" />
        <Card><Empty title="No orders here">Only approved participants can trade in this competition.</Empty></Card>
      </>
    );
  }
  const now = new Date();
  const [settings, windows, orders, positions, cash] = await Promise.all([
    getSettings(comp.id), getWindows(comp.id), getOrders(me.id), getPositions(me.id), getCash(me.id),
  ]);
  const byId = await getSecuritiesByIds([...positions.map((p) => p.security_id), ...(sp.security ? [sp.security] : [])]);
  // "Buy" link from the Securities page: pre-select that security if it can be bought here
  const pre = sp.security ? byId.get(sp.security) : undefined;
  const initialBuy = pre && pre.eligible && (settings?.allowed_kinds ?? []).includes(pre.kind)
    && !lowVolume(pre.security_quotes, settings?.min_daily_value_usd) ? {
    id: pre.id, name: pre.name, symbol: pre.symbol, currency: pre.currency, mic: pre.mic, exchange: pre.exchanges?.name ?? pre.mic,
    lastPrice: pre.security_quotes?.last_price ?? null, priceCurrency: pre.security_quotes?.price_currency ?? null,
    priceAt: pre.security_quotes?.price_at ?? null,
  } : null;
  const continuous = settings?.trading_mode === "CONTINUOUS";
  const window = continuous ? null : openWindow(windows, now);
  const next = continuous ? null : nextWindow(windows, now);
  // Trading any time has no separate initial portfolio: trading simply starts at launch.
  const initial = !continuous && initialOpen(settings?.initial_deadline, now);
  const notStarted = continuous && !!settings?.initial_deadline && now < new Date(settings.initial_deadline);
  const ended = settings?.end_date && settings.end_date < now.toISOString().slice(0, 10) ? settings.end_date : null;
  const tradingOpen = continuous ? !notStarted && !ended : !!window;
  const hasInitial = orders.some((o) => o.kind === "INITIAL" && o.status !== "REJECTED" && o.status !== "CANCELLED");
  // Cash already reserved by pending buys (same rule as the database: continuous trading also counts
  // initial-portfolio buys still waiting for their price).
  const reserving = continuous ? ["CONTINUOUS", "INITIAL"] : ["WINDOW"];
  const pendingBuys = orders.filter((o) => o.status === "ACCEPTED" && o.side === "BUY" && reserving.includes(o.kind))
    .reduce((s, o) => s + Number(o.amount_usd ?? 0), 0);
  const [nextCloses, fills] = await Promise.all([
    getNextCloses(),
    getExpectedFills(orders.map((o) => ({ id: o.id, status: o.status, submitted_at: o.submitted_at, mic: o.securities?.mic ?? "" }))),
  ]);
  const closeInfo = Object.fromEntries([...nextCloses.values()].map((c) => [c.mic, { name: c.name, next_close: c.next_close }]));
  const fee = { bps: Number(settings?.transaction_cost_bps ?? 0), cap: settings?.transaction_cost_cap_usd == null ? null : Number(settings.transaction_cost_cap_usd) };
  /** A pending order can be cancelled until its market's close (continuous) or until its window closes. */
  const canCancel = (o: (typeof orders)[number]) => {
    if (o.status !== "ACCEPTED") return false;
    if (o.kind === "INITIAL") return initial;
    if (o.kind === "CONTINUOUS") { const f = fills.get(o.id); return !!f && now < new Date(f); }
    return !!window && o.window_id === window.id;
  };
  const pendingText = (o: (typeof orders)[number]) => {
    const f = fills.get(o.id);
    const mic = o.securities?.mic;
    if (o.kind !== "CONTINUOUS" || !f) return "Fills at the next close";
    const name = (mic && nextCloses.get(mic)?.name) ?? "market";
    return new Date(f) > now
      ? `Fills at the ${name} close, ${beijing(f, { weekday: true })}`
      : `${name} closed ${beijing(f)}; executes within about an hour`;
  };

  return (
    <>
      <PageHeader title="Orders" sub="Orders fill at the first market close after you submit them. The trade will appear about an hour after that close. All times are Beijing time." />

      <div className="mb-4 space-y-3">
        {sp.error && <Notice tone="warn">{sp.error}</Notice>}
        {sp.cancelled && <Notice>Order cancelled.</Notice>}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <div className="min-w-0 lg:col-span-2">
          {tradingOpen ? (
            <Card title={<span className="flex items-center gap-2"><CircleCheck aria-hidden className="size-[18px] text-accent" />
              {continuous ? "Trading is open" : `Window ${window!.label} is open`}</span>}>
              {!continuous && (
                <p className="-mt-1 mb-4 text-sm text-muted">Closes {until(window!.closes_at, now)} · {beijing(window!.closes_at)}</p>
              )}
              <OrderForm initialBuy={initialBuy} continuous={continuous} closes={closeInfo} fee={fee}
                positions={positions.map((p) => ({ id: p.security_id, name: byId.get(p.security_id)?.name ?? p.security_id,
                  shares: Number(p.shares), mic: byId.get(p.security_id)?.mic ?? "" }))}
                cash={Number(cash?.cash_usd ?? 0)} pendingBuys={pendingBuys} />
            </Card>
          ) : initial ? (
            <Card title="Initial portfolio">
              <p className="-mt-1 mb-4 text-sm text-muted">
                Due {until(settings!.initial_deadline, now)} · {beijing(settings!.initial_deadline)}. Weights are shares of your
                {" "}{usd(settings!.starting_capital, { decimals: 0 })} starting capital.
                {hasInitial && " You have already submitted orders; new ones are added to them, and you can cancel any below."}
              </p>
              <InitialPortfolioForm maxHoldings={settings!.max_holdings} capital={Number(settings!.starting_capital)} />
            </Card>
          ) : (
            <Card>
              <div className="flex flex-col items-center px-2 py-8 text-center">
                <span className="mb-3 grid size-11 place-items-center rounded-full bg-accent-soft"><CalendarClock aria-hidden className="size-5 text-accent" /></span>
                <p className="text-[15px] font-semibold text-ink">{ended ? "The competition has finished" : continuous ? `Trading opens on ${day(settings!.launch_date)}` : "Trading is closed"}</p>
                <p className="mt-1.5 max-w-sm text-sm text-muted">
                  {ended ? <>The last valuation day was {day(ended)}. Your order history stays available below.</> : notStarted
                    ? <>From {beijing(settings!.initial_deadline)} on, every order fills at its market&apos;s next close.</> : next
                    ? <>The next window, {next.label}, opens {until(next.opens_at, now)}: {beijing(next.opens_at, { weekday: true })}.</>
                    : "No upcoming window is scheduled yet. The organizers announce each monthly window in advance."}
                </p>
                <Link href="/schedule" className={btn.secondary + " mt-4"}>See the schedule</Link>
              </div>
            </Card>
          )}
        </div>

        <Card title="Order history" className="lg:col-span-3">
          {orders.length === 0 ? (
            <Empty title="No orders yet">Your orders, their status and the price they filled at appear here.</Empty>
          ) : (
            <>
            <ul className="-mx-5 divide-y divide-line/70 sm:hidden">
              {orders.map((o) => {
                const ex = o.executions;
                return (
                  <li key={o.id} className="px-5 py-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-semibold text-ink">{o.side === "BUY" ? "Buy" : "Sell"} {o.security_id}</p>
                        <p className="num text-[13px] text-muted">
                          {o.side === "BUY" ? usd(o.amount_usd) : o.sell_all ? "All shares" : `${shares(o.quantity)} shares`}
                          {" · "}{beijing(o.submitted_at).replace(" Beijing", "")}
                        </p>
                      </div>
                      <OrderStatus status={o.status} />
                    </div>
                    {ex ? (
                      <p className="num mt-1 text-[13px] text-ink-2">{shares(ex.quantity)} sh at {price(ex.price_local, ex.currency)} = {usd(ex.gross_usd)} · close of {day(ex.fill_date)}{Number(ex.fee_usd) > 0 && ` · fee ${usd(ex.fee_usd)}`}</p>
                    ) : o.status === "REJECTED" ? (
                      <p className="mt-1 text-[13px] text-warn">{plainReason(o.reason)}</p>
                    ) : o.status === "ACCEPTED" ? (
                      <p className="mt-1 text-[13px] text-muted">{pendingText(o)}</p>
                    ) : null}
                    {canCancel(o) && (
                      <form action={cancelOrder} className="mt-1.5">
                        <input type="hidden" name="order" value={o.id} />
                        <button type="submit" className="text-[13px] font-medium text-accent hover:underline">Cancel order</button>
                      </form>
                    )}
                  </li>
                );
              })}
            </ul>
            <div className="hidden sm:block">
            <Table className="min-w-[620px]">
              <thead>
                <tr><th className={th}>Order</th><th className={th}>Submitted</th><th className={th}>Result</th><th className={th + " text-right"}>Status</th></tr>
              </thead>
              <tbody>
                {orders.map((o) => {
                  const ex = o.executions;
                  return (
                    <tr key={o.id}>
                      <td className={td}>
                        <p className="font-semibold text-ink">{o.side === "BUY" ? "Buy" : "Sell"} {o.security_id}</p>
                        <p className="num text-[13px] text-muted">
                          {o.side === "BUY" ? usd(o.amount_usd) : o.sell_all ? "All shares" : `${shares(o.quantity)} shares`}
                          {o.kind === "INITIAL" && " · initial"}
                        </p>
                      </td>
                      <td className={td + " num text-[13px] text-ink-2"}>{beijing(o.submitted_at).replace(" Beijing", "")}</td>
                      <td className={td + " max-w-[260px] text-[13px]"}>
                        {ex ? (
                          <span className="num text-ink-2">
                            {shares(ex.quantity)} sh at {price(ex.price_local, ex.currency)}
                            {ex.currency !== "USD" && ` × ${Number(ex.fx_usd_per_unit).toPrecision(5)}`} = {usd(ex.gross_usd)}
                            <span className="block text-muted">Close of {day(ex.fill_date)}{Number(ex.fee_usd) > 0 && ` · fee ${usd(ex.fee_usd)}`}</span>
                          </span>
                        ) : o.status === "REJECTED" ? (
                          <span className="text-warn">{plainReason(o.reason)}</span>
                        ) : o.status === "ACCEPTED" ? (
                          <span className="text-muted">{pendingText(o)}</span>
                        ) : <span className="text-muted">—</span>}
                      </td>
                      <td className={td + " text-right"}>
                        <div className="flex flex-col items-end gap-1.5">
                          <OrderStatus status={o.status} />
                          {canCancel(o) && (
                            <form action={cancelOrder}>
                              <input type="hidden" name="order" value={o.id} />
                              <button type="submit" className="text-[13px] font-medium text-accent hover:underline">Cancel</button>
                            </form>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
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
