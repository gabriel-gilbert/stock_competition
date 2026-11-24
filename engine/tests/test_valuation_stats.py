import math
import statistics
from datetime import date

from engine.calendar import global_trading_days
from engine.leaderboard import build_leaderboard, competition_ranks
from engine.ledger import Ledger
from engine.models import OrderSide, PriceBar
from engine.orders import OrderRequest
from engine.stats import (annualized_volatility, compute_stats, daily_returns, max_drawdown,
                          risk_adjusted_score, sharpe_ratio)
from engine.valuation import value_portfolio

from .helpers import FEB2, FRIDAY, IN_WINDOW, SAT, D, flat_market, make_comp, run, run_through, utc

FEB5, FEB6, FEB13 = date(2026, 2, 5), date(2026, 2, 6), date(2026, 2, 13)


def started(m, alloc=(("US:AAA", "1"),), participants=("p1",), **kw):
    c = make_comp(m, participants=participants, **kw)
    for p in participants:
        c.submit_initial_portfolio(p, [(s, D(w)) for s, w in alloc], SAT)
    return c


# ---------------- valuation -----------------------------------------------------------------------
def test_rebalance_creates_no_artificial_gain_or_loss():
    m = flat_market(overrides={"US:AAA": {FEB2: "120", date(2026, 2, 3): "125"}, "US:LEV": {date(2026, 2, 3): "110"}})
    c = started(m, participants=("trader", "holder"))
    run_through(c, date(2026, 1, 30))
    c.submit_order("trader", OrderRequest("US:AAA", OrderSide.SELL, sell_all=True), IN_WINDOW)
    c.submit_order("trader", OrderRequest("US:LEV", OrderSide.BUY, amount_usd=D("1000000")), IN_WINDOW)
    run(c, FEB2)
    t, h = c.snapshots[("trader", FEB2)].nav, c.snapshots[("holder", FEB2)].nav
    assert t == h == D("1200000")  # same NAV at the rebalance close: no jump
    run(c, date(2026, 2, 3))
    # afterwards each NAV follows its own holdings
    assert c.snapshots[("trader", date(2026, 2, 3))].nav == D("10000") * 110 + D("200000")
    assert c.snapshots[("holder", date(2026, 2, 3))].nav == D("1250000")


def test_holiday_carry_forward_is_final_but_missing_data_is_provisional():
    m = flat_market(holidays={"XTKS": {FEB5}}, drop={"KR:DDD": {FEB5}})
    c = started(m, alloc=(("JP:CCC", "0.4"), ("US:AAA", "0.4")), participants=("jp",))
    c2 = started(m, alloc=(("KR:DDD", "0.4"),), participants=("kr",))
    run_through(c, FEB5)
    run_through(c2, FEB5)
    assert c.snapshots[("jp", FEB5)].status == "FINAL"  # Tokyo holiday: last close carried forward
    snap = c2.snapshots[("kr", FEB5)]
    assert snap.status == "PROVISIONAL" and any(p.kind == "MISSING_PRICE" for p in snap.problems)


def test_data_not_downloaded_yet_is_provisional():
    m = flat_market()
    c = started(m)
    run_through(c, FEB5)
    m.fetched_through["US:AAA"] = date(2026, 2, 4)
    m._bars["US:AAA"] = [b for b in m._bars["US:AAA"] if b.date <= date(2026, 2, 4)]  # noqa: SLF001
    m._bar_dates["US:AAA"] = [b.date for b in m._bars["US:AAA"]]  # noqa: SLF001
    run(c, FEB6)
    assert c.snapshots[("p1", FEB6)].status == "PROVISIONAL"


def test_stale_price_alert_after_five_trading_days():
    m = flat_market(drop={"KR:DDD": set(global_trading_days(date(2026, 2, 2), FEB13))})
    c = started(m, alloc=(("KR:DDD", "0.5"),))
    r = run_through(c, FEB13)
    assert any(p.kind == "STALE_PRICE" for p in r.exceptions)


