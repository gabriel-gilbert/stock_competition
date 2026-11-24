"""Seeing classmates: holdings and trades only once they are 14 days old (holdings_delay_days); the class
portfolio's return live and its composition after 7 days (class_delay_days). Migrations 20261125000002/4."""
from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal as D

import psycopg
import pytest

from engine.tests.helpers import make_settings

from .conftest import add_participant, as_user, create_competition, new_user


@pytest.fixture
def klass(conn):
    """A competition with two students (Ann, Bob), a benchmark, and valuations 16, 10 and 6 days ago."""
    today = conn.execute("select (now() at time zone 'Asia/Shanghai')::date as d").fetchone()["d"]
    cid, _ = create_competition(conn, make_settings())
    ann_uid, ann = add_participant(conn, cid, "Ann")
    bob_uid, bob = add_participant(conn, cid, "Bob")
    bench = str(conn.execute("insert into public.participants (competition_id, display_name, status, is_benchmark) "
                             "values (%s, 'S&P 500 benchmark', 'APPROVED', true) returning id", [cid]).fetchone()["id"])
    conn.execute("insert into public.exchanges (mic, name, tz, close_time) values ('XNAS','Nasdaq','America/New_York','16:00') "
                 "on conflict do nothing")
    for sid in ("XNAS:ZZOLD", "XNAS:ZZNEW"):
        conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind) values (%s,%s,'XNAS','USD',%s,'EQUITY') "
                     "on conflict do nothing", [sid, sid[5:], sid[5:] + " Inc."])
    older, old, recent = today - timedelta(days=16), today - timedelta(days=10), today - timedelta(days=6)

    def snap(pid, d, nav, cash, holdings):
        conn.execute("insert into public.nav_snapshots (participant_id, date, nav, cash, securities_value, status, holdings) "
                     "values (%s,%s,%s,%s,%s,'FINAL',%s)",
                     [pid, d, nav, cash, D(nav) - D(cash), json.dumps([{"security_id": s, "shares": "10", "value_usd": v}
                                                                       for s, v in holdings])])

    snap(ann, older, "1050000", "50000", [("XNAS:ZZOLD", "1000000")])     # classmates (14 days) see this one
    snap(bob, older, "950000", "450000", [("XNAS:ZZOLD", "500000")])
    snap(ann, old, "1100000", "100000", [("XNAS:ZZOLD", "1000000")])      # the class portfolio (7 days) shows this one
    snap(bob, old, "900000", "400000", [("XNAS:ZZOLD", "500000")])
    snap(bench, old, "1050000", "0", [("XNAS:ZZOLD", "1050000")])
    snap(ann, recent, "1200000", "200000", [("XNAS:ZZNEW", "1000000")])   # too recent to be seen
    snap(bob, recent, "1000000", "1000000", [])

    def trade(pid, d, sid):
        oid = conn.execute("insert into public.orders (competition_id, participant_id, security_id, side, kind, amount_usd, status) "
                           "values (%s,%s,%s,'BUY','CONTINUOUS',1000,'EXECUTED') returning id", [cid, pid, sid]).fetchone()["id"]
        conn.execute("insert into public.executions (order_id, participant_id, security_id, side, fill_date, fill_at, quantity, "
                     "price_local, currency, fx_usd_per_unit, gross_usd, fee_usd, price_source, fx_source) "
                     "values (%s,%s,%s,'BUY',%s,now(),10,100,'USD',1,1000,0.5,'TEST','TEST')", [oid, pid, sid, d])

    trade(ann, older, "XNAS:ZZOLD")
    trade(ann, old, "XNAS:ZZOLD")
    trade(ann, recent, "XNAS:ZZNEW")
    outsider = new_user(conn, "outsider")
    return dict(cid=cid, ann_uid=ann_uid, ann=ann, bob_uid=bob_uid, bob=bob, older=older, old=old, recent=recent, outsider=outsider)


def rows(conn, uid, sql, args):
    with as_user(conn, uid):
        return conn.execute(sql, args).fetchall()


def set_visibility(conn, cid, vis, days=7):
    conn.execute("insert into public.competition_settings (competition_id, version, launch_date, initial_deadline, "
                 "holdings_visibility, holdings_delay_days) select competition_id, version + 1, launch_date, initial_deadline, "
                 "%s, %s from public.current_settings where competition_id = %s", [vis, days, cid])


def test_classmates_holdings_are_shown_only_once_fourteen_days_old(conn, klass):
    got = rows(conn, klass["bob_uid"], "select * from public.classmate_holdings(%s)", [klass["cid"]])
    by = {r["display_name"]: r for r in got}
    assert set(by) == {"Ann", "Bob"}                     # benchmark is not a classmate
    assert by["Ann"]["as_of"] == klass["older"]          # the 10- and 6-day-old valuations are not shown
    assert [h["security_id"] for h in by["Ann"]["holdings"]] == ["XNAS:ZZOLD"]


def test_only_trades_older_than_the_delay_are_shown(conn, klass):
    got = rows(conn, klass["bob_uid"], "select * from public.classmate_trades(%s, %s)", [klass["cid"], klass["ann"]])
    assert [(r["security_id"], r["fill_date"]) for r in got] == [("XNAS:ZZOLD", klass["older"])]  # not the 10-day-old one


