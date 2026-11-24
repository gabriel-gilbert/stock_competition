"""Order execution.

Fill-price rules (never a price the student chose, never an invented price):
- INITIAL + PREVIOUS_FRIDAY_CLOSE: every participant buying a security gets the same Friday
  close and the same Friday FX rate (the requested launch convention; see fairness warning).
- INITIAL + NEXT_CLOSE: first official close on/after the launch date that is after submission.
- WINDOW + NEXT_CLOSE (default): first official close of the security's exchange strictly
  after the order's server timestamp.
- WINDOW + DESIGNATED_DAY_CLOSE: close on the designated day (or the next trading day if the
  exchange was closed), which must still be after submission unless historical mode is on.
- CONTINUOUS (trading any time): first official close of the security's exchange strictly after
  the order's server timestamp. One minute before the close counts; one minute after goes to
  the next session's close.
If the price has not been published yet, the order waits. If it never arrives within the
allowed delay, the order is rejected and an exception is raised for admins.

Batch rules (one participant, one window):
- The batch executes only when every order in it has a known fill price, so the result never
  depends on which data happened to arrive first.
- Orders then execute in chronological order of their fill moments; at the same moment sells go
  before buys, then by submission time. Proceeds from a sale can only fund buys that fill at or
  after that sale. Cash can never be negative at any moment.
- A buy is a USD amount, reduced to the available cash if necessary.

Continuous rules (one participant, all their CONTINUOUS orders):
- Orders run in order of their close (then sells before buys, then submission order). A buy can
  use the proceeds of every sell that closed before it or at the same close.
- If an earlier-closing order is still waiting for its price, every later order waits too, so the
  result never depends on which data happened to arrive first.
- If a buy finds less cash than ordered, it uses all the cash available at that moment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Optional

from .calendar import UTC, global_trading_days, previous_friday, trading_days_between
from .ledger import EntryKind, Ledger, LedgerEntry
from .marketdata import MarketData
from .models import (
    DataException,
    Execution,
    FxRate,
    Order,
    OrderKind,
    OrderSide,
    OrderStatus,
    PriceBar,
    TradingWindow,
)
from .money import (
    FRACTIONAL_SHARE,
    WHOLE_SHARE,
    ZERO,
    cents_down,
    cents_up,
    floor_to,
)
from .settings import CompetitionSettings, InitialPriceMode, WindowPriceMode


@dataclass
class FillDecision:
    status: str  # "FILL" | "WAIT" | "REJECT"
    bar: Optional[PriceBar] = None
    fx: Optional[FxRate] = None
    effective_date: Optional[date] = None
    effective_at: Optional[datetime] = None
    reason: str = ""


@dataclass
class BatchResult:
    executions: list[Execution] = field(default_factory=list)
    rejected: list[Order] = field(default_factory=list)
    waiting: list[Order] = field(default_factory=list)
    exceptions: list[DataException] = field(default_factory=list)


def inception_date(settings: CompetitionSettings) -> date:
    """Date of the first NAV observation (USD starting capital)."""
    if settings.initial_price_mode == InitialPriceMode.PREVIOUS_FRIDAY_CLOSE:
        return previous_friday(settings.launch_date)
    return settings.launch_date


def capital_timestamp(d: date) -> datetime:
    # Noon UTC the day before: earlier than any exchange close on date d anywhere in the world.
    return datetime.combine(d - timedelta(days=1), time(12, 0), tzinfo=UTC)


def add_trading_days(d: date, n: int) -> date:
    days = global_trading_days(d + timedelta(days=1), d + timedelta(days=n * 2 + 10))
    return days[n - 1] if n > 0 else d


# --------------------------------------------------------------------------------------------
# Fill price resolution
# --------------------------------------------------------------------------------------------
def resolve_fill(
    order: Order,
    market: MarketData,
    settings: CompetitionSettings,
    window: Optional[TradingWindow] = None,
    now: Optional[datetime] = None,
) -> FillDecision:
    d = _resolve_fill(order, market, settings, window)
    # Safety net: a close that has not happened yet (by the server clock) can never be used,
    # even if a provider delivered a wrongly dated record.
    if d.status == "FILL" and now is not None and d.effective_at > now:
        return FillDecision("WAIT", reason="Execution close has not happened yet")
    return d


def _resolve_fill(
    order: Order,
    market: MarketData,
    settings: CompetitionSettings,
    window: Optional[TradingWindow] = None,
) -> FillDecision:
    sec_id = order.security_id
    ex = market.exchange_of(sec_id)
    sec = market.security(sec_id)
    through = market.fetched_through.get(sec_id)

    if order.kind == OrderKind.INITIAL and settings.initial_price_mode == InitialPriceMode.PREVIOUS_FRIDAY_CLOSE:
        ref = previous_friday(settings.launch_date)
        bar = market.latest_close(sec_id, ref)
        if bar is None:
            if through is None or through < ref:
                return FillDecision("WAIT", reason="Friday reference close not downloaded yet")
            return FillDecision("REJECT", reason="NO_PRICE: no close on or before reference Friday")
        if trading_days_between(bar.date, ref) > settings.max_stale_days:
            return FillDecision("REJECT", reason=f"STALE_PRICE: last close {bar.date} too old for {ref}")
        fx = market.fx_rate(sec.currency, ref)
        if fx is None or trading_days_between(fx.date, ref) > settings.max_stale_days:
            return FillDecision("WAIT", reason=f"MISSING_FX: {sec.currency} on {ref}")
        return FillDecision("FILL", bar, fx, ref, ex.close_datetime(ref))

    if order.kind == OrderKind.INITIAL:  # NEXT_CLOSE initial mode
        after, min_date = order.submitted_at, settings.launch_date
        limit_date = add_trading_days(settings.launch_date, settings.max_fill_delay_days)
    elif order.kind == OrderKind.CONTINUOUS:
        after, min_date = order.submitted_at, None
        limit_date = add_trading_days(order.submitted_at.date(), settings.max_fill_delay_days)
    else:
        if window is None:
            raise ValueError(f"Window order {order.id} needs its window")
        limit_date = add_trading_days(window.closes_at.date(), settings.max_fill_delay_days)
        min_date = None
        after = order.submitted_at
        if settings.window_price_mode == WindowPriceMode.DESIGNATED_DAY_CLOSE:
            if window.designated_date is None:
                raise ValueError(f"Window {window.id} has no designated_date")
            min_date = window.designated_date
            if settings.allow_historical_prices:
                after = datetime(1970, 1, 1, tzinfo=UTC)

    bar = market.first_bar_after(sec_id, after, min_date=min_date)
    if bar is None:
        if through is not None and through >= limit_date:
            return FillDecision("REJECT", reason=f"NO_FILL_PRICE: no close by {limit_date}")
        return FillDecision("WAIT", reason="Execution close not published yet")
    if bar.date > limit_date:
        return FillDecision("REJECT", reason=f"NO_FILL_PRICE: first close {bar.date} after limit {limit_date}")
    if order.kind == OrderKind.CONTINUOUS:  # the rate already published at the close (deterministic)
        fx = market.fx_known_at(sec.currency, ex.close_datetime(bar.date))
    else:
        fx = market.fx_rate(sec.currency, bar.date)
    if fx is None or trading_days_between(fx.date, bar.date) > settings.max_stale_days:
        return FillDecision("WAIT", reason=f"MISSING_FX: {sec.currency} on {bar.date}")
    return FillDecision("FILL", bar, fx, bar.date, ex.close_datetime(bar.date))


# --------------------------------------------------------------------------------------------
# Batch execution
# --------------------------------------------------------------------------------------------
def execute_batch(
    ledger: Ledger,
    orders: list[Order],
    market: MarketData,
    settings: CompetitionSettings,
    windows: dict[str, TradingWindow],
    now: Optional[datetime] = None,
) -> BatchResult:
    """Execute one participant's batch (their initial orders, or one window's orders)."""
    result = BatchResult()
    live = [o for o in orders if o.status == OrderStatus.ACCEPTED]
    if not live:
        return result
    pids = {o.participant_id for o in live}
    if len(pids) != 1:
        raise ValueError("A batch must contain exactly one participant")
    pid = pids.pop()

    decisions: dict[str, FillDecision] = {}
    for o in live:
        d = resolve_fill(o, market, settings, windows.get(o.window_id) if o.window_id else None, now)
        decisions[o.id] = d
        if d.status == "REJECT":
            o.status, o.reason = OrderStatus.REJECTED, d.reason
            result.rejected.append(o)
            result.exceptions.append(DataException("NO_FILL_PRICE", d.reason, o.security_id, None, pid))
        elif d.status == "WAIT":
            result.waiting.append(o)
            if d.reason.startswith("MISSING_FX"):
                result.exceptions.append(DataException("MISSING_FX", d.reason, o.security_id, None, pid))
    if result.waiting:
        return result  # all-or-nothing: wait until every price is known

    fills = [o for o in live if o.status == OrderStatus.ACCEPTED]
    fills.sort(
        key=lambda o: (
            decisions[o.id].effective_at,
            0 if o.side == OrderSide.SELL else 1,
            o.submitted_at,
            o.seq,
            o.id,
        )
    )
    for o in fills:
        _apply_fill(ledger, o, decisions[o.id], market, settings, result)
    return result


def _apply_fill(ledger, o: Order, d: FillDecision, market, settings, result: BatchResult) -> None:
    pid = o.participant_id
    kind = EntryKind.BUY if o.side == OrderSide.BUY else EntryKind.SELL
    if ledger.has(pid, kind, o.id):  # already executed in an earlier run: never twice
        o.status = OrderStatus.EXECUTED
        return
    if o.side == OrderSide.BUY:
        outcome = _execute_buy(ledger, o, d, market, settings)
    else:
        outcome = _execute_sell(ledger, o, d, market, settings)
    if isinstance(outcome, str):
        o.status, o.reason = OrderStatus.REJECTED, outcome
        result.rejected.append(o)
        return
    entries, execution = outcome
    ledger.append_many(entries)  # atomic; raises on duplicates / negative balances
    o.status = OrderStatus.EXECUTED
    o.reason = execution.note or None
    result.executions.append(execution)


def expected_close(o: Order, market: MarketData) -> datetime:
    """When a CONTINUOUS order is due to fill: its market's first close after submission."""
    return market.next_close(market.security(o.security_id).mic, o.submitted_at)


