# AGENTS.md

## Goal
A secure, automated virtual stock trading competition for the Fudan University EMF program (working title: **Fudan EMF Global Investment Challenge**). Roughly 20–50 students each get USD 1,000,000 of virtual capital and trade real global stocks and ETFs at real closing prices: an initial portfolio, then one trading window per month. The system calculates daily NAV, volatility, Sharpe ratios and three leaderboards automatically. Two student organizers administer it. Everything must be free: no paid services, only the AI agents we already have.

Full brief: the organizers' plan, revised in the session of 2026-11-21. Calculation rules: `docs/CONVENTIONS.md`. Security model: `docs/SECURITY.md`. Data sources and checks: `docs/MARKET_DATA.md`.

## Stack
- **Engine (Python 3.13, standard library only)** in `engine/`: ledger, order execution, dividends/splits, FX, NAV, statistics, leaderboards. Exact `Decimal` math.
- **Database + login: Supabase free tier** (Postgres + Auth + row-level security). Schema, security rules and the student/admin functions are in `supabase/migrations/`. The engine ↔ database bridge, daily job and demo seed are in `engine/db/`. Driver: `psycopg`. *Milestone 2: done locally.*
- **Market data:** yfinance (prices, dividends, splits), ECB via Frankfurter (FX, with Yahoo fallback for TWD), US Treasury 13-week bill (risk-free; FRED fallback), and `exchange_calendars` (holidays, early closes). Providers are in `engine/providers/`; the updater is `engine/db/market_update.py`. *Milestone 3: done.*
- **Scheduled jobs: GitHub Actions:** `daily.yml` (08:30 Beijing, Tue–Sat: data + valuation), `backup.yml` (weekly), `add-securities.yml` (organizers add symbols). They only run from `main` and once the `DATABASE_URL` secret exists (milestone 5).
- **Website: Next.js 16 + TypeScript + Tailwind on Vercel Hobby (free)** in `web/` (see `web/README.md`). Design context: `PRODUCT.md`, `DESIGN.md`, `.impeccable/` (Impeccable plugin). *Milestone 4: done locally.*

## How to run
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m engine.demo       # demo competition on SYNTHETIC (fake) data, no database needed

