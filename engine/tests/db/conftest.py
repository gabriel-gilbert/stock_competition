"""Database test fixtures. Requires local Supabase (`supabase start`); otherwise these tests are
skipped with a clear message. Every test runs inside a transaction that is ROLLED BACK at the
end, so tests never leave data behind (except the explicitly committed race/REST tests)."""
from __future__ import annotations

import json
import uuid
from contextlib import contextmanager

import psycopg
import pytest

from engine.db.connection import connect, database_url, is_local
from engine.reference import EXCHANGES


def _db_available() -> bool:
    try:
        with psycopg.connect(database_url(), connect_timeout=2) as c:
            c.execute("select 1 from public.competitions limit 1")
        return True
    except Exception:
        return False


if not is_local(database_url()) or not _db_available():
    pytest.skip("Local Supabase not running (start it with `supabase start`)", allow_module_level=True)


@pytest.fixture
def conn():
    c = connect()
    with c.transaction(force_rollback=True):
        yield c
    c.close()


def new_user(c, name="user") -> str:
    uid = str(uuid.uuid4())
    c.execute("insert into auth.users (id, email, aud, role) values (%s,%s,'authenticated','authenticated')",
              [uid, f"{name}-{uid[:8]}@test.local"])
    return uid


@contextmanager
def as_user(c, uid: str | None, role: str = "authenticated"):
    """Act as a logged-in user (or anonymous visitor when uid is None) with the web role's rights."""
    with c.transaction():
        claims = {"role": role} if uid is None else {"sub": uid, "role": role}
        c.execute("select set_config('request.jwt.claims', %s, true)", [json.dumps(claims)])
        c.execute(f"set local role {role}")  # undone automatically when this savepoint ends
        yield
        c.execute("reset role")


@contextmanager
def claims_only(c, uid: str):
    """Set auth.uid() but keep the owner role: used to call private.*_at test entry points."""
    with c.transaction():
        c.execute("select set_config('request.jwt.claims', %s, true)",
                  [json.dumps({"sub": uid, "role": "authenticated"})])
        yield


def load_market(c, market) -> None:
    for e in EXCHANGES.values():
        c.execute("insert into public.exchanges (mic, name, tz, close_time) values (%s,%s,%s,%s) on conflict do nothing",
                  [e.mic, e.name, e.tz, e.close_time])
    for mic, days in market.holidays.items():
        for d in days:
            c.execute("insert into public.exchange_holidays values (%s,%s) on conflict do nothing", [mic, d])
    with c.cursor() as cur:
        for s in market.securities.values():
            cur.execute("insert into public.securities (id, symbol, mic, currency, name, kind, eligible, feed) "
                        "values (%s,%s,%s,%s,%s,%s,%s,'TEST') on conflict (id) do nothing",
                        [s.id, s.symbol, s.mic, s.currency, s.name, s.kind.value, s.eligible])
        cur.executemany("insert into public.security_quotes (security_id, last_price, avg_daily_value_usd) "
                        "values (%s, 1, %s) on conflict (security_id) do update set "
                        "avg_daily_value_usd = excluded.avg_daily_value_usd",
                        [[s.id, s.avg_daily_value_usd] for s in market.securities.values()
                         if s.avg_daily_value_usd is not None])
        cur.executemany("insert into public.prices (security_id, date, close, adj_close, source) values (%s,%s,%s,%s,%s) "
                        "on conflict do nothing",
                        [[b.security_id, b.date, b.close, b.adj_close, b.source]
                         for sid in market.securities for b in market.bars(sid)])
        cur.executemany("insert into public.fx_rates (dataset, currency, date, usd_per_unit, source) values ('TEST',%s,%s,%s,%s) "
                        "on conflict do nothing",
                        [[r.currency, r.date, r.usd_per_unit, r.source] for ccy in market._fx for r in market._fx[ccy]])
        cur.executemany("insert into public.risk_free_rates (dataset, date, annual_rate, source) values ('TEST',%s,%s,%s) "
                        "on conflict do nothing", [[r.date, r.annual_rate, r.source] for r in market._rf])
        cur.executemany("insert into public.corporate_actions (id, security_id, kind, ex_date, amount, currency, ratio, source) "
                        "values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict do nothing",
                        [[a.id, a.security_id, a.kind.value, a.ex_date, a.amount, a.currency, a.ratio, a.source]
                         for sid in market.securities for a in market.actions_for(sid)])
        cur.executemany("insert into public.price_fetch_status (security_id, fetched_through) values (%s,%s) "
                        "on conflict (security_id) do update set fetched_through = excluded.fetched_through",
                        [[sid, d] for sid, d in market.fetched_through.items()])


def create_competition(c, settings, windows=(), slug=None) -> tuple[str, dict[str, str]]:
    slug = slug or f"t-{uuid.uuid4().hex[:10]}"
    cid = str(c.execute("insert into public.competitions (slug, name, dataset) values (%s, 'Test', 'TEST') returning id",
                        [slug]).fetchone()["id"])
    c.execute("insert into public.competition_settings (competition_id, version, launch_date, initial_deadline, "
              "end_date, starting_capital, max_holdings, max_position_weight, fractional_shares, transaction_cost_bps, "
              "initial_price_mode, window_price_mode, allow_historical_prices, min_risk_observations, "
              "trading_mode, transaction_cost_cap_usd, min_daily_value_usd, dividend_tax_rate) "
              "values (%s,1,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
              [cid, settings.launch_date, settings.initial_deadline, settings.end_date, settings.starting_capital,
               settings.max_holdings, settings.max_position_weight, settings.fractional_shares,
               settings.transaction_cost_bps, settings.initial_price_mode.value, settings.window_price_mode.value,
               settings.allow_historical_prices, settings.min_risk_observations, settings.trading_mode.value,
               settings.transaction_cost_cap_usd, settings.min_daily_value_usd, settings.dividend_tax_rate])
    ids = {}
    for w in windows:
        ids[w.id] = str(c.execute("insert into public.trading_windows (competition_id, label, opens_at, closes_at, "
                                  "designated_date) values (%s,%s,%s,%s,%s) returning id",
                                  [cid, w.id, w.opens_at, w.closes_at, w.designated_date]).fetchone()["id"])
    return cid, ids


def add_participant(c, cid: str, name: str, status: str = "APPROVED") -> tuple[str, str]:
    """Create a user + participant (+ starting capital when approved). Returns (user_id, participant_id)."""
    uid = new_user(c, name)
    pid = str(c.execute("insert into public.participants (competition_id, user_id, display_name, status) "
                        "values (%s,%s,%s,%s) returning id", [cid, uid, name, status]).fetchone()["id"])
    if status == "APPROVED":
        c.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                  "cash_delta_usd) select %s, 'INITIAL_CAPITAL', 'capital', private.inception_date(s), "
                  "private.capital_timestamp(private.inception_date(s)), s.starting_capital "
                  "from public.competition_settings s where s.competition_id = %s order by version desc limit 1",
                  [pid, cid])
    return uid, pid


def make_admin(c, cid: str) -> str:
    uid = new_user(c, "admin")
    c.execute("insert into public.competition_admins values (%s,%s)", [cid, uid])
    return uid