def execute_continuous(
    ledger: Ledger,
    orders: list[Order],
    market: MarketData,
    settings: CompetitionSettings,
    now: Optional[datetime] = None,
) -> BatchResult:
    """Execute one participant's CONTINUOUS orders in order of their closes (see module doc)."""
    result = BatchResult()
    live = [o for o in orders if o.status == OrderStatus.ACCEPTED]
    if not live:
        return result
    if len({o.participant_id for o in live}) != 1:
        raise ValueError("Continuous execution is per participant")
    pid = live[0].participant_id
    live.sort(key=lambda o: (expected_close(o, market), 0 if o.side == OrderSide.SELL else 1,
                             o.submitted_at, o.seq, o.id))
    for i, o in enumerate(live):
        d = resolve_fill(o, market, settings, None, now)
        if d.status == "WAIT":
            result.waiting += live[i:]  # later closes wait for this one: deterministic order
            if d.reason.startswith("MISSING_FX"):
                result.exceptions.append(DataException("MISSING_FX", d.reason, o.security_id, None, pid))
            break
        if d.status == "REJECT":
            o.status, o.reason = OrderStatus.REJECTED, d.reason
            result.rejected.append(o)
            result.exceptions.append(DataException("NO_FILL_PRICE", d.reason, o.security_id, None, pid))
            continue
        _apply_fill(ledger, o, d, market, settings, result)
    return result


