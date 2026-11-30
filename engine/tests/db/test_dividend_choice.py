"""Dividend tax and per-stock choice in the database (migration 20261130000002_dividend_tax_and_choice.sql)."""
from __future__ import annotations

import json
from datetime import date, timedelta

import psycopg
import pytest

from engine.db import jobs, repository
from engine.models import DividendMode
from engine.tests.helpers import D, flat_market, make_settings, run_through, utc
from engine.tests.test_corporate_actions_fx import FEB10, div

from .conftest import add_participant, as_user, claims_only, create_competition, make_admin, new_user
from .test_db_parity import build_twin, job_now


@pytest.fixture
def two(conn):
    cid, _ = create_competition(conn, make_settings())
    alice, apid = add_participant(conn, cid, "Alice")
    ben, _ = add_participant(conn, cid, "Ben")
    return dict(cid=cid, alice=alice, apid=apid, ben=ben, admin=make_admin(conn, cid))


def choose(conn, uid, cid, sec, mode):
    with as_user(conn, uid):
        return conn.execute("select * from public.set_dividend_choice(%s, %s, %s)", [cid, sec, mode]).fetchone()


def rows(conn, cid, uid=None):
    """This competition's choices only (other tests, e.g. the browser tests, may have left their own)."""
    sql = ("select c.participant_id, c.security_id, c.mode from public.dividend_choices c "
           "join public.participants p on p.id = c.participant_id where p.competition_id = %s order by c.id")
    if uid is None:
        return conn.execute(sql, [cid]).fetchall()
    with as_user(conn, uid):
        return conn.execute(sql, [cid]).fetchall()


def test_a_student_records_a_choice_and_only_real_changes_are_kept(conn, two):
    c, a = two["cid"], two["alice"]
    assert choose(conn, a, c, "US:AAA", "REINVEST")["id"] is None      # already the default: nothing stored
    assert rows(conn, c) == []
    first = choose(conn, a, c, "US:AAA", "CASH")
    assert first["mode"] == "CASH" and str(first["participant_id"]) == two["apid"]
    assert choose(conn, a, c, "US:AAA", "CASH")["id"] == first["id"]    # same again: no new row
    choose(conn, a, c, "US:AAA", "REINVEST")                             # back to reinvest: kept as history
    assert [r["mode"] for r in rows(conn, c)] == ["CASH", "REINVEST"]


def test_choices_are_private_to_the_student_and_visible_to_organizers(conn, two):
    choose(conn, two["alice"], two["cid"], "US:AAA", "CASH")
    cid = two["cid"]
    assert len(rows(conn, cid, two["alice"])) == 1
    assert rows(conn, cid, two["ben"]) == []          # a classmate sees nothing
    assert len(rows(conn, cid, two["admin"])) == 1    # an organizer can check
    assert rows(conn, cid, new_user(conn)) == []      # a stranger sees nothing


def test_only_approved_participants_and_known_securities(conn, two):
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="NOT_A_PARTICIPANT"):
        choose(conn, new_user(conn), two["cid"], "US:AAA", "CASH")
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="UNKNOWN_SECURITY"):
        choose(conn, two["alice"], two["cid"], "XX:NOPE", "CASH")
    with pytest.raises(psycopg.errors.InvalidTextRepresentation):
        choose(conn, two["alice"], two["cid"], "US:AAA", "SOMETIMES")


def test_choices_cannot_be_rewritten_or_written_directly(conn, two):
    choose(conn, two["alice"], two["cid"], "US:AAA", "CASH")
    for sql in ("update public.dividend_choices set mode = 'REINVEST'", "delete from public.dividend_choices"):
        with pytest.raises(psycopg.errors.RaiseException, match="APPEND_ONLY"):
            with conn.transaction():
                conn.execute(sql)  # even the database owner can't rewrite history
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with as_user(conn, two["alice"]):
            conn.execute("insert into public.dividend_choices (participant_id, security_id, mode) "
                         "values (%s, 'US:AAA', 'CASH')", [two["apid"]])


def test_tax_rate_is_15_percent_and_locked_once_started(conn, two):
    cur = lambda cid: conn.execute("select dividend_tax_rate from public.current_settings where competition_id = %s",
                                   [cid]).fetchone()["dividend_tax_rate"]
    assert cur(two["cid"]) == D("0.15")
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="LOCKED_AFTER_LAUNCH"):
        with as_user(conn, two["admin"]):
            conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [two["cid"], json.dumps({"dividend_tax_rate": 0.3})])
    # a competition that hasn't started yet can still change it, within 0-100%
    future, _ = create_competition(conn, make_settings(launch_date=date(2027, 1, 4), initial_deadline=utc(2027, 1, 4)))
    admin = make_admin(conn, future)
    with as_user(conn, admin):
        conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [future, json.dumps({"dividend_tax_rate": 0.3})])
    assert cur(future) == D("0.3")
    with pytest.raises(psycopg.errors.CheckViolation):
        with as_user(conn, admin):
            conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [future, json.dumps({"dividend_tax_rate": 1})])


def test_the_daily_job_uses_the_choice_exactly_like_the_engine(conn):
    """Dividend on AAA, ex-date Tue 10 Feb. The student chose CASH on 3 Feb, through the website function."""
    twin = build_twin(conn, market=flat_market(actions=[div("US:AAA", FEB10, "2")]))
    py, cid, uid, pid = twin["py"], twin["cid"], twin["uid"], twin["pid"]
    at = utc(2026, 2, 3, 2, 0)
    py.set_dividend_choice("p1", "US:AAA", DividendMode.CASH, at)
    with claims_only(conn, uid):
        conn.execute("select private.set_dividend_choice_at(%s, 'US:AAA', 'CASH', %s)", [cid, at])
    end = date(2026, 2, 11)
    run_through(py, end, start=date(2026, 2, 2))
    d = date(2026, 2, 2)
    while d <= end:
        if d.weekday() < 5:
            jobs.run_job(conn, cid, d, job_now(d))
        d += timedelta(days=1)

    kinds = [r["kind"] for r in conn.execute("select kind from public.ledger_entries where participant_id = %s "
                                             "and kind::text like 'DIVIDEND%%'", [pid])]
    assert kinds == ["DIVIDEND_CASH"]
    loaded = repository.load_competition(conn, cid).comp
    assert loaded.ledger.state(pid).cash_usd == py.ledger.state("p1").cash_usd
    assert loaded.ledger.state(pid).positions == py.ledger.state("p1").positions
    assert loaded.snapshots[(pid, end)].nav == py.snapshots[("p1", end)].nav
