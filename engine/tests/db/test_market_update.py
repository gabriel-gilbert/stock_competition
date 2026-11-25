"""The daily market-data update, with fake providers (no internet) so every case is controlled."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from engine.db.market_update import run_update
from engine.models import ActionKind, CorporateAction, FxRate, PriceBar, RiskFreeRate
from engine.providers.yahoo import FetchResult

NOW = datetime(2026, 11, 21, 1, 0, tzinfo=timezone.utc)  # Sat 09:00 Beijing: Friday 20 Nov is final everywhere
SESSIONS = [date(2026, 11, d) for d in (9, 10, 11, 12, 13, 16, 17, 18, 19, 20)]
TEST_SECS = ["XNAS:TST1", "XNAS:TST2", "XKRX:TST3"]


class FakePrices:
    def __init__(self, closes: dict[str, dict[date, str]], actions=None, errors=None, currency=None):
        self.closes, self.actions, self.errors, self.currency = closes, actions or {}, errors or {}, currency or {}
        self.calls = []

    def fetch(self, sec, exchange, start, end, now):
        self.calls.append(sec.id)
        if sec.id in self.errors:
            return FetchResult(sec.id, error=self.errors[sec.id])
        bars = [PriceBar(sec.id, d, D(v), D(v), "FAKE") for d, v in sorted(self.closes.get(sec.id, {}).items())
                if start <= d <= end]
        return FetchResult(sec.id, bars, list(self.actions.get(sec.id, [])), self.currency.get(sec.id, sec.currency))


class FakeFx:
    name = "FAKE-ECB"

    def supported(self):
        return {"KRW", "EUR"}

    def fetch_fx(self, currencies, start, end):
        return [FxRate(c, d, D("0.00075"), "FAKE-ECB") for c in currencies for d in SESSIONS if start <= d <= end]


class FakeFallbackFx:
    def fetch_fx(self, currency, start, end):
        return []


class FakeRf:
    def fetch_risk_free(self, start, end):
        return [RiskFreeRate(d, D("0.0423"), "FAKE-TREASURY") for d in SESSIONS if start <= d <= end]


def providers(prices):
    return {"prices": prices, "fx": FakeFx(), "fx_fallback": FakeFallbackFx(), "risk_free": FakeRf()}


@pytest.fixture
def secs(conn):
    for mic, name, tz, t in [("XNAS", "Nasdaq", "America/New_York", "16:00"), ("XKRX", "KRX", "Asia/Seoul", "15:30")]:
        conn.execute("insert into public.exchanges values (%s,%s,%s,%s) on conflict do nothing", [mic, name, tz, t])
    for sid, mic, ccy in [("XNAS:TST1", "XNAS", "USD"), ("XNAS:TST2", "XNAS", "USD"), ("XKRX:TST3", "XKRX", "KRW")]:
        conn.execute("insert into public.securities (id, symbol, mic, currency, name, kind) values (%s,%s,%s,%s,%s,'EQUITY')",
                     [sid, sid.split(":")[1], mic, ccy, sid])
    # Full price history is only downloaded for securities someone holds or has an open order in.
    for sid in TEST_SECS:
        make_active(conn, sid)
    return conn


def make_active(conn, sid):
    cid = conn.execute("insert into public.competitions (slug, name, dataset) values (%s, 'MU test', 'TEST') returning id",
                       [f"mu-{sid.lower().replace(':', '-')}"]).fetchone()["id"]
    pid = conn.execute("insert into public.participants (competition_id, display_name, status, is_benchmark) "
                       "values (%s, 'holder', 'APPROVED', true) returning id", [cid]).fetchone()["id"]
    conn.execute("insert into public.orders (competition_id, participant_id, security_id, side, kind, amount_usd, status) "
                 "values (%s, %s, %s, 'BUY', 'INITIAL', 1000, 'ACCEPTED')", [cid, pid, sid])


def full(v="100"):
    return {d: v for d in SESSIONS}


def run(conn, prices, now=NOW, since=date(2026, 11, 9)):
    return run_update(conn, providers(prices), now=now, since=since, only=TEST_SECS)


def through(conn, sid):
    return conn.execute("select fetched_through from public.price_fetch_status where security_id = %s", [sid]).fetchone()["fetched_through"]


def issues(conn, kind):
    return conn.execute("select * from public.data_exceptions where kind = %s and status = 'OPEN' and security_id = any(%s)",
                        [kind, TEST_SECS]).fetchall()


def test_first_run_stores_everything_and_marks_completeness(secs):
    split = CorporateAction("XNAS:TST1:SPLIT:2026-11-16", "XNAS:TST1", ActionKind.SPLIT, date(2026, 11, 16), ratio=D("2"))
    p = FakePrices({s: full() for s in TEST_SECS}, actions={"XNAS:TST1": [split]})
    # The risk-free update re-checks the last 10 days it already has (real local data may exist)
    last_rf = secs.execute("select max(date) as d from public.risk_free_rates where dataset = 'REAL'").fetchone()["d"]
    rf_from = last_rf - timedelta(days=10) if last_rf else SESSIONS[0]
    r = run(secs, p)
    assert r.failures == [] and r.bars_inserted == 30 and r.actions_inserted == 1
    assert {through(secs, s) for s in TEST_SECS} >= {date(2026, 11, 20)}
    # (rates already in the database, e.g. real ones from an earlier download, are kept as they are)
    assert secs.execute("select count(*) as n from public.fx_rates where dataset = 'REAL' and currency = 'KRW' "
                        "and date = any(%s)", [SESSIONS]).fetchone()["n"] == 10
    covered = [d for d in SESSIONS if d >= rf_from]
    assert secs.execute("select count(*) as n from public.risk_free_rates where dataset = 'REAL' "
                        "and date = any(%s)", [covered]).fetchone()["n"] == len(covered)
    job = secs.execute("select * from public.job_runs where job = 'market_data' order by id desc limit 1").fetchone()
    assert job["status"] == "SUCCESS"


def test_rerun_changes_nothing(secs):
    p = FakePrices({s: full() for s in TEST_SECS})
    run(secs, p)
    r = run(secs, p)
    assert (r.bars_inserted, r.bars_revised, r.actions_inserted) == (0, 0, 0)


def test_small_correction_applied_with_history_and_recompute_large_one_held_back(secs):
    run(secs, FakePrices({s: full() for s in TEST_SECS}))
    corrected = {s: full() for s in TEST_SECS}
    corrected["XNAS:TST1"][date(2026, 11, 18)] = "101"   # +1 %: provider fix
    corrected["XNAS:TST2"][date(2026, 11, 18)] = "150"   # +50 %: suspicious
    r = run(secs, FakePrices(corrected))
    px = lambda s: secs.execute("select close, source from public.prices where security_id = %s and date = '2026-11-18'",
                                [s]).fetchone()
    assert px("XNAS:TST1")["close"] == D("101") and px("XNAS:TST1")["source"].endswith("CORRECTED")
    assert secs.execute("select old_close from public.price_revisions where security_id = 'XNAS:TST1'").fetchone()["old_close"] == 100
    assert secs.execute("select count(*) as n from public.recompute_requests where from_date = '2026-11-18' "
                        "and reason like '%%TST1%%'").fetchone()["n"] >= 1
    assert px("XNAS:TST2")["close"] == D("100") and issues(secs, "LARGE_REVISION")
    assert r.bars_revised == 1


def test_one_failing_symbol_does_not_stop_the_others(secs):
    r = run(secs, FakePrices({s: full() for s in TEST_SECS}, errors={"XNAS:TST2": "HTTP 429 Too Many Requests"}))
    assert len(r.failures) == 1 and through(secs, "XNAS:TST1") == date(2026, 11, 20)
    assert issues(secs, "FETCH_FAILED")[0]["message"].startswith("HTTP 429")
    st = secs.execute("select last_error from public.price_fetch_status where security_id = 'XNAS:TST2'").fetchone()
    assert "429" in st["last_error"]


def test_wrong_currency_is_not_stored(secs):
    run(secs, FakePrices({s: full() for s in TEST_SECS}, currency={"XKRX:TST3": "USD"}))
    assert secs.execute("select count(*) as n from public.prices where security_id = 'XKRX:TST3'").fetchone()["n"] == 0
    assert issues(secs, "CURRENCY_MISMATCH")


def test_recent_gap_makes_orders_wait_old_gap_is_accepted(secs):
    gappy = {s: full() for s in TEST_SECS}
    del gappy["XNAS:TST1"][date(2026, 11, 19)]          # only TST1 misses 19 Nov
    run(secs, FakePrices(gappy))
    assert through(secs, "XNAS:TST1") == date(2026, 11, 18)  # 2 days old: orders on TST1 wait
    assert issues(secs, "MISSING_PRICE")
    later = NOW + timedelta(days=5)
    for s in TEST_SECS:
        gappy[s].update({date(2026, 11, 23): "100", date(2026, 11, 24): "100"})
    run(secs, FakePrices(gappy), now=later)
    assert secs.execute("select count(*) as n from public.security_no_trade_days where security_id = 'XNAS:TST1' "
                        "and date = '2026-11-19'").fetchone()["n"] == 1
    assert through(secs, "XNAS:TST1") >= date(2026, 11, 24)  # accepted gap: the competition keeps going


def test_exchange_wide_gap_becomes_an_inferred_holiday(secs):
    data = {s: full() for s in TEST_SECS}
    for s in ("XNAS:TST1", "XNAS:TST2"):
        del data[s][date(2026, 11, 12)]
    run(secs, data and FakePrices(data))
    assert secs.execute("select source from public.exchange_holidays where mic = 'XNAS' and date = '2026-11-12'"
                        ).fetchone()["source"] == "INFERRED"
    assert issues(secs, "INFERRED_HOLIDAY")


def test_demo_and_test_securities_are_never_fetched(secs):
    secs.execute("insert into public.exchanges values ('ARCX','Arca','America/New_York','16:00') on conflict do nothing")
    secs.execute("insert into public.securities (id, symbol, mic, currency, name, kind, feed) values "
                 "('SYN:ZZZ','SYN-ZZZ','ARCX','USD','fake','ETF','SYNTHETIC'), ('XNAS:TSTX','AAA','XNAS','USD','test','ETF','TEST')")
    p = FakePrices({s: full() for s in TEST_SECS})
    run_update(secs, providers(p), now=NOW, since=date(2026, 11, 9), only=TEST_SECS + ["SYN:ZZZ", "XNAS:TSTX"])
    assert "SYN:ZZZ" not in p.calls and "XNAS:TSTX" not in p.calls  # even though "AAA" is a real Yahoo ticker


def test_suspicious_jump_is_flagged(secs):
    data = {s: full() for s in TEST_SECS}
    data["XNAS:TST1"].update({d: "300" for d in SESSIONS[-2:]})
    run(secs, FakePrices(data))
    assert issues(secs, "SUSPICIOUS_MOVE")


def test_only_held_or_ordered_securities_are_downloaded(secs):
    secs.execute("insert into public.securities (id, symbol, mic, currency, name, kind) "
                 "values ('XNAS:IDLE', 'IDLE', 'XNAS', 'USD', 'Nobody holds me', 'EQUITY')")
    prices = FakePrices({sid: full() for sid in TEST_SECS + ["XNAS:IDLE"]})
    run_update(secs, providers(prices), now=NOW, since=date(2026, 11, 9), only=TEST_SECS + ["XNAS:IDLE"])
    assert "XNAS:IDLE" not in prices.calls
    assert set(TEST_SECS) <= set(prices.calls)


class WeekendStartFx:
    """Like Frankfurter: a range starting on a weekend also returns the previous business day."""
    def supported(self):
        return {"XTS"}

    def fetch_fx(self, currencies, start, end):
        days = [d for d in SESSIONS + [date(2026, 11, 23), date(2026, 11, 24)] if d <= end]
        first = max(d for d in days if d <= start) if any(d <= start for d in days) else days[0]
        return [FxRate(c, d, D("0.5"), "FAKE-ECB") for c in currencies for d in days if d >= first]


def test_fx_source_returning_a_day_before_the_start_is_not_inserted_twice(conn):
    from engine.db.market_update import Report, update_fx

    # Last stored rate Tue 24 Nov: the re-check starts 10 days earlier, Sat 14 Nov, and the source
    # answers from Fri 13 Nov, which is already stored. This crashed the online jobs on 24-25 Nov 2026.
    for d in [date(2026, 11, 13), date(2026, 11, 16), date(2026, 11, 24)]:
        conn.execute("insert into public.fx_rates (currency, date, usd_per_unit, source) values ('XTS', %s, 0.5, 'FAKE-ECB')", [d])
    report = Report()
    update_fx(conn, WeekendStartFx(), FakeFallbackFx(), {"XTS"}, date(2026, 11, 9), date(2026, 11, 25), report)
    n = conn.execute("select count(*) as n from public.fx_rates where currency = 'XTS'").fetchone()["n"]
    assert n == 8 and report.fx_inserted == 5  # 17-20 Nov and 23 Nov added, nothing duplicated
