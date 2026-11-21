"""Performance statistics, computed from the stored daily NAV series.

Definitions (all in USD):
- Cumulative return  R = NAV / starting capital - 1
- Daily return       r(t) = NAV(t) / NAV(t-1) - 1   (the first one uses the starting capital)
- Annualised vol     = sample std dev of daily returns x sqrt(252)
- Sharpe             = mean(r - rf) / sample std(r - rf) x sqrt(252), rf daily = annual / 252
- Risk-adjusted score = R - lambda x annualised vol x sqrt(T / 252)
  ("horizon-scaled": vol is rescaled to the T daily returns observed so far)
Any statistic that cannot be computed (too few observations, zero volatility) is None,
never a division by zero.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional, Sequence

from .money import ZERO


def daily_returns(navs: Sequence[tuple[date, Decimal]], starting_capital: Decimal) -> list[tuple[date, Decimal]]:
    out = []
    prev = starting_capital
    for d, nav in navs:
        out.append((d, nav / prev - 1))
        prev = nav
    return out


def mean(xs: Sequence[Decimal]) -> Decimal:
    return sum(xs, ZERO) / len(xs)


def sample_std(xs: Sequence[Decimal]) -> Optional[Decimal]:
    n = len(xs)
    if n < 2:
        return None
    m = mean(xs)
    var = sum(((x - m) ** 2 for x in xs), ZERO) / (n - 1)
    return var.sqrt()


def annualized_volatility(returns: Sequence[Decimal], days: int = 252) -> Optional[Decimal]:
    s = sample_std(returns)
    return None if s is None else s * Decimal(days).sqrt()


def sharpe_ratio(
    returns: Sequence[Decimal], rf_daily: Sequence[Decimal], days: int = 252
) -> Optional[Decimal]:
    if len(returns) != len(rf_daily):
        raise ValueError("returns and risk-free series must have the same length")
    excess = [r - f for r, f in zip(returns, rf_daily)]
    s = sample_std(excess)
    if s is None or s == 0:
        return None
    return mean(excess) / s * Decimal(days).sqrt()


def risk_adjusted_score(
    cumulative_return: Decimal,
    annual_vol: Optional[Decimal],
    n_observations: int,
    lam: Decimal,
    days: int = 252,
) -> Optional[Decimal]:
    if annual_vol is None or n_observations < 2:
        return None
    horizon_vol = annual_vol * (Decimal(n_observations) / Decimal(days)).sqrt()
    return cumulative_return - lam * horizon_vol


def max_drawdown(navs: Sequence[Decimal]) -> Optional[Decimal]:
    if not navs:
        return None
    peak, worst = navs[0], ZERO
    for v in navs:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return worst


@dataclass(frozen=True)
class PerformanceStats:
    participant_id: str
    as_of: date
    nav: Decimal
    cumulative_return: Decimal
    n_observations: int
    annual_volatility: Optional[Decimal]
    sharpe: Optional[Decimal]
    risk_adjusted_score: Optional[Decimal]
    max_drawdown: Optional[Decimal]
    holdings_count: int
    risk_ranking_eligible: bool


def compute_stats(
    participant_id: str,
    navs: Sequence[tuple[date, Decimal]],
    rf_annual_by_date: dict[date, Decimal],
    starting_capital: Decimal,
    lam: Decimal,
    min_obs: int,
    days: int = 252,
    holdings_count: int = 0,
) -> PerformanceStats:
    if not navs:
        raise ValueError("No NAV observations")
    rets = daily_returns(navs, starting_capital)
    r = [x for _, x in rets]
    rf = [rf_annual_by_date.get(d, ZERO) / Decimal(days) for d, _ in rets]
    cum = navs[-1][1] / starting_capital - 1
    vol = annualized_volatility(r, days)
    return PerformanceStats(
        participant_id=participant_id,
        as_of=navs[-1][0],
        nav=navs[-1][1],
        cumulative_return=cum,
        n_observations=len(r),
        annual_volatility=vol,
        sharpe=sharpe_ratio(r, rf, days),
        risk_adjusted_score=risk_adjusted_score(cum, vol, len(r), lam, days),
        max_drawdown=max_drawdown([starting_capital] + [v for _, v in navs]),
        holdings_count=holdings_count,
        risk_ranking_eligible=len(r) >= min_obs,
    )
