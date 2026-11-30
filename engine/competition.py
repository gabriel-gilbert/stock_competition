"""Competition orchestrator: the daily workflow that the scheduled job will run.

run_daily(d, now):
  1. Execute every batch whose submission period is over and whose prices are now known.
  2. Apply dividends and splits (never past a participant's still-waiting orders).
  3. (Re)value every trading day from inception to d that is not FINAL yet, plus any day
     affected by ledger entries added in this run. Changed values are written to the audit log.
  4. Compute statistics and the leaderboard as of d.
Running it twice for the same day changes nothing (idempotent).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, Optional

from .calendar import global_trading_days, require_utc
from .corporate_actions import apply_corporate_actions
from .execution import capital_timestamp, execute_batch, execute_continuous, expected_close, inception_date
from .leaderboard import LeaderboardRow, build_leaderboard
from .ledger import EntryKind, Ledger, LedgerEntry, PortfolioState
from .marketdata import MarketData
from .models import (DataException, DividendMode, Execution, Order, OrderKind, OrderSide, OrderStatus,
                     TradingWindow)
from .money import ZERO, cents_down
from .orders import OrderRequest, validate_order
from .settings import CompetitionSettings, TradingMode
from .stats import PerformanceStats, compute_stats
from .valuation import NavSnapshot, value_portfolio

BENCHMARK_ID = "__benchmark__"


@dataclass
class AuditRecord:
    at: datetime
    actor: str
    action: str
    detail: str


@dataclass
class DailyResult:
    date: date
    executions: list[Execution] = field(default_factory=list)
    rejected: list[Order] = field(default_factory=list)
    exceptions: list[DataException] = field(default_factory=list)
    leaderboard: list[LeaderboardRow] = field(default_factory=list)
    benchmark: Optional[PerformanceStats] = None


class Competition:
    def __init__(
        self,
        settings: CompetitionSettings,
        market: MarketData,
        windows: list[TradingWindow] = (),
        benchmark_security_id: Optional[str] = None,
    ) -> None:
        self.settings = settings
        self.market = market
        self.windows = sorted(windows, key=lambda w: w.opens_at)
        self.ledger = Ledger()
        self.orders: dict[str, Order] = {}
        self.names: dict[str, str] = {}
        self.snapshots: dict[tuple[str, date], NavSnapshot] = {}
        self.audit: list[AuditRecord] = []
        self.exceptions: list[DataException] = []
        self._idempotency: dict[tuple[str, str], str] = {}
        self._seq = 0  # last order sequence number
        self._forced: set[tuple[str, date]] = set()
        # (participant, security) -> [(chosen_at, mode)], oldest first. No entry = REINVEST.
        self.dividend_choices: dict[tuple[str, str], list[tuple[datetime, DividendMode]]] = {}
        self.inception = inception_date(settings)
        self.benchmark_ids: set[str] = set()  # system participants holding an index ETF; never ranked
        if benchmark_security_id:
            self.benchmark_ids = {BENCHMARK_ID}
            self._register(BENCHMARK_ID, "S&P 500 benchmark")
            self._submit(BENCHMARK_ID, OrderRequest(benchmark_security_id, OrderSide.BUY,
                                                    amount_usd=settings.starting_capital),
                         OrderKind.INITIAL, settings.initial_deadline - timedelta(seconds=1),
                         actor="system")

    @classmethod
    def restore(
        cls,
        settings: CompetitionSettings,
        market: MarketData,
        windows: list[TradingWindow],
        names: dict[str, str],
        ledger_entries: list[LedgerEntry],
        orders: list[Order],
        snapshots: dict[tuple[str, date], NavSnapshot],
        benchmark_ids: Iterable[str] | str | None = (),
        dividend_choices: Iterable[tuple[str, str, datetime, DividendMode]] = (),
    ) -> "Competition":
        """Rebuild a competition from stored records (used by the database job)."""
        comp = cls(settings, market, windows)
        comp.names = dict(names)
        comp.benchmark_ids = {benchmark_ids} if isinstance(benchmark_ids, str) else set(benchmark_ids or ())
        comp.ledger = Ledger(ledger_entries)
        comp.orders = {o.id: o for o in sorted(orders, key=lambda o: (o.seq, o.id))}
        comp._idempotency = {(o.participant_id, o.idempotency_key): o.id for o in orders if o.idempotency_key}
        comp.snapshots = dict(snapshots)
        comp._seq = max((o.seq for o in orders), default=0)
        for pid, sec, at, mode in dividend_choices:
            comp.set_dividend_choice(pid, sec, mode, at)
        return comp

    # ---- dividend choice ---------------------------------------------------------------------
    def set_dividend_choice(self, participant_id: str, security_id: str, mode: DividendMode, at: datetime) -> None:
        """Record a choice (REINVEST or CASH) for one security, from moment `at` on."""
        hist = self.dividend_choices.setdefault((participant_id, security_id), [])
        hist.append((require_utc(at), DividendMode(mode)))
        hist.sort(key=lambda x: x[0])

    def dividend_mode(self, participant_id: str, security_id: str, at: datetime) -> DividendMode:
        """The choice in force for a dividend whose ex-date close is `at`: the last one made strictly
        before it. Benchmarks always reinvest."""
        if participant_id in self.benchmark_ids:
            return DividendMode.REINVEST
        mode = DividendMode.REINVEST
        for chosen_at, m in self.dividend_choices.get((participant_id, security_id), []):
            if chosen_at < at:
                mode = m
        return mode

    # ---- participants ------------------------------------------------------------------------
    def register_participant(self, participant_id: str, name: str) -> None:
        if participant_id == BENCHMARK_ID or participant_id in self.benchmark_ids:
            raise ValueError("reserved id")
        self._register(participant_id, name)

    def _register(self, participant_id: str, name: str) -> None:
        if participant_id in self.names:
            raise ValueError(f"{participant_id} already registered")
        self.names[participant_id] = name
        self.ledger.append(LedgerEntry(participant_id, EntryKind.INITIAL_CAPITAL, "capital",
                                       self.inception, capital_timestamp(self.inception),
                                       cash_delta_usd=self.settings.starting_capital,
                                       note="starting capital"))

    @property
    def participants(self) -> list[str]:
        return [p for p in self.names if p not in self.benchmark_ids]

    @property
    def benchmark_id(self) -> Optional[str]:
        """The first benchmark (the demo has exactly one)."""
        return next((p for p in self.names if p in self.benchmark_ids), None)

    # ---- orders ----------------------------------------------------------------------------
    def submit_order(self, participant_id: str, req: OrderRequest, now: datetime,
                     kind: Optional[OrderKind] = None) -> Order:
        if participant_id not in self.names or participant_id in self.benchmark_ids:
            raise PermissionError("unknown participant")
        if kind is None:
            kind = OrderKind.CONTINUOUS if self.settings.trading_mode == TradingMode.CONTINUOUS else OrderKind.WINDOW
        return self._submit(participant_id, req, kind, now, actor=participant_id)

    def _submit(self, pid: str, req: OrderRequest, kind: OrderKind, now: datetime, actor: str) -> Order:
        now = require_utc(now)  # server clock, never a client-supplied time
        if req.idempotency_key:
            existing = self._idempotency.get((pid, req.idempotency_key))
            if existing:
                return self.orders[existing]  # duplicate submission: same order back, nothing new
        if kind == OrderKind.INITIAL:
            state = PortfolioState(cash_usd=self.settings.starting_capital, positions={})
        else:
            state = self.ledger.state(pid)
        pending = [o for o in self.orders.values() if o.participant_id == pid]
        window_id, errors = validate_order(req, kind=kind, now=now, settings=self.settings,
                                           windows=self.windows, market=self.market,
                                           state=state, pending=pending)
        self._seq += 1
        seq = self._seq
        order = Order(
            id=f"O{seq:06d}", seq=seq, participant_id=pid, security_id=req.security_id,
            side=req.side, kind=kind, submitted_at=now, window_id=window_id,
            amount_usd=req.amount_usd, quantity=req.quantity, sell_all=req.sell_all,
            idempotency_key=req.idempotency_key,
            status=OrderStatus.REJECTED if errors else OrderStatus.ACCEPTED,
            reason="; ".join(errors) or None,
        )
        self.orders[order.id] = order
        if req.idempotency_key:
            self._idempotency[(pid, req.idempotency_key)] = order.id
        self.audit.append(AuditRecord(now, actor, "SUBMIT_ORDER",
                                      f"{order.id} {order.side.value} {order.security_id} {order.status.value}"))
        return order

    def submit_initial_portfolio(self, participant_id: str, allocations: list[tuple[str, Decimal]],
                                 now: datetime) -> list[Order]:
        """allocations: (security_id, weight). Weights must sum to <= 1; the rest stays cash."""
        total = sum((w for _, w in allocations), ZERO)
        if total > 1 or any(w <= 0 for _, w in allocations):
            raise ValueError("weights must be positive and sum to at most 1")
        if len({s for s, _ in allocations}) != len(allocations):
            raise ValueError("each security only once")
        return [
            self.submit_order(participant_id,
                              OrderRequest(sec, OrderSide.BUY,
                                           amount_usd=cents_down(w * self.settings.starting_capital)),
                              now, kind=OrderKind.INITIAL)
            for sec, w in allocations
        ]

    def cancel_order(self, participant_id: str, order_id: str, now: datetime) -> Order:
        now = require_utc(now)
        o = self.orders.get(order_id)
        if o is None or o.participant_id != participant_id:
            raise PermissionError("not your order")
        if o.status != OrderStatus.ACCEPTED:
            raise ValueError(f"cannot cancel an order that is {o.status.value}")
        if not self._submission_open(o, now):
            raise ValueError("the submission period for this order is over")
        o.status = OrderStatus.CANCELLED
        self.audit.append(AuditRecord(now, participant_id, "CANCEL_ORDER", order_id))
        return o

    def _submission_open(self, o: Order, now: datetime) -> bool:
        if o.kind == OrderKind.INITIAL:
            return now < self.settings.initial_deadline
        if o.kind == OrderKind.CONTINUOUS:  # can be cancelled until its close
            return now < expected_close(o, self.market)
        w = next(w for w in self.windows if w.id == o.window_id)
        return w.is_open(now)

    # ---- daily job -------------------------------------------------------------------------
    def run_daily(self, d: date, now: datetime) -> DailyResult:
        now = require_utc(now)
        result = DailyResult(d)
        before = {p: len(self.ledger.entries_for(p)) for p in self.names}
        windows = {w.id: w for w in self.windows}

        # 1. execute batches whose submission period has ended
        batches: dict[tuple[str, str], list[Order]] = defaultdict(list)
        for o in self.orders.values():
            if (o.status == OrderStatus.ACCEPTED and o.kind != OrderKind.CONTINUOUS
                    and not self._submission_open(o, now)):
                batches[(o.participant_id, o.window_id or "INITIAL")].append(o)
        for key in sorted(batches):
            r = execute_batch(self.ledger, batches[key], self.market, self.settings, windows, now)
            result.executions += r.executions
            result.rejected += r.rejected
            result.exceptions += r.exceptions

        # 1b. continuous orders, per participant, once their initial portfolio has executed
        continuous: dict[str, list[Order]] = defaultdict(list)
        for o in self.orders.values():
            if o.status == OrderStatus.ACCEPTED and o.kind == OrderKind.CONTINUOUS:
                continuous[o.participant_id].append(o)
        for pid in sorted(continuous):
            if any(o.participant_id == pid and o.status == OrderStatus.ACCEPTED and o.kind == OrderKind.INITIAL
                   for o in self.orders.values()):
                continue  # the initial portfolio comes first
            r = execute_continuous(self.ledger, continuous[pid], self.market, self.settings, now)
            result.executions += r.executions
            result.rejected += r.rejected
            result.exceptions += r.exceptions

        # 2. corporate actions, never beyond a participant's oldest still-waiting order
        for pid in self.names:
            cap = d
            waiting = [o for o in self.orders.values()
                       if o.participant_id == pid and o.status == OrderStatus.ACCEPTED]
            if waiting:
                cap = min(cap, min(o.submitted_at.date() for o in waiting) - timedelta(days=1))
            result.exceptions += apply_corporate_actions(
                self.ledger, pid, self.market, cap, self.settings.dividend_tax_rate,
                lambda sec, at, pid=pid: self.dividend_mode(pid, sec, at))

        # 3. valuations (backfill + recompute days touched by new ledger entries)
        days = [x for x in global_trading_days(self.inception, d)]
        for pid in self.names:
            touched = self._new_entry_dates(pid, before[pid])
            dirty_from = min(touched) if touched else None
            waiting = [o for o in self.orders.values()
                       if o.participant_id == pid and o.status == OrderStatus.ACCEPTED]
            for day in days:
                old = self.snapshots.get((pid, day))
                if old and old.status == "FINAL" and (dirty_from is None or day < dirty_from):
                    continue
                snap = value_portfolio(self.ledger, pid, self.market, day, self.settings.max_stale_days)
                if any(self._overdue(o, day) for o in waiting):
                    snap.status = "PROVISIONAL"
                    snap.problems.append(DataException("PENDING_ORDERS", "orders waiting for prices",
                                                       None, day, pid))
                if old and old.nav != snap.nav and (old.status == "FINAL" or (pid, day) in self._forced):
                    self.audit.append(AuditRecord(now, "system", "RECOMPUTE_NAV",
                                                  f"{pid} {day}: {old.nav} -> {snap.nav}"))
                self.snapshots[(pid, day)] = snap
                self._forced.discard((pid, day))
            if days:
                result.exceptions += self.snapshots[(pid, days[-1])].problems

        # 4. statistics and leaderboard
        stats = [self.stats(pid, d) for pid in self.participants]
        stats = [s for s in stats if s is not None]
        result.leaderboard = build_leaderboard(stats, self.names)
        if self.benchmark_id is not None:
            result.benchmark = self.stats(self.benchmark_id, d)
        self.exceptions += result.exceptions
        return result

    def _overdue(self, o: Order, day: date) -> bool:
        """Should this still-waiting order already be in the value of `day`?"""
        if o.kind == OrderKind.CONTINUOUS:
            return expected_close(o, self.market).date() <= day
        return o.submitted_at.date() <= day + timedelta(days=1)

    def _new_entry_dates(self, pid: str, count_before: int) -> list[date]:
        # Ledger keeps per-participant insertion order internally; use it to find new entries.
        inserted = self.ledger._by_participant.get(pid, [])  # noqa: SLF001 (engine-internal)
        return [e.effective_date for e in inserted[count_before:]]

    def nav_series(self, pid: str, through: date) -> list[tuple[date, Decimal]]:
        return [(d, self.snapshots[(pid, d)].nav)
                for d in global_trading_days(self.inception, through) if (pid, d) in self.snapshots]

    def stats(self, pid: str, through: date) -> Optional[PerformanceStats]:
        navs = self.nav_series(pid, through)
        if not navs:
            return None
        rf = {}
        for day, _ in navs:
            r = self.market.risk_free(day)
            rf[day] = r.annual_rate if r else ZERO
        last = self.snapshots[(pid, navs[-1][0])]
        return compute_stats(pid, navs, rf, self.settings.starting_capital,
                             self.settings.risk_penalty_lambda, self.settings.min_risk_observations,
                             self.settings.annualization_days, last.holdings_count)

    def recompute_from(self, d: date, actor: str, reason: str, now: datetime) -> None:
        """Admin action after a data correction: forget snapshots from d onward; the next run
        recomputes them and records every changed value in the audit log."""
        self.audit.append(AuditRecord(require_utc(now), actor, "REQUEST_RECOMPUTE", f"from {d}: {reason}"))
        for key, snap in self.snapshots.items():
            if key[1] >= d:
                snap.status = "PROVISIONAL"
                self._forced.add(key)
