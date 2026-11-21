"""The secure functions students and admins call."""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from engine.db.connection import connect
from engine.models import TradingWindow
from engine.tests.helpers import (DEADLINE, IN_WINDOW, LAUNCH, SAT, WINDOW, D, flat_market, make_settings, utc)

from .conftest import add_participant, as_user, claims_only, create_competition, load_market, make_admin, new_user

NOW = datetime.now(timezone.utc)


@pytest.fixture
def comp(conn):
    """A competition that already started, with a trading window open RIGHT NOW (for the public
    functions, which use the real server clock) plus the historical Feb window."""
    load_market(conn, flat_market())
    live = TradingWindow("live", NOW - timedelta(hours=1), NOW + timedelta(hours=1), None)
    cid, wids = create_competition(conn, make_settings(), [WINDOW, live])
    uid, pid = add_participant(conn, cid, "Ann")
    admin = make_admin(conn, cid)
    # Ann holds 5,000 AAA (bought at 100) and 500,000 cash
    conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, security_id, "
                 "share_delta, cash_delta_usd, price_local, fx_usd_per_unit) values (%s,'BUY','seed','2026-01-02',%s,"
                 "'US:AAA',5000,-500000,100,1)", [pid, utc(2026, 1, 2, 21)])
    return dict(cid=cid, uid=uid, pid=pid, admin=admin, wids=wids)


def submit(conn, uid, cid, sec, side, amount=None, qty=None, sell_all=False, key=None):
    with as_user(conn, uid):
        return conn.execute("select * from public.submit_order(%s,%s,%s,%s,%s,%s,%s)",
                            [cid, sec, side, amount, qty, sell_all, key]).fetchone()


def submit_at(conn, uid, cid, at, sec, side, amount=None, qty=None, sell_all=False, kind="WINDOW"):
    with claims_only(conn, uid):
        return conn.execute("select * from private.submit_order_at(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                            [cid, sec, side, amount, qty, sell_all, None, kind, at]).fetchone()


# ---- order submission ---------------------------------------------------------------------------
def test_public_submit_uses_the_server_clock(conn, comp):
    o = submit(conn, comp["uid"], comp["cid"], "US:BBB", "BUY", amount=1000)
    assert o["status"] == "ACCEPTED" and o["kind"] == "WINDOW"
    assert str(o["window_id"]) == comp["wids"]["live"]
    assert abs((o["submitted_at"] - datetime.now(timezone.utc)).total_seconds()) < 60


def test_there_is_no_way_to_pass_a_price_or_a_time(conn, comp):
    with pytest.raises(psycopg.errors.UndefinedFunction):
        with as_user(conn, comp["uid"]):
            conn.execute("select public.submit_order(p_competition_id => %s, p_security_id => 'US:BBB', "
                         "p_side => 'BUY', p_amount_usd => 1000, p_price => 1)", [comp["cid"]])
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # the timed test entry point is off-limits
        with as_user(conn, comp["uid"]):
            conn.execute("select private.submit_order_at(%s,'US:BBB','BUY',1000,null,false,null,'WINDOW',%s)",
                         [comp["cid"], utc(2026, 2, 2)])


@pytest.mark.parametrize("at,sec,side,kw,code", [
    (utc(2026, 1, 20), "US:BBB", "BUY", dict(amount=1000), "WINDOW_CLOSED"),
    (IN_WINDOW, "US:OFF", "BUY", dict(amount=1000), "INELIGIBLE_SECURITY"),
    (IN_WINDOW, "US:FUT", "BUY", dict(amount=1000), "INELIGIBLE_SECURITY"),
    (IN_WINDOW, "US:BBB", "SELL", dict(qty=1), "INSUFFICIENT_SHARES"),            # short sale
    (IN_WINDOW, "US:AAA", "SELL", dict(qty=5001), "INSUFFICIENT_SHARES"),         # oversell
    (IN_WINDOW, "US:BBB", "BUY", dict(amount=2000000), "INSUFFICIENT_CASH"),
    (IN_WINDOW, "US:BBB", "BUY", dict(amount="10.005"), "INVALID_AMOUNT"),
    (IN_WINDOW, "US:BBB", "BUY", dict(amount=-5), "INVALID_AMOUNT"),
    (IN_WINDOW, "US:AAA", "SELL", dict(qty=1, sell_all=True), "INVALID_ORDER"),
    (SAT, "US:BBB", "SELL", dict(qty=1), "WINDOW_CLOSED"),
])
def test_rule_violations_are_rejected_and_recorded(conn, comp, at, sec, side, kw, code):
    o = submit_at(conn, comp["uid"], comp["cid"], at, sec, side, **kw)
    assert o["status"] == "REJECTED" and code in o["reason"]
    with as_user(conn, comp["uid"]):  # the student can see their rejected order and why
        assert conn.execute("select reason from public.orders where id = %s", [o["id"]]).fetchone()["reason"] == o["reason"]


def test_initial_portfolio_deadline_and_weights(conn, comp):
    with claims_only(conn, comp["uid"]):
        late = conn.execute("select * from private.submit_initial_portfolio_at(%s, %s::jsonb, %s)",
                            [comp["cid"], json.dumps([{"security_id": "US:BBB", "weight": "0.5"}]), DEADLINE]).fetchall()
    assert late[0]["status"] == "REJECTED" and "DEADLINE_PASSED" in late[0]["reason"]
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="more than 100"):
        with claims_only(conn, comp["uid"]):
            conn.execute("select * from private.submit_initial_portfolio_at(%s, %s::jsonb, %s)",
                         [comp["cid"], json.dumps([{"security_id": "US:BBB", "weight": "0.7"},
                                                   {"security_id": "US:AAA", "weight": "0.4"}]), SAT])


