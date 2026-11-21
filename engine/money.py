"""Decimal helpers. All money and share math in the engine uses Decimal, never float.

Rounding policy (chosen so rounding can never create money for a participant):
- Buy cost        -> rounded UP to the cent      (participant pays at least the exact cost)
- Sell proceeds   -> rounded DOWN to the cent    (participant receives at most the exact value)
- Fees            -> rounded UP to the cent
- Whole shares    -> rounded DOWN to 1 share
- Fractional      -> rounded DOWN to 0.000001 share
- Dividend reinvest (DRIP) shares -> rounded DOWN to 0.00000001 share, leftover goes to cash (rounded DOWN)
"""
from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Decimal, getcontext

getcontext().prec = 34

ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")
NAV_QUANTUM = Decimal("0.000001")
WHOLE_SHARE = Decimal("1")
FRACTIONAL_SHARE = Decimal("0.000001")
DRIP_SHARE = Decimal("0.00000001")
RATIO_QUANTUM = Decimal("0.000000000001")


def dec(value: object) -> Decimal:
    """Convert to Decimal. Floats are refused because they carry binary rounding errors."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise TypeError("bool is not a number")
    if isinstance(value, float):
        raise TypeError("Pass money as str or int, not float (got %r)" % value)
    return Decimal(str(value))


def cents_up(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_UP)


def cents_down(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_DOWN)


def floor_to(x: Decimal, quantum: Decimal) -> Decimal:
    return x.quantize(quantum, rounding=ROUND_DOWN)


def nav_round(x: Decimal) -> Decimal:
    return x.quantize(NAV_QUANTUM, rounding=ROUND_HALF_EVEN)


def ratio_round(x: Decimal) -> Decimal:
    return x.quantize(RATIO_QUANTUM, rounding=ROUND_HALF_EVEN)
