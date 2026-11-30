"""Load a competition from the database into the engine, and save the results back.

The engine (engine/competition.py) does all the calculations. This module only translates
between database rows and engine objects, and writes back only what is new or changed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

import psycopg

from ..competition import Competition, DailyResult
from ..ledger import EntryKind, LedgerEntry
from ..marketdata import MarketData
from ..models import (ActionKind, CorporateAction, DataException, DividendMode, Exchange, FxRate, Order, OrderKind,
                      OrderSide, OrderStatus, PriceBar, RiskFreeRate, Security, SecurityKind,
                      TradingWindow)
from ..settings import CompetitionSettings, InitialPriceMode, TradingMode, WindowPriceMode
from ..stats import daily_returns
from ..valuation import HoldingValue, NavSnapshot

# Exceptions worth an admin's attention (transient states such as "orders still pending" are not stored)
STORED_EXCEPTION_KINDS = {"MISSING_PRICE", "STALE_PRICE", "MISSING_FX", "STALE_FX", "NO_FILL_PRICE",
                          "BAD_ACTION", "ADJ_MISMATCH"}


@dataclass
class Loaded:
    competition_id: str
    comp: Competition
    ledger_keys: set = field(default_factory=set)
    order_status: dict[str, tuple[OrderStatus, Optional[str]]] = field(default_factory=dict)
    snapshot_sig: dict[tuple[str, date], tuple] = field(default_factory=dict)


# ---------------------------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------------------------
def load_settings(conn: psycopg.Connection, competition_id: str) -> CompetitionSettings:
    r = conn.execute("select *, allowed_kinds::text[] as kinds from public.current_settings "
                     "where competition_id = %s", [competition_id]).fetchone()
    if r is None:
        raise LookupError(f"No settings for competition {competition_id}")
    return CompetitionSettings(
        launch_date=r["launch_date"], initial_deadline=r["initial_deadline"], end_date=r["end_date"],
        starting_capital=r["starting_capital"], max_holdings=r["max_holdings"],
        max_position_weight=r["max_position_weight"], fractional_shares=r["fractional_shares"],
        transaction_cost_bps=r["transaction_cost_bps"],
        transaction_cost_cap_usd=r["transaction_cost_cap_usd"],
        trading_mode=TradingMode(r["trading_mode"]),
        initial_price_mode=InitialPriceMode(r["initial_price_mode"]),
        window_price_mode=WindowPriceMode(r["window_price_mode"]),
        allow_historical_prices=r["allow_historical_prices"], max_stale_days=r["max_stale_days"],
        max_fill_delay_days=r["max_fill_delay_days"], risk_penalty_lambda=r["risk_penalty_lambda"],
        min_risk_observations=r["min_risk_observations"], annualization_days=r["annualization_days"],
        allowed_kinds=frozenset(SecurityKind(k) for k in r["kinds"]),
        min_daily_value_usd=r["min_daily_value_usd"],
        dividend_tax_rate=r["dividend_tax_rate"],
    )


def load_market(conn: psycopg.Connection, dataset: str = "REAL") -> MarketData:
    early: dict[str, dict] = {}
    for r in conn.execute("select * from public.exchange_early_closes"):
        early.setdefault(r["mic"], {})[r["date"]] = r["close_time"]
    exchanges = [Exchange(r["mic"], r["name"], r["tz"], r["close_time"], early.get(r["mic"], {}))
                 for r in conn.execute("select * from public.exchanges")]
    securities = [Security(r["id"], r["symbol"], r["mic"], r["currency"], r["name"], SecurityKind(r["kind"]),
                           r["eligible"], r["avg_daily_value_usd"]) for r in conn.execute(
                      # Only what the engine can need: securities with prices or orders. The catalog's tens of
                      # thousands of other securities are never valued or executed until someone orders them.
                      "select s.*, q.avg_daily_value_usd from public.securities s "
                      "left join public.security_quotes q on q.security_id = s.id where exists (select 1 from public.prices p where p.security_id = s.id) "
                      "or exists (select 1 from public.orders o where o.security_id = s.id)")]
    prices = [PriceBar(r["security_id"], r["date"], r["close"], r["adj_close"], r["source"], r["fetched_at"])
              for r in conn.execute("select * from public.prices order by security_id, date")]
    fx = [FxRate(r["currency"], r["date"], r["usd_per_unit"], r["source"])
          for r in conn.execute("select * from public.fx_rates where dataset = %s order by currency, date", [dataset])]
    rf = [RiskFreeRate(r["date"], r["annual_rate"], r["source"])
          for r in conn.execute("select * from public.risk_free_rates where dataset = %s order by date", [dataset])]
    actions = [CorporateAction(r["id"], r["security_id"], ActionKind(r["kind"]), r["ex_date"], r["amount"],
                               r["currency"], r["ratio"], r["source"])
               for r in conn.execute("select * from public.corporate_actions")]
    holidays: dict[str, set] = {}
    for r in conn.execute("select * from public.exchange_holidays"):
        holidays.setdefault(r["mic"], set()).add(r["date"])
    through = {r["security_id"]: r["fetched_through"]
               for r in conn.execute("select * from public.price_fetch_status where fetched_through is not null")}
    no_trade: dict[str, set] = {}
    for r in conn.execute("select * from public.security_no_trade_days"):
        no_trade.setdefault(r["security_id"], set()).add(r["date"])
    return MarketData(exchanges, securities, prices, fx, rf, actions, through, holidays, no_trade)


def _holding_from_json(h: dict) -> HoldingValue:
    dec = lambda k: None if h.get(k) is None else Decimal(h[k])
    day = lambda k: None if h.get(k) is None else date.fromisoformat(h[k])
    return HoldingValue(h["security_id"], Decimal(h["shares"]), dec("price_local"), day("price_date"),
                        h["currency"], dec("fx_usd_per_unit"), day("fx_date"), Decimal(h["value_usd"]),
                        h.get("price_source", ""))


def _holding_to_json(h: HoldingValue) -> dict:
    s = lambda v: None if v is None else str(v)
    return {"security_id": h.security_id, "shares": str(h.shares), "price_local": s(h.price_local),
            "price_date": s(h.price_date), "currency": h.currency, "fx_usd_per_unit": s(h.fx_usd_per_unit),
            "fx_date": s(h.fx_date), "value_usd": str(h.value_usd), "price_source": h.price_source}


def _problem_to_json(p: DataException) -> dict:
    return {"kind": p.kind, "message": p.message, "security_id": p.security_id,
            "date": None if p.date is None else p.date.isoformat()}


def _problem_from_json(p: dict, pid: str) -> DataException:
    return DataException(p["kind"], p["message"], p.get("security_id"),
                         None if p.get("date") is None else date.fromisoformat(p["date"]), pid)


def load_competition(conn: psycopg.Connection, competition_id: str) -> Loaded:
    settings = load_settings(conn, competition_id)
    dataset = conn.execute("select dataset from public.competitions where id = %s", [competition_id]).fetchone()["dataset"]
    market = load_market(conn, dataset)
    windows = [TradingWindow(str(r["id"]), r["opens_at"], r["closes_at"], r["designated_date"])
               for r in conn.execute("select * from public.trading_windows where competition_id = %s",
                                     [competition_id])]
    parts = conn.execute("select * from public.participants where competition_id = %s "
                         "and (status = 'APPROVED' or is_benchmark) order by joined_at, id",
                         [competition_id]).fetchall()
    names = {str(r["id"]): r["display_name"] for r in parts}
    benchmarks = [str(r["id"]) for r in parts if r["is_benchmark"]]
    pids = list(names)

    entries = [LedgerEntry(str(r["participant_id"]), EntryKind(r["kind"]), r["ref"], r["effective_date"],
                           r["effective_at"], r["security_id"], r["share_delta"], r["cash_delta_usd"],
                           r["price_local"], r["fx_usd_per_unit"], r["note"])
               for r in conn.execute("select * from public.ledger_entries where participant_id = any(%s) "
                                     "order by id", [pids])]
    orders = [Order(str(r["id"]), str(r["participant_id"]), r["security_id"], OrderSide(r["side"]),
                    OrderKind(r["kind"]), r["submitted_at"], None if r["window_id"] is None else str(r["window_id"]),
                    r["amount_usd"], r["quantity"], r["sell_all"], r["idempotency_key"],
                    OrderStatus(r["status"]), r["reason"], r["seq"])
              for r in conn.execute("select * from public.orders where participant_id = any(%s) order by seq",
                                    [pids])]
    snapshots = {}
    for r in conn.execute("select * from public.nav_snapshots where participant_id = any(%s)", [pids]):
        pid = str(r["participant_id"])
        snapshots[(pid, r["date"])] = NavSnapshot(
            pid, r["date"], r["nav"], r["cash"], r["securities_value"],
            [_holding_from_json(h) for h in r["holdings"]], r["status"],
            [_problem_from_json(p, pid) for p in r["problems"]])

    choices = [(str(r["participant_id"]), r["security_id"], r["chosen_at"], DividendMode(r["mode"]))
               for r in conn.execute("select * from public.dividend_choices where participant_id = any(%s) "
                                     "order by chosen_at, id", [pids])]
    comp = Competition.restore(settings, market, windows, names, entries, orders, snapshots, benchmarks, choices)
    return Loaded(
        competition_id=competition_id,
        comp=comp,
        ledger_keys={e.key for e in entries},
        order_status={o.id: (o.status, o.reason) for o in orders},
        snapshot_sig={k: _snapshot_sig(s) for k, s in snapshots.items()},
    )


def _snapshot_sig(s: NavSnapshot) -> tuple:
    return (s.nav, s.status, json.dumps([_holding_to_json(h) for h in s.holdings], sort_keys=True))


# ---------------------------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------------------------
def save_results(conn: psycopg.Connection, loaded: Loaded, result: DailyResult) -> dict[str, int]:
    comp, cid = loaded.comp, loaded.competition_id
    counts = {"ledger": 0, "executions": 0, "orders": 0, "snapshots": 0, "exceptions": 0}

    new_entries = [e for e in comp.ledger.all_entries() if e.key not in loaded.ledger_keys]
    for e in new_entries:
        conn.execute(
            "insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
            "security_id, share_delta, cash_delta_usd, price_local, fx_usd_per_unit, note) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
            [e.participant_id, e.kind.value, e.ref, e.effective_date, e.effective_at, e.security_id,
             e.share_delta, e.cash_delta_usd, e.price_local, e.fx_usd_per_unit, e.note])
    counts["ledger"] = len(new_entries)

    for x in result.executions:
        cur = conn.execute(
            "insert into public.executions (order_id, participant_id, security_id, side, fill_date, fill_at, "
            "quantity, price_local, currency, fx_usd_per_unit, gross_usd, fee_usd, price_source, fx_source, note) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (order_id) do nothing",
            [x.order_id, x.participant_id, x.security_id, x.side.value, x.fill_date, x.fill_at, x.quantity,
             x.price_local, x.currency, x.fx_usd_per_unit, x.gross_usd, x.fee_usd, x.price_source,
             x.fx_source, x.note])
        counts["executions"] += cur.rowcount

    for o in comp.orders.values():
        old = loaded.order_status.get(o.id)
        if old is None or (o.status, o.reason) == old:
            continue
        cur = conn.execute("update public.orders set status = %s, reason = %s where id = %s and status = %s",
                           [o.status.value, o.reason, o.id, old[0].value])
        if cur.rowcount != 1:  # changed by someone else meanwhile (e.g. cancelled): abort the whole run
            raise RuntimeError(f"Order {o.id} changed during the job; aborting so nothing is half-saved")
        counts["orders"] += 1

    # NAV snapshots (+ daily and cumulative returns)
    last_day = result.date
    for pid in comp.names:
        series = comp.nav_series(pid, last_day)
        rets = dict(daily_returns(series, comp.settings.starting_capital))
        for d, _ in series:
            snap = comp.snapshots[(pid, d)]
            if loaded.snapshot_sig.get((pid, d)) == _snapshot_sig(snap):
                continue
            conn.execute(
                "insert into public.nav_snapshots (participant_id, date, nav, cash, securities_value, "
                "daily_return, cumulative_return, status, holdings, problems, computed_at) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now()) "
                "on conflict (participant_id, date) do update set nav = excluded.nav, cash = excluded.cash, "
                "securities_value = excluded.securities_value, daily_return = excluded.daily_return, "
                "cumulative_return = excluded.cumulative_return, status = excluded.status, "
                "holdings = excluded.holdings, problems = excluded.problems, computed_at = now()",
                [pid, d, snap.nav, snap.cash, snap.securities_value, rets[d],
                 snap.nav / comp.settings.starting_capital - 1, snap.status,
                 json.dumps([_holding_to_json(h) for h in snap.holdings]),
                 json.dumps([_problem_to_json(p) for p in snap.problems])])
            counts["snapshots"] += 1

    # Statistics and leaderboard as of the run date
    for pid in comp.names:
        st = comp.stats(pid, last_day)
        if st is None:
            continue
        conn.execute(
            "insert into public.stats_snapshots (participant_id, as_of, nav, cumulative_return, n_observations, "
            "annual_volatility, sharpe, risk_adjusted_score, max_drawdown, holdings_count, risk_ranking_eligible) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (participant_id, as_of) do update set "
            "nav = excluded.nav, cumulative_return = excluded.cumulative_return, "
            "n_observations = excluded.n_observations, annual_volatility = excluded.annual_volatility, "
            "sharpe = excluded.sharpe, risk_adjusted_score = excluded.risk_adjusted_score, "
            "max_drawdown = excluded.max_drawdown, holdings_count = excluded.holdings_count, "
            "risk_ranking_eligible = excluded.risk_ranking_eligible, computed_at = now()",
            [pid, last_day, st.nav, st.cumulative_return, st.n_observations, st.annual_volatility, st.sharpe,
             st.risk_adjusted_score, st.max_drawdown, st.holdings_count, st.risk_ranking_eligible])
    for r in result.leaderboard:
        conn.execute(
            "insert into public.leaderboard_snapshots (competition_id, as_of, participant_id, display_name, nav, "
            "total_return, annual_volatility, sharpe, risk_adjusted_score, holdings_count, n_observations, "
            "rank_return, rank_risk_adjusted, rank_combined) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "on conflict (competition_id, as_of, participant_id) do update set display_name = excluded.display_name, "
            "nav = excluded.nav, total_return = excluded.total_return, annual_volatility = excluded.annual_volatility, "
            "sharpe = excluded.sharpe, risk_adjusted_score = excluded.risk_adjusted_score, "
            "holdings_count = excluded.holdings_count, n_observations = excluded.n_observations, "
            "rank_return = excluded.rank_return, rank_risk_adjusted = excluded.rank_risk_adjusted, "
            "rank_combined = excluded.rank_combined, computed_at = now()",
            [cid, last_day, r.participant_id, r.name, r.nav, r.total_return, r.annual_volatility, r.sharpe,
             r.risk_adjusted_score, r.holdings_count, r.n_observations, r.rank_return, r.rank_risk_adjusted,
             r.rank_combined])

    # Data exceptions for the admin dashboard (deduplicated while open)
    seen = {}
    for x in result.exceptions:
        if x.kind in STORED_EXCEPTION_KINDS:
            seen[(x.kind, x.security_id or "", x.date, x.participant_id or "")] = x
    for x in seen.values():
        conn.execute(
            "insert into public.data_exceptions (competition_id, kind, security_id, date, participant_id, message) "
            "values (%s,%s,%s,%s,%s,%s) on conflict (coalesce(competition_id::text, ''), kind, coalesce(security_id, ''), "
            "coalesce(date, '1900-01-01'), coalesce(participant_id::text, '')) where status = 'OPEN' "
            "do update set last_seen = now(), occurrences = data_exceptions.occurrences + 1, message = excluded.message",
            [cid, x.kind, x.security_id, x.date, x.participant_id, x.message])
    counts["exceptions"] = len(seen)

    for a in comp.audit:
        conn.execute("insert into public.audit_log (competition_id, actor, action, detail) values (%s,%s,%s,%s)",
                     [cid, "job" if a.actor == "system" else a.actor, a.action,
                      json.dumps({"detail": a.detail, "at": a.at.isoformat()})])
    return counts