def test_ten_holding_limit(conn, comp):
    for i in range(1, 10):  # AAA + 9 new = 10
        assert submit_at(conn, comp["uid"], comp["cid"], IN_WINDOW, f"US:S{i}", "BUY", amount=1000)["status"] == "ACCEPTED"
    o = submit_at(conn, comp["uid"], comp["cid"], IN_WINDOW, "US:S10", "BUY", amount=1000)
    assert "MAX_HOLDINGS" in o["reason"]
    submit_at(conn, comp["uid"], comp["cid"], IN_WINDOW, "US:AAA", "SELL", sell_all=True)
    assert submit_at(conn, comp["uid"], comp["cid"], IN_WINDOW, "US:S10", "BUY", amount=1000)["status"] == "ACCEPTED"


def test_idempotency_key_prevents_duplicates(conn, comp):
    a = submit(conn, comp["uid"], comp["cid"], "US:BBB", "BUY", amount=1000, key="click-1")
    b = submit(conn, comp["uid"], comp["cid"], "US:BBB", "BUY", amount=1000, key="click-1")
    assert a["id"] == b["id"]
    assert conn.execute("select count(*) as n from public.orders where participant_id = %s", [comp["pid"]]).fetchone()["n"] == 1


def test_unknown_or_unapproved_users_cannot_submit(conn, comp):
    stranger = new_user(conn, "stranger")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_A_PARTICIPANT"):
        submit(conn, stranger, comp["cid"], "US:BBB", "BUY", amount=1000)
    pending_uid, _ = add_participant(conn, comp["cid"], "Pat", status="PENDING")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_A_PARTICIPANT"):
        submit(conn, pending_uid, comp["cid"], "US:BBB", "BUY", amount=1000)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # not logged in at all
        with as_user(conn, None, role="anon"):
            conn.execute("select public.submit_order(%s,'US:BBB','BUY',1000)", [comp["cid"]])


def test_cancel_rules(conn, comp):
    o = submit(conn, comp["uid"], comp["cid"], "US:BBB", "BUY", amount=1000)
    other, _ = add_participant(conn, comp["cid"], "Bob")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_YOUR_ORDER"):
        with as_user(conn, other):
            conn.execute("select public.cancel_order(%s)", [o["id"]])
    with as_user(conn, comp["uid"]):
        assert conn.execute("select (public.cancel_order(%s)).status as s", [o["id"]]).fetchone()["s"] == "CANCELLED"
    old = submit_at(conn, comp["uid"], comp["cid"], IN_WINDOW, "US:BBB", "BUY", amount=1000)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="SUBMISSION_CLOSED"):
        with as_user(conn, comp["uid"]):
            conn.execute("select public.cancel_order(%s)", [old["id"]])


# ---- joining and admin functions ----------------------------------------------------------------
def test_join_with_invite_and_admin_approval_gives_starting_capital(conn, comp):
    with as_user(conn, comp["admin"]):
        conn.execute("select public.admin_create_invite(%s, 'CLASS-2026', 2)", [comp["cid"]])
    u1, u2, u3 = new_user(conn), new_user(conn), new_user(conn)
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="INVALID_INVITE"):
        with as_user(conn, u1):
            conn.execute("select public.join_competition('WRONG-CODE', 'Me')")
    with as_user(conn, u1):
        p1 = conn.execute("select * from public.join_competition('CLASS-2026', '  Mia  ')").fetchone()
    assert p1["status"] == "PENDING" and p1["display_name"] == "Mia"
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="ALREADY_JOINED"):
        with as_user(conn, u1):
            conn.execute("select public.join_competition('CLASS-2026', 'Mia again')")
    with as_user(conn, u2):
        conn.execute("select public.join_competition('CLASS-2026', 'Noa')")
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="INVITE_USED_UP"):
        with as_user(conn, u3):
            conn.execute("select public.join_competition('CLASS-2026', 'Oli')")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_ADMIN"):
        with as_user(conn, comp["uid"]):  # a student cannot approve
            conn.execute("select public.admin_approve_participant(%s)", [p1["id"]])
    with as_user(conn, comp["admin"]):
        conn.execute("select public.admin_approve_participant(%s)", [p1["id"]])
    cash = conn.execute("select cash_usd from public.cash_balances where participant_id = %s", [p1["id"]]).fetchone()
    assert cash["cash_usd"] == D("1000000")
    actions = [r["action"] for r in conn.execute("select action from public.audit_log where competition_id = %s order by id",
                                                 [comp["cid"]])]
    assert actions[-4:] == ["CREATE_INVITE", "JOIN", "JOIN", "APPROVE_PARTICIPANT"]


