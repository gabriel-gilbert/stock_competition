"""Daily market-data update: prices, dividends, splits, FX, risk-free rate, exchange calendars.

  python -m engine.db.market_update                 # normal daily run
  python -m engine.db.market_update --since 2026-01-01   # backfill history (new competition)

Rules:
- Only securities with feed = 'YAHOO' are fetched. Demo ('SYNTHETIC') and test ('TEST') securities are
  never touched, even when their ticker happens to exist on Yahoo.
- Each security is saved in its own transaction: one bad symbol never blocks the others.
- Nothing is invented. Missing or suspicious data becomes a data exception for the admins.
- A provider correction to an already stored close of up to 10 % is applied (the old value is
  kept in price_revisions) and a recompute is requested. Bigger changes are NOT applied
  automatically: an admin must check them.
- `price_fetch_status.fetched_through` only advances over days where every expected session
  (per the exchange calendar) has a final close, so orders never skip a close that is missing.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

import psycopg

from ..calendar import SHANGHAI, UTC
from ..corporate_actions import check_adjusted_close
from ..marketdata import MarketData
from ..models import Exchange, Security, SecurityKind
from ..providers.calendars import calendar_info, fetched_through
from ..providers.yahoo import FINAL_AFTER
from ..reference import EXCHANGES
from .connection import connect

OVERLAP_DAYS = 10  # re-check recent days to catch late corrections
MAX_AUTO_REVISION = Decimal("0.10")
SUSPICIOUS_MOVE = Decimal("0.40")
GAP_GRACE_DAYS = 4  # calendar days before a never-delivered session is accepted as a gap
SYSTEM_RECOMPUTE_REASON = "provider corrected a stored price"


@dataclass
class Report:
    securities: int = 0
    bars_inserted: int = 0
    bars_revised: int = 0
    actions_inserted: int = 0
    fx_inserted: int = 0
    rf_inserted: int = 0
    failures: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (f"{self.securities} securities, {self.bars_inserted} new closes, {self.bars_revised} corrections, "
                f"{self.actions_inserted} dividends/splits, {self.fx_inserted} FX rates, {self.rf_inserted} risk-free rates, "
                f"{len(self.failures)} failures, {len(self.exceptions)} data issues")


def add_exception(conn, report: Report, kind: str, message: str, security_id=None, d=None) -> None:
    report.exceptions.append(f"{kind} {security_id or ''} {d or ''}: {message}")
    conn.execute(
        "insert into public.data_exceptions (competition_id, kind, security_id, date, message) values (null,%s,%s,%s,%s) "
        "on conflict (coalesce(competition_id::text, ''), kind, coalesce(security_id, ''), coalesce(date, '1900-01-01'), "
        "coalesce(participant_id::text, '')) where status = 'OPEN' "
        "do update set last_seen = now(), occurrences = data_exceptions.occurrences + 1, message = excluded.message",
        [kind, security_id, d, message])


def active_securities(conn, only: Optional[list[str]] = None) -> list[Security]:
    """Real securities whose full price history is needed: someone holds them or has an open order.
    (The catalog can hold thousands of securities; their recent price comes from the daily catalog
    snapshot instead. A newly ordered security is backfilled from default_since() on the next run.)"""
    rows = conn.execute(
        "select s.* from public.securities s where s.feed = 'YAHOO' and ("
        " exists (select 1 from public.positions p where p.security_id = s.id and p.shares > 0)"
        " or exists (select 1 from public.orders o where o.security_id = s.id and o.status = 'ACCEPTED'))"
        " order by s.id").fetchall()
    secs = [Security(r["id"], r["symbol"], r["mic"], r["currency"], r["name"], SecurityKind(r["kind"]), r["eligible"])
            for r in rows]
    return [s for s in secs if only is None or s.id in only or s.symbol in only]


def default_since(conn, today: date) -> date:
    """History needed: from 15 days before the earliest competition start (or 30 days back)."""
    r = conn.execute("select min(launch_date) as d from public.current_settings").fetchone()
    start = r["d"] - timedelta(days=18) if r and r["d"] else today - timedelta(days=30)
    return min(start, today - timedelta(days=30))


def update_calendars(conn, mics: set[str], start: date, end: date) -> dict:
    infos = {}
    for mic in mics:
        ex = EXCHANGES.get(mic)
        if ex is None:
            continue
        info = calendar_info(mic, ex.tz, ex.close_time, start, end)
        infos[mic] = info
        for d in info.holidays:
            conn.execute("insert into public.exchange_holidays values (%s,%s) on conflict do nothing", [mic, d])
        for d, t in info.early_closes.items():
            conn.execute("insert into public.exchange_early_closes values (%s,%s,%s) on conflict (mic, date) "
                         "do update set close_time = excluded.close_time", [mic, d, t])
    return infos


def update_security(conn, provider, sec: Security, exchange: Exchange, cal, start: date, today: date,
                    now: datetime, report: Report, backfill: bool = False,
                    pending_status: Optional[dict] = None) -> None:
    pending_status = {} if pending_status is None else pending_status
    status = conn.execute("select * from public.price_fetch_status where security_id = %s", [sec.id]).fetchone()
    previous = status["fetched_through"] if status else None
    # normal run: re-check the last OVERLAP_DAYS; new security or explicit backfill: from `start`
    window_start = previous - timedelta(days=OVERLAP_DAYS) if previous and not backfill else start
    res = provider.fetch(sec, exchange, window_start, today, now)
    if res.error:
        conn.execute("insert into public.price_fetch_status (security_id, last_attempt_at, last_error) values (%s, now(), %s) "
                     "on conflict (security_id) do update set last_attempt_at = now(), last_error = excluded.last_error",
                     [sec.id, res.error])
        add_exception(conn, report, "FETCH_FAILED", res.error, sec.id, today)
        report.failures.append(f"{sec.symbol}: {res.error}")
        return
    if res.currency and res.currency != sec.currency:
        add_exception(conn, report, "CURRENCY_MISMATCH",
                      f"provider says {res.currency}, database says {sec.currency}: not stored", sec.id, today)
        return
    for p in res.problems:
        add_exception(conn, report, "BAD_PRICE_ROW", p, sec.id)

    stored = {r["date"]: r for r in conn.execute(
        "select date, close, adj_close from public.prices where security_id = %s and date >= %s", [sec.id, window_start])}
    revised_from = None
    for b in res.bars:
        old = stored.get(b.date)
        if old is None:
            conn.execute("insert into public.prices (security_id, date, close, adj_close, source) values (%s,%s,%s,%s,%s)",
                         [sec.id, b.date, b.close, b.adj_close, b.source])
            report.bars_inserted += 1
        elif old["close"] != b.close:
            change = abs(b.close / old["close"] - 1)
            if change > MAX_AUTO_REVISION:
                add_exception(conn, report, "LARGE_REVISION",
                              f"provider now says {b.close} instead of {old['close']} ({change:.1%}); not applied - please check",
                              sec.id, b.date)
                continue
            conn.execute("update public.prices set close = %s, adj_close = %s, source = %s, fetched_at = now() "
                         "where security_id = %s and date = %s", [b.close, b.adj_close, b.source + "-CORRECTED", sec.id, b.date])
            report.bars_revised += 1
            revised_from = b.date if revised_from is None else min(revised_from, b.date)
        elif old["adj_close"] != b.adj_close:  # adjusted close changes after every dividend: cross-check input only
            conn.execute("update public.prices set adj_close = %s where security_id = %s and date = %s",
                         [b.adj_close, sec.id, b.date])

    stored_actions = {r["id"]: r for r in conn.execute(
        "select * from public.corporate_actions where security_id = %s", [sec.id])}
    for a in res.actions:
        old = stored_actions.get(a.id)
        if old is None:
            conn.execute("insert into public.corporate_actions (id, security_id, kind, ex_date, amount, currency, ratio, source) "
                         "values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
                         [a.id, a.security_id, a.kind.value, a.ex_date, a.amount, a.currency, a.ratio, a.source])
            report.actions_inserted += 1
        elif (old["amount"], old["ratio"]) != (a.amount, a.ratio):
            add_exception(conn, report, "ACTION_REVISED",
                          f"provider changed {a.kind.value} on {a.ex_date}: {old['amount'] or old['ratio']} -> "
                          f"{a.amount or a.ratio}; the stored value was kept - please check", sec.id, a.ex_date)

    # sanity checks on the closes we now have
    closes = sorted(((r["date"], r["close"]) for r in conn.execute(
        "select date, close from public.prices where security_id = %s and date >= %s order by date",
        [sec.id, window_start - timedelta(days=7)])), key=lambda x: x[0])
    split_days = {a.ex_date for a in res.actions if a.kind.value == "SPLIT"} | {
        r["ex_date"] for r in stored_actions.values() if r["kind"] == "SPLIT"}
    for (d0, c0), (d1, c1) in zip(closes, closes[1:]):
        if d1 >= window_start and d1 not in split_days and abs(c1 / c0 - 1) > SUSPICIOUS_MOVE:
            add_exception(conn, report, "SUSPICIOUS_MOVE", f"close moved {c1 / c0 - 1:+.1%} from {d0} to {d1}", sec.id, d1)
    if len(res.bars) >= 2:
        m = MarketData([exchange], [sec], res.bars, actions=res.actions)
        for x in check_adjusted_close(m, sec.id, res.bars[0].date, res.bars[-1].date, Decimal("0.01")):
            add_exception(conn, report, x.kind, x.message, sec.id, x.date)

    pending_status[sec.id] = (previous, window_start)

    if revised_from is not None:
        for c in conn.execute("select id from public.competitions"):
            conn.execute("insert into public.recompute_requests (competition_id, from_date, reason, requested_by) "
                         "values (%s,%s,%s,null)", [c["id"], revised_from, f"{SYSTEM_RECOMPUTE_REASON}: {sec.id}"])


def finalize_status(conn, sec: Security, exchange: Exchange, cal, previous: Optional[date], window_start: date,
                    today: date, now: datetime, report: Report, same_exchange: list[str]) -> None:
    """Advance fetched_through, after accepting old gaps (sessions the provider never delivered)."""
    have = {r["date"] for r in conn.execute("select date from public.prices where security_id = %s and date >= %s",
                                            [sec.id, window_start - timedelta(days=7)])}
    final = lambda d: exchange.close_datetime(d) + FINAL_AFTER <= now
    accepted = {r["date"] for r in conn.execute(
        "select date from public.exchange_holidays where mic = %s and source = 'INFERRED' "
        "union select date from public.security_no_trade_days where security_id = %s", [sec.mic, sec.id])}
    last_bar = max(have) if have else None
    begin = (previous + timedelta(days=1)) if previous else window_start
    for d in sorted(cal.sessions if cal.known else []):
        if d < begin or d > today or d in have or d in accepted or not final(d):
            continue
        if last_bar is None or last_bar <= d or (today - d).days < GAP_GRACE_DAYS:
            add_exception(conn, report, "MISSING_PRICE", f"no close yet for session {d}; orders wait", sec.id, d)
            continue
        others_have = conn.execute("select count(*) as n from public.prices where date = %s and security_id = any(%s)",
                                   [d, same_exchange]).fetchone()["n"] if same_exchange else 0
        if len(same_exchange) >= 1 and others_have == 0:
            conn.execute("insert into public.exchange_holidays (mic, date, source) values (%s,%s,'INFERRED') "
                         "on conflict do nothing", [sec.mic, d])
            add_exception(conn, report, "INFERRED_HOLIDAY",
                          f"no security on {sec.mic} has a close for {d}: treated as an exchange holiday - please confirm",
                          sec.id, d)
        else:
            conn.execute("insert into public.security_no_trade_days (security_id, date, reason) values (%s,%s,%s) "
                         "on conflict do nothing", [sec.id, d, "provider delivered no close (suspension or data gap)"])
            add_exception(conn, report, "MISSING_PRICE",
                          f"no close for {d} although the exchange traded: last close carried forward - please check",
                          sec.id, d)
        accepted.add(d)
    effective = cal
    if cal.known:
        from ..providers.calendars import CalendarInfo

        effective = CalendarInfo(cal.sessions - accepted, cal.holidays | accepted, cal.early_closes)
    through = fetched_through(effective, have, begin, today, final, previous)
    conn.execute(
        "insert into public.price_fetch_status (security_id, fetched_through, last_attempt_at, last_error) "
        "values (%s,%s,now(),null) on conflict (security_id) do update set fetched_through = excluded.fetched_through, "
        "last_attempt_at = now(), last_error = null", [sec.id, through])


def update_fx(conn, fx_provider, fallback, currencies: set[str], start: date, today: date, report: Report) -> None:
    if not currencies:
        return
    last = {r["currency"]: r["d"] for r in conn.execute(
        "select currency, max(date) as d from public.fx_rates where dataset = 'REAL' group by currency")}
    begin = min((last[c] - timedelta(days=OVERLAP_DAYS)) if c in last else start for c in currencies)
    try:
        supported = fx_provider.supported()
    except Exception as exc:
        supported = set()
        add_exception(conn, report, "FETCH_FAILED", f"ECB currency list: {exc}"[:500], None, today)
    rates, missing = [], set()
    ecb = sorted(c for c in currencies if c in supported)
    try:
        rates += fx_provider.fetch_fx(ecb, begin, today)
    except Exception as exc:
        add_exception(conn, report, "FETCH_FAILED", f"ECB FX: {exc}"[:500], None, today)
        missing |= set(ecb)
    missing |= set(currencies) - set(ecb)
    for ccy in sorted(missing):
        try:
            rates += fallback.fetch_fx(ccy, begin, today)
        except Exception as exc:
            add_exception(conn, report, "FETCH_FAILED", f"FX {ccy}: {exc}"[:500], None, today)
    # Sources may return days before the requested start: Frankfurter answers a range that starts on a
    # weekend with the previous business day's rate. Compare against everything from the earliest day returned.
    earliest = min([begin] + [r.date for r in rates])
    stored = {(r["currency"], r["date"]): r["usd_per_unit"] for r in conn.execute(
        "select currency, date, usd_per_unit from public.fx_rates where dataset = 'REAL' and date >= %s", [earliest])}
    for r in rates:
        old = stored.get((r.currency, r.date))
        if old is None:
            conn.execute("insert into public.fx_rates (currency, date, usd_per_unit, source) values (%s,%s,%s,%s)",
                         [r.currency, r.date, r.usd_per_unit, r.source])
            report.fx_inserted += 1
        elif old != r.usd_per_unit and abs(r.usd_per_unit / old - 1) > Decimal("0.000001"):
            add_exception(conn, report, "FX_REVISED", f"{r.source} changed {r.currency} on {r.date}: {old} -> "
                          f"{r.usd_per_unit}; the stored value was kept", None, r.date)
    for ccy in currencies:
        got = [r.date for r in rates if r.currency == ccy] + ([last[ccy]] if ccy in last else [])
        if not got or (today - max(got)).days > 5:
            add_exception(conn, report, "STALE_FX", f"no {ccy} rate for more than 5 days", None, today)


def update_risk_free(conn, provider, start: date, today: date, report: Report) -> None:
    last = conn.execute("select max(date) as d from public.risk_free_rates where dataset = 'REAL'").fetchone()["d"]
    begin = (last - timedelta(days=OVERLAP_DAYS)) if last else start
    try:
        rates = provider.fetch_risk_free(begin, today)
    except Exception as exc:
        add_exception(conn, report, "FETCH_FAILED", f"risk-free rate: {exc}"[:500], None, today)
        return
    for r in rates:
        cur = conn.execute("insert into public.risk_free_rates (date, annual_rate, source) values (%s,%s,%s) "
                           "on conflict (dataset, date) do nothing", [r.date, r.annual_rate, r.source])
        report.rf_inserted += cur.rowcount


def run_update(conn: psycopg.Connection, providers: dict, now: Optional[datetime] = None,
               since: Optional[date] = None, only: Optional[list[str]] = None) -> Report:
    now = now or datetime.now(UTC)
    today = now.astimezone(SHANGHAI).date()
    report = Report()
    with conn.transaction():
        run_id = conn.execute("insert into public.job_runs (job, run_date, status) values ('market_data', %s, 'RUNNING') "
                              "returning id", [today]).fetchone()["id"]
        start = since or default_since(conn, today)
        secs = active_securities(conn, only)
        for mic in {s.mic for s in secs}:
            ex = EXCHANGES[mic]
            conn.execute("insert into public.exchanges (mic, name, tz, close_time) values (%s,%s,%s,%s) on conflict do nothing",
                         [ex.mic, ex.name, ex.tz, ex.close_time])
        cals = update_calendars(conn, {s.mic for s in secs}, start - timedelta(days=30), today + timedelta(days=370))
    report.securities = len(secs)
    pending: dict = {}
    for sec in secs:  # pass 1: download and store
        ex = EXCHANGES[sec.mic]
        try:
            with conn.transaction():
                update_security(conn, providers["prices"], sec, ex, cals[sec.mic], start, today, now, report,
                                backfill=since is not None, pending_status=pending)
        except Exception as exc:  # unexpected error for one security: record it, continue with the rest
            report.failures.append(f"{sec.symbol}: {type(exc).__name__}: {exc}")
            with conn.transaction():
                add_exception(conn, report, "UPDATE_FAILED", f"{type(exc).__name__}: {exc}"[:500], sec.id, today)
    for sec in secs:  # pass 2: with everything stored, decide gaps and how far data is complete
        if sec.id not in pending:
            continue
        previous, window_start = pending[sec.id]
        peers = [s.id for s in secs if s.mic == sec.mic and s.id != sec.id]
        with conn.transaction():
            finalize_status(conn, sec, EXCHANGES[sec.mic], cals[sec.mic], previous, window_start, today, now,
                            report, peers)
    with conn.transaction():
        currencies = {s.currency for s in secs if s.currency != "USD"}
        update_fx(conn, providers["fx"], providers["fx_fallback"], currencies, start, today, report)
    with conn.transaction():
        update_risk_free(conn, providers["risk_free"], start, today, report)
    with conn.transaction():
        conn.execute("update public.job_runs set status = %s, finished_at = now(), detail = %s where id = %s",
                     ["FAILED" if report.failures and len(report.failures) == len(secs) else "SUCCESS",
                      json.dumps({"summary": report.summary(), "failures": report.failures[:50],
                                  "exceptions": report.exceptions[:100]}), run_id])
    return report


def default_providers() -> dict:
    from ..providers.rates import EcbFxProvider, TreasuryRiskFreeProvider
    from ..providers.yahoo import YahooFxProvider, YahooProvider

    return {"prices": YahooProvider(), "fx": EcbFxProvider(), "fx_fallback": YahooFxProvider(),
            "risk_free": TreasuryRiskFreeProvider()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fetch real market data")
    ap.add_argument("--since", type=date.fromisoformat, help="backfill from this date")
    ap.add_argument("--only", nargs="*", help="only these symbols or ids")
    args = ap.parse_args(argv)
    with connect() as conn:
        report = run_update(conn, default_providers(), since=args.since, only=args.only)
    print(report.summary())
    for line in report.failures[:20]:
        print("  FAILED", line, file=sys.stderr)
    for line in report.exceptions[:30]:
        print("  ISSUE ", line)
    return 1 if report.securities and len(report.failures) == report.securities else 0


if __name__ == "__main__":
    raise SystemExit(main())
