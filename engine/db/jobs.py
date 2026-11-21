"""The daily job: load -> calculate -> save, in ONE database transaction.

  python -m engine.db.jobs                      # all competitions, previous global trading day
  python -m engine.db.jobs --date 2026-02-02    # a specific valuation date
  python -m engine.db.jobs --competition demo

Safety:
- A per-competition advisory lock means two runs can never work on the same competition at once.
- Everything is saved in one transaction: either the whole day is saved, or nothing is.
- Re-running for the same day is harmless (idempotent): nothing is executed or paid twice.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from typing import Optional

import psycopg

from ..calendar import SHANGHAI, UTC
from ..competition import DailyResult
from .connection import connect
from .repository import load_competition, save_results


class JobLocked(Exception):
    pass


def previous_trading_day(now: datetime) -> date:
    d = now.astimezone(SHANGHAI).date() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def run_job(conn: psycopg.Connection, competition_id: str, d: date, now: Optional[datetime] = None) -> DailyResult:
    now = now or datetime.now(UTC)
    try:
        with conn.transaction():
            got = conn.execute("select pg_try_advisory_xact_lock(hashtextextended(%s, 0)) as ok",
                               [f"daily:{competition_id}"]).fetchone()["ok"]
            if not got:
                raise JobLocked(f"Another daily job is running for competition {competition_id}")
            run_id = conn.execute("insert into public.job_runs (competition_id, job, run_date, status) "
                                  "values (%s, 'daily', %s, 'RUNNING') returning id", [competition_id, d]).fetchone()["id"]
            loaded = load_competition(conn, competition_id)
            requests = conn.execute("select * from public.recompute_requests where competition_id = %s "
                                    "and processed_at is null order by id for update", [competition_id]).fetchall()
            for r in requests:
                loaded.comp.recompute_from(r["from_date"], actor=str(r["requested_by"] or "system"),
                                           reason=r["reason"], now=now)
            result = loaded.comp.run_daily(d, now)
            counts = save_results(conn, loaded, result)
            if requests:
                conn.execute("update public.recompute_requests set processed_at = now() where id = any(%s)",
                             [[r["id"] for r in requests]])
            conn.execute("update public.job_runs set status = 'SUCCESS', finished_at = now(), detail = %s where id = %s",
                         [json.dumps(counts), run_id])
        return result
    except JobLocked:
        raise
    except Exception as exc:
        # The transaction was rolled back. Record the failure separately so admins can see it.
        with conn.transaction():
            conn.execute("insert into public.job_runs (competition_id, job, run_date, status, finished_at, detail) "
                         "values (%s, 'daily', %s, 'FAILED', now(), %s)",
                         [competition_id, d, json.dumps({"error": str(exc)[:2000]})])
        raise


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the daily valuation job")
    ap.add_argument("--date", type=date.fromisoformat, help="valuation date (default: previous trading day)")
    ap.add_argument("--competition", help="competition slug (default: all)")
    args = ap.parse_args(argv)
    now = datetime.now(UTC)
    d = args.date or previous_trading_day(now)
    with connect() as conn:
        q = "select id, slug from public.competitions" + (" where slug = %s" if args.competition else "")
        comps = conn.execute(q, [args.competition] if args.competition else []).fetchall()
        conn.commit()
        failed = 0
        for c in comps:
            try:
                r = run_job(conn, str(c["id"]), d, now)
                print(f"{c['slug']}: {d} done - {len(r.executions)} executions, {len(r.rejected)} rejected, "
                      f"{len(r.exceptions)} data issues")
            except Exception as exc:  # keep going with the other competitions
                failed += 1
                print(f"{c['slug']}: FAILED - {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
