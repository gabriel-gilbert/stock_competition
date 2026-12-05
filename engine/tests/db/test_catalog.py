"""The securities catalog and student requests, with a fake screener (no internet)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal as D

import psycopg
import pytest

from engine.db.catalog import process_requests, refresh
from engine.providers.yahoo import CatalogRow, security_id
from engine.tests.helpers import make_settings

from .conftest import add_participant, as_user, create_competition, make_admin

NOW = datetime(2026, 11, 24, 1, 0, tzinfo=timezone.utc)
FAR = date(2099, 12, 31)  # a test FX rate dated after any real one, so it is "the latest"
T = datetime(2026, 11, 23, 6, 30, tzinfo=timezone.utc)


def stock(sym, code, ccy, cap, price="100"):
    return CatalogRow(sym, code, "EQUITY", ccy, f"{sym} Corp", D(cap), D(price), T)


def etf(sym, code, ccy, name=None, leveraged=False, price="50"):
    return CatalogRow(sym, code, "ETF", ccy, name or f"{sym} ETF", None, D(price), T, leveraged)


class FakeCatalog:
    def __init__(self, stocks=None, etfs=None, fail=()):
        self._stocks, self._etfs, self.fail = stocks or {}, etfs or {}, set(fail)
        self.prefilters = {}

    def stocks(self, code, min_local_cap):
        if code in self.fail:
            raise RuntimeError("screener down")
        self.prefilters[code] = min_local_cap
        return list(self._stocks.get(code, [])), len(self._stocks.get(code, []))

    def etfs(self, code):
        if code in self.fail:
            raise RuntimeError("screener down")
        return list(self._etfs.get(code, [])), len(self._etfs.get(code, []))


@pytest.fixture
def fx(conn):
    for ccy, rate in [("KRW", "0.00075"), ("GBP", "1.25")]:
        conn.execute("insert into public.fx_rates (dataset, currency, date, usd_per_unit, source) "
                     "values ('REAL', %s, %s, %s, 'TEST')", [ccy, FAR, rate])
    return conn


def sec(conn, sid):
    return conn.execute("select * from public.securities where id = %s", [sid]).fetchone()


def quote(conn, sid):
    return conn.execute("select * from public.security_quotes where security_id = %s", [sid]).fetchone()


def test_stocks_need_usd_1b_measured_in_usd_etfs_all_go_in(fx):
    cat = FakeCatalog(
        stocks={"KSC": [stock("ZZBIG.KS", "KSC", "KRW", "1600000000000"),     # 1.2B USD
                        stock("ZZSMALL.KS", "KSC", "KRW", "1000000000000")]},  # 0.75B USD
        etfs={"KSC": [etf("ZZETF.KS", "KSC", "KRW"), etf("ZZLEV.KS", "KSC", "KRW", "ZZ 2X Leverage", leveraged=True)]})
    rep = refresh(fx, cat, None, NOW, codes=["KSC"])
    assert sec(fx, security_id("XKRX", "ZZBIG.KS"))["kind"] == "EQUITY"
    assert sec(fx, security_id("XKRX", "ZZSMALL.KS")) is None and rep.skipped_small == 1
    assert sec(fx, security_id("XKRX", "ZZETF.KS"))["kind"] == "ETF"
    assert sec(fx, security_id("XKRX", "ZZLEV.KS"))["kind"] == "LEVERAGED_ETF"
    assert sec(fx, security_id("XKRX", "ZZBIG.KS"))["source"] == "CATALOG" and sec(fx, security_id("XKRX", "ZZBIG.KS"))["eligible"]
    assert quote(fx, security_id("XKRX", "ZZBIG.KS"))["market_cap_usd"] == D("1200000000.00000")
    # Yahoo's own filter is only a loose pre-filter in local currency (80% of 1B USD in KRW)
    assert cat.prefilters["KSC"] == pytest.approx(1e9 / 0.00075 * 0.8)


def test_london_prices_in_pence_are_stored_in_pounds(fx):
    refresh(fx, FakeCatalog(stocks={"LSE": [stock("ZZUK.L", "LSE", "GBp", "2000000000", price="1274")]}), None, NOW,
            codes=["LSE"])
    s, q = sec(fx, security_id("XLON", "ZZUK.L")), quote(fx, security_id("XLON", "ZZUK.L"))
    assert s["currency"] == "GBP" and q["price_currency"] == "GBP" and q["last_price"] == D("12.74")
    assert q["market_cap_usd"] == D("2500000000")  # market cap is in pounds already: 2B GBP x 1.25


def test_refresh_only_adds_never_disables_never_undoes_a_block(fx):
    first = FakeCatalog(stocks={"KSC": [stock("ZZBIG.KS", "KSC", "KRW", "1600000000000")]})
    refresh(fx, first, None, NOW, codes=["KSC"])
    fx.execute("update public.securities set eligible = false where id = %s", [security_id("XKRX", "ZZBIG.KS")])  # an organizer blocks it
    # next morning: it fell under 1B and the price changed
    later = FakeCatalog(stocks={"KSC": [stock("ZZBIG.KS", "KSC", "KRW", "900000000000", price="90")]})
    rep = refresh(fx, later, None, NOW, codes=["KSC"])
    s = sec(fx, security_id("XKRX", "ZZBIG.KS"))
    assert s is not None and s["eligible"] is False     # still there, still blocked
    assert rep.added == {"KSC": 0}
    # still above: its snapshot is updated; under 1B it's no longer re-listed, so the old snapshot stays
    assert quote(fx, security_id("XKRX", "ZZBIG.KS"))["last_price"] == D("100")
    refresh(fx, FakeCatalog(stocks={"KSC": [stock("ZZBIG.KS", "KSC", "KRW", "1700000000000", price="110")]}),
            None, NOW, codes=["KSC"])
    assert quote(fx, security_id("XKRX", "ZZBIG.KS"))["last_price"] == D("110")
    assert sec(fx, security_id("XKRX", "ZZBIG.KS"))["eligible"] is False  # listed again, still blocked


def test_one_exchange_failing_does_not_stop_the_others(fx):
    cat = FakeCatalog(etfs={"LSE": [etf("ZZETF.L", "LSE", "GBP")]}, fail={"KSC"})
    rep = refresh(fx, cat, None, NOW, codes=["KSC", "LSE"])
    assert sec(fx, security_id("XLON", "ZZETF.L")) is not None
    assert len(rep.failures) == 1 and rep.failures[0].startswith("KSC")


# ---- requests ----------------------------------------------------------------------------------
class FakeResolver:
    def resolve(self, symbol):
        if symbol == "ZZBAD":
            raise ValueError("ZZBAD: exchange 'OTC' (Other OTC) is not supported")
        return {"symbol": symbol, "mic": "XNAS", "currency": "USD", "kind": __import__("engine.models").models.SecurityKind.EQUITY,
                "name": f"{symbol} Inc.", "id": f"XNAS:{symbol}"}


@pytest.fixture
def people(conn):
    cid, _ = create_competition(conn, make_settings())
    alice, _ = add_participant(conn, cid, "Alice")
    ben, _ = add_participant(conn, cid, "Ben")
    admin = make_admin(conn, cid)
    return dict(alice=alice, ben=ben, admin=admin)


def call(conn, uid, sql, args):
    with as_user(conn, uid):
        return conn.execute(sql, args).fetchone()


def test_student_requests_organizer_approves_job_adds(conn, people):
    r = call(conn, people["alice"], "select * from public.request_security(%s, %s)", ["zznew", "small cap I like"])
    assert r["symbol"] == "ZZNEW" and r["status"] == "PENDING"
    bad = call(conn, people["alice"], "select * from public.request_security(%s, %s)", ["ZZBAD", ""])
    rej = call(conn, people["alice"], "select * from public.request_security(%s, %s)", ["ZZNO", ""])
    for rid, ok in [(r["id"], True), (bad["id"], True), (rej["id"], False)]:
        call(conn, people["admin"], "select * from public.admin_decide_security_request(%s, %s, %s)",
             [rid, ok, "" if ok else "not suitable"])
    process_requests(conn, FakeResolver())
    rows = {x["symbol"]: x for x in conn.execute("select * from public.security_requests where id = any(%s)",
                                                 [[r["id"], bad["id"], rej["id"]]])}
    assert rows["ZZNEW"]["status"] == "ADDED" and sec(conn, "XNAS:ZZNEW")["source"] == "REQUEST"
    assert rows["ZZBAD"]["status"] == "FAILED" and "not supported" in rows["ZZBAD"]["reason"]
    assert rows["ZZNO"]["status"] == "REJECTED" and rows["ZZNO"]["reason"] == "not suitable"
    assert sec(conn, "XNAS:ZZNO") is None


def test_requests_are_private_and_only_organizers_decide(conn, people):
    r = call(conn, people["alice"], "select * from public.request_security(%s, %s)", ["ZZPRIV", ""])
    with as_user(conn, people["ben"]):
        assert conn.execute("select count(*) as n from public.security_requests where id = %s", [r["id"]]).fetchone()["n"] == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        call(conn, people["ben"], "select * from public.admin_decide_security_request(%s, true, '')", [r["id"]])


@pytest.mark.parametrize("symbol,code", [("not a symbol!", "INVALID_SYMBOL"), ("ZZDUP", "ALREADY_REQUESTED")])
def test_bad_or_duplicate_requests_are_refused(conn, people, symbol, code):
    call(conn, people["ben"], "select * from public.request_security(%s, %s)", ["ZZDUP", ""])
    with pytest.raises(psycopg.errors.InvalidParameterValue, match=code):
        call(conn, people["alice"], "select * from public.request_security(%s, %s)", [symbol, ""])


def test_at_most_five_pending_requests_per_student(conn, people):
    for i in range(5):
        call(conn, people["alice"], "select * from public.request_security(%s, %s)", [f"ZZMANY{i}", ""])
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="TOO_MANY_REQUESTS"):
        call(conn, people["alice"], "select * from public.request_security(%s, %s)", ["ZZMANY5", ""])


def test_already_listed_securities_cannot_be_requested(conn, people):
    conn.execute("insert into public.exchanges (mic, name, tz, close_time) values ('XNAS','Nasdaq','America/New_York','16:00') "
                 "on conflict do nothing")
    conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind) "
                 "values ('XNAS:ZZHAVE', 'ZZHAVE', 'XNAS', 'USD', 'Have', 'EQUITY')")
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="ALREADY_AVAILABLE"):
        call(conn, people["alice"], "select * from public.request_security(%s, %s)", ["ZZHAVE", ""])


def test_search_ranks_exact_symbol_then_size_with_the_home_listing_first(fx):
    cat = FakeCatalog(stocks={
        "KSC": [stock("ZZSAM.KS", "KSC", "KRW", "800000000000000")],             # 600B USD, home market
        "LSE": [stock("ZZSAMGDR.L", "LSE", "USD", "650000000000")],             # same company, second listing
    }, etfs={"KSC": [etf("ZZSAMETF.KS", "KSC", "KRW", "ZZSAM Group ETF")]})
    refresh(fx, cat, None, NOW, codes=["KSC", "LSE"])
    fx.execute("update public.securities set name = 'ZZSAM Electronics' where symbol in ('ZZSAM.KS', 'ZZSAMGDR.L')")
    got = [r["symbol"] for r in fx.execute("select * from public.search_securities('zzsam')")]
    assert got == ["ZZSAM.KS", "ZZSAMGDR.L", "ZZSAMETF.KS"]  # exact symbol, its second listing, then the ETF
    assert [r["symbol"] for r in fx.execute("select * from public.search_securities('ZZSAMETF')")][0] == "ZZSAMETF.KS"
    fx.execute("update public.securities set eligible = false where symbol = 'ZZSAMGDR.L'")
    tradable = [r["symbol"] for r in fx.execute(
        "select * from public.search_securities('zzsam', 'YAHOO', null, null, array['EQUITY'])")]
    assert tradable == ["ZZSAM.KS"]  # blocked listing and ETF (type not allowed here) are not offered


def test_search_ranks_companies_by_their_largest_listing_and_filters_by_type(conn):
    for mic, name, tz in [("XNYS", "NYSE", "America/New_York"), ("XLON", "London", "Europe/London")]:
        conn.execute("insert into public.exchanges (mic, name, tz, close_time) values (%s, %s, %s, '16:00') "
                     "on conflict do nothing", [mic, name, tz])
    rows = [  # id, symbol, mic, name, kind, market cap in USD
        ("XNYS:ZZQBIG", "ZZQBIG", "XNYS", "ZZQ Big Co", "EQUITY", 10),       # home listing, small figure...
        ("XLON:ZZQBIG", "ZZQBIG.L", "XLON", "ZZQ Big Co", "EQUITY", 900),   # ...its London listing is the large one
        ("XNYS:ZZQMID", "ZZQMID", "XNYS", "ZZQ Mid Co", "EQUITY", 500),
        ("XNYS:ZZQFND", "ZZQFND", "XNYS", "ZZQ Fund", "ETF", None),
    ]
    for sid, sym, mic, name, kind, cap in rows:
        conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind) values (%s, %s, %s, 'USD', %s, %s)",
                     [sid, sym, mic, name, kind])
        conn.execute("insert into public.security_quotes (security_id, market_cap_usd) values (%s, %s)", [sid, cap])
    got = [r["id"] for r in conn.execute("select * from public.search_securities('zzq')")]
    # Big Co ranks by its largest listing (900 > 500), with its home market first; no figure last
    assert got == ["XNYS:ZZQBIG", "XLON:ZZQBIG", "XNYS:ZZQMID", "XNYS:ZZQFND"]
    etfs = [r["id"] for r in conn.execute("select * from public.search_securities('zzq', 'YAHOO', 'ETF')")]
    assert etfs == ["XNYS:ZZQFND"]
    # the total counts every match, not just the page; a later page continues the same order
    page2 = conn.execute("select * from public.search_securities('zzq', 'YAHOO', null, null, null, 2, 2)").fetchall()
    assert [r["id"] for r in page2] == ["XNYS:ZZQMID", "XNYS:ZZQFND"] and all(r["total"] == 4 for r in page2)
