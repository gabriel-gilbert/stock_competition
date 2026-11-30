from datetime import date

from engine.corporate_actions import check_adjusted_close
from engine.ledger import EntryKind
from engine.marketdata import MarketData
from engine.models import ActionKind, CorporateAction, OrderSide, PriceBar, Security, SecurityKind
from engine.orders import OrderRequest
from engine.reference import EXCHANGES

from .helpers import FEB2, FRIDAY, IN_WINDOW, SAT, D, flat_market, make_comp, run, run_through, utc

FEB9, FEB10, FEB11 = date(2026, 2, 9), date(2026, 2, 10), date(2026, 2, 11)


def div(sid, ex, amount, ccy="USD", aid=None):
    return CorporateAction(aid or f"{sid}:div:{ex}", sid, ActionKind.DIVIDEND, ex, amount=D(amount), currency=ccy)


def started(m, alloc=(("US:AAA", "1"),), participants=("p1",), **kw):
    # These tests check the dividend mechanics on GROSS amounts; the tax has its own tests (test_dividend_tax.py).
    kw.setdefault("dividend_tax_rate", D("0"))
    c = make_comp(m, participants=participants, **kw)
    for p in participants:
        c.submit_initial_portfolio(p, [(s, D(w)) for s, w in alloc], SAT)
    return c


# ---------------- dividends ---------------------------------------------------------------------
def test_dividend_reinvested_on_ex_date_causes_no_artificial_gain_or_loss():
    m = flat_market(overrides={"US:AAA": {FEB10: "98", FEB11: "99"}}, actions=[div("US:AAA", FEB10, "2")])
    c = started(m)
    run_through(c, FEB11)
    nav9, nav10, nav11 = (c.snapshots[("p1", d)].nav for d in (FEB9, FEB10, FEB11))
    assert nav9 == D("1000000")
    assert abs(nav10 - nav9) < D("0.01")  # price drop exactly offset by reinvested dividend
    shares = c.ledger.state("p1").shares("US:AAA")
    assert shares == D("10000") + D("204.08163265")
    # Total return equals the dividend-adjusted (adj-close style) return: (98 + 2) / 100 * 99 / 98
    expected = D("1000000") * (D("100") / D("100")) * (D("99") / D("98"))
    assert abs(nav11 - expected) < D("0.01")


def test_dividend_applied_only_once_even_if_job_reruns():
    m = flat_market(overrides={"US:AAA": {FEB10: "98"}}, actions=[div("US:AAA", FEB10, "2")])
    c = started(m)
    run_through(c, FEB10)
    for _ in range(3):
        run(c, FEB10)
    reinvest = [e for e in c.ledger.all_entries() if e.kind == EntryKind.DIVIDEND_REINVEST]
    assert len(reinvest) == 1


def test_entitlement_buyer_on_ex_date_gets_nothing_seller_gets_cash():
    m = flat_market(overrides={"US:BBB": {FEB2: "97"}}, actions=[div("US:BBB", FEB2, "3")])
    c = started(m, alloc=(("US:BBB", "0.5"),), participants=("buyer", "seller"))
    run_through(c, date(2026, 1, 30))
    c.submit_order("buyer", OrderRequest("US:BBB", OrderSide.BUY, amount_usd=D("97000")), IN_WINDOW)
    c.submit_order("seller", OrderRequest("US:BBB", OrderSide.SELL, sell_all=True), IN_WINDOW)
    run(c, FEB2)
    b = c.ledger.state("buyer")
    # buyer: 5000 initial shares entitled; the 1000 bought at the ex-date close are not
    reinvest = [e for e in c.ledger.entries_for("buyer") if e.kind == EntryKind.DIVIDEND_REINVEST][0]
    assert reinvest.share_delta == (D("5000") * 3 / 97).quantize(D("0.00000001"), rounding="ROUND_DOWN")
    assert b.shares("US:BBB") == D("6000") + reinvest.share_delta
    # seller: sold everything at the ex-date close, still entitled -> paid in cash, no position re-created
    s = c.ledger.state("seller")
    assert s.shares("US:BBB") == 0 and s.holdings_count == 0
    assert s.cash_usd == D("500000") + D("5000") * 97 + D("15000")


def test_partial_sale_before_ex_date_reduces_entitlement():
    m = flat_market(actions=[div("US:AAA", FEB10, "1")])
    c = started(m)
    run_through(c, date(2026, 1, 30))
    c.submit_order("p1", OrderRequest("US:AAA", OrderSide.SELL, quantity=D("4000")), IN_WINDOW)
    run_through(c, FEB10, start=FEB2)
    e = [e for e in c.ledger.entries_for("p1") if e.kind == EntryKind.DIVIDEND_REINVEST][0]
    assert e.share_delta == D("60")  # 6000 shares x 1 USD / 100


def test_dividend_in_a_different_currency_than_the_listing():
    m = flat_market(actions=[div("JP:CCC", FEB10, "0.67", ccy="USD")])
    c = started(m, alloc=(("JP:CCC", "0.5"),))
    run_through(c, FEB10)
    held = D("74626")  # floor(500000 / (1000 * 0.0067))
    e = [e for e in c.ledger.entries_for("p1") if e.kind == EntryKind.DIVIDEND_REINVEST][0]
    # 0.67 USD = 100 JPY per share -> 100 / 1000 = 0.1 new share per share
    assert e.share_delta == held * D("0.1")