def _execute_buy(ledger, o: Order, d: FillDecision, market, settings):
    from .valuation import value_state  # local import avoids a cycle

    pid = o.participant_id
    state = ledger.state(pid)
    sec = market.security(o.security_id)
    held = state.shares(o.security_id) > 0
    if not held and state.holdings_count >= settings.max_holdings:
        return f"MAX_HOLDINGS: already holding {settings.max_holdings} securities"

    price, fx = d.bar.close, d.fx.usd_per_unit
    unit_usd = price * fx
    fee_rate = settings.fee_rate
    budget = min(o.amount_usd, state.cash_usd)
    notes = []
    if budget < o.amount_usd:
        notes.append(f"reduced from {o.amount_usd} to available cash {budget}")

    if settings.max_position_weight is not None:
        valued = value_state(state, market, d.effective_date)
        nav = valued.nav
        current = next((h.value_usd for h in valued.holdings if h.security_id == o.security_id), ZERO)
        room = settings.max_position_weight * nav - current
        if room <= 0:
            return f"POSITION_LIMIT: position already at {settings.max_position_weight:%} cap"
        if room < budget:
            budget = room
            notes.append(f"capped by max position weight {settings.max_position_weight}")

    quantum = FRACTIONAL_SHARE if settings.fractional_shares else WHOLE_SHARE
    if settings.transaction_cost_cap_usd is None:
        qty = floor_to(budget / (unit_usd * (1 + fee_rate)), quantum)
    else:
        # With a capped fee, the fee on the whole budget is an upper bound for any smaller trade.
        qty = floor_to(max(budget - settings.fee_for(budget), ZERO) / unit_usd, quantum)
    while qty > 0:
        gross = cents_up(qty * unit_usd)
        fee = settings.fee_for(gross)
        if gross + fee <= budget:  # budget <= available cash, so cash can never go negative
            break
        qty -= quantum
    if qty <= 0:
        return "INSUFFICIENT_CASH: amount too small to buy one unit at the fill price"

    gross = cents_up(qty * unit_usd)
    fee = settings.fee_for(gross)
    entries = [
        LedgerEntry(pid, EntryKind.BUY, o.id, d.effective_date, d.effective_at, o.security_id,
                    qty, -gross, price, fx, "; ".join(notes)),
    ]
    if fee:
        entries.append(LedgerEntry(pid, EntryKind.FEE, o.id, d.effective_date, d.effective_at,
                                   o.security_id, ZERO, -fee, note="transaction cost"))
    ex = Execution(o.id, pid, o.security_id, o.side, d.effective_date, d.effective_at, qty, price,
                   sec.currency, fx, gross, fee, d.bar.source, d.fx.source, "; ".join(notes))
    return entries, ex


def _execute_sell(ledger, o: Order, d: FillDecision, market, settings):
    pid = o.participant_id
    held = ledger.state(pid).shares(o.security_id)
    sec = market.security(o.security_id)
    if held <= 0:
        return "INSUFFICIENT_SHARES: security not held"
    qty = held if o.sell_all else o.quantity
    if qty is None or qty <= 0:
        return "INVALID_QUANTITY"
    if qty > held:
        return f"INSUFFICIENT_SHARES: tried to sell {qty}, holding {held}"
    price, fx = d.bar.close, d.fx.usd_per_unit
    gross = cents_down(qty * price * fx)
    fee = min(settings.fee_for(gross), gross)
    entries = [
        LedgerEntry(pid, EntryKind.SELL, o.id, d.effective_date, d.effective_at, o.security_id,
                    -qty, gross, price, fx),
    ]
    if fee:
        entries.append(LedgerEntry(pid, EntryKind.FEE, o.id, d.effective_date, d.effective_at,
                                   o.security_id, ZERO, -fee, note="transaction cost"))
    ex = Execution(o.id, pid, o.security_id, o.side, d.effective_date, d.effective_at, qty, price,
                   sec.currency, fx, gross, fee, d.bar.source, d.fx.source)
    return entries, ex
