"""Add a LOCAL "practice" competition on REAL market data, open for trading right now.

  python -m engine.db.seed_demo        # first (creates the login accounts)
  python -m engine.db.seed_practice    # needs internet: downloads real prices from Yahoo/ECB/Treasury

Why: the demo competition is finished history (Jan-Apr 2026), so nobody can place an order in it.
Here the demo students already hold real stocks: their first orders were placed on the launch Monday
morning and filled at that day's closes, like any order (there is no separate initial portfolio).
It uses the default rules of a new competition: trading any time, every order at its market's
next close, fractional shares, 0.05% fee capped at USD 10. Click "Buy" on the website, then run
`python -m engine.db.intraday` about an hour after that market's close and watch the order execute.
Everything goes through the same secure database functions the website uses.
It refuses to run against anything but a local database.
"""
from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

import psycopg

from ..calendar import SHANGHAI
from .connection import connect, database_url, is_local
from .jobs import previous_trading_day, run_job
from .market_update import default_providers, run_update
from .benchmarks import add_benchmarks
from .securities import add
from .seed_demo import acting_as

SLUG = "practice"
NAME = "Practice competition (real prices, local only)"
INVITE_CODE = "PRACTICE-LOCAL"
SYMBOLS = ["AAPL", "MSFT", "NVDA", "SPY", "VEA", "005930.KS", "MC.PA", "7203.T", "2330.TW"]
# Each demo student's first buys on launch morning (symbol, share of the starting capital)
PORTFOLIOS = {
    "alice": [("AAPL", "0.30"), ("NVDA", "0.30"), ("SPY", "0.30")],
    "ben": [("MSFT", "0.25"), ("005930.KS", "0.25"), ("MC.PA", "0.25"), ("VEA", "0.20")],
    "chen": [("NVDA", "0.40"), ("2330.TW", "0.40"), ("7203.T", "0.15")],
    "divya": [("AAPL", "0.50"), ("MSFT", "0.45")],
}
NAMES = {"alice": "Alice", "ben": "Ben", "chen": "Chen", "divya": "Divya"}


def user_id(conn, handle: str) -> str:
    row = conn.execute("select id from auth.users where email = %s", [f"{handle}@demo.local"]).fetchone()
    if not row:
        raise SystemExit("Demo accounts missing: run `python -m engine.db.seed_demo` first.")
    return str(row["id"])


def seed(conn: psycopg.Connection, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    if conn.execute("select 1 from public.competitions where slug = %s", [SLUG]).fetchone():
        raise SystemExit("Practice competition already exists. Run `supabase db reset` for a fresh start.")
    users = {h: user_id(conn, h) for h in [*NAMES, "admin1", "admin2"]}

    # 1. real securities and their price history (about 6 weeks)
    from ..providers.yahoo import YahooProvider
    for m in add(conn, SYMBOLS, YahooProvider()):
        print(" ", m)
    ids = {r["symbol"]: r["id"] for r in conn.execute(
        "select id, symbol from public.securities where feed = 'YAHOO' and symbol = any(%s)", [SYMBOLS])}
    today = now.astimezone(SHANGHAI).date()
    launch = today - timedelta(days=today.weekday() + 21)        # the Monday three weeks ago

    # 2. the competition: launched three weeks ago, default rules (continuous trading)
    deadline = datetime.combine(launch, datetime.min.time(), SHANGHAI)   # trading starts Monday 00:00 Beijing
    with conn.transaction():
        cid = str(conn.execute("insert into public.competitions (slug, name, dataset) values (%s,%s,'REAL') returning id",
                               [SLUG, NAME]).fetchone()["id"])
        conn.execute("insert into public.competition_settings (competition_id, version, launch_date, initial_deadline, "
                     "initial_price_mode) values (%s, 1, %s, %s, 'NEXT_CLOSE')", [cid, launch, deadline])
        for h in ("admin1", "admin2"):
            conn.execute("insert into public.competition_admins (competition_id, user_id) values (%s,%s)", [cid, users[h]])

    # 3. invite -> join -> approve, through the secure functions
    with acting_as(conn, users["admin1"]):
        conn.execute("select public.admin_create_invite(%s, %s, %s)", [cid, INVITE_CODE, 60])
    for h, name in NAMES.items():
        with acting_as(conn, users[h]):
            pid = conn.execute("select (public.join_competition(%s, %s)).id as id", [INVITE_CODE, name]).fetchone()["id"]
        with acting_as(conn, users["admin1"]):
            conn.execute("select public.admin_approve_participant(%s)", [pid])

    # 4. the market benchmarks (S&P 500, Nasdaq 100, ...), each holding its index ETF from launch day
    for line in add_benchmarks(conn, cid, resolver=YahooProvider()):
        print(" ", line)

    # 5. first orders, placed on launch morning (09:00 Beijing): normal orders at each market's next close
    submitted = deadline + timedelta(hours=9)
    for h, alloc in PORTFOLIOS.items():
        with acting_as(conn, users[h]):
            for s, w in alloc:
                if s in ids:
                    conn.execute("select private.submit_order_at(%s::uuid, %s::text, 'BUY', %s::numeric, null::numeric, false, null::text, 'CONTINUOUS', %s::timestamptz)",
                                 [cid, ids[s], round(1_000_000 * float(w), 2), submitted])

    # 6. real prices for everything held or ordered (only those are downloaded), then value every
    #    trading day since launch, like the morning job does
    print(f"Downloading real prices since {launch - timedelta(days=14)} (needs internet)...")
    report = run_update(conn, default_providers(), now=now, since=launch - timedelta(days=14))
    print(" ", report.summary())
    last = previous_trading_day(now)
    d = launch
    while d <= last:
        if d.weekday() < 5:
            run_job(conn, cid, d, now)
        d += timedelta(days=1)
    return cid


def main() -> int:
    if not is_local(database_url()):
        print("Refusing: seed_practice only runs against a LOCAL database.")
        return 1
    with connect() as conn:
        seed(conn)
    print(f"Practice competition ready. Invite code {INVITE_CODE}. Trading is open: orders fill at the next close.")
    print("Log in as alice@demo.local and switch to it with the competition picker at the top.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
