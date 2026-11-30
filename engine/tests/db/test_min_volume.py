"""Minimum trading volume and no London copies (migration 20261130000001_min_volume_no_london_copies.sql).

- Buys need an average daily traded value (USD) of at least `min_daily_value_usd` (default 1,000,000).
- No figure = allowed. Selling is never checked. 0 switches the rule off.
- London "0xxx.L" copies are never added to the catalog, by the morning job or by hand.
The SQL check and the Python engine must agree exactly (same parity harness as test_db_parity).
"""
from __future__ import annotations

import dataclasses
import json
from decimal import Decimal as D

import psycopg
import pytest

from engine.db.catalog import refresh
from engine.db.securities import add
from engine.models import SecurityKind
from engine.providers.yahoo import CatalogRow, security_id
from engine.reference import is_london_copy
from engine.settings import TradingMode

from .conftest import as_user, make_admin
from .test_catalog import NOW, T, FakeCatalog, etf, fx, quote, sec, stock  # noqa: F401  (fx is a fixture)
from .test_db_parity import B, C, MON, R, S, _check_parity, build_twin

# S1 just under the minimum, S2 exactly at it, BBB (held from the initial portfolio) far under it.
# The others (AAA, ETF, ...) have no figure, which means allowed.
VALUES = {"US:S1": D("999999.99"), "US:S2": D("1000000"), "US:BBB": D("250000")}


def with_values(conn, twin, values=VALUES):
    """Give some securities a daily traded value, in the engine and in the database alike."""
    m = twin["py"].market
    for sid, v in values.items():
        m.securities[sid] = dataclasses.replace(m.securities[sid], avg_daily_value_usd=v)
        conn.execute("insert into public.security_quotes (security_id, last_price, avg_daily_value_usd) "
                     "values (%s, 1, %s) on conflict (security_id) do update set "
                     "avg_daily_value_usd = excluded.avg_daily_value_usd", [sid, v])
    return twin


CONTINUOUS = dict(windows=(), trading_mode=TradingMode.CONTINUOUS, fractional_shares=True,
                  transaction_cost_bps=D("5"), transaction_cost_cap_usd=D("10"))


@pytest.fixture
def twin_volume(conn):
    return with_values(conn, build_twin(conn, **CONTINUOUS))


@pytest.fixture
def twin_volume_off(conn):
    return with_values(conn, build_twin(conn, min_daily_value_usd=D("0"), **CONTINUOUS))


# (steps, expected result of each step) -- checked against SQL AND Python
SCENARIOS = {
    "just under the minimum: refused": ([(MON, C, R("US:S1", B, "1000"))], [("REJECTED", ["LOW_VOLUME"])]),
    "exactly the minimum: allowed": ([(MON, C, R("US:S2", B, "1000"))], [("ACCEPTED", [])]),
    "no figure: allowed": ([(MON, C, R("US:ETF", B, "1000"))], [("ACCEPTED", [])]),
    "low volume held: can be sold": ([(MON, C, R("US:BBB", S, qty="100"))], [("ACCEPTED", [])]),
    "low volume held: sell all": ([(MON, C, R("US:BBB", S, all_=True))], [("ACCEPTED", [])]),
    "low volume held: can't buy more": ([(MON, C, R("US:BBB", B, "1000"))], [("REJECTED", ["LOW_VOLUME"])]),
    "blocked and low volume: both reasons": ([(MON, C, R("US:OFF", B, "1000"))], [("REJECTED", ["INELIGIBLE_SECURITY"])]),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_low_volume_buys_are_refused_sells_never(conn, twin_volume, name):
    steps, expected = SCENARIOS[name]
    assert _check_parity(conn, twin_volume, steps) == expected


def test_minimum_zero_switches_the_rule_off(conn, twin_volume_off):
    got = _check_parity(conn, twin_volume_off, [(MON, C, R("US:S1", B, "1000")), (MON, C, R("US:BBB", B, "1000"))])
    assert got == [("ACCEPTED", []), ("ACCEPTED", [])]


def test_the_message_says_how_much_it_trades(conn, twin_volume):
    with conn.transaction(force_rollback=True):
        from .conftest import claims_only
        with claims_only(conn, twin_volume["uid"]):
            r = conn.execute("select * from private.submit_order_at(%s,%s,'BUY',1000,null,false,null,'CONTINUOUS',%s)",
                             [twin_volume["cid"], "US:BBB", MON]).fetchone()
    assert r["reason"] == "LOW_VOLUME: trades about USD 250,000 a day, the minimum is USD 1,000,000"
    py = twin_volume["py"].submit_order("p1", R("US:BBB", B, "1000"), MON, kind=C)
    assert py.reason == r["reason"]


def test_organizers_can_change_the_minimum_but_not_below_zero(conn, twin_volume):
    admin = make_admin(conn, twin_volume["cid"])
    with as_user(conn, admin):
        conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [twin_volume["cid"],
                                                                             json.dumps({"min_daily_value_usd": 200000})])
    cur = conn.execute("select min_daily_value_usd from public.current_settings where competition_id = %s",
                       [twin_volume["cid"]]).fetchone()
    assert cur["min_daily_value_usd"] == 200000
    with pytest.raises(psycopg.errors.CheckViolation):
        with as_user(conn, admin):
            conn.execute("select public.admin_update_settings(%s, %s::jsonb)", [twin_volume["cid"],
                                                                                 json.dumps({"min_daily_value_usd": -1})])