def test_nav_can_be_rebuilt_from_the_ledger_alone():
    m = flat_market(overrides={"US:AAA": {FEB2: "120"}, "JP:CCC": {FEB5: "1100"}},
                    fx_overrides={"JPY": {FEB6: "0.0069"}})
    c = started(m, alloc=(("US:AAA", "0.5"), ("JP:CCC", "0.3")))
    run_through(c, date(2026, 1, 30))
    c.submit_order("p1", OrderRequest("US:AAA", OrderSide.SELL, quantity=D("1000")), IN_WINDOW)
    run_through(c, FEB13, start=FEB2)
    rebuilt = Ledger(c.ledger.all_entries())
    for d in global_trading_days(FRIDAY, FEB13):
        assert value_portfolio(rebuilt, "p1", m, d).nav == c.snapshots[("p1", d)].nav


def test_price_correction_recompute_is_audited():
    m = flat_market()
    c = started(m)
    run_through(c, FEB6)
    assert c.snapshots[("p1", FEB5)].nav == D("1000000")
    m.add_price(PriceBar("US:AAA", FEB5, D("101"), None, "SYNTHETIC-CORRECTED"))
    c.recompute_from(FEB5, actor="admin1", reason="provider corrected Feb 5 close", now=utc(2026, 2, 9))
    run(c, FEB6)
    assert c.snapshots[("p1", FEB5)].nav == D("1010000")
    assert any(a.action == "RECOMPUTE_NAV" and "2026-02-05" in a.detail for a in c.audit)
    assert any(a.action == "REQUEST_RECOMPUTE" and a.actor == "admin1" for a in c.audit)


# ---------------- statistics: checked against an independent float implementation ----------------
NAVS = [D(x) for x in ("1010000", "1005000", "1020000", "1015500", "1030000", "1001000", "1012000")]
DATES = global_trading_days(date(2026, 1, 5), date(2026, 1, 13))


def test_daily_returns_chain_to_cumulative_return():
    rets = daily_returns(list(zip(DATES, NAVS)), D("1000000"))
    prod = D(1)
    for _, r in rets:
        prod *= 1 + r
    assert abs(prod - NAVS[-1] / D("1000000")) < D("1e-20")


def test_volatility_sharpe_and_score_match_independent_calculation():
    rets = [r for _, r in daily_returns(list(zip(DATES, NAVS)), D("1000000"))]
    fl = [float(r) for r in rets]
    vol = annualized_volatility(rets)
    assert math.isclose(float(vol), statistics.stdev(fl) * math.sqrt(252), rel_tol=1e-12)
    rf = [D("0.0504") / 252] * len(rets)
    ex = [x - 0.0504 / 252 for x in fl]
    assert math.isclose(float(sharpe_ratio(rets, rf)), statistics.mean(ex) / statistics.stdev(ex) * math.sqrt(252),
                        rel_tol=1e-12)
    cum = NAVS[-1] / D("1000000") - 1
    score = risk_adjusted_score(cum, vol, len(rets), D("0.5"))
    assert math.isclose(float(score), 0.012 - 0.5 * float(vol) * math.sqrt(len(rets) / 252), rel_tol=1e-12)


def test_degenerate_cases_never_divide_by_zero():
    assert annualized_volatility([D("0.01")]) is None
    assert sharpe_ratio([D("0.001")] * 5, [D("0.001")] * 5) is None  # zero excess volatility
    assert risk_adjusted_score(D("0.1"), None, 1, D("0.5")) is None
    s = compute_stats("p", [(DATES[0], D("1000000"))], {}, D("1000000"), D("0.5"), 63)
    assert s.annual_volatility is None and s.sharpe is None and not s.risk_ranking_eligible


def test_max_drawdown():
    assert max_drawdown([D(100), D(120), D(90), D(130), D(117)]) == D(90) / D(120) - 1


# ---------------- leaderboards -------------------------------------------------------------------
def test_competition_ranks_share_ties():
    assert competition_ranks([("a", D("0.1")), ("b", D("0.3")), ("c", D("0.1")), ("d", D("-0.2"))]) == \
        {"b": 1, "a": 2, "c": 2, "d": 4}


def test_risk_adjusted_ranking_requires_minimum_observations():
    m = flat_market(overrides={"US:AAA": {d: str(100 + (i % 3)) for i, d in enumerate(global_trading_days(date(2026, 1, 5), date(2026, 3, 31)))}})
    c = make_comp(m, participants=("risky", "calm"), min_risk_observations=10)
    c.submit_initial_portfolio("risky", [("US:AAA", D("0.9"))], SAT)
    # "calm" submits nothing and stays 100 % cash (zero volatility is a valid, rankable score)
    r = run_through(c, date(2026, 1, 13))  # 7 returns: not eligible yet
    assert all(row.rank_risk_adjusted is None and row.rank_combined is None for row in r.leaderboard)
    r = run_through(c, date(2026, 1, 20), start=date(2026, 1, 14))
    assert all(row.rank_risk_adjusted is not None for row in r.leaderboard)


