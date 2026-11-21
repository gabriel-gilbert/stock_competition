"""Provider interfaces. Portfolio code only ever talks to these, so a data source (Yahoo,
EODHD, ...) can be swapped by writing one new class."""
from __future__ import annotations

from datetime import date
from typing import Protocol

from ..models import CorporateAction, FxRate, PriceBar, RiskFreeRate, Security


class PriceProvider(Protocol):
    name: str

    def fetch_prices(self, security: Security, start: date, end: date) -> list[PriceBar]: ...

    def fetch_actions(self, security: Security, start: date, end: date) -> list[CorporateAction]: ...


class FxProvider(Protocol):
    name: str

    def fetch_fx(self, currencies: list[str], start: date, end: date) -> list[FxRate]: ...


class RiskFreeProvider(Protocol):
    name: str

    def fetch_risk_free(self, start: date, end: date) -> list[RiskFreeRate]: ...
