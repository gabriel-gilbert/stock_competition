"""What the scheduled GitHub Action runs every morning at 08:30 Beijing time (Tue-Sat):

  1. securities catalog: add organizer-approved requests, refresh the list of every stock >= USD 1B and
     every ETF with yesterday's price snapshot (a failure here never stops the valuation)
  2. fetch real market data (prices, dividends, splits, FX, risk-free rate) for everything held or ordered
  3. run the daily valuation job for every competition (orders, dividends, NAV, stats, leaderboard)

  python -m engine.db.daily
Writes a short report (also to the GitHub Actions summary page when run there).
"""
from __future__ import annotations

import os
import sys

from . import catalog, jobs, market_update


def main() -> int:
    from datetime import datetime

    from ..calendar import UTC
    from .connection import connect

    now = datetime.now(UTC)
    lines = []
    with connect() as conn:
        try:
            lines.append(catalog.run(conn, "all", now))
        except Exception as exc:  # the catalog is a convenience; valuation must still run
            lines.append(f"**Catalog FAILED:** {exc}")
        report = market_update.run_update(conn, market_update.default_providers(), now=now)
        lines.append(f"**Market data:** {report.summary()}")
        lines += [f"- failed: {f}" for f in report.failures[:20]]
        lines += [f"- issue: {x}" for x in report.exceptions[:30]]
        d = jobs.previous_trading_day(now)
        # only real competitions; demo (SYNTHETIC) and test competitions are run by hand
        comps = conn.execute("select id, slug from public.competitions where dataset = 'REAL'").fetchall()
        conn.commit()
        failed = 0
        for c in comps:
            try:
                r = jobs.run_job(conn, str(c["id"]), d, now)
                lines.append(f"**{c['slug']} {d}:** {len(r.executions)} executions, {len(r.rejected)} rejected, "
                             f"{len(r.exceptions)} data issues")
            except Exception as exc:
                failed += 1
                lines.append(f"**{c['slug']} {d}: FAILED** {exc}")
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")
    all_prices_failed = report.securities and len(report.failures) == report.securities
    return 1 if failed or all_prices_failed else 0


if __name__ == "__main__":
    sys.exit(main())
