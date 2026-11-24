"""Yahoo Finance (via the unofficial `yfinance` library): daily closes, dividends, splits.

LICENSING: Yahoo's terms cover personal use. A closed, non-commercial class competition is low
risk but not clearly permitted. Raw prices are only shown to logged-in participants. Swap this
provider for a licensed one (e.g. EODHD) by implementing the same methods.

How the raw data is cleaned (never invented):
- Prices arrive as binary floats (342.55999755859375) and are rounded to 4 decimals.
- Yahoo's "Close" is already adjusted for LATER splits. We store AS-TRADED closes, so every close
  is multiplied back by the splits that happened after it (splits are recorded separately and
  applied to holdings by the engine). Dividend amounts are un-adjusted the same way.
- A bar is only accepted once its exchange's official close is at least 45 minutes in the past
  (during trading hours Yahoo returns a live, unfinished "close" for today).
- London (GBp), Johannesburg (ZAc) and Tel Aviv (ILA) quote in minor units: converted to GBP/ZAR/ILS.
- ETF capital-gains distributions are added to that day's dividend (both are cash paid to holders).
"""
from __future__ import annotations

import math
import time as _time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from ..models import ActionKind, CorporateAction, Exchange, PriceBar, Security, SecurityKind

SOURCE = "YAHOO"
PRICE_QUANTUM = Decimal("0.0001")
# A close counts as final this long after the official close. 45 minutes lets trades appear about an hour after
# the close; a close Yahoo corrects later is fixed by the correction rules (<= 10% automatic, with recalculation).
FINAL_AFTER = timedelta(minutes=45)

# Yahoo exchange code -> ISO MIC used in our database
YAHOO_EXCHANGE_TO_MIC = {
    "NMS": "XNAS", "NGM": "XNAS", "NCM": "XNAS", "NAS": "XNAS",
    "NYQ": "XNYS", "PCX": "ARCX", "BTS": "BATS",
    "KSC": "XKRX", "KOE": "XKOS", "TAI": "XTAI", "JPX": "XTKS", "HKG": "XHKG",
    "SHH": "XSHG", "SHZ": "XSHE", "PAR": "XPAR", "AMS": "XAMS", "GER": "XETR",
    "LSE": "XLON", "EBS": "XSWX", "ASX": "XASX",
}
MINOR_UNITS = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}
KIND = {"EQUITY": SecurityKind.EQUITY, "ETF": SecurityKind.ETF, "MUTUALFUND": SecurityKind.FUND}


def to_decimal(x, quantum: Decimal = PRICE_QUANTUM) -> Optional[Decimal]:
    if x is None:
        return None
    f = float(x)
    if math.isnan(f) or math.isinf(f):
        return None
    return Decimal(repr(f)).quantize(quantum)


def normalize_currency(code: str) -> tuple[str, int]:
    """('GBp') -> ('GBP', 100): the ISO currency and the divisor to apply to quoted values."""
    return MINOR_UNITS.get(code, (code.upper(), 1))


def security_id(mic: str, symbol: str) -> str:
    """Internal id, e.g. ('XKRX', '005930.KS') -> 'XKRX:005930'."""
    return f"{mic}:{symbol.split('.')[0]}"


@dataclass
class FetchResult:
    security_id: str
    bars: list[PriceBar] = field(default_factory=list)
    actions: list[CorporateAction] = field(default_factory=list)
    currency: Optional[str] = None
    error: Optional[str] = None
    skipped_unfinished: int = 0
    problems: list[str] = field(default_factory=list)


