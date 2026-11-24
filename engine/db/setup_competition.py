"""Create a REAL competition (locally or in the online database). For the organizers, once.

  python -m engine.db.setup_competition \\
      --name "Fudan EMF Global Investment Challenge 2027" --slug emf-2027 \\
      --launch 2027-03-01 --end 2027-06-30 \\
      --admin organizer1@example.com --admin organizer2@example.com \\
      --invite EMF-2027 --uses 60

- The organizers must first create their accounts on the website (Sign up), so their emails exist.
- Default rules of a new competition (decided 2026-11-24): trading any time, every order at its
  market's next close, fractional shares, fee 0.05% capped at USD 10, initial portfolio at the
  previous Friday's close, max 10 holdings, USD 1,000,000 each. Everything except the launch rules
  can still be changed on the website's Organizer -> Settings page.
- The initial-portfolio deadline defaults to the launch Monday 07:00 Beijing time (before the first
  Asian market opens).
- An "S&P 500 benchmark" participant holding the SPY ETF is added, for the comparison chart.
Uses DATABASE_URL (from .env locally, or the environment). Prints what it did; changes nothing with --dry-run.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, time, timedelta

import psycopg

from ..calendar import SHANGHAI
from .securities import add

BENCHMARK_SYMBOL = "SPY"


def default_deadline(launch: date) -> datetime:
    return datetime.combine(launch, time(7, 0), SHANGHAI)


def setup(conn: psycopg.Connection, *, name: str, slug: str, launch: date, end: date | None,
          admins: list[str], invite: str, uses: int, deadline: datetime | None = None,
          resolver=None, dry_run: bool = False) -> list[str]:
    if launch.weekday() != 0:
        raise SystemExit(f"--launch must be a Monday ({launch} is a {launch:%A}).")
    if end is not None and end <= launch:
        raise SystemExit("--end must be after --launch.")
    if len(invite) < 6:
        raise SystemExit("--invite needs at least 6 characters.")
    deadline = deadline or default_deadline(launch)
    if conn.execute("select 1 from public.competitions where slug = %s", [slug]).fetchone():
        raise SystemExit(f"A competition with slug '{slug}' already exists.")
    users = {}
    for email in admins:
        row = conn.execute("select id from auth.users where lower(email) = lower(%s)", [email]).fetchone()
        if not row:
            raise SystemExit(f"No account for {email}: sign up on the website first, then run this again.")
        users[email] = str(row["id"])
    log = [f"Competition '{name}' ({slug}), launch {launch}, initial deadline {deadline.astimezone(SHANGHAI):%Y-%m-%d %H:%M} "
           f"Beijing, end {end or 'not set'}", f"Organizers: {', '.join(admins)}", f"Invite code {invite} ({uses} uses)"]
    if dry_run:
        return log + ["(dry run: nothing was changed)"]

    # the benchmark security (downloaded from Yahoo if it isn't there yet)
    bench = conn.execute("select id from public.securities where symbol = %s and feed = 'YAHOO'", [BENCHMARK_SYMBOL]).fetchone()
    if bench is None:
        if resolver is None:
            from ..providers.yahoo import YahooProvider
            resolver = YahooProvider()
        log += add(conn, [BENCHMARK_SYMBOL], resolver)
        bench = conn.execute("select id from public.securities where symbol = %s and feed = 'YAHOO'", [BENCHMARK_SYMBOL]).fetchone()
        if bench is None:
            raise SystemExit("Could not add the SPY benchmark (no internet?). Nothing else was changed.")

    with conn.transaction():
        cid = str(conn.execute("insert into public.competitions (slug, name, dataset) values (%s,%s,'REAL') returning id",
                               [slug, name]).fetchone()["id"])
        conn.execute("insert into public.competition_settings (competition_id, version, launch_date, initial_deadline, end_date) "
                     "values (%s, 1, %s, %s, %s)", [cid, launch, deadline, end])
        for uid in users.values():
            conn.execute("insert into public.competition_admins (competition_id, user_id) values (%s,%s)", [cid, uid])
        conn.execute("insert into public.invite_codes (code, competition_id, max_uses, created_by) values (%s,%s,%s,%s)",
                     [invite, cid, uses, next(iter(users.values()), None)])
        # S&P 500 benchmark: a system participant holding SPY from the first day
        bid = str(conn.execute(
            "insert into public.participants (competition_id, display_name, status, is_benchmark, approved_at) "
            "values (%s, 'S&P 500 benchmark', 'APPROVED', true, now()) returning id", [cid]).fetchone()["id"])
        conn.execute("insert into public.ledger_entries (participant_id, kind, ref, effective_date, effective_at, "
                     "cash_delta_usd, note) select %s, 'INITIAL_CAPITAL', 'capital', private.inception_date(s), "
                     "private.capital_timestamp(private.inception_date(s)), s.starting_capital, 'starting capital' "
                     "from public.competition_settings s where s.competition_id = %s order by version desc limit 1", [bid, cid])
        conn.execute("insert into public.orders (competition_id, participant_id, security_id, side, kind, amount_usd, "
                     "status, submitted_at) select %s, %s, %s, 'BUY', 'INITIAL', s.starting_capital, 'ACCEPTED', %s "
                     "from public.competition_settings s where s.competition_id = %s",
                     [cid, bid, bench["id"], deadline - timedelta(seconds=1), cid])
        conn.execute("insert into public.audit_log (competition_id, actor, action, detail) values (%s, 'setup', "
                     "'CREATE_COMPETITION', jsonb_build_object('slug', %s::text, 'launch', %s::text))", [cid, slug, launch])
    return log + [f"Created. Students sign up on the website and join with the invite code {invite}; "
                  "you approve them in Organizer -> Participants."]


def main(argv=None) -> int:
    from .connection import connect

    ap = argparse.ArgumentParser(description="Create a real competition")
    ap.add_argument("--name", required=True)
    ap.add_argument("--slug", required=True, help="short id, lowercase letters, digits and dashes, e.g. emf-2027")
    ap.add_argument("--launch", required=True, type=date.fromisoformat, help="the launch Monday, YYYY-MM-DD")
    ap.add_argument("--end", type=date.fromisoformat, help="final valuation day, YYYY-MM-DD (can be set later)")
    ap.add_argument("--deadline", help="initial-portfolio deadline in Beijing time, 'YYYY-MM-DD HH:MM' "
                                       "(default: launch Monday 07:00)")
    ap.add_argument("--admin", action="append", required=True, help="an organizer's email (repeat for each)")
    ap.add_argument("--invite", required=True, help="invite code students type to join")
    ap.add_argument("--uses", type=int, default=60, help="how many students can use the code (default 60)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    deadline = datetime.strptime(a.deadline, "%Y-%m-%d %H:%M").replace(tzinfo=SHANGHAI) if a.deadline else None
    with connect() as conn:
        for line in setup(conn, name=a.name, slug=a.slug, launch=a.launch, end=a.end, admins=a.admin,
                          invite=a.invite, uses=a.uses, deadline=deadline, dry_run=a.dry_run):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
