"""LIVE checks against the real free data sources. Skipped unless RUN_LIVE=1 (they need internet
and depend on outside services):  RUN_LIVE=1 pytest engine/tests/test_live_sources.py"""
import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from engine.models import Security, SecurityKind
from engine.providers.rates import EcbFxProvider, TreasuryRiskFreeProvider
from engine.providers.yahoo import YahooFxProvider, YahooProvider
from engine.reference import EXCHANGES

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="live data checks: set RUN_LIVE=1")
TODAY = date.today()
START = TODAY - timedelta(days=21)

REFERENCE = [("AAPL", "XNAS", "USD"), ("NVDA", "XNAS", "USD"), ("000660.KS", "XKRX", "KRW"),
             ("005930.KS", "XKRX", "KRW"), ("2330.TW", "XTAI", "TWD"), ("MC.PA", "XPAR", "EUR"),
             ("SPY", "ARCX", "USD"), ("SSO", "ARCX", "USD")]


@pytest.mark.parametrize("symbol,mic,ccy", REFERENCE)
def test_yahoo_delivers_reference_instruments(symbol, mic, ccy):
    y = YahooProvider()
    info = y.resolve(symbol)
    assert (info["mic"], info["currency"]) == (mic, ccy)
    sec = Security(info["id"], symbol, mic, ccy, info["name"], info["kind"])
    r = y.fetch(sec, EXCHANGES[mic], START, TODAY, datetime.now(timezone.utc))
    assert r.error is None and len(r.bars) >= 5
    assert all(b.close > 0 and b.source == "YAHOO" for b in r.bars)


def test_unsupported_instruments_are_refused():
    for sym in ("BTC-USD", "ES=F"):
        with pytest.raises(ValueError, match="not supported|not allowed"):
            YahooProvider().resolve(sym)


def test_ecb_fx_and_twd_fallback():
    rates = EcbFxProvider().fetch_fx(["EUR", "KRW", "JPY"], START, TODAY)
    assert {r.currency for r in rates} == {"EUR", "KRW", "JPY"}
    eur = [r for r in rates if r.currency == "EUR"][-1].usd_per_unit
    assert Decimal("0.8") < eur < Decimal("1.6")
    twd = YahooFxProvider().fetch_fx("TWD", START, TODAY)
    assert twd and Decimal("0.02") < twd[-1].usd_per_unit < Decimal("0.05")


def test_treasury_risk_free_rate():
    rates = TreasuryRiskFreeProvider().fetch_risk_free(START, TODAY)
    assert rates and all(Decimal("-0.01") < r.annual_rate < Decimal("0.15") for r in rates)
