"""Market benchmarks: system participants that put the whole starting capital into one index ETF.

They are valued every day like a student, shown as unranked rows on the leaderboard and as lines on
the charts, and never take part in the ranking.

  python -m engine.db.benchmarks add --competition trial-2026            # add every missing benchmark
  python -m engine.db.benchmarks add --competition trial-2026 --only "Nasdaq 100"

Each benchmark buys at the same moment as the original S&P 500 benchmark: an initial order submitted
one second before trading starts, so all of them start from the same close. Running it twice adds nothing.
Uses DATABASE_URL (from .env locally, or the environment).
"""
from __future__ import annotations

import argparse
import sys
from datetime import timedelta

import psycopg

from .securities import add

# (name shown on the website, Yahoo symbol of the ETF that tracks it)
BENCHMARKS: list[tuple[str, str]] = [
    ("S&P 500", "SPY"),
    ("Nasdaq 100", "QQQ"),
    ("MSCI World", "URTH"),
    ("CSI 300", "510300.SS"),
    ("Hang Seng", "2800.HK"),
    ("MSCI Emerging Markets", "EEM"),
    ("Euro Stoxx 50", "FEZ"),
    ("ASX 200", "STW.AX"),
]
SUFFIX = " benchmark"  # stored name: "Nasdaq 100 benchmark" (the website shows "Nasdaq 100")


def _security_id(conn, symbol: str):
    row = conn.execute("select id from public.securities where symbol = %s and feed = 'YAHOO' "
                       "order by (source = 'CATALOG') limit 1", [symbol]).fetchone()
    return row["id"] if row else None


def add_benchmarks(conn: psycopg.Connection, competition_id: str, only: list[str] | None = None,
                   resolver=None) -> list[str]:
    """Add the benchmarks this competition doesn't have yet. Returns what it did, one line each."""
    wanted = [(n, s) for n, s in BENCHMARKS if not only or n in only]
    unknown = set(only or []) - {n for n, _ in BENCHMARKS}
    if unknown:
        raise SystemExit(f"Unknown benchmark(s): {', '.join(sorted(unknown))}. Choose from: "
                         + ", ".join(n for n, _ in BENCHMARKS))
    s = conn.execute("select * from public.current_settings where competition_id = %s", [competition_id]).fetchone()
    if s is None:
        raise SystemExit("Unknown competition.")
    have = {r["display_name"] for r in conn.execute(
        "select display_name from public.participants where competition_id = %s and is_benchmark", [competition_id])}
    log = []
    for name, symbol in wanted:
        if name + SUFFIX in have:
            log.append(f"{name}: already there")
            continue
        sid = _security_id(conn, symbol)
        if sid is None:
            if resolver is None:
                from ..providers.yahoo import YahooProvider
                resolver = YahooProvider()
            log += add(conn, [symbol + ":ETF"], resolver)  # all benchmarks are index ETFs
            sid = _security_id(conn, symbol)
            if sid is None:
                log.append(f"{name}: SKIPPED, could not add {symbol} (no internet?)")
                continue
        with conn.transaction():
            bid = str(conn.execute(
                "insert into public.participants (competition_id, display_name, status, is_benchmark, approved_at) "
                "values (%s, %s, 'APPROVED', true, now()) returning id", [competition_id, name + SUFFIX]).fetchone()["id"])
            conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                         "cash_delta_usd, note) select %s, 'INITIAL_CAPITAL', 'capital', private.inception_date(s), "
                         "private.capital_timestamp(private.inception_date(s)), s.starting_capital, 'starting capital' "
                         "from public.competition_settings s where s.competition_id = %s order by version desc limit 1",
                         [bid, competition_id])
            conn.execute("insert into public.orders (competition_id, participant_id, security_id, side, kind, amount_usd, "
                         "status, submitted_at) values (%s, %s, %s, 'BUY', 'INITIAL', %s, 'ACCEPTED', %s)",
                         [competition_id, bid, sid, s["starting_capital"], s["initial_deadline"] - timedelta(seconds=1)])
        log.append(f"{name}: added ({sid})")
    return log


def main(argv=None) -> int:
    from .connection import connect

    ap = argparse.ArgumentParser(description="Add market benchmarks to a competition")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--competition", required=True, help="the competition's slug, e.g. trial-2026")
    a.add_argument("--only", action="append", help="one benchmark name (repeat); default: all missing ones")
    args = ap.parse_args(argv)
    with connect() as conn:
        row = conn.execute("select id from public.competitions where slug = %s", [args.competition]).fetchone()
        if row is None:
            raise SystemExit(f"No competition with slug '{args.competition}'.")
        for line in add_benchmarks(conn, str(row["id"]), args.only):
            print(line)
    print("Their prices are downloaded and valued by the next morning job (or run `python -m engine.db.daily`).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