def test_class_portfolio_holdings_are_delayed_but_its_return_is_live(conn, klass):
    with as_user(conn, klass["bob_uid"]):
        h = conn.execute("select public.class_holdings(%s) as h", [klass["cid"]]).fetchone()["h"]
        perf = conn.execute("select * from public.class_performance(%s)", [klass["cid"]]).fetchall()
    assert h["as_of"] == str(klass["old"]) and h["students"] == 2
    assert D(str(h["total_nav"])) == D("2000000") and D(str(h["cash"])) == D("500000")
    assert [(x["security_id"], D(str(x["value_usd"])), x["holders"]) for x in h["holdings"]] == [("XNAS:ZZOLD", D("1500000"), 2)]
    live = {r["date"]: r for r in perf}
    # live: the most recent day is included; (1,200,000 + 1,000,000) / (2 x 1,000,000) - 1 = +10%
    assert live[klass["recent"]]["cumulative_return"] == D("0.1") and live[klass["recent"]]["students"] == 2
    assert live[klass["old"]]["cumulative_return"] == D("0")  # 2,000,000 / 2,000,000 - 1


def test_private_competitions_show_nothing_public_ones_show_today(conn, klass):
    set_visibility(conn, klass["cid"], "PRIVATE")
    assert rows(conn, klass["bob_uid"], "select * from public.classmate_holdings(%s)", [klass["cid"]]) == []
    assert rows(conn, klass["bob_uid"], "select * from public.classmate_trades(%s, %s)", [klass["cid"], klass["ann"]]) == []
    set_visibility(conn, klass["cid"], "PUBLIC")
    by = {r["display_name"]: r for r in rows(conn, klass["bob_uid"], "select * from public.classmate_holdings(%s)", [klass["cid"]])}
    assert by["Ann"]["as_of"] == klass["recent"]


def test_a_shorter_delay_reveals_more_recent_data(conn, klass):
    set_visibility(conn, klass["cid"], "DELAYED", days=5)
    by = {r["display_name"]: r for r in rows(conn, klass["bob_uid"], "select * from public.classmate_holdings(%s)", [klass["cid"]])}
    assert by["Ann"]["as_of"] == klass["recent"]


@pytest.mark.parametrize("fn", ["classmate_holdings(%s)", "classmate_trades(%s, null)", "class_holdings(%s)",
                                "class_performance(%s)"])
def test_outsiders_and_visitors_get_nothing(conn, klass, fn):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        rows(conn, klass["outsider"], f"select * from public.{fn}", [klass["cid"]])
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        rows(conn, None, f"select * from public.{fn}", [klass["cid"]])


def test_the_class_portfolio_is_shown_with_the_delay_even_when_classmates_are_private(conn, klass):
    set_visibility(conn, klass["cid"], "PRIVATE")
    with as_user(conn, klass["bob_uid"]):
        h = conn.execute("select public.class_holdings(%s) as h", [klass["cid"]]).fetchone()["h"]
    assert h["as_of"] == str(klass["old"])  # 10 days old: shown; the 6-day-old valuation is not
    set_visibility(conn, klass["cid"], "PUBLIC")
    with as_user(conn, klass["bob_uid"]):
        h = conn.execute("select public.class_holdings(%s) as h", [klass["cid"]]).fetchone()["h"]
    assert h["as_of"] == str(klass["recent"])


def test_organizers_set_the_two_delays_separately(conn, klass):
    from .conftest import make_admin

    admin = make_admin(conn, klass["cid"])
    with as_user(conn, admin):
        conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [klass["cid"], '{"class_delay_days": 12}'])
    with as_user(conn, klass["bob_uid"]):
        h = conn.execute("select public.class_holdings(%s) as h", [klass["cid"]]).fetchone()["h"]
    assert h["as_of"] == str(klass["older"])               # class composition now 12 days late
    by = {r["display_name"]: r for r in rows(conn, klass["bob_uid"], "select * from public.classmate_holdings(%s)", [klass["cid"]])}
    assert by["Ann"]["as_of"] == klass["older"]           # classmates unchanged (14)
    with as_user(conn, admin):
        conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [klass["cid"], '{"holdings_delay_days": 8}'])
    by = {r["display_name"]: r for r in rows(conn, klass["bob_uid"], "select * from public.classmate_holdings(%s)", [klass["cid"]])}
    assert by["Ann"]["as_of"] == klass["old"]             # classmates now 8 days late
    s = conn.execute("select holdings_delay_days, class_delay_days from public.current_settings where competition_id = %s",
                     [klass["cid"]]).fetchone()
    assert (s["holdings_delay_days"], s["class_delay_days"]) == (8, 12)


def test_new_competitions_default_to_14_days_for_classmates_and_7_for_the_class(conn):
    d = {r["column_name"]: r["column_default"] for r in conn.execute(
        "select column_name, column_default from information_schema.columns where table_schema = 'public' "
        "and table_name = 'competition_settings' and column_name in ('holdings_delay_days', 'class_delay_days')")}
    assert (d["holdings_delay_days"], d["class_delay_days"]) == ("14", "7")
