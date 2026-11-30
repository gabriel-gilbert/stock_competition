"""The securities catalog: every stock with a market cap >= USD 1B and every ETF on the supported
exchanges, so students can search and trade them from the website.

  python -m engine.db.catalog refresh    # list the catalog with Yahoo's screener (about 140 requests)
  python -m engine.db.catalog requests   # add the securities organizers approved on the website
  python -m engine.db.catalog all        # both (what the morning job runs)

Rules (decided 2026-11-24):
- Only ever ADDS securities. Nothing is removed or disabled automatically, even if a company falls
  below USD 1B later ("stays tradable"), and an organizer's block is never undone.
- The USD 1B test is done here in USD with the stored ECB rates (Yahoo's own filter is in local
  currency and only used as a loose pre-filter).
- Leveraged and inverse ETFs are stored as LEVERAGED_ETF, so organizers can switch them off in Settings.
- London "0xxx.L" lines (foreign securities on the LSE international order book) are never added: no real
  London close on Yahoo, and almost all are listed on their home market (decided 2026-11-30).
- The snapshot also keeps the average daily traded value in USD (3-month average volume x price x FX):
  buys of securities under the competition's `min_daily_value_usd` are refused (no figure = allowed).
- The quote snapshot (last price, market cap) is for display only. Order fills always use the
  official close, downloaded by market_update for securities someone holds or has ordered.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Optional

import psycopg

from ..calendar import SHANGHAI
from ..providers.yahoo import (EXCHANGE_CURRENCY, YAHOO_EXCHANGE_TO_MIC, CatalogRow, normalize_currency,
                               security_id)
from ..reference import EXCHANGES, is_london_copy
from . import market_update
from .securities import add

MIN_MARKET_CAP_USD = Decimal("1000000000")
PREFILTER_MARGIN = Decimal("0.8")  # Yahoo's pre-filter is loose; the exact USD test is ours


@dataclass
class CatalogReport:
    added: dict[str, int] = field(default_factory=dict)  # per exchange code
    quotes: int = 0
    skipped_small: int = 0
    skipped_no_fx: int = 0
    skipped_london_copies: int = 0
    incomplete: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    requests: int = 0

    def summary(self) -> str:
        return (f"{sum(self.added.values())} new securities, {self.quotes} price snapshots, "
                f"{self.skipped_small} stocks under USD 1B skipped, {len(self.failures)} exchange failures")


def _latest_fx(conn) -> dict[str, Decimal]:
    rows = conn.execute("select distinct on (currency) currency, usd_per_unit from public.fx_rates "
                        "where dataset = 'REAL' order by currency, date desc").fetchall()
    out = {r["currency"]: Decimal(r["usd_per_unit"]) for r in rows}
    out["USD"] = Decimal("1")
    return out


def _kind(row: CatalogRow) -> str:
    if row.quote_type == "ETF":
        return "LEVERAGED_ETF" if row.leveraged else "ETF"
    return "EQUITY"


def refresh(conn: psycopg.Connection, catalog, fx_providers: Optional[dict] = None,
            now: Optional[datetime] = None, codes: Optional[list[str]] = None) -> CatalogReport:
    """List every supported exchange and add what is new. `catalog` is a YahooCatalog (or a fake)."""
    now = now or datetime.now(UTC)
    rep = CatalogReport()
    codes = codes or [c for c in EXCHANGE_CURRENCY if c in YAHOO_EXCHANGE_TO_MIC]

    with conn.transaction():
        for ex in EXCHANGES.values():
            conn.execute("insert into public.exchanges (mic, name, tz, close_time) values (%s,%s,%s,%s) "
                         "on conflict do nothing", [ex.mic, ex.name, ex.tz, ex.close_time])
    if fx_providers:  # make sure every catalog currency has a recent ECB rate for the USD 1B test
        today = now.astimezone(SHANGHAI).date()
        with conn.transaction():
            market_update.update_fx(conn, fx_providers["fx"], fx_providers["fx_fallback"],
                                    set(EXCHANGE_CURRENCY.values()) - {"USD"}, today - timedelta(days=10), today,
                                    market_update.Report())
    fx = _latest_fx(conn)

    for code in codes:
        mic = YAHOO_EXCHANGE_TO_MIC[code]
        local = fx.get(EXCHANGE_CURRENCY[code])
        try:
            rows: list[CatalogRow] = []
            if local:
                stocks, _ = catalog.stocks(code, float(MIN_MARKET_CAP_USD / local * PREFILTER_MARGIN))
                rows += stocks
            else:
                rep.failures.append(f"{code}: no {EXCHANGE_CURRENCY[code]} rate, stocks skipped")
            etfs, total = catalog.etfs(code)
            rows += etfs
            if total and len(etfs) < total * 0.95:
                rep.incomplete.append(f"{code}: {len(etfs)} of {total} ETFs listed")
        except Exception as exc:  # one exchange failing must not stop the others
            rep.failures.append(f"{code}: {type(exc).__name__}: {exc}"[:300])
            continue

        new_secs, quotes = [], []
        for r in rows:
            if is_london_copy(r.symbol, mic):
                rep.skipped_london_copies += 1
                continue
            ccy, divisor = normalize_currency(r.currency)
            rate = fx.get(ccy)
            cap_usd = r.market_cap * rate if (r.market_cap is not None and rate) else None
            if r.quote_type == "EQUITY":
                if cap_usd is None:
                    rep.skipped_no_fx += 1
                    continue
                if cap_usd < MIN_MARKET_CAP_USD:
                    rep.skipped_small += 1
                    continue
            if len(ccy) != 3 or not ccy.isalpha():
                continue
            sid = security_id(mic, r.symbol)
            new_secs.append([sid, r.symbol, mic, ccy, r.name, _kind(r)])
            if r.price is not None and r.price > 0:
                # average daily traded value in USD = shares a day x price x exchange rate
                value = (r.avg_volume * r.price / divisor * rate).quantize(Decimal("1")) \
                    if (r.avg_volume is not None and rate) else None
                quotes.append([sid, cap_usd, r.price / divisor, ccy, r.price_time, value])
        with conn.transaction():
            with conn.cursor() as cur:
                before = conn.execute("select count(*) as n from public.securities where mic = %s", [mic]).fetchone()["n"]
                # ON CONFLICT DO NOTHING: an existing security keeps its eligibility, kind and name
                cur.executemany("insert into public.securities (id, symbol, mic, currency, name, kind, eligible, feed, source) "
                                "values (%s,%s,%s,%s,%s,%s,true,'YAHOO','CATALOG') on conflict do nothing", new_secs)
                after = conn.execute("select count(*) as n from public.securities where mic = %s", [mic]).fetchone()["n"]
                rep.added[code] = after - before
                cur.executemany(
                    "insert into public.security_quotes (security_id, market_cap_usd, last_price, price_currency, price_at, "
                    "avg_daily_value_usd) "
                    "select %s,%s,%s,%s,%s,%s where exists (select 1 from public.securities where id = %s) "
                    "on conflict (security_id) do update set market_cap_usd = excluded.market_cap_usd, "
                    "last_price = excluded.last_price, price_currency = excluded.price_currency, "
                    "price_at = excluded.price_at, avg_daily_value_usd = excluded.avg_daily_value_usd, updated_at = now()",
                    [q + [q[0]] for q in quotes])
                rep.quotes += len(quotes)
    return rep


def process_requests(conn: psycopg.Connection, resolver) -> list[str]:
    """Add the securities organizers approved. Each is checked exactly like an organizer adding it by
    hand (supported exchange, stocks/ETFs only); the result is written back for the student to see."""
    lines = []
    reqs = conn.execute("select * from public.security_requests where status = 'APPROVED' order by id").fetchall()
    for r in reqs:
        msg = add(conn, [r["symbol"]], resolver)[0]
        with conn.transaction():
            if msg.startswith(("ADDED", "UPDATED")):
                sid = msg.split()[1]
                conn.execute("update public.securities set source = 'REQUEST' where id = %s and source = 'CURATED' "
                             "and created_at > now() - interval '1 hour'", [sid])
                conn.execute("update public.security_requests set status = 'ADDED', security_id = %s, processed_at = now() "
                             "where id = %s", [sid, r["id"]])
            else:
                reason = msg.split(":", 1)[1].strip() if ":" in msg else msg
                conn.execute("update public.security_requests set status = 'FAILED', reason = %s, processed_at = now() "
                             "where id = %s", [reason[:300], r["id"]])
        lines.append(msg)
    return lines


def run(conn: psycopg.Connection, what: str = "all", now: Optional[datetime] = None) -> str:
    from ..providers.yahoo import YahooCatalog, YahooProvider

    now = now or datetime.now(UTC)
    lines = []
    with conn.transaction():
        run_id = conn.execute("insert into public.job_runs (job, run_date, status) values ('catalog', %s, 'RUNNING') "
                              "returning id", [now.astimezone(SHANGHAI).date()]).fetchone()["id"]
    detail: dict = {}
    status = "SUCCESS"
    try:
        if what in ("requests", "all"):
            done = process_requests(conn, YahooProvider())
            detail["requests"] = done
            lines.append(f"**Requests:** {len(done)} processed" + "".join(f"\n- {m}" for m in done))
        if what in ("refresh", "all"):
            cat = YahooCatalog()
            rep = refresh(conn, cat, market_update.default_providers(), now)
            detail.update(added=rep.added, quotes=rep.quotes, failures=rep.failures, incomplete=rep.incomplete,
                          requests_to_yahoo=cat.requests)
            lines.append(f"**Catalog:** {rep.summary()} ({cat.requests} requests to Yahoo)")
            lines += [f"- {f}" for f in rep.failures + rep.incomplete]
            if rep.failures and len(rep.failures) >= len(EXCHANGE_CURRENCY) // 2:
                status = "FAILED"
            for f in rep.failures:
                with conn.transaction():
                    market_update.add_exception(conn, market_update.Report(), "CATALOG_FAILED", f[:500], None,
                                                now.astimezone(SHANGHAI).date())
    except Exception as exc:
        status, detail["error"] = "FAILED", f"{type(exc).__name__}: {exc}"[:2000]
        lines.append(f"**Catalog FAILED:** {exc}")
    with conn.transaction():
        conn.execute("update public.job_runs set status = %s, finished_at = now(), detail = %s where id = %s",
                     [status, json.dumps(detail, default=str), run_id])
    return "\n".join(lines)


def main(argv=None) -> int:
    from .connection import connect

    ap = argparse.ArgumentParser(description="Refresh the securities catalog and process approved requests")
    ap.add_argument("what", choices=["refresh", "requests", "all"], nargs="?", default="all")
    args = ap.parse_args(argv)
    with connect() as conn:
        text = run(conn, args.what)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
