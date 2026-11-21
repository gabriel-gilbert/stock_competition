"""Exchange rates (European Central Bank via Frankfurter) and the US risk-free rate (US Treasury).

FX convention stored everywhere: usd_per_unit = how many USD one unit of the currency is worth.
Frankfurter gives "units per 1 USD" (e.g. KRW 1385.12), so we store 1 / 1385.12.

The ECB publishes one reference rate per currency per TARGET business day, around 16:00 CET.
Currencies it does not cover (e.g. TWD) fall back to Yahoo's XXXUSD=X close.

Risk-free rate: the US Treasury's official daily 13-week T-bill rate, "coupon equivalent" (an
annualised yield, the right input for a Sharpe ratio). Fallback: FRED series DTB3.
"""
from __future__ import annotations

import csv
import io
import json
import urllib.request
from datetime import date, datetime
from decimal import Decimal

from ..models import FxRate, RiskFreeRate

FX_QUANTUM = Decimal("0.000000000001")
USER_AGENT = "emf-competition/1.0 (class project)"


def _get(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


# ---- FX: ECB via Frankfurter -----------------------------------------------------------------
ECB_SOURCE = "ECB"


def parse_frankfurter(payload: dict, currencies: list[str]) -> list[FxRate]:
    out = []
    for day, rates in sorted(payload.get("rates", {}).items()):
        d = date.fromisoformat(day)
        for ccy in currencies:
            v = rates.get(ccy)
            if v is None:
                continue
            per_usd = Decimal(repr(float(v)))
            if per_usd <= 0:
                continue
            out.append(FxRate(ccy, d, (Decimal(1) / per_usd).quantize(FX_QUANTUM), ECB_SOURCE))
    return out


class EcbFxProvider:
    name = ECB_SOURCE
    base_url = "https://api.frankfurter.dev/v1"

    def supported(self) -> set[str]:
        return set(json.loads(_get(f"{self.base_url}/currencies")))

    def fetch_fx(self, currencies: list[str], start: date, end: date) -> list[FxRate]:
        if not currencies:
            return []
        url = f"{self.base_url}/{start.isoformat()}..{end.isoformat()}?base=USD&symbols={','.join(sorted(currencies))}"
        return parse_frankfurter(json.loads(_get(url)), currencies)


# ---- risk-free: US Treasury 13-week bill ----------------------------------------------------------
TREASURY_SOURCE = "US-TREASURY-13W"
TREASURY_COLUMN = "13 WEEKS COUPON EQUIVALENT"


def parse_treasury_csv(text: str) -> list[RiskFreeRate]:
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        v = (row.get(TREASURY_COLUMN) or "").strip()
        if not v or v in ("N/A", "."):
            continue
        d = datetime.strptime(row["Date"], "%m/%d/%Y").date()
        out.append(RiskFreeRate(d, (Decimal(v) / 100).quantize(Decimal("0.000001")), TREASURY_SOURCE))
    return sorted(out, key=lambda r: r.date)


def parse_fred_csv(text: str) -> list[RiskFreeRate]:
    out = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) != 2 or row[0] in ("DATE", "observation_date") or row[1].strip() in ("", "."):
            continue
        out.append(RiskFreeRate(date.fromisoformat(row[0]), (Decimal(row[1]) / 100).quantize(Decimal("0.000001")),
                                "FRED-DTB3"))
    return out


class TreasuryRiskFreeProvider:
    name = TREASURY_SOURCE

    def fetch_risk_free(self, start: date, end: date) -> list[RiskFreeRate]:
        out: list[RiskFreeRate] = []
        try:
            for year in range(start.year, end.year + 1):
                url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                       f"daily-treasury-rates.csv/{year}/all?type=daily_treasury_bill_rates"
                       f"&field_tdr_date_value={year}&page&_format=csv")
                out += parse_treasury_csv(_get(url))
        except Exception:
            out = parse_fred_csv(_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3&cosd={start}"))
        return [r for r in out if start <= r.date <= end]