def test_expired_invite(conn, comp):
    with as_user(conn, comp["admin"]):
        conn.execute("select public.admin_create_invite(%s, 'OLD-CODE', 5, %s)", [comp["cid"], NOW - timedelta(days=1)])
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="INVITE_EXPIRED"):
        with as_user(conn, new_user(conn)):
            conn.execute("select public.join_competition('OLD-CODE', 'Late')")


def test_settings_changes_are_versioned_audited_and_locked_after_launch(conn, comp):
    with as_user(conn, comp["admin"]):
        r = conn.execute("select public.admin_update_settings(%s, %s::jsonb) as r",
                         [comp["cid"], json.dumps({"risk_penalty_lambda": "0.75", "max_holdings": 12})]).fetchone()["r"]
    assert r["version"] == 2 and any("look-ahead" in w for w in r["warnings"])
    cur = conn.execute("select * from public.current_settings where competition_id = %s", [comp["cid"]]).fetchone()
    assert cur["risk_penalty_lambda"] == D("0.75") and cur["max_holdings"] == 12 and cur["version"] == 2
    assert conn.execute("select count(*) as n from public.competition_settings where competition_id = %s",
                        [comp["cid"]]).fetchone()["n"] == 2  # old version kept
    for bad, err in [({"starting_capital": "5000000"}, "LOCKED_AFTER_LAUNCH"), ({"version": 7}, "UNKNOWN_SETTING")]:
        with pytest.raises(psycopg.errors.InvalidParameterValue, match=err):
            with as_user(conn, comp["admin"]):
                conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [comp["cid"], json.dumps(bad)])
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_ADMIN"):
        with as_user(conn, comp["uid"]):
            conn.execute("select public.admin_update_settings(%s, '{\"max_holdings\": 50}'::jsonb)", [comp["cid"]])


def test_windows_cannot_be_created_in_the_past_or_changed_once_open(conn, comp):
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="WINDOW_IN_PAST"):
        with as_user(conn, comp["admin"]):
            conn.execute("select public.admin_upsert_window(%s, null, 'x', %s, %s)",
                         [comp["cid"], NOW - timedelta(days=1), NOW + timedelta(days=1)])
    with as_user(conn, comp["admin"]):
        w = conn.execute("select * from public.admin_upsert_window(%s, null, 'next', %s, %s)",
                         [comp["cid"], NOW + timedelta(days=30), NOW + timedelta(days=31)]).fetchone()
    assert w["label"] == "next"
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="WINDOW_IN_PAST"):
        with as_user(conn, comp["admin"]):  # moving an open window would also be refused
            conn.execute("select public.admin_upsert_window(%s, %s, 'live', %s, %s)",
                         [comp["cid"], comp["wids"]["live"], NOW - timedelta(hours=2), NOW + timedelta(hours=5)])


# ---- race condition: two simultaneous submissions cannot both spend the same cash -----------------
def test_concurrent_submissions_cannot_double_spend():
    setup = connect()
    with setup.transaction():
        load_market(setup, flat_market())
        cid, _ = create_competition(setup, make_settings(), [TradingWindow("live", NOW - timedelta(hours=1),
                                                                           NOW + timedelta(hours=1), None)])
        uid, pid = add_participant(setup, cid, "Racer")
    setup.close()

    c1, c2 = connect(), connect()
    results = {}

    def second():
        with c2.transaction():
            c2.execute("select set_config('request.jwt.claims', %s, true)", [json.dumps({"sub": uid, "role": "authenticated"})])
            results["second"] = c2.execute("select * from public.submit_order(%s,'US:BBB','BUY',700000)", [cid]).fetchone()

    with c1.transaction():
        c1.execute("select set_config('request.jwt.claims', %s, true)", [json.dumps({"sub": uid, "role": "authenticated"})])
        results["first"] = c1.execute("select * from public.submit_order(%s,'US:AAA','BUY',700000)", [cid]).fetchone()
        t = threading.Thread(target=second)
        t.start()
        time.sleep(0.5)
        assert t.is_alive(), "second submission must wait for the first (row lock)"
    t.join(5)
    c1.close(); c2.close()
    assert results["first"]["status"] == "ACCEPTED"
    assert results["second"]["status"] == "REJECTED" and "INSUFFICIENT_CASH" in results["second"]["reason"]
