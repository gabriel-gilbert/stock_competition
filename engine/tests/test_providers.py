"""Market-data cleaning logic, tested offline with hand-made provider responses."""
from datetime import date, datetime, time, timezone
from decimal import Decimal as D

from engine.models import ActionKind, Security, SecurityKind
from engine.providers.calendars import CalendarInfo, calendar_info, fetched_through
from engine.providers.rates import parse_fred_csv, parse_frankfurter, parse_treasury_csv
from engine.providers.yahoo import normalize_currency, normalize_history, security_id, to_decimal
from engine.reference import EXCHANGES

NY, LON = EXCHANGES["XNYS"], EXCHANGES["XLON"]
AAA = Security("XNYS:AAA", "AAA", "XNYS", "USD", "Alpha", SecurityKind.EQUITY)
VOD = Security("XLON:VOD", "VOD.L", "XLON", "GBP", "Vodafone", SecurityKind.EQUITY)
LATER = datetime(2030, 1, 1, tzinfo=timezone.utc)


def row(close, adj=None, div=0.0, split=0.0, cg=None):
    r = {"Close": close, "Adj Close": adj if adj is not None else close, "Dividends": div, "Stock Splits": split}
    if cg is not None:
        r["Capital Gains"] = cg
    return r


def test_float_noise_is_rounded_to_four_decimals():
    assert to_decimal(342.55999755859375) == D("342.5600")
    assert to_decimal(float("nan")) is None and to_decimal(None) is None


def test_closes_and_dividends_before_a_split_are_restored_to_as_traded_values():
    # Yahoo divides history by later splits: 1208.88 traded on Jun 7 shows as 120.888
    rows = [(date(2024, 6, 6), row(120.0, div=0.01)), (date(2024, 6, 7), row(120.888)),
            (date(2024, 6, 10), row(121.79, split=10.0)), (date(2024, 6, 11), row(122.0))]
    r = normalize_history(rows, AAA, NY, LATER)
    closes = {b.date: b.close for b in r.bars}
    assert closes[date(2024, 6, 7)] == D("1208.8800") and closes[date(2024, 6, 10)] == D("121.7900")
    split = [a for a in r.actions if a.kind == ActionKind.SPLIT][0]
    assert split.ex_date == date(2024, 6, 10) and split.ratio == D("10")
    div = [a for a in r.actions if a.kind == ActionKind.DIVIDEND][0]
    assert div.amount == D("0.1")  # 0.01 per post-split share = 0.10 per share actually held then


def test_reverse_split():
    rows = [(date(2025, 3, 3), row(2.0)), (date(2025, 3, 4), row(21.0, split=0.1))]
    closes = {b.date: b.close for b in normalize_history(rows, AAA, NY, LATER).bars}
    assert closes[date(2025, 3, 3)] == D("0.2000")  # traded at 0.20 before a 1-for-10 consolidation


def test_unfinished_bar_of_today_is_never_stored():
    d = date(2026, 11, 20)
    during_trading = datetime(2026, 11, 20, 18, 0, tzinfo=timezone.utc)  # 13:00 New York
    just_after_close = datetime(2026, 11, 20, 21, 30, tzinfo=timezone.utc)
    final = datetime(2026, 11, 20, 23, 30, tzinfo=timezone.utc)
    rows = [(d, row(100.0))]
    assert normalize_history(rows, AAA, NY, during_trading).bars == []
    assert normalize_history(rows, AAA, NY, just_after_close).bars == []  # 2 h safety margin
    assert len(normalize_history(rows, AAA, NY, final).bars) == 1


def test_pence_are_converted_to_pounds():
    assert normalize_currency("GBp") == ("GBP", 100) and normalize_currency("usd") == ("USD", 1)
    r = normalize_history([(date(2026, 11, 19), row(108.35, div=1.9327))], VOD, LON, LATER, quoted_currency="GBp")
    assert r.currency == "GBP" and r.bars[0].close == D("1.0835") and r.actions[0].amount == D("0.01932700")


def test_capital_gains_count_as_cash_distribution():
    r = normalize_history([(date(2026, 12, 18), row(500.0, div=1.5, cg=0.25))], AAA, NY, LATER)
    assert r.actions[0].amount == D("1.75")


def test_bad_rows_are_reported_not_stored():
    r = normalize_history([(date(2026, 1, 5), row(float("nan"))), (date(2026, 1, 6), row(0.0))], AAA, NY, LATER)
    assert r.bars == [] and len(r.problems) == 2


def test_security_ids():
    assert security_id("XKRX", "005930.KS") == "XKRX:005930" and security_id("XNAS", "AAPL") == "XNAS:AAPL"


# ---- FX and risk-free --------------------------------------------------------------------------
def test_ecb_rates_are_inverted_to_usd_per_unit():
    payload = {"rates": {"2026-11-20": {"EUR": 0.90992, "KRW": 1339.44}, "2026-11-19": {"EUR": 0.91}}}
    out = {(r.currency, r.date): r.usd_per_unit for r in parse_frankfurter(payload, ["EUR", "KRW", "TWD"])}
    assert out[("EUR", date(2026, 11, 20))] == (D(1) / D("0.90992")).quantize(D("1e-12"))
    assert out[("KRW", date(2026, 11, 20))] == D("0.000746580661")
    assert ("KRW", date(2026, 11, 19)) not in out and not any(c == "TWD" for c, _ in out)


def test_treasury_and_fred_parsing():
    csv_text = ('Date,"13 WEEKS BANK DISCOUNT","13 WEEKS COUPON EQUIVALENT"\n'
                '11/20/2026,4.13,4.23\n11/19/2026,4.16,N/A\n')
    rates = parse_treasury_csv(csv_text)
    assert [(r.date, r.annual_rate) for r in rates] == [(date(2026, 11, 20), D("0.042300"))]
    fred = parse_fred_csv("observation_date,DTB3\n2026-11-19,4.16\n2026-11-20,.\n")
    assert [(r.date, r.annual_rate) for r in fred] == [(date(2026, 11, 19), D("0.041600"))]


# ---- calendars and completeness --------------------------------------------------------------------
def test_exchange_calendar_knows_holidays_and_early_closes():
    nyse = calendar_info("XNYS", "America/New_York", time(16), date(2026, 11, 1), date(2026, 12, 31))
    assert date(2026, 11, 26) in nyse.holidays  # Thanksgiving
    assert nyse.early_closes[date(2026, 11, 27)] == time(13, 0)
    unknown = calendar_info("XXXX", "UTC", time(16), date(2026, 11, 2), date(2026, 11, 8))
    assert not unknown.known and len(unknown.sessions) == 5


def test_fetched_through_stops_at_a_missing_or_unfinished_session():
    cal = CalendarInfo({date(2026, 11, d) for d in (16, 17, 18, 19, 20)}, set(), {})
    final = lambda d: d <= date(2026, 11, 20)
    all_days = {date(2026, 11, d) for d in (16, 17, 18, 19, 20)}
    assert fetched_through(cal, all_days, date(2026, 11, 16), date(2026, 11, 21), final, None) == date(2026, 11, 20)
    gap = all_days - {date(2026, 11, 18)}
    assert fetched_through(cal, gap, date(2026, 11, 16), date(2026, 11, 21), final, None) == date(2026, 11, 17)
    not_final = lambda d: d <= date(2026, 11, 19)
    assert fetched_through(cal, all_days, date(2026, 11, 16), date(2026, 11, 21), not_final, None) == date(2026, 11, 19)
