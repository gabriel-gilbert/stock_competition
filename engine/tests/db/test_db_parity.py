"""The database must give exactly the same answers as the Python engine.

1. Order validation: the same ~30 scenarios go through engine/orders.py and SQL submit_order.
2. The daily job through the database reproduces the in-memory engine to the last decimal.
3. The job is idempotent, atomic, and can't run twice at the same time.
"""
from __future__ import annotations

import copy
import json
import uuid
from datetime import date, timedelta

import pytest

from engine import demo
from engine.db import jobs, repository
from engine.db.connection import connect
from engine.models import OrderKind, OrderSide
from engine.orders import OrderRequest
from engine.settings import TradingMode
from engine.tests.helpers import (DEADLINE, FRIDAY, IN_WINDOW, SAT, WINDOW, D, flat_market, make_comp, run,
                                  run_through, utc)

from .conftest import add_participant, claims_only, create_competition, load_market

BEFORE_WINDOW = utc(2026, 1, 20)
B, S = OrderSide.BUY, OrderSide.SELL
W, I, C = OrderKind.WINDOW, OrderKind.INITIAL, OrderKind.CONTINUOUS
MON = utc(2026, 2, 2, 1, 0)  # Monday 09:00 Beijing: before Seoul's and New York's Monday close


def job_now(d: date):
    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return utc(nxt.year, nxt.month, nxt.day, 0, 30)


def build_twin(conn, **settings_kw):
    """The same competition twice: in the Python engine and in the database, run through 30 Jan."""
    market = settings_kw.pop("market", None) or flat_market()
    windows = settings_kw.pop("windows", (WINDOW,))
    py = make_comp(market, windows=windows, participants=("p1",), **settings_kw)
    alloc = [("US:AAA", D("0.5")), ("US:BBB", D("0.3"))]
    py.submit_initial_portfolio("p1", alloc, SAT)
    run_through(py, date(2026, 1, 30))

    load_market(conn, market)
    cid, _ = create_competition(conn, py.settings, list(windows))
    uid, pid = add_participant(conn, cid, "P1")
    with claims_only(conn, uid):
        conn.execute("select * from private.submit_initial_portfolio_at(%s, %s::jsonb, %s)",
                     [cid, json.dumps([{"security_id": s, "weight": str(w)} for s, w in alloc]), SAT])
    for d in [x for x in (FRIDAY + timedelta(days=i) for i in range(29)) if x.weekday() < 5]:
        jobs.run_job(conn, cid, d, job_now(d))
    return dict(py=py, cid=cid, uid=uid, pid=pid)


@pytest.fixture
def twin(conn):
    return build_twin(conn)


@pytest.fixture
def twin_continuous(conn):
    return build_twin(conn, windows=(), trading_mode=TradingMode.CONTINUOUS, fractional_shares=True,
                      transaction_cost_bps=D("5"), transaction_cost_cap_usd=D("10"))


def codes(reason):
    return [] if not reason else sorted(p.split(":")[0].strip() for p in reason.split("; "))


R = lambda sec, side, amt=None, qty=None, all_=False: OrderRequest(sec, side, None if amt is None else D(amt),
                                                                   None if qty is None else D(qty), all_)
SCENARIOS = {
    "valid buy": [(IN_WINDOW, W, R("US:ETF", B, "1000"))],
    "zero amount": [(IN_WINDOW, W, R("US:ETF", B, "0"))],
    "negative amount": [(IN_WINDOW, W, R("US:ETF", B, "-5"))],
    "three decimals": [(IN_WINDOW, W, R("US:ETF", B, "1.234"))],
    "buy with quantity": [(IN_WINDOW, W, R("US:ETF", B, "100", qty="1"))],
    "too expensive": [(IN_WINDOW, W, R("US:ETF", B, "200000.01"))],
    "exactly all cash": [(IN_WINDOW, W, R("US:ETF", B, "200000"))],
    "sell all": [(IN_WINDOW, W, R("US:AAA", S, all_=True))],
    "partial sell": [(IN_WINDOW, W, R("US:AAA", S, qty="100"))],
    "oversell": [(IN_WINDOW, W, R("US:AAA", S, qty="5001"))],
    "short sale": [(IN_WINDOW, W, R("US:ETF", S, qty="1"))],
    "sell with amount": [(IN_WINDOW, W, R("US:AAA", S, "100", qty="1"))],
    "sell with nothing": [(IN_WINDOW, W, R("US:AAA", S))],
    "sell both qty and all": [(IN_WINDOW, W, R("US:AAA", S, qty="1", all_=True))],
    "sell zero": [(IN_WINDOW, W, R("US:AAA", S, qty="0"))],
    "ineligible": [(IN_WINDOW, W, R("US:OFF", B, "1000"))],
    "fund not allowed": [(IN_WINDOW, W, R("US:FUT", B, "1000"))],
    "window closed": [(BEFORE_WINDOW, W, R("US:ETF", B, "1000"))],
    "after window": [(WINDOW.closes_at, W, R("US:AAA", S, qty="1"))],
    "initial after deadline": [(IN_WINDOW, I, R("US:ETF", B, "1000"))],
    "initial sell": [(IN_WINDOW, I, R("US:AAA", S, qty="1"))],
    "sell then reinvest": [(IN_WINDOW, W, R("US:AAA", S, all_=True)), (IN_WINDOW, W, R("US:ETF", B, "700000"))],
    "reinvest too much": [(IN_WINDOW, W, R("US:AAA", S, all_=True)), (IN_WINDOW, W, R("US:ETF", B, "700000.01"))],
    "duplicate sell all": [(IN_WINDOW, W, R("US:AAA", S, all_=True)), (IN_WINDOW, W, R("US:AAA", S, all_=True))],
    "qty then sell all": [(IN_WINDOW, W, R("US:AAA", S, qty="10")), (IN_WINDOW, W, R("US:AAA", S, all_=True))],
    "cumulative oversell": [(IN_WINDOW, W, R("US:AAA", S, qty="3000")), (IN_WINDOW, W, R("US:AAA", S, qty="2001"))],
    "two buys over budget": [(IN_WINDOW, W, R("US:ETF", B, "150000")), (IN_WINDOW, W, R("US:LEV", B, "50000.01"))],
    "holdings limit": [(IN_WINDOW, W, R(f"US:S{i}", B, "1000")) for i in range(1, 10)],
    "sell frees a slot": [(IN_WINDOW, W, R("US:AAA", S, all_=True))]
                         + [(IN_WINDOW, W, R(f"US:S{i}", B, "1000")) for i in range(1, 10)],
    "full qty sell frees a slot": [(IN_WINDOW, W, R("US:BBB", S, qty="3000"))]
                                  + [(IN_WINDOW, W, R(f"US:S{i}", B, "1000")) for i in range(1, 10)],
}