def normalize_history(rows, security: Security, exchange: Exchange, now: datetime,
                      quoted_currency: Optional[str] = None) -> FetchResult:
    """rows: iterable of (local_date, dict with Close, Adj Close, Dividends, Stock Splits, Capital Gains).
    Pure function (no network), so it can be tested with hand-made data."""
    res = FetchResult(security.id)
    ccy, divisor = normalize_currency(quoted_currency or security.currency)
    res.currency = ccy
    rows = sorted(rows, key=lambda r: r[0])

    splits = []
    for d, r in rows:
        ratio = to_decimal(r.get("Stock Splits"), Decimal("0.000001"))
        if ratio is not None and ratio > 0 and ratio != 1:
            splits.append((d, ratio))
            res.actions.append(CorporateAction(f"{security.id}:SPLIT:{d.isoformat()}", security.id,
                                               ActionKind.SPLIT, d, ratio=ratio, source=SOURCE))

    def later_splits(d: date) -> Decimal:
        f = Decimal(1)
        for sd, ratio in splits:
            if sd > d:
                f *= ratio
        return f

    for d, r in rows:
        if exchange.close_datetime(d) + FINAL_AFTER > now:
            res.skipped_unfinished += 1
            continue
        close = to_decimal(r.get("Close"), Decimal("0.00000001"))
        if close is None or close <= 0:
            res.problems.append(f"{d}: missing or non-positive close")
            continue
        factor = later_splits(d)
        close = (close * factor / divisor).quantize(PRICE_QUANTUM)
        adj = to_decimal(r.get("Adj Close"), Decimal("0.00000001"))
        adj = None if adj is None or adj <= 0 else (adj / divisor).quantize(PRICE_QUANTUM)
        res.bars.append(PriceBar(security.id, d, close, adj, SOURCE))

        cash = (to_decimal(r.get("Dividends"), Decimal("0.00000001")) or Decimal(0)) + \
               (to_decimal(r.get("Capital Gains"), Decimal("0.00000001")) or Decimal(0))
        if cash > 0:
            amount = (cash * factor / divisor).quantize(Decimal("0.00000001"))
            res.actions.append(CorporateAction(f"{security.id}:DIV:{d.isoformat()}", security.id,
                                               ActionKind.DIVIDEND, d, amount=amount, currency=ccy, source=SOURCE))
    return res


def _rows_from_dataframe(df):
    out = []
    for ts, row in df.iterrows():
        out.append((ts.date(), {k: row.get(k) for k in ("Close", "Adj Close", "Dividends", "Stock Splits",
                                                          "Capital Gains")}))
    return out


class YahooProvider:
    name = SOURCE

    def __init__(self, pause_seconds: float = 0.3, retries: int = 3) -> None:
        self.pause = pause_seconds
        self.retries = retries

    def fetch(self, security: Security, exchange: Exchange, start: date, end: date, now: datetime) -> FetchResult:
        import yfinance as yf  # imported here so the engine core works without it

        last_err = None
        for attempt in range(self.retries):
            try:
                t = yf.Ticker(security.symbol)
                df = t.history(start=start.isoformat(), end=(end + timedelta(days=1)).isoformat(),
                               auto_adjust=False, actions=True, raise_errors=True)
                meta = t.history_metadata or {}
                res = normalize_history(_rows_from_dataframe(df), security, exchange, now, meta.get("currency"))
                _time.sleep(self.pause)
                return res
            except Exception as exc:  # network trouble, rate limit, delisted symbol...
                last_err = f"{type(exc).__name__}: {exc}"[:500]
                _time.sleep(self.pause * (2 ** attempt) * 3)
        return FetchResult(security.id, error=last_err)

    def resolve(self, symbol: str) -> dict:
        """Look a symbol up for admins adding a security. Raises ValueError if unsupported."""
        import yfinance as yf

        t = yf.Ticker(symbol)
        df = t.history(period="1mo", auto_adjust=False)
        meta = t.history_metadata or {}
        if df.empty or not meta:
            raise ValueError(f"{symbol}: no data from Yahoo (wrong symbol or delisted?)")
        ex = meta.get("exchangeName")
        mic = YAHOO_EXCHANGE_TO_MIC.get(ex)
        if mic is None:
            raise ValueError(f"{symbol}: exchange '{ex}' ({meta.get('fullExchangeName')}) is not supported")
        itype = meta.get("instrumentType")
        if itype not in KIND:
            raise ValueError(f"{symbol}: instrument type '{itype}' is not allowed (stocks and ETFs only)")
        ccy, _ = normalize_currency(meta.get("currency", ""))
        return {"symbol": symbol.upper(), "mic": mic, "currency": ccy, "kind": KIND[itype],
                "name": meta.get("longName") or meta.get("shortName") or symbol,
                "id": security_id(mic, symbol.upper())}


class YahooFxProvider:
    """Fallback FX for currencies the ECB does not publish (e.g. TWD): Yahoo pair XXXUSD=X."""
    name = "YAHOO-FX"

    def fetch_fx(self, currency: str, start: date, end: date):
        import yfinance as yf

        from ..models import FxRate

        df = yf.Ticker(f"{currency}USD=X").history(start=start.isoformat(),
                                                   end=(end + timedelta(days=1)).isoformat(), auto_adjust=False)
        out = []
        for ts, row in df.iterrows():
            v = to_decimal(row.get("Close"), Decimal("0.000000000001"))
            if v is not None and v > 0:
                out.append(FxRate(currency, ts.date(), v, self.name))
        return out
