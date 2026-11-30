"""Fill the LOCAL database with the demo competition (SYNTHETIC data, not real prices).

  supabase db reset            # start from an empty database
  python -m engine.db.seed_demo

What it does (and why it is a good end-to-end test):
1. Loads the SYNTHETIC market data and creates the demo competition, windows and admins.
2. Creates real local login accounts: admin1/admin2@demo.local and alice/ben/chen/divya@demo.local
   (password: demo-password-123, local only).
3. Every student joins with the invite code, an admin approves them, and each student submits their
   own initial portfolio and window orders THROUGH THE SECURE DATABASE FUNCTIONS, acting as that user.
4. Runs the daily job for every demo day, exactly like the scheduled job will.
It refuses to run against anything but a local database.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal

import psycopg

from .. import demo
from ..models import OrderKind
from ..providers.synthetic import build_synthetic_market
from ..reference import EXCHANGES
from .connection import connect, database_url, is_local, setting
from .jobs import run_job

DEMO_SLUG = "demo"
DEMO_PASSWORD = "demo-password-123"
INVITE_CODE = "DEMO-2026"
ADMINS = [("admin1", "Organizer One"), ("admin2", "Organizer Two")]


@contextmanager
def acting_as(conn: psycopg.Connection, user_id: str):
    """Run the block as if `user_id` were logged in (auth.uid() returns this id)."""
    with conn.transaction():
        conn.execute("select set_config('request.jwt.claims', %s, true)",
                     [json.dumps({"sub": str(user_id), "role": "authenticated"})])
        yield


def create_auth_user(email: str, password: str, name: str) -> str:
    """Create (or find) a login account through the local Supabase Auth admin API."""
    url = setting("SUPABASE_URL", "http://127.0.0.1:54321")
    key = setting("SUPABASE_SERVICE_ROLE_KEY")
    if not key:
        raise SystemExit("SUPABASE_SERVICE_ROLE_KEY missing: run `python -m engine.db.local_env` first")
    body = json.dumps({"email": email, "password": password, "email_confirm": True,
                       "user_metadata": {"display_name": name}}).encode()
    req = urllib.request.Request(f"{url}/auth/v1/admin/users", data=body, method="POST",
                                 headers={"apikey": key, "Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            return json.load(resp)["id"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Could not create {email}: {e.code} {e.read().decode()[:200]}")


def seed(conn: psycopg.Connection) -> str:
    if conn.execute("select 1 from public.competitions where slug = %s", [DEMO_SLUG]).fetchone():
        raise SystemExit("Demo already seeded. Run `supabase db reset` first for a fresh start.")
    market = build_synthetic_market(demo.DATA_START, demo.END)
    s = demo.demo_settings()

    with conn.transaction():
        for e in EXCHANGES.values():
            conn.execute("insert into public.exchanges (mic, name, tz, close_time) values (%s,%s,%s,%s) "
                         "on conflict do nothing", [e.mic, e.name, e.tz, e.close_time])
        for sec in market.securities.values():
            conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind, eligible, feed) "
                         "values (%s,%s,%s,%s,%s,%s,%s,'SYNTHETIC')",
                         [sec.id, sec.symbol, sec.mic, sec.currency, sec.name, sec.kind.value, sec.eligible])
        with conn.cursor() as cur:
            cur.executemany("insert into public.prices (security_id, date, close, adj_close, source) values (%s,%s,%s,%s,%s)",
                            [[b.security_id, b.date, b.close, b.adj_close, b.source]
                             for sid in market.securities for b in market.bars(sid)])
            cur.executemany("insert into public.fx_rates (dataset, currency, date, usd_per_unit, source) values ('SYNTHETIC',%s,%s,%s,%s)",
                            [[r.currency, r.date, r.usd_per_unit, r.source]
                             for ccy in market._fx for r in market._fx[ccy]])  # noqa: SLF001
            cur.executemany("insert into public.risk_free_rates (dataset, date, annual_rate, source) values ('SYNTHETIC',%s,%s,%s)",
                            [[r.date, r.annual_rate, r.source] for r in market._rf])  # noqa: SLF001
            cur.executemany("insert into public.corporate_actions (id, security_id, kind, ex_date, amount, currency, ratio, source) "
                            "values (%s,%s,%s,%s,%s,%s,%s,%s)",
                            [[a.id, a.security_id, a.kind.value, a.ex_date, a.amount, a.currency, a.ratio, a.source]
                             for sid in market.securities for a in market.actions_for(sid)])
            cur.executemany("insert into public.price_fetch_status (security_id, fetched_through) values (%s,%s)",
                            [[sid, d] for sid, d in market.fetched_through.items()])

        cid = str(conn.execute("insert into public.competitions (slug, name, dataset) values (%s, %s, 'SYNTHETIC') returning id",
                               [DEMO_SLUG, "EMF Global Investment Challenge (DEMO, synthetic data)"]).fetchone()["id"])
        conn.execute(
            # The demo is the original monthly-window game: say so explicitly (new competitions default
            # to continuous trading with fractional shares and a capped fee).
            "insert into public.competition_settings (competition_id, version, launch_date, initial_deadline, end_date, "
            "starting_capital, max_holdings, min_risk_observations, trading_mode, fractional_shares, "
            "transaction_cost_bps, transaction_cost_cap_usd, initial_price_mode, min_daily_value_usd, dividend_tax_rate) "
            "values (%s, 1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [cid, s.launch_date, s.initial_deadline, s.end_date, s.starting_capital, s.max_holdings,
             s.min_risk_observations, s.trading_mode.value, s.fractional_shares, s.transaction_cost_bps,
             s.transaction_cost_cap_usd, s.initial_price_mode.value, s.min_daily_value_usd, s.dividend_tax_rate])
        window_ids = {}
        for w in demo.WINDOWS:  # historical windows are inserted directly (admins can only create future ones)
            window_ids[w.id] = str(conn.execute(
                "insert into public.trading_windows (competition_id, label, opens_at, closes_at, designated_date) "
                "values (%s,%s,%s,%s,%s) returning id", [cid, w.id, w.opens_at, w.closes_at, w.designated_date]
            ).fetchone()["id"])

    # login accounts
    users = {}
    for handle, name in ADMINS + demo.PARTICIPANTS:
        users[handle] = create_auth_user(f"{handle}@demo.local", DEMO_PASSWORD, name)
    with conn.transaction():
        for handle, _ in ADMINS:
            conn.execute("insert into public.competition_admins (competition_id, user_id) values (%s,%s)",
                         [cid, users[handle]])

    # invite -> join -> approve, all through the secure functions
    with acting_as(conn, users["admin1"]):
        conn.execute("select public.admin_create_invite(%s, %s, %s)", [cid, INVITE_CODE, 60])
    part_ids = {}
    for handle, name in demo.PARTICIPANTS:
        with acting_as(conn, users[handle]):
            part_ids[handle] = str(conn.execute("select (public.join_competition(%s, %s)).id as id",
                                                [INVITE_CODE, name]).fetchone()["id"])
    for handle, _ in demo.PARTICIPANTS:
        with acting_as(conn, users["admin1"]):
            conn.execute("select public.admin_approve_participant(%s)", [part_ids[handle]])

    # S&P 500 benchmark: a system participant holding the ETF from day one
    with conn.transaction():
        bid = str(conn.execute(
            "insert into public.participants (competition_id, display_name, status, is_benchmark, approved_at) "
            "values (%s, 'S&P 500 benchmark', 'APPROVED', true, now()) returning id", [cid]).fetchone()["id"])
        conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                     "cash_delta_usd, note) select %s, 'INITIAL_CAPITAL', 'capital', private.inception_date(s), "
                     "private.capital_timestamp(private.inception_date(s)), s.starting_capital, 'starting capital' "
                     "from public.competition_settings s where s.competition_id = %s order by version desc limit 1", [bid, cid])
        conn.execute("insert into public.orders (competition_id, participant_id, security_id, side, kind, amount_usd, "
                     "status, submitted_at) values (%s,%s,%s,'BUY','INITIAL',%s,'ACCEPTED',%s)",
                     [cid, bid, demo.BENCHMARK_SECURITY, s.starting_capital, s.initial_deadline - timedelta(seconds=1)])

    # students submit their initial portfolios (at the demo's Saturday-evening time)
    for handle, alloc in demo.INITIAL_ALLOCATIONS.items():
        payload = json.dumps([{"security_id": sid, "weight": str(w)} for sid, w in alloc])
        with acting_as(conn, users[handle]):
            conn.execute("select * from private.submit_initial_portfolio_at(%s, %s::jsonb, %s)",
                         [cid, payload, demo.INITIAL_SUBMITTED_AT])

    # replay the demo day by day, exactly like run_demo()
    pending = sorted(demo.WINDOW_ORDERS, key=lambda x: x[0])
    for d in demo.demo_days():
        run_job(conn, cid, d, demo.job_time(d))
        nxt = demo.job_time(d + timedelta(days=3 if d.weekday() == 4 else 1))
        while pending and pending[0][0] < nxt:
            t, handle, req = pending.pop(0)
            with acting_as(conn, users[handle]):
                conn.execute("select * from private.submit_order_at(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                             [cid, req.security_id, req.side.value, req.amount_usd, req.quantity, req.sell_all,
                              req.idempotency_key, OrderKind.WINDOW.value, t])
    return cid


def main() -> int:
    url = database_url()
    if not is_local(url):
        print("Refusing to seed demo data into a non-local database.", file=sys.stderr)
        return 1
    with connect(url) as conn:
        cid = seed(conn)
        rows = conn.execute("select display_name, nav, total_return, rank_return from public.leaderboard_snapshots "
                            "where competition_id = %s and as_of = %s order by rank_return, display_name",
                            [cid, demo.END]).fetchall()
    print(f"Seeded demo competition {cid} (SYNTHETIC data)")
    for r in rows:
        print(f"  #{r['rank_return']} {r['display_name']:<8} NAV {r['nav']:>16,.2f}  return {r['total_return']:.2%}")
    print(f"\nLogins (local only): alice@demo.local ... divya@demo.local, admin1@demo.local; password {DEMO_PASSWORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