# Trading any time: same checks, plus the "sell must close first" cash rule and buys-only eligibility.
CONTINUOUS_SCENARIOS = {
    "c valid buy": [(MON, C, R("US:ETF", B, "1000"))],
    "c fractional sell": [(MON, C, R("US:AAA", S, qty="0.5"))],
    "c before deadline": [(SAT, C, R("US:ETF", B, "1000"))],
    "c too expensive": [(MON, C, R("US:ETF", B, "200000.01"))],
    "c ineligible buy": [(MON, C, R("US:OFF", B, "1000"))],
    "c ineligible sell is only a holdings question": [(MON, C, R("US:OFF", S, qty="1"))],
    # cash 200,000 + Apple sale 4,999.9 sh x 100 = 699,990 (the initial buys paid the $10 fee in shares)
    "c same close funds the buy": [(MON, C, R("US:AAA", S, all_=True)), (MON, C, R("US:ETF", B, "699990"))],
    "c same close, too much": [(MON, C, R("US:AAA", S, all_=True)), (MON, C, R("US:ETF", B, "699990.01"))],
    "c later close can't fund an earlier one": [(MON, C, R("US:AAA", S, all_=True)), (MON, C, R("KR:DDD", B, "300000"))],
    "c earlier buy within cash": [(MON, C, R("US:AAA", S, all_=True)), (MON, C, R("KR:DDD", B, "200000"))],
    "c two buys over budget": [(MON, C, R("US:ETF", B, "150000")), (MON, C, R("US:LEV", B, "50000.01"))],
    "c holdings limit": [(MON, C, R(f"US:S{i}", B, "1000")) for i in range(1, 10)],
    "c window order in continuous mode": [(MON, W, R("US:ETF", B, "1000"))],
}


def _check_parity(conn, twin, steps):
    py = copy.deepcopy(twin["py"])
    got_py, got_sql = [], []
    with conn.transaction(force_rollback=True):
        for at, kind, req in steps:
            o = py.submit_order("p1", req, at, kind=kind)
            got_py.append((o.status.value, codes(o.reason)))
            with claims_only(conn, twin["uid"]):
                r = conn.execute("select * from private.submit_order_at(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                                 [twin["cid"], req.security_id, req.side.value, req.amount_usd, req.quantity,
                                  req.sell_all, None, kind.value, at]).fetchone()
            got_sql.append((r["status"], codes(r["reason"])))
    assert got_sql == got_py
    assert any(s == "ACCEPTED" for s, _ in got_py) or any(c for _, c in got_py)  # scenario is meaningful
    return got_py


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_sql_validation_matches_python(conn, twin, name):
    _check_parity(conn, twin, SCENARIOS[name])


@pytest.mark.parametrize("name", list(CONTINUOUS_SCENARIOS))
def test_sql_continuous_validation_matches_python(conn, twin_continuous, name):
    _check_parity(conn, twin_continuous, CONTINUOUS_SCENARIOS[name])


def test_continuous_mode_refuses_window_orders_and_windows_mode_refuses_continuous(conn, twin):
    got = _check_parity(conn, twin, [(IN_WINDOW, C, R("US:ETF", B, "1000"))])
    assert got == [("REJECTED", ["WINDOW_CLOSED"])]


