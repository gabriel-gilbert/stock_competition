"""No separate initial portfolio with trading any time (migration 20261125000003): before trading
starts every order is refused; from then on, every order is a normal next-close order."""
from __future__ import annotations

from datetime import datetime, time, timedelta

import psycopg
import pytest

from engine.calendar import SHANGHAI
from engine.settings import TradingMode
from engine.tests.helpers import make_settings

from .conftest import add_participant, as_user, create_competition


def _future_launch(conn):
    today = conn.execute("select (now() at time zone 'Asia/Shanghai')::date as d").fetchone()["d"]
    launch = today + timedelta(days=7 - today.weekday())  # next Monday
    return launch, datetime.combine(launch, time(0, 0), SHANGHAI)


def _security(conn):
    conn.execute("insert into public.exchanges (mic, name, tz, close_time) values ('XNAS','Nasdaq','America/New_York','16:00') "
                 "on conflict do nothing")
    conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind) values "
                 "('XNAS:ZZSTART','ZZSTART','XNAS','USD','Start Inc.','EQUITY') on conflict do nothing")
    return "XNAS:ZZSTART"


def _competition(conn, mode, started):
    launch, start = _future_launch(conn)
    if started:
        launch, start = launch - timedelta(days=14), start - timedelta(days=14)
    cid, _ = create_competition(conn, make_settings(launch_date=launch, initial_deadline=start, trading_mode=mode))
    uid, pid = add_participant(conn, cid, "Ann")
    return cid, uid, pid


def test_continuous_orders_before_trading_starts_are_refused_and_never_initial(conn):
    sid = _security(conn)
    cid, uid, pid = _competition(conn, TradingMode.CONTINUOUS, started=False)
    with as_user(conn, uid):
        o = conn.execute("select (public.submit_order(%s, %s, 'BUY', 1000)).*", [cid, sid]).fetchone()
    assert (o["kind"], o["status"]) == ("CONTINUOUS", "REJECTED") and "TRADING_NOT_STARTED" in o["reason"]
    with pytest.raises(psycopg.Error, match="NO_INITIAL_PORTFOLIO"), as_user(conn, uid):
        conn.execute("select * from public.submit_initial_portfolio(%s, %s::jsonb)",
                     [cid, '[{"security_id": "XNAS:ZZSTART", "weight": 1}]'])
    assert conn.execute("select count(*) as n from public.orders where participant_id = %s and kind = 'INITIAL'",
                        [pid]).fetchone()["n"] == 0


def test_once_trading_has_started_the_first_order_is_a_normal_next_close_order(conn):
    sid = _security(conn)
    cid, uid, pid = _competition(conn, TradingMode.CONTINUOUS, started=True)
    with as_user(conn, uid):
        o = conn.execute("select (public.submit_order(%s, %s, 'BUY', 1000)).*", [cid, sid]).fetchone()
    assert (o["kind"], o["status"]) == ("CONTINUOUS", "ACCEPTED")


def test_monthly_windows_keep_their_initial_portfolio(conn):
    sid = _security(conn)
    cid, uid, pid = _competition(conn, TradingMode.WINDOWS, started=False)
    with as_user(conn, uid):
        o = conn.execute("select (public.submit_order(%s, %s, 'BUY', 1000)).*", [cid, sid]).fetchone()
    assert o["kind"] == "INITIAL"


def test_new_competitions_start_benchmarks_at_the_next_close(conn):
    default = conn.execute("select column_default from information_schema.columns where table_schema = 'public' "
                           "and table_name = 'competition_settings' and column_name = 'initial_price_mode'").fetchone()
    assert "NEXT_CLOSE" in default["column_default"]