# Local database (needs Docker Desktop running + `brew install supabase/tap/supabase`)
supabase start              # local Supabase: database, logins, web API
python -m engine.db.local_env   # writes local connection settings into .env (never committed)
supabase db reset           # rebuild the database from supabase/migrations/
python -m engine.db.seed_demo   # fill it with the demo (Alice, Ben, Chen, Divya; admins admin1/admin2)
python -m engine.db.seed_practice   # practice competition on REAL prices, trading window open 7 days (needs internet)
python -m engine.db.jobs --date 2026-04-30   # run the daily valuation job by hand
python -m engine.db.securities add AAPL 005930.KS SSO:LEVERAGED_ETF   # add real securities (refuses crypto/futures)
python -m engine.db.market_update --since 2025-12-01   # download real prices/FX/rates (backfill)
python -m engine.db.daily   # what GitHub runs every morning: download + valuation of REAL competitions
RUN_LIVE=1 pytest engine/tests/test_live_sources.py   # check the free data sources are reachable
pytest                      # all tests (database tests are skipped if Supabase isn't running)
cd web && npm install && npm run dev   # the website: http://localhost:3000
npm run test:e2e            # (in web/) browser tests against the seeded local database
supabase stop               # stop it when done (data is kept)
```
Local demo logins: `alice@demo.local` … `divya@demo.local`, `admin1@demo.local`, password `demo-password-123` (local only).

## Rules
- Check the current branch first. Never change main unless I explicitly say so. Work on the task's branch (reuse it if it exists, else create feature/x or fix/x from up-to-date main), commit there. Pushing branches is fine.
- Merge or push to main only with my approval. Delete the branch after merging.
- Never commit secrets.
- If I say "plan": plan and wait for my OK. Otherwise just build.
- Test before saying done. Explain simply, I'm a beginner.
- End of session: update Current state, Decisions, Lessons, and add a PROGRESS.md entry.

## Lessons
- Run deliberate-bug ("mutation") checks on key rules: the first test suite passed but didn't notice when the sells-before-buys ordering was removed.
- Synthetic test data contains "future" prices. The engine must refuse any close later than the job's own clock (`resolve_fill(now=...)`).
- Selling a whole position at the ex-date close plus dividend reinvestment would recreate a tiny position (and could break the 10-holding limit). Such dividends are paid in cash instead.
- Postgres advisory locks taken inside a transaction are held until that transaction ends. A test that keeps one transaction open (rollback fixtures) already holds the lock, so a second connection waiting on it hangs. Use a fresh key, or `pg_try_advisory_xact_lock`.
- When checking `proconfig` for `search_path`, use `'search_path=""' = any(proconfig)`, not a LIKE on the text form (it is escaped).
- Supabase views without `security_invoker = true` bypass RLS. Only the deliberate `public_performance` / `public_nav_series` views do this, and they expose safe columns only.
- Keep the demo scenario as data (`engine/demo.py`) so the database seed replays exactly the same events. The parity test then compares to the cent.
- Fake and real data must be separated by an explicit label, not by naming. The demo's synthetic FX collided with real ECB rates, and fake test tickers ("AAA") are real Yahoo tickers. Hence `competitions.dataset` and `securities.feed`.
- Yahoo's `Close` is split-adjusted backwards. Always rebuild as-traded prices (multiply by later splits). Verified against NVDA's 2024 10:1 split (1208.88 → 120.89).
- Free sources have gaps (KRX 2026-07-17, TSMC 2026-07-10). Never wait forever: accept old gaps after a grace period, and flag them.
- Tests that commit data (race test, API test) leave traces. Any comparison test must filter by time or by data set.
- FRED was unreachable from this network, but the US Treasury site worked. Always keep a fallback source.
- Test as the real website user, not as the database owner. The seed's `acting_as` keeps the owner's rights, so a permission bug in a DEFERRED trigger (it runs at COMMIT, outside the secure function) only showed up in the browser tests.
- PostgREST refuses an embed when two foreign keys link the same tables (`participants` ↔ `competitions`): name the key, e.g. `competitions!participants_competition_id_fkey(...)`.
- Next.js has its own hidden `role="alert"` element; tests should find form messages by a test id, not by role.
- npm on this Mac failed with UNABLE_TO_GET_ISSUER_CERT_LOCALLY while curl worked: use `NODE_EXTRA_CA_CERTS` with the Mac's exported certificates (web/README.md), never turn TLS checks off.

## Current state
- **Done:** Project setup. Milestone 1, the engine. Milestone 2, the database and security. Milestone 3, real market data and GitHub Actions. Milestone 4, the website (`web/`): every student and organizer page, the per-user red/green setting, and a practice competition on real prices. Tests: 187 Python (plus 11 live checks), 20 unit and 13 browser tests for the website. Everything is local; there is no online database yet.
- **In progress:** nothing. Branch `feature/web-app` (made from `feature/engine-core`) holds milestone 4; nothing is merged into main.
- **Next:** milestone 5: online Supabase + Vercel, the `DATABASE_URL` GitHub secret, merging to main so the schedule runs. Then send the Fudan/EMF logo file so it can replace the text wordmark.

## Decisions
| Date | Decision | Why |
|------|----------|-----|
| 2026-11-21 | ~~Python + Streamlit~~, replaced by the row below | |
| 2026-11-21 | Next.js + Supabase + Vercel for the web, Python engine run by GitHub Actions | Streamlit can't give real login/row-level security or a proper admin area. GitHub Actions cron is free, logged and retryable; Vercel Hobby cron is too limited |
| 2026-11-21 | yfinance as the only price source for now, behind a provider interface | Only free source with global coverage. **Licensing:** Yahoo's terms cover personal use, so a closed class competition is low risk but not clearly permitted. Swap to EODHD (~USD 20/mo) if needed |
| 2026-11-21 | Dividends via an automatic corporate-action ledger (reinvested at the ex-date close), adjusted close only as a cross-check | Yahoo revises adjusted prices; a share ledger is auditable and can't double-count |
| 2026-11-21 | USD-only cash; trades convert at the execution-day FX rate | Removes currency-arbitrage exploits and complexity |
| 2026-11-21 | Window orders fill at the first close after submission. One batch per participant once all prices are known, run in time order, sells first at the same close; buys capped at cash | No look-ahead, no overspending, deterministic |
| 2026-11-21 | Launch uses the previous-Friday close as requested, with an admin fairness warning; `NEXT_CLOSE` available | Brief says flag it, don't silently change it |
| 2026-11-21 | Risk-adjusted score uses horizon-scaled vol: R − λ·σ·√(T/252), λ=0.5, min 63 returns | Puts return and volatility on the same horizon |
| 2026-11-21 | Rounding: costs up, proceeds down, shares down | Rounding can never create money |
| 2026-11-21 | Default transaction cost 0 bps, configurable | Not in the brief; organizers can add one to discourage churn |
| 2026-11-21 | Milestone 2 built on `feature/engine-core` (not `feature/database`), nothing merged into main | User's instruction |
| 2026-11-21 | Students/admins write only through SECURITY DEFINER functions; all direct table writes revoked; RLS on every table | Security enforced by the database, not the website |
| 2026-11-21 | Order validation implemented in SQL (mirrors `engine/orders.py`), kept in sync by a 30-scenario parity test | Row lock + same transaction prevents double spending. Running Python on the server would add a paid/complex service |
| 2026-11-21 | Execution, valuation and stats stay in the Python engine; the job loads → calculates → saves in one transaction with an advisory lock | One calculation engine, atomic, idempotent |
| 2026-11-21 | Classmates see performance but not holdings by default (`holdings_visibility`); leaderboard requires login (`leaderboard_public = false`) | Privacy of student names and strategies; both are settings |
| 2026-11-21 | Join = invite code + admin approval; the starting capital is credited on approval | Free-tier email limits; organizers control who plays |
| 2026-11-21 | Launch date, deadline, starting capital and launch price rule are locked after the deadline; windows can only be created for the future | Fairness: rules can't change mid-game |
| 2026-11-21 | Milestone 3 also on `feature/engine-core`, nothing merged | User's instruction |
| 2026-11-21 | Risk-free = US Treasury 13-week bill, coupon equivalent (FRED DTB3 as fallback) | Official source, annualized yield. FRED was unreachable here |
| 2026-11-21 | FX = ECB reference rates, Yahoo `XXXUSD=X` only for currencies the ECB lacks (TWD) | Official and free; one consistent convention |
| 2026-11-21 | Store as-traded closes (undo Yahoo's split adjustment); a close only counts 2 h after the official close | Matches the share ledger; no unfinished intraday prices |
| 2026-11-21 | Corrections ≤ 10% are auto-applied with history + recompute; bigger ones need an admin | Minimal admin work without silently rewriting history |
| 2026-11-21 | Missing sessions: orders wait; after 4 days the gap is accepted (inferred exchange holiday or security no-trade day) and flagged | Competition never stalls on a free-data gap |
| 2026-11-21 | `securities.feed` (YAHOO/SYNTHETIC/TEST) and `competitions.dataset` (REAL/SYNTHETIC/TEST) | Demo/test data can never be downloaded over or mixed with real data |
| 2026-11-21 | Daily schedule 00:30 UTC Tue–Sat with one automatic retry; weekly pg_dump artifact (90 days) | After New York closes; free; Supabase free tier has no backups |
| 2026-11-21 | Securities are curated by organizers (`add-securities` workflow / CLI), not free text by students | Unsupported instruments are refused before anyone can order them |
| 2026-11-22 | Milestone 4 on `feature/web-app` (from `feature/engine-core`) | User's choice |
| 2026-11-22 | Look: the familiar "category standard" brokerage layout, quality bar Robinhood / Futu moomoo (chosen on Impeccable's decision page) | Students should know where everything is at once; replaces the old "financial terminal" idea |
| 2026-11-22 | Red = up or green = up is a per-user setting (cookie, default red = up), always with a + / − sign | Chinese and Western conventions differ; colour is never the only signal |
| 2026-11-22 | The website reads with the user's own login and writes only through the secure functions; no service key in `web/` | The database stays the only place rules are enforced |
| 2026-11-22 | `check_ledger_invariants` runs as SECURITY DEFINER (migration 20261122000001) | The deferred check ran with the website user's rights and blocked organizer approvals |