def test_next_close_matches_the_engine(conn, twin):
    m = twin["py"].market
    for mic in ("XNYS", "XKRX", "XTKS", "ARCX"):
        for at in (MON, utc(2026, 2, 2, 20, 59), utc(2026, 2, 2, 21, 0), utc(2026, 2, 7, 12), utc(2026, 2, 6, 23)):
            sql = conn.execute("select public.next_close(%s, %s) as t", [mic, at]).fetchone()["t"]
            assert sql == m.next_close(mic, at), (mic, at)


def test_database_run_matches_python_engine_exactly(conn, twin):
    py = twin["py"]
    loaded = repository.load_competition(conn, twin["cid"])
    for d in [x for x in (FRIDAY + timedelta(days=i) for i in range(29)) if x.weekday() < 5]:
        assert loaded.comp.snapshots[(twin["pid"], d)].nav == py.snapshots[("p1", d)].nav
    assert loaded.comp.ledger.state(twin["pid"]).positions == py.ledger.state("p1").positions
    assert loaded.comp.ledger.state(twin["pid"]).cash_usd == py.ledger.state("p1").cash_usd


def test_job_is_idempotent(conn, twin):
    count = lambda t: conn.execute(f"select count(*) as n from public.{t}").fetchone()["n"]
    before = {t: count(t) for t in ("ledger_entries", "executions", "nav_snapshots", "nav_snapshot_history")}
    d = date(2026, 1, 30)
    for _ in range(3):
        jobs.run_job(conn, twin["cid"], d, job_now(d))
    assert {t: count(t) for t in before} == before


def test_failed_job_saves_nothing(conn, twin, monkeypatch):
    def boom(*a, **k):
        conn.execute("insert into public.audit_log (actor, action) values ('x', 'PARTIAL')")
        raise RuntimeError("simulated crash halfway")
    monkeypatch.setattr(jobs, "save_results", boom)
    with pytest.raises(RuntimeError):
        jobs.run_job(conn, twin["cid"], date(2026, 2, 2), job_now(date(2026, 2, 2)))
    assert conn.execute("select count(*) as n from public.audit_log where action = 'PARTIAL'").fetchone()["n"] == 0
    run = conn.execute("select * from public.job_runs where competition_id = %s order by id desc limit 1",
                       [twin["cid"]]).fetchone()
    assert run["status"] == "FAILED" and "simulated crash" in run["detail"]["error"]


def test_two_jobs_cannot_run_at_once(conn):
    cid = str(uuid.uuid4())  # a key nobody holds yet (the lock is taken before anything is loaded)
    other = connect()
    with other.transaction():
        other.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"daily:{cid}"])
        with pytest.raises(jobs.JobLocked):
            jobs.run_job(conn, cid, date(2026, 2, 2), job_now(date(2026, 2, 2)))
    other.close()


# ---- the seeded demo (python -m engine.db.seed_demo) matches run_demo() exactly ------------------
def test_seeded_demo_matches_in_memory_demo():
    with connect() as c:
        row = c.execute("select id from public.competitions where slug = 'demo'").fetchone()
        if row is None:
            pytest.skip("demo not seeded (run: supabase db reset && python -m engine.db.seed_demo)")
        cid = str(row["id"])
        db_lb = {r["display_name"]: r for r in c.execute(
            "select * from public.leaderboard_snapshots where competition_id = %s and as_of = %s", [cid, demo.END])}
        db_nav = {(r["display_name"], r["date"]): r["nav"] for r in c.execute(
            "select p.display_name, n.date, n.nav from public.nav_snapshots n join public.participants p "
            "on p.id = n.participant_id where p.competition_id = %s", [cid])}
        db_orders = sorted((r["display_name"], r["security_id"], r["side"], r["status"]) for r in c.execute(
            "select p.display_name, o.security_id, o.side, o.status from public.orders o join public.participants p "
            "on p.id = o.participant_id where p.competition_id = %s and not p.is_benchmark "
            "and o.submitted_at <= %s", [cid, demo.job_time(demo.END)]))  # ignore later API-test orders
    mem = demo.run_demo(verbose=False)
    lb = mem.run_daily(demo.END, demo.job_time(demo.END)).leaderboard
    assert set(db_lb) == {r.name for r in lb}
    for r in lb:
        d = db_lb[r.name]
        assert (d["nav"], d["total_return"], d["annual_volatility"], d["sharpe"], d["risk_adjusted_score"],
                d["rank_return"], d["rank_risk_adjusted"], d["rank_combined"]) == \
               (r.nav, r.total_return, r.annual_volatility, r.sharpe, r.risk_adjusted_score,
                r.rank_return, r.rank_risk_adjusted, r.rank_combined)
    for (pid, d), snap in mem.snapshots.items():
        assert db_nav[(mem.names[pid], d)] == snap.nav
    mem_orders = sorted((mem.names[o.participant_id], o.security_id, o.side.value, o.status.value)
                        for o in mem.orders.values() if o.participant_id not in mem.benchmark_ids)
    assert db_orders == mem_orders
