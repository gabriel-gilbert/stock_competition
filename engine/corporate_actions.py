"""Dividends and splits, applied automatically from the corporate-action records.

Policy (same for every participant):
- Dividends are reinvested automatically into the same security at the ex-date close
  (like a DRIP), so the dividend never shows up as an artificial gain or loss.
  Entitlement = shares held at the end of the day before the ex-date.
  Reinvested shares are fractional (8 decimals, rounded down); the leftover goes to cash.
  Dividends are gross: withholding taxes are ignored (documented limitation).
  Exception: if the participant no longer holds the security at the end of the ex-date
  (they sold it all at that close), the dividend is paid as USD cash instead, so a sold
  position is never re-created (which could also break the 10-holding limit).
- Splits multiply the entitled shares by the split ratio; no cash changes.
- Every application is recorded once per (participant, action) in the ledger, so re-running
  the job can never pay a dividend twice.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from .ledger import EntryKind, Ledger, LedgerEntry
from .marketdata import MarketData
from .models import ActionKind, CorporateAction, DataException
from .money import DRIP_SHARE, ZERO, cents_down, floor_to


def apply_corporate_actions(
    ledger: Ledger, participant_id: str, market: MarketData, through_date: date
) -> list[DataException]:
    """Apply every not-yet-applied action with ex_date <= through_date. Returns data problems."""
    problems: list[DataException] = []
    actions: list[CorporateAction] = []
    for sec_id in ledger.securities_ever_held(participant_id):
        actions.extend(a for a in market.actions_for(sec_id) if a.ex_date <= through_date)
    actions.sort(key=lambda a: (a.ex_date, 0 if a.kind == ActionKind.SPLIT else 1, a.id))

    for a in actions:
        kind = EntryKind.SPLIT if a.kind == ActionKind.SPLIT else EntryKind.DIVIDEND_REINVEST
        if ledger.has(participant_id, kind, a.id) or ledger.has(participant_id, EntryKind.DIVIDEND_CASH, a.id):
            continue
        entitled = ledger.state(participant_id, before_date=a.ex_date).shares(a.security_id)
        if entitled <= 0:
            continue
        ex = market.exchange_of(a.security_id)
        at = ex.close_datetime(a.ex_date)
        if a.kind == ActionKind.SPLIT:
            if a.ratio is None or a.ratio <= 0:
                problems.append(DataException("BAD_ACTION", f"Split {a.id} has no valid ratio",
                                              a.security_id, a.ex_date, participant_id))
                continue
            delta = entitled * a.ratio - entitled
            ledger.append(LedgerEntry(participant_id, EntryKind.SPLIT, a.id, a.ex_date, at,
                                      a.security_id, delta, ZERO, note=f"split {a.ratio}:1"))
            continue

        # Dividend
        sec = market.security(a.security_id)
        bar = market.close_on(a.security_id, a.ex_date)
        if bar is None:
            problems.append(DataException("MISSING_PRICE", f"No ex-date close to reinvest dividend {a.id}",
                                          a.security_id, a.ex_date, participant_id))
            continue
        if a.amount is None or a.amount <= 0:
            problems.append(DataException("BAD_ACTION", f"Dividend {a.id} has no valid amount",
                                          a.security_id, a.ex_date, participant_id))
            continue
        fx_px = market.fx_rate(sec.currency, a.ex_date)
        div_ccy = a.currency or sec.currency
        fx_div = market.fx_rate(div_ccy, a.ex_date)
        if fx_px is None or fx_div is None:
            problems.append(DataException("MISSING_FX", f"No FX to process dividend {a.id}",
                                          a.security_id, a.ex_date, participant_id))
            continue
        # Dividend cash expressed in the security's trading currency.
        cash_local = entitled * a.amount * fx_div.usd_per_unit / fx_px.usd_per_unit
        if ledger.state(participant_id, through_date=a.ex_date).shares(a.security_id) <= 0:
            cash_usd = cents_down(cash_local * fx_px.usd_per_unit)
            ledger.append(LedgerEntry(participant_id, EntryKind.DIVIDEND_CASH, a.id, a.ex_date, at,
                                      a.security_id, ZERO, cash_usd, bar.close, fx_px.usd_per_unit,
                                      f"dividend paid in cash: position sold at ex-date close"))
            continue
        new_shares = floor_to(cash_local / bar.close, DRIP_SHARE)
        residual_usd = cents_down((cash_local - new_shares * bar.close) * fx_px.usd_per_unit)
        entries = [LedgerEntry(participant_id, EntryKind.DIVIDEND_REINVEST, a.id, a.ex_date, at,
                               a.security_id, new_shares, ZERO, bar.close, fx_px.usd_per_unit,
                               f"dividend {a.amount} {div_ccy}/share on {entitled} shares reinvested")]
        if residual_usd > 0:
            entries.append(LedgerEntry(participant_id, EntryKind.DIVIDEND_RESIDUAL_CASH, a.id,
                                       a.ex_date, at, a.security_id, ZERO, residual_usd,
                                       note="dividend remainder below 1e-8 share"))
        ledger.append_many(entries)
    return problems


def check_adjusted_close(
    market: MarketData, security_id: str, start: date, end: date, tolerance: Decimal = Decimal("0.005")
) -> list[DataException]:
    """Cross-check: total return from closes + recorded dividends vs the provider's adjusted
    closes. A mismatch usually means a missing or wrong dividend/split record."""
    bars = [b for b in market.bars(security_id) if start <= b.date <= end]
    if len(bars) < 2 or any(b.adj_close is None for b in bars):
        return []
    ours = Decimal(1)
    actions = {(a.ex_date, a.kind): a for a in market.actions_for(security_id)}
    for prev, cur in zip(bars, bars[1:]):
        split = actions.get((cur.date, ActionKind.SPLIT))
        div = actions.get((cur.date, ActionKind.DIVIDEND))
        ratio = split.ratio if split and split.ratio else Decimal(1)
        d = div.amount if div and div.amount else ZERO
        ours *= (cur.close + d) * ratio / prev.close  # (price + dividend) per old share
    theirs = bars[-1].adj_close / bars[0].adj_close
    if abs(ours / theirs - 1) > tolerance:
        return [DataException("ADJ_MISMATCH",
                              f"Total return {ours:.6f} vs adjusted-close {theirs:.6f}",
                              security_id, end)]
    return []
