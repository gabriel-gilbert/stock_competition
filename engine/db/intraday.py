"""Runs about an hour after each group of markets closes (GitHub schedule, see intraday.yml):

  1. find the exchanges whose official close was 45 minutes to 4 hours ago
  2. download the new closes of the securities held or ordered on those exchanges
  3. run the valuation job for every REAL competition: orders due at those closes execute

  python -m engine.db.intraday
  python -m engine.db.intraday --lookback-hours 12   # catch up after a missed run (e.g. GitHub skipped one)
Safe to run as often as you like: the job is locked and idempotent, and does nothing new if no
close is new. The 08:30 Beijing morning run (engine.db.daily) stays the final run of each day.
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta
from typing import Optional

from ..calendar import UTC
from ..providers.yahoo import FINAL_AFTER
from ..reference import EXCHANGES

LOOKBACK = timedelta(hours=4)  # GitHub can start a scheduled run late; a later re-run is harmless


def last_close(mic: str, now: datetime) -> Optional[datetime]:
    """The most recent weekday close of an exchange at or before `now` (holidays don't matter here:
    on a holiday there is simply no new price, and nothing executes)."""
    ex = EXCHANGES[mic]
    d = now.date() + timedelta(days=1)
    for _ in range(10):
        if d.weekday() < 5 and ex.close_datetime(d) <= now:
            return ex.close_datetime(d)
        d -= timedelta(days=1)
    return None


def due_exchanges(now: datetime, lookback: timedelta = LOOKBACK) -> list[str]:
    """Exchanges whose last close is final (45 min old) but recent enough to be worth a run."""
    out = []
    for mic in EXCHANGES:
        t = last_close(mic, now)
        if t is not None and t + FINAL_AFTER <= now <= t + lookback:
            out.append(mic)
    return sorted(out)


def valuation_day(now: datetime) -> date:
    """The trading day whose closes are being processed: today (UTC) on weekdays."""
    d = now.date()
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def main(argv=None) -> int:
    import argparse

    from . import jobs, market_update
    from .connection import connect

    ap = argparse.ArgumentParser(description="Execute orders at the closes of recently closed markets")
    ap.add_argument("--lookback-hours", type=float, default=LOOKBACK.total_seconds() / 3600,
                    help="how long ago a close may be and still count as recent (default 4; max 20)")
    args = ap.parse_args(argv)
    if not 0 < args.lookback_hours <= 20:
        ap.error("--lookback-hours must be between 0 and 20")  # beyond 20 h yesterday's closes would mix in
    now = datetime.now(UTC)
    due = due_exchanges(now, timedelta(hours=args.lookback_hours))
    lines = [f"**Intraday run {now:%Y-%m-%d %H:%M} UTC.** Recently closed: {', '.join(due) or 'none'}"]
    if not due:
        print(lines[0])
        return 0
    failed = 0
    with connect() as conn:
        active = [s for s in market_update.active_securities(conn) if s.mic in due]
        if active:
            report = market_update.run_update(conn, market_update.default_providers(), now=now,
                                              only=[s.id for s in active])
            lines.append(f"**Market data:** {report.summary()}")
            lines += [f"- failed: {f}" for f in report.failures[:20]]
        d = valuation_day(now)
        comps = conn.execute("select id, slug from public.competitions where dataset = 'REAL'").fetchall()
        conn.commit()
        for c in comps:
            try:
                r = jobs.run_job(conn, str(c["id"]), d, now)
                lines.append(f"**{c['slug']} {d}:** {len(r.executions)} executions, {len(r.rejected)} rejected")
            except jobs.JobLocked:
                lines.append(f"**{c['slug']}:** another run is busy; the next run will catch up")
            except Exception as exc:
                failed += 1
                lines.append(f"**{c['slug']} {d}: FAILED** {exc}")
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