def test_missing_ex_date_price_is_flagged_then_processed_when_it_arrives():
    m = flat_market(actions=[div("US:AAA", FEB10, "2")], drop={"US:AAA": {FEB10}})
    c = started(m)
    r = run_through(c, FEB10)
    assert any(x.kind == "MISSING_PRICE" for x in r.exceptions)
    assert not [e for e in c.ledger.all_entries() if e.kind == EntryKind.DIVIDEND_REINVEST]
    assert c.snapshots[("p1", FEB10)].status == "PROVISIONAL"
    m.add_price(PriceBar("US:AAA", FEB10, D("98"), None, "SYNTHETIC"))  # late data arrives
    run(c, FEB11)
    assert [e for e in c.ledger.all_entries() if e.kind == EntryKind.DIVIDEND_REINVEST]
    assert c.snapshots[("p1", FEB10)].status == "FINAL"


# ---------------- splits ------------------------------------------------------------------------
def test_split_doubles_shares_without_changing_value_and_shares_can_be_sold():
    split = CorporateAction("US:AAA:split", "US:AAA", ActionKind.SPLIT, date(2026, 1, 20), ratio=D("2"))
    m = flat_market(overrides={"US:AAA": {date(2026, 1, 20): "50"}}, actions=[split])
    c = started(m)
    run_through(c, date(2026, 1, 30))
    assert c.ledger.state("p1").shares("US:AAA") == D("20000")
    assert c.snapshots[("p1", date(2026, 1, 19))].nav == c.snapshots[("p1", date(2026, 1, 20))].nav == D("1000000")
    c.submit_order("p1", OrderRequest("US:AAA", OrderSide.SELL, quantity=D("15000")), IN_WINDOW)
    run(c, FEB2)
    s = c.ledger.state("p1")
    assert s.shares("US:AAA") == D("5000") and s.cash_usd == D("750000")


def test_adjusted_close_cross_check_detects_missing_dividend():
    sec = Security("US:X", "X", "XNYS", "USD", "X", SecurityKind.EQUITY)
    bars = [PriceBar("US:X", date(2026, 2, 2), D("100"), D("98"), "T"),
            PriceBar("US:X", date(2026, 2, 3), D("98"), D("98"), "T")]  # adj says: no loss -> dividend of 2
    m = MarketData([EXCHANGES["XNYS"]], [sec], bars)
    assert check_adjusted_close(m, "US:X", date(2026, 2, 2), date(2026, 2, 3))
    m.add_action(div("US:X", date(2026, 2, 3), "2"))
    assert not check_adjusted_close(m, "US:X", date(2026, 2, 2), date(2026, 2, 3))


# ---------------- FX ----------------------------------------------------------------------------
def test_flat_local_price_still_moves_in_usd_with_fx():
    m = flat_market(fx_overrides={"JPY": {FEB10: "0.00737"}})  # yen +10 % vs USD
    c = started(m, alloc=(("JP:CCC", "1"),))
    run_through(c, FEB10)
    snap9, snap10 = c.snapshots[("p1", FEB9)], c.snapshots[("p1", FEB10)]
    assert snap9.securities_value * D("1.1") - snap10.securities_value < D("0.000001")
    assert snap10.nav / snap9.nav - 1 > D("0.0999")


def test_every_trade_records_fx_rate_and_source():
    c = started(flat_market(), alloc=(("KR:DDD", "0.5"),))
    e = run(c, FRIDAY).executions[0]
    assert e.fx_usd_per_unit == D("0.00075") and e.fx_source == "SYNTHETIC" and e.currency == "KRW"
    # 500,000 USD / (10,000 KRW * 0.00075) = 66,666.67 -> 66,666 shares
    assert e.quantity == D("66666")


def test_missing_fx_makes_order_wait_not_guess():
    m = flat_market()
    m._fx["KRW"].clear()  # noqa: SLF001 - simulate a provider outage
    m._fx_dates["KRW"].clear()  # noqa: SLF001
    c = started(m, alloc=(("KR:DDD", "0.5"),))
    r = run(c, FRIDAY)
    assert not r.executions and any(x.kind == "MISSING_FX" for x in r.exceptions)


def test_exchange_close_times_follow_daylight_saving():
    ny, paris, seoul = EXCHANGES["XNYS"], EXCHANGES["XPAR"], EXCHANGES["XKRX"]
    assert ny.close_datetime(date(2026, 1, 5)) == utc(2026, 1, 5, 21)
    assert ny.close_datetime(date(2026, 3, 9)) == utc(2026, 3, 9, 20)  # US DST started 8 March
    assert paris.close_datetime(date(2026, 3, 27)) == utc(2026, 3, 27, 16, 30)
    assert paris.close_datetime(date(2026, 3, 30)) == utc(2026, 3, 30, 15, 30)  # EU DST started 29 March
    assert seoul.close_datetime(date(2026, 7, 1)) == utc(2026, 7, 1, 6, 30)  # no DST in Korea