def test_leaderboard_orders_by_return_and_combines_ranks():
    from engine.stats import PerformanceStats

    mk = lambda pid, cum, score: PerformanceStats(pid, DATES[-1], D(1), D(cum), 70, D("0.2"), D(1),
                                                  None if score is None else D(score), D(0), 3, score is not None)
    rows = build_leaderboard([mk("a", "0.30", "0.05"), mk("b", "0.20", "0.15"), mk("c", "0.10", "0.10"),
                              mk("d", "0.40", None)], {"a": "A", "b": "B", "c": "C", "d": "D"})
    assert [r.participant_id for r in rows] == ["d", "a", "b", "c"]
    by = {r.participant_id: r for r in rows}
    assert (by["a"].rank_risk_adjusted, by["b"].rank_risk_adjusted, by["c"].rank_risk_adjusted) == (3, 1, 2)
    assert by["d"].rank_risk_adjusted is None and by["d"].rank_combined is None
    # averages: a (2+3)/2=2.5, b (3+1)/2=2, c (4+2)/2=3
    assert (by["b"].rank_combined, by["a"].rank_combined, by["c"].rank_combined) == (1, 2, 3)


# ---------------- end-to-end demo ----------------------------------------------------------------
def test_demo_competition_end_to_end():
    from engine.demo import END, run_demo
    from engine.ledger import EntryKind

    c = run_demo(verbose=False)
    lb = c.run_daily(END, utc(2026, 5, 1, 0, 30)).leaderboard
    assert {r.name for r in lb} == {"Alice", "Ben", "Chen", "Divya"}
    for pid in c.participants:
        snap = c.snapshots[(pid, END)]
        assert snap.status == "FINAL"
        st = c.ledger.state(pid)
        assert st.cash_usd >= 0 and all(q > 0 for q in st.positions.values()) and st.holdings_count <= 10
        # cumulative return equals the product of the daily returns
        navs = c.nav_series(pid, END)
        prod = D(1)
        for _, r in daily_returns(navs, D("1000000")):
            prod *= 1 + r
        assert abs(prod - navs[-1][1] / D("1000000")) < D("1e-20")
    kinds = {e.kind for e in c.ledger.all_entries()}
    assert {EntryKind.SPLIT, EntryKind.DIVIDEND_REINVEST, EntryKind.BUY, EntryKind.SELL} <= kinds
    # the demo can never be mistaken for real data
    assert all(b.source == "SYNTHETIC" for sid in c.market.securities for b in c.market.bars(sid))
    assert all(sid.startswith("SYN:") for sid in c.market.securities)


# ---------------- several benchmarks ------------------------------------------------------------
def test_several_benchmarks_are_valued_but_never_ranked():
    from engine.models import OrderKind

    m = flat_market(overrides={"US:ETF": {FEB2: "110"}, "US:BBB": {FEB2: "90"}})
    c = started(m, participants=("p1", "p2"))
    for bid, sid in (("bench-spy", "US:ETF"), ("bench-qqq", "US:BBB")):
        c._register(bid, bid)  # noqa: SLF001 (what the database job restores)
        c.benchmark_ids.add(bid)
        c._submit(bid, OrderRequest(sid, OrderSide.BUY, amount_usd=D("1000000")), OrderKind.INITIAL, SAT,  # noqa: SLF001
                  actor="system")
    r = run_through(c, FEB2)
    assert sorted(c.participants) == ["p1", "p2"]
    assert {row.participant_id for row in r.leaderboard} == {"p1", "p2"}
    assert len(r.leaderboard) == 2  # the benchmarks take no place in the ranking
    assert c.snapshots[("bench-spy", FEB2)].nav == D("1100000")
    assert c.snapshots[("bench-qqq", FEB2)].nav == D("900000")
    try:
        c.submit_order("bench-qqq", OrderRequest("US:AAA", OrderSide.BUY, amount_usd=D("1")), IN_WINDOW)
        raise AssertionError("a benchmark must not trade")
    except PermissionError:
        pass
