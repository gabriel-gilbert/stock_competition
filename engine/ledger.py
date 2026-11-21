"""Append-only ledger. Holdings and cash are never stored directly; they are always derived
from ledger entries, so any balance can be reconstructed and audited.

Safety rules enforced here (independently of the callers):
- An entry with the same (participant, kind, ref) can never be added twice
  -> prevents double execution and double dividend processing.
- An entry that would make cash or any share position negative is refused.
- Entries can never be edited or deleted.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Iterable, Optional

from .money import ZERO


class EntryKind(str, Enum):
    INITIAL_CAPITAL = "INITIAL_CAPITAL"
    BUY = "BUY"
    SELL = "SELL"
    FEE = "FEE"
    DIVIDEND_REINVEST = "DIVIDEND_REINVEST"
    DIVIDEND_RESIDUAL_CASH = "DIVIDEND_RESIDUAL_CASH"
    DIVIDEND_CASH = "DIVIDEND_CASH"
    SPLIT = "SPLIT"


@dataclass(frozen=True)
class LedgerEntry:
    participant_id: str
    kind: EntryKind
    ref: str  # order id, corporate action id, ... (idempotency reference)
    effective_date: date  # date the entry counts from (local trading date of the fill/ex-date)
    effective_at: datetime  # UTC moment, for chronological ordering
    security_id: Optional[str] = None
    share_delta: Decimal = ZERO
    cash_delta_usd: Decimal = ZERO
    price_local: Optional[Decimal] = None
    fx_usd_per_unit: Optional[Decimal] = None
    note: str = ""

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.participant_id, self.kind.value, self.ref)


class DuplicateEntryError(Exception):
    pass


class InvariantViolation(Exception):
    pass


@dataclass
class PortfolioState:
    cash_usd: Decimal = ZERO
    positions: dict[str, Decimal] = field(default_factory=dict)

    @property
    def holdings_count(self) -> int:
        return sum(1 for q in self.positions.values() if q > 0)

    def shares(self, security_id: str) -> Decimal:
        return self.positions.get(security_id, ZERO)


class Ledger:
    def __init__(self, entries: Iterable[LedgerEntry] = ()) -> None:
        self._entries: list[LedgerEntry] = []
        self._keys: set[tuple[str, str, str]] = set()
        self._by_participant: dict[str, list[LedgerEntry]] = defaultdict(list)
        for e in entries:
            self.append(e)

    def has(self, participant_id: str, kind: EntryKind, ref: str) -> bool:
        return (participant_id, kind.value, ref) in self._keys

    def append(self, entry: LedgerEntry) -> None:
        self.append_many([entry])

    def append_many(self, entries: list[LedgerEntry]) -> None:
        """Atomic: either every entry is added or none is."""
        keys = [e.key for e in entries]
        if len(set(keys)) != len(keys):
            raise DuplicateEntryError("Duplicate entries inside one batch")
        for k in keys:
            if k in self._keys:
                raise DuplicateEntryError(f"Entry already recorded: {k}")
        by_p: dict[str, list[LedgerEntry]] = defaultdict(list)
        for e in entries:
            by_p[e.participant_id].append(e)
        for pid, new in by_p.items():
            self._check_invariants(self._by_participant[pid] + new, pid)
        for e in entries:
            self._entries.append(e)
            self._keys.add(e.key)
            self._by_participant[e.participant_id].append(e)

    @staticmethod
    def _check_invariants(entries: list[LedgerEntry], pid: str) -> None:
        # Walk chronologically: cash and shares must never go negative at any point in time.
        state = PortfolioState()
        for e in sorted(entries, key=_chrono_key):
            _apply(state, e)
            if state.cash_usd < 0:
                raise InvariantViolation(f"{pid}: cash would become negative ({e.kind} {e.ref})")
            if e.security_id and state.positions.get(e.security_id, ZERO) < 0:
                raise InvariantViolation(f"{pid}: negative position in {e.security_id} ({e.ref})")

    def entries_for(self, participant_id: str) -> list[LedgerEntry]:
        return sorted(self._by_participant.get(participant_id, []), key=_chrono_key)

    def all_entries(self) -> list[LedgerEntry]:
        return list(self._entries)

    def state(
        self,
        participant_id: str,
        through_date: Optional[date] = None,
        before_date: Optional[date] = None,
    ) -> PortfolioState:
        """Holdings and cash from entries with effective_date <= through_date (or < before_date)."""
        state = PortfolioState()
        for e in self.entries_for(participant_id):
            if through_date is not None and e.effective_date > through_date:
                continue
            if before_date is not None and e.effective_date >= before_date:
                continue
            _apply(state, e)
        return state

    def securities_ever_held(self, participant_id: str) -> set[str]:
        return {e.security_id for e in self._by_participant.get(participant_id, []) if e.security_id}


def _chrono_key(e: LedgerEntry):
    # Same moment: corporate actions first, then cash-raising entries, then spending entries.
    order = {
        EntryKind.INITIAL_CAPITAL: 0,
        EntryKind.SPLIT: 1,
        EntryKind.DIVIDEND_REINVEST: 2,
        EntryKind.DIVIDEND_RESIDUAL_CASH: 3,
        EntryKind.DIVIDEND_CASH: 3,
        EntryKind.SELL: 4,
        EntryKind.BUY: 5,
        EntryKind.FEE: 6,
    }[e.kind]
    return (e.effective_at, order, e.ref)


def _apply(state: PortfolioState, e: LedgerEntry) -> None:
    state.cash_usd += e.cash_delta_usd
    if e.security_id and e.share_delta != 0:
        q = state.positions.get(e.security_id, ZERO) + e.share_delta
        if q == 0:
            state.positions.pop(e.security_id, None)
        else:
            state.positions[e.security_id] = q
