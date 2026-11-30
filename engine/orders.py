"""Server-side order validation at submission time.

A request has no price field at all: students choose WHAT and HOW MUCH, never the price.
Every check here is repeated or reinforced at execution time (cash cap, holdings, ledger
invariants), so a validation gap can never produce an invalid portfolio.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from .calendar import UTC, require_utc
from .ledger import PortfolioState
from .marketdata import MarketData
from .models import Order, OrderKind, OrderSide, OrderStatus, TradingWindow
from .money import CENT, ZERO
from .settings import CompetitionSettings, TradingMode


@dataclass(frozen=True)
class OrderRequest:
    security_id: str
    side: OrderSide
    amount_usd: Optional[Decimal] = None  # BUY only
    quantity: Optional[Decimal] = None  # SELL only
    sell_all: bool = False  # SELL only
    idempotency_key: Optional[str] = None


def find_open_window(windows: list[TradingWindow], now: datetime) -> Optional[TradingWindow]:
    for w in windows:
        if w.is_open(now):
            return w
    return None


def validate_order(
    req: OrderRequest,
    *,
    kind: OrderKind,
    now: datetime,
    settings: CompetitionSettings,
    windows: list[TradingWindow],
    market: MarketData,
    state: PortfolioState,
    pending: list[Order],
) -> tuple[Optional[str], list[str]]:
    """Returns (window_id, errors). No errors = accepted."""
    now = require_utc(now)
    errors: list[str] = []
    window_id: Optional[str] = None

    # --- timing ---------------------------------------------------------------------------
    if kind == OrderKind.INITIAL:
        if now >= settings.initial_deadline:
            errors.append("DEADLINE_PASSED: initial portfolio deadline has passed")
        if req.side != OrderSide.BUY:
            errors.append("INVALID_SIDE: initial portfolio orders are buys")
    elif kind == OrderKind.CONTINUOUS:
        if settings.trading_mode != TradingMode.CONTINUOUS:
            errors.append("WINDOW_CLOSED: trading is only allowed during a trading window")
        elif now < settings.initial_deadline:
            errors.append("TRADING_NOT_STARTED: trading opens after the initial portfolio deadline")
    else:
        w = find_open_window(windows, now)
        if w is None or now < settings.initial_deadline:
            errors.append("WINDOW_CLOSED: trading is only allowed during a trading window")
        else:
            window_id = w.id
    if settings.end_date is not None and now.date() > settings.end_date:
        errors.append("COMPETITION_ENDED")

    # --- security ---------------------------------------------------------------------------
    sec = market.securities.get(req.security_id)
    if sec is None:
        errors.append("UNKNOWN_SECURITY")
        return window_id, errors
    # Blocked or no-longer-allowed securities can't be BOUGHT; holders can always sell them.
    if req.side == OrderSide.BUY and (not sec.eligible or sec.kind not in settings.allowed_kinds):
        errors.append("INELIGIBLE_SECURITY")
    # Too little traded each day can't be BOUGHT. No figure = allowed; selling is never checked.
    value, minimum = sec.avg_daily_value_usd, settings.min_daily_value_usd
    if req.side == OrderSide.BUY and minimum > 0 and value is not None and value < minimum:
        whole = lambda x: f"{x.quantize(Decimal('1'), ROUND_HALF_UP):,}"  # same rounding as SQL round()
        errors.append(f"LOW_VOLUME: trades about USD {whole(value)} a day, the minimum is USD {whole(minimum)}")

    relevant = [o for o in pending if o.status == OrderStatus.ACCEPTED and o.kind == kind]
    held = {s for s, q in state.positions.items() if q > 0}

    # --- side-specific ------------------------------------------------------------------------
    if req.side == OrderSide.BUY:
        if req.quantity is not None or req.sell_all:
            errors.append("INVALID_ORDER: buys are given as a USD amount")
        amt = req.amount_usd
        if amt is None or amt <= 0:
            errors.append("INVALID_AMOUNT: amount must be positive")
        elif amt != amt.quantize(CENT):
            errors.append("INVALID_AMOUNT: at most 2 decimals")
        else:
            pending_buys = sum((o.amount_usd for o in relevant if o.side == OrderSide.BUY), ZERO)
            if kind == OrderKind.CONTINUOUS:
                # Initial-portfolio buys still waiting for their price also reserve cash.
                pending_buys += sum((o.amount_usd for o in pending if o.status == OrderStatus.ACCEPTED
                                     and o.kind == OrderKind.INITIAL and o.side == OrderSide.BUY), ZERO)
            if kind == OrderKind.INITIAL:
                budget = settings.starting_capital
                if settings.max_position_weight is not None:
                    same = sum((o.amount_usd for o in relevant
                                if o.side == OrderSide.BUY and o.security_id == req.security_id), ZERO)
                    if same + amt > settings.max_position_weight * settings.starting_capital:
                        errors.append("POSITION_LIMIT: exceeds maximum position weight")
            elif kind == OrderKind.CONTINUOUS:
                # Pending sells count only if their market closes before or at this buy's close.
                fills_at = market.next_close(sec.mic, now)
                funding = [o for o in relevant if o.side == OrderSide.SELL
                           and market.next_close(market.security(o.security_id).mic, o.submitted_at) <= fills_at]
                budget = state.cash_usd + _estimated_sell_proceeds(funding, state, market, now)
            else:
                budget = state.cash_usd + _estimated_sell_proceeds(relevant, state, market, now)
            if pending_buys + amt > budget:
                errors.append(f"INSUFFICIENT_CASH: buys {pending_buys + amt} exceed available {budget:.2f}")
    else:
        if req.amount_usd is not None:
            errors.append("INVALID_ORDER: sells are given as a quantity or 'sell all'")
        if req.sell_all == (req.quantity is not None):
            errors.append("INVALID_ORDER: give either a quantity or sell_all")
        if req.quantity is not None and req.quantity <= 0:
            errors.append("INVALID_QUANTITY: must be positive")
        holding = state.shares(req.security_id)
        if holding <= 0:
            errors.append("INSUFFICIENT_SHARES: you do not hold this security (short selling is not allowed)")
        else:
            same = [o for o in relevant if o.side == OrderSide.SELL and o.security_id == req.security_id]
            if any(o.sell_all for o in same) or (same and req.sell_all):
                errors.append("DUPLICATE_SELL: a 'sell all' order already covers this security")
            already = sum((o.quantity for o in same if o.quantity is not None), ZERO)
            if req.quantity is not None and already + req.quantity > holding:
                errors.append(f"INSUFFICIENT_SHARES: selling {already + req.quantity}, holding {holding}")

    # --- max holdings, projected after all pending orders -------------------------------------
    projected = set(held)
    for o in relevant + [_as_order(req)]:
        if o.side == OrderSide.BUY:
            projected.add(o.security_id)
    for o in relevant + [_as_order(req)]:
        if o.side == OrderSide.SELL and (o.sell_all or (o.quantity is not None and o.quantity >= state.shares(o.security_id))):
            projected.discard(o.security_id)
    if req.side == OrderSide.BUY and len(projected) > settings.max_holdings:
        errors.append(f"MAX_HOLDINGS: would hold {len(projected)} securities (max {settings.max_holdings})")

    return window_id, errors


def _as_order(req: OrderRequest) -> Order:
    return Order("_new", "_", req.security_id, req.side, OrderKind.WINDOW,
                 datetime(1970, 1, 1, tzinfo=UTC), amount_usd=req.amount_usd,
                 quantity=req.quantity, sell_all=req.sell_all, status=OrderStatus.ACCEPTED)


def _estimated_sell_proceeds(pending: list[Order], state: PortfolioState, market: MarketData, now: datetime) -> Decimal:
    """Rough estimate at the latest known close (no haircut needed: buys are capped at execution)."""
    total = ZERO
    for o in pending:
        if o.side != OrderSide.SELL:
            continue
        qty = state.shares(o.security_id) if o.sell_all else (o.quantity or ZERO)
        bar = market.latest_close(o.security_id, now.date())
        fx = market.fx_rate(market.security(o.security_id).currency, now.date())
        if bar and fx:
            total += qty * bar.close * fx.usd_per_unit
    return total
