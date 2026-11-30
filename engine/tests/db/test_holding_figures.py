"""Display figures (migration 20261130000003): purchase cost per holding and each security's last-close change."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest

from engine.tests.helpers import D

from .conftest import add_participant, as_user
from .test_db_parity import build_twin


def reference_costs(conn, pid):
    """An independent average-cost calculation, straight from the ledger rows."""
    rows = conn.execute("select * from public.ledger_entries where participant_id = %s order by effective_at, id",
                        [pid]).fetchall()
    buys = {r["ref"] for r in rows if r["kind"] == "BUY"}
    book: dict[str, list[Decimal]] = {}
    for r in rows:
        if r["security_id"] is None:
            continue
        sh, cost = book.setdefault(r["security_id"], [Decimal(0), Decimal(0)])
        k, sd = r["kind"], r["share_delta"]
        if k == "BUY":
            sh, cost = sh + sd, cost - r["cash_delta_usd"]
        elif k == "FEE" and r["ref"] in buys:
            cost -= r["cash_delta_usd"]
        elif k == "SELL":
            cost = cost * (1 - min(-sd / sh, Decimal(1))) if sh > 0 else cost
            sh += sd
        elif k == "DIVIDEND_REINVEST":
            sh, cost = sh + sd, cost + sd * r["price_local"] * r["fx_usd_per_unit"]
        elif k == "SPLIT":
            sh += sd
        book[r["security_id"]] = [sh, cost]
    return {s: (sh, round(cost, 2)) for s, (sh, cost) in book.items() if sh > 0}


def db_costs(conn, pid):
    return {r["security_id"]: (r["shares"], r["cost_usd"])
            for r in conn.execute("select * from public.holding_costs(%s)", [pid])}


def test_costs_match_an_independent_calculation_for_every_demo_student(conn):
    """The demo has buys, a sell, a reinvested dividend and a split (python -m engine.db.seed_demo)."""
    parts = conn.execute("select p.id, p.display_name from public.participants p join public.competitions c "
                         "on c.id = p.competition_id where c.slug = 'demo'").fetchall()
    if not parts:
        pytest.skip("demo not seeded (run: python -m engine.db.seed_demo)")
    kinds = set()
    for p in parts:
        assert db_costs(conn, p["id"]) == reference_costs(conn, p["id"]), p["display_name"]
        kinds |= {r["kind"] for r in conn.execute("select kind::text from public.ledger_entries where participant_id = %s",
                                                  [p["id"]])}
    assert {"BUY", "SELL", "DIVIDEND_REINVEST", "SPLIT"} <= kinds  # every case is really covered
    # the shares are exactly the holdings
    for p in parts:
        held = {r["security_id"]: r["shares"] for r in conn.execute(
            "select security_id, shares from public.positions where participant_id = %s and shares > 0", [p["id"]])}
        assert {s: v[0] for s, v in db_costs(conn, p["id"]).items()} == held


def test_buy_fees_are_part_of_the_cost(conn):
    """Initial portfolio 50% AAA + 30% BBB at 100, fee 0.05% capped at USD 10 (the parity twin)."""
    from engine.settings import TradingMode
    twin = build_twin(conn, windows=(), trading_mode=TradingMode.CONTINUOUS, fractional_shares=True,
                      transaction_cost_bps=D("5"), transaction_cost_cap_usd=D("10"))
    got = db_costs(conn, twin["pid"])
    assert got["US:AAA"] == (D("4999.9"), D("500000.00"))  # 499,990 for 4,999.9 shares + the USD 10 fee
    assert got["US:BBB"] == (D("2999.9"), D("300000.00"))
    assert got == reference_costs(conn, twin["pid"])


def test_a_student_only_gets_their_own_costs(conn):
    twin = build_twin(conn)
    with as_user(conn, twin["uid"]):
        assert len(conn.execute("select * from public.holding_costs(%s)", [twin["pid"]]).fetchall()) == 2
    other, _ = add_participant(conn, twin["cid"], "Classmate")
    with as_user(conn, other):
        assert conn.execute("select * from public.holding_costs(%s)", [twin["pid"]]).fetchall() == []


def test_change_between_the_last_two_closes_with_and_without_a_split(conn):
    # own securities: other tests may have committed prices for the usual fake ones
    tag = uuid.uuid4().hex[:6].upper()
    plain, split, flat, empty = (f"T{tag}{x}" for x in "PSFE")
    for sid in (plain, split, flat, empty):
        conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind, feed) "
                     "values (%s, %s, 'XNYS', 'USD', 'Test', 'EQUITY', 'TEST')", [sid, sid])
    d1, d2 = date(2026, 3, 30), date(2026, 3, 31)
    for sid, p1, p2 in [(plain, "100", "110"), (split, "100", "55"), (flat, "100", "100")]:
        conn.execute("insert into public.prices (security_id, date, close, source) values (%s,%s,%s,'TEST'), (%s,%s,%s,'TEST'), "
                     "(%s,%s,%s,'TEST')", [sid, date(2026, 3, 27), "90", sid, d1, p1, sid, d2, p2])
    conn.execute("insert into public.corporate_actions (id, security_id, kind, ex_date, ratio, source) "
                 "values (%s, %s, 'SPLIT', %s, 2, 'TEST')", [f"{split}:split", split, d2])
    rows = {r["security_id"]: r for r in conn.execute("select * from public.price_changes(%s)",
                                                       [[plain, split, flat, empty]])}
    assert rows[plain]["change"] == D("0.1") and rows[plain]["last_date"] == d2 and rows[plain]["prev_date"] == d1
    assert abs(rows[split]["change"] - D("0.1")) < D("1e-12")  # 2:1 split: 55 x 2 vs 100 = +10%, not -45%
    assert rows[flat]["change"] == 0
    assert empty not in rows  # no prices: no row


def test_a_partial_sell_removes_its_share_of_the_cost(conn):
    """4,999.9 AAA cost 500,000 (incl. fee). Selling 1,000 at Monday's close leaves 3,999.9 costing
    500,000 x 3,999.9 / 4,999.9 = 399,998.00 (the sell's own fee is not part of the remaining cost)."""
    from engine.settings import TradingMode
    from engine.db import jobs
    from .conftest import claims_only
    from .test_db_parity import MON, job_now
    twin = build_twin(conn, windows=(), trading_mode=TradingMode.CONTINUOUS, fractional_shares=True,
                      transaction_cost_bps=D("5"), transaction_cost_cap_usd=D("10"))
    with claims_only(conn, twin["uid"]):
        r = conn.execute("select * from private.submit_order_at(%s, 'US:AAA', 'SELL', null, 1000, false, null, "
                         "'CONTINUOUS', %s)", [twin["cid"], MON]).fetchone()
    assert r["status"] == "ACCEPTED"
    jobs.run_job(conn, twin["cid"], date(2026, 2, 2), job_now(date(2026, 2, 2)))
    got = db_costs(conn, twin["pid"])
    assert got["US:AAA"] == (D("3999.9"), D("399998.00"))
    assert got["US:BBB"] == (D("2999.9"), D("300000.00"))  # untouched
    assert got == reference_costs(conn, twin["pid"])
