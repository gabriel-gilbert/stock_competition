"""Leaderboards.

1. Absolute return: rank by cumulative return.
2. Risk-adjusted: rank by cumulative return - lambda x horizon-scaled volatility. Only
   participants with enough daily returns (default 63) are ranked here.
3. Combined: average of ranks 1 and 2 (only for participants ranked in both).
Ties share the same rank ("1, 1, 3"); display order then falls back to name.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Sequence

from .stats import PerformanceStats


@dataclass(frozen=True)
class LeaderboardRow:
    participant_id: str
    name: str
    nav: Decimal
    total_return: Decimal
    annual_volatility: Optional[Decimal]
    sharpe: Optional[Decimal]
    risk_adjusted_score: Optional[Decimal]
    holdings_count: int
    n_observations: int
    rank_return: int
    rank_risk_adjusted: Optional[int]
    rank_combined: Optional[int]


def competition_ranks(values: Sequence[tuple[str, Decimal]], higher_is_better: bool = True) -> dict[str, int]:
    ordered = sorted(values, key=lambda x: x[1], reverse=higher_is_better)
    ranks: dict[str, int] = {}
    prev_val, prev_rank = None, 0
    for i, (pid, v) in enumerate(ordered, start=1):
        if v != prev_val:
            prev_rank, prev_val = i, v
        ranks[pid] = prev_rank
    return ranks


def build_leaderboard(stats: Sequence[PerformanceStats], names: dict[str, str]) -> list[LeaderboardRow]:
    r1 = competition_ranks([(s.participant_id, s.cumulative_return) for s in stats])
    eligible = [s for s in stats if s.risk_ranking_eligible and s.risk_adjusted_score is not None]
    r2 = competition_ranks([(s.participant_id, s.risk_adjusted_score) for s in eligible])
    avg = [(pid, Decimal(r1[pid] + r2[pid]) / 2) for pid in r2]
    r3 = competition_ranks(avg, higher_is_better=False)
    rows = [
        LeaderboardRow(
            participant_id=s.participant_id,
            name=names.get(s.participant_id, s.participant_id),
            nav=s.nav,
            total_return=s.cumulative_return,
            annual_volatility=s.annual_volatility,
            sharpe=s.sharpe,
            risk_adjusted_score=s.risk_adjusted_score,
            holdings_count=s.holdings_count,
            n_observations=s.n_observations,
            rank_return=r1[s.participant_id],
            rank_risk_adjusted=r2.get(s.participant_id),
            rank_combined=r3.get(s.participant_id),
        )
        for s in stats
    ]
    rows.sort(key=lambda r: (r.rank_return, r.name))
    return rows