def test_new_competitions_start_with_usd_1_million(conn):
    default = conn.execute("select column_default from information_schema.columns where table_schema = 'public' "
                           "and table_name = 'competition_settings' and column_name = 'min_daily_value_usd'").fetchone()
    assert default["column_default"] == "1000000"
    from engine.settings import CompetitionSettings
    assert CompetitionSettings.__dataclass_fields__["min_daily_value_usd"].default == D("1000000")


# ---- the catalog -------------------------------------------------------------------------------------
def test_catalog_saves_the_daily_traded_value_in_usd(fx):
    rows = [dataclasses.replace(stock("ZZBIG.KS", "KSC", "KRW", "1600000000000", price="10000"), avg_volume=D("2000")),
            stock("ZZNOVOL.KS", "KSC", "KRW", "1600000000000")]  # Yahoo gave no volume
    refresh(fx, FakeCatalog(stocks={"KSC": rows}), None, NOW, codes=["KSC"])
    assert quote(fx, security_id("XKRX", "ZZBIG.KS"))["avg_daily_value_usd"] == D("15000")  # 2000 x 10000 x 0.00075
    assert quote(fx, security_id("XKRX", "ZZNOVOL.KS"))["avg_daily_value_usd"] is None


def test_catalog_value_of_a_london_stock_quoted_in_pence(fx):
    row = dataclasses.replace(stock("ZZUK.L", "LSE", "GBp", "2000000000", price="1274"), avg_volume=D("1000000"))
    refresh(fx, FakeCatalog(stocks={"LSE": [row]}), None, NOW, codes=["LSE"])
    assert quote(fx, security_id("XLON", "ZZUK.L"))["avg_daily_value_usd"] == D("15925000")  # 12.74 GBP x 1.25 x 1M


def test_catalog_never_adds_london_copies_but_still_adds_normal_london_listings(fx):
    cat = FakeCatalog(stocks={"LSE": [stock("0ZZQ.L", "LSE", "USD", "900000000000"),
                                      stock("ZZUK.L", "LSE", "GBp", "2000000000")]},
                      etfs={"LSE": [etf("0ZZR.L", "LSE", "EUR"), etf("ZZETF.L", "LSE", "GBP")]})
    rep = refresh(fx, cat, None, NOW, codes=["LSE"])
    assert sec(fx, security_id("XLON", "0ZZQ.L")) is None and sec(fx, security_id("XLON", "0ZZR.L")) is None
    assert sec(fx, security_id("XLON", "ZZUK.L")) is not None and sec(fx, security_id("XLON", "ZZETF.L")) is not None
    assert rep.skipped_london_copies == 2


def test_london_copy_rule():
    assert is_london_copy("0QZI.L") and is_london_copy("0a1u.l") and is_london_copy("0QZI.L", "XLON")
    for sym, mic in [("LLOY.L", "XLON"), ("BP.L", "XLON"), ("0300.HK", "XHKG"), ("005930.KS", "XKRX"),
                     ("0QZI.L", "XETR"), ("00QZI.L", "XLON"), ("0QZ.L", "XLON")]:
        assert not is_london_copy(sym, mic), sym


class Resolver:
    def resolve(self, symbol):
        return {"symbol": symbol.upper(), "mic": "XLON", "currency": "USD", "kind": SecurityKind.EQUITY,
                "name": f"{symbol} plc", "id": security_id("XLON", symbol.upper())}


def test_organizers_and_student_requests_cannot_add_london_copies(conn):
    got = add(conn, ["0ZZQ.L", "ZZUK.L"], Resolver())
    assert got[0].startswith("REFUSED 0ZZQ.L") and "home listing" in got[0]
    assert got[1].startswith("ADDED XLON:ZZUK")
    assert sec(conn, security_id("XLON", "0ZZQ.L")) is None


# ---- search --------------------------------------------------------------------------------------------
def test_search_shows_the_figure_and_tradable_search_leaves_out_low_volume(fx):
    rows = [dataclasses.replace(stock("ZZVA.KS", "KSC", "KRW", "1600000000000", price="10000"), avg_volume=D("10")),
            dataclasses.replace(stock("ZZVB.KS", "KSC", "KRW", "1700000000000", price="10000"), avg_volume=D("1000000")),
            stock("ZZVC.KS", "KSC", "KRW", "1800000000000")]
    refresh(fx, FakeCatalog(stocks={"KSC": rows}), None, NOW, codes=["KSC"])
    every = {r["symbol"]: r["avg_daily_value_usd"] for r in fx.execute("select * from public.search_securities('zzv')")}
    assert every == {"ZZVA.KS": D("75"), "ZZVB.KS": D("7500000"), "ZZVC.KS": None}
    tradable = {r["symbol"] for r in fx.execute(
        "select * from public.search_securities('zzv', 'YAHOO', null, null, array['EQUITY'], 25, 0, 1000000)")}
    assert tradable == {"ZZVB.KS", "ZZVC.KS"}  # under the minimum left out; no figure kept
    off = {r["symbol"] for r in fx.execute(
        "select * from public.search_securities('zzv', 'YAHOO', null, null, array['EQUITY'], 25, 0, 0)")}
    assert off == {"ZZVA.KS", "ZZVB.KS", "ZZVC.KS"}
