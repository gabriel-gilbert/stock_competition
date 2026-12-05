# AGENTS.md

## Goal
A secure, automated virtual stock trading competition for the Fudan University EMF program (working title: **Fudan EMF Global Investment Challenge**). Roughly 20–50 students each get USD 1,000,000 of virtual capital and trade real global stocks and ETFs at real closing prices: an initial portfolio at the previous Friday close, then trading at any time, each order filling at its market's next close (monthly windows remain available as a setting). The system calculates daily NAV, volatility, Sharpe ratios and three leaderboards automatically. Two student organizers administer it. Everything must be free: no paid services, only the AI agents we already have.

Full brief: the organizers' plan, revised in the session of 2026-11-21. Calculation rules: `docs/CONVENTIONS.md`. Security model: `docs/SECURITY.md`. Data sources and checks: `docs/MARKET_DATA.md`. Going online: `docs/DEPLOY.md`.

## Stack
- **Engine (Python 3.13, standard library only)** in `engine/`: ledger, order execution, dividends/splits, FX, NAV, statistics, leaderboards. Exact `Decimal` math.
- **Database + login: Supabase free tier** (Postgres + Auth + row-level security). Schema, security rules and the student/admin functions are in `supabase/migrations/`. The engine ↔ database bridge, daily job and demo seed are in `engine/db/`. Driver: `psycopg`. *Milestone 2: done locally.*
- **Market data:** yfinance (prices, dividends, splits), ECB via Frankfurter (FX, with Yahoo fallback for TWD), US Treasury 13-week bill (risk-free; FRED fallback), and `exchange_calendars` (holidays, early closes). Providers are in `engine/providers/`; the updater is `engine/db/market_update.py`. *Milestone 3: done.*
- **Scheduled jobs: GitHub Actions:** `daily.yml` (08:30 Beijing, Tue–Sat: catalog + data + valuation), `intraday.yml` (about 1 h after Asia, Europe and US closes: execution), `backup.yml` (weekly), `add-securities.yml` (emergency manual adds). They only run from `main` and once the `DATABASE_URL` secret exists (milestone 5). Supabase's timer (`pg_cron`) starts them on time through GitHub's API; GitHub's own timer is the backup (`docs/DEPLOY.md` 4b).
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
python -m engine.db.seed_practice   # practice competition on REAL prices, open for trading now (needs internet)
python -m engine.db.jobs --date 2026-04-30   # run the daily valuation job by hand
python -m engine.db.securities add AAPL 005930.KS SSO:LEVERAGED_ETF   # add real securities (refuses crypto/futures)
python -m engine.db.market_update --since 2025-12-01   # download real prices/FX/rates (backfill)
python -m engine.db.daily   # what GitHub runs every morning: catalog + download + valuation of REAL competitions
python -m engine.db.intraday   # what GitHub runs ~1 h after each market group closes: new closes + execution
python -m engine.db.intraday --lookback-hours 12   # catch up after a missed run
python -m engine.db.catalog refresh   # list every stock >= USD 1B and every ETF (~31,000, ~3 min, needs internet)
python -m engine.db.setup_competition --dry-run --name ... --slug ... --launch YYYY-MM-DD --admin EMAIL --invite CODE   # create the REAL competition (see docs/DEPLOY.md)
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
- Deliberate-bug checks must run with `PYTHONDONTWRITEBYTECODE=1` (or clear `__pycache__`). A bug and its undo of the same size within the same second left Python running the cached bugged version.
- A deliberate-bug check on SQL means changing the LIVE database function and restoring it afterwards; editing the migration file changes nothing in a running database.
- Every new rule needs a test that shows the opposite case too: the "never undo an organizer block" check first passed because the test never re-listed the blocked security.
- Exchange rates are part of determinism: a rule like "the day's rate" gives different answers depending on when the job runs. Use "the rate already published at that moment".
- Same company, several listings: Yahoo reports different market caps per listing. Rank by company (same name) and prefer the home market, not by raw market cap.
- A Postgres row variable `is not null` is true only when EVERY field is filled (a null `end_date` made it false). Test one key field instead, e.g. `v_set.trading_mode = ...`.
- Changing a column default can silently change seeds that relied on it: the demo seed lost its "previous Friday" rule and the parity test caught it. Seeds pass every rule explicitly.
- With tens of thousands of securities, never load them all: the website searches page by page, and the valuation job loads only securities with prices or orders.
- A data source may return more than asked: Frankfurter answers a range starting on a weekend with the previous Friday too. "Already stored?" checks must cover every date returned, not the date requested.
- GitHub's scheduled workflows are best effort: hours late or skipped (25 Nov 2026). Anything time-critical needs a reliable trigger (Supabase pg_cron → workflow_dispatch) and a catch-up path.
- Setup steps with secrets need an unmistakable placeholder (`PASTE-TOKEN-HERE`): with `'github_pat_...'` the token went into Vault's unencrypted name column. Verify secrets by booleans/lengths only, never by printing a text column.
- A `DATABASE_URL` exported in the terminal overrides `.env`, and a `#` in the password cut it short there. Tests refuse non-local databases, so set the local URL explicitly when running them.
- Before making a repo public, check what Actions exposes, not only the code: the weekly backup artifact was an unencrypted copy of the competition (names, trades, invite codes) downloadable by any GitHub user. Backups are now encrypted.
- London "0xxx.L" lines (foreign stocks on the LSE international order book, e.g. 0QZI.L = Meta in USD) have no real London close on Yahoo: the day's value keeps moving for hours after 16:30 and follows New York. A fill there depends on when the job ran (Will's #4: 593.09 used, later 592.85).
- pg_net (0.20) has only GET, POST and DELETE: GitHub's PUT endpoints (e.g. enable a workflow) can't be called from Supabase.
- In SQL, `not (x < y)` is unknown, not true, when x is null: a "no figure = allowed" filter needs `coalesce(x < y, false)`. The test with a missing figure caught it.
- A deliberate-bug check needs a scenario where the rule matters: the demo's only sells sold whole positions, so "a sell keeps its full cost" went unnoticed until a partial-sale test was added.
- Browser tests commit data (choices, quotes) to the local database: database tests must filter by their own competition or use unique ids (`uuid`), or they pass alone and fail in the full run.
- Undo a deliberate bug by restoring the saved file content, never with `git checkout` on uncommitted work (it would throw the real changes away).
- Vercel runs server code in Washington (`iad1`) unless told otherwise, far from a Singapore database: every query cost ~0.2 s. The `x-vercel-id` response header shows the region (`cdg1::iad1::…` = entered in Paris, ran in Washington).
- `python -m engine.db.local_env` overwrites `DATABASE_URL` in `.env` with the local one: an online URL kept there is lost. Keep the online one elsewhere (password manager).
- Never print a connection string through `sed` to "show only the host": special characters can break the pattern and print the password. Use Python's `urllib.parse.urlsplit(url).hostname`.
- A search parameter inside `(p = '' or name ilike ...)` in a SQL function hides the value from the planner: indexes are skipped. Build only the needed conditions and `EXECUTE ... USING` (values never pasted into the SQL).
- `pg_get_functiondef` never prints the default SECURITY INVOKER; a mutation script must insert SECURITY DEFINER rather than search for INVOKER.

## Current state
- **Done:** Milestones 1–5. Online: Supabase `emf-challenge`, website https://stock-competition-nine.vercel.app/, GitHub jobs on main. Trial competition `trial-2026` running.
  - Trading any time, every order at its market's next close, no separate initial portfolio; fee 0.05% (max USD 10).
  - Catalog of ~31,000 securities; students request missing ones.
  - Classmates' holdings and trades after 14 days; class portfolio (live return, composition after 7 days).
  - 8 market benchmarks as unranked leaderboard rows and chart lines, chosen by each student.
  - Supabase's timer starts the GitHub jobs on time (token in Vault, tested 25 Nov: GitHub answered 204); catch-up option for missed runs.
  - Repository public since 30 Nov (Actions minutes free); weekly backups encrypted with `BACKUP_PASSPHRASE` (GitHub secret, copy in `.env`); the daily job re-enables the scheduled workflows.
  - Audit of the trial's 35 orders (30 Nov): all at the right close, price, FX and fee, except Will's 0QZI.L (see Lessons).
  - Buys need USD 1M average daily traded value (`min_daily_value_usd`, from the morning catalog; no figure = allowed); London `0xxx.L` copies removed (0QZI.L kept for history, blocked).
  - Dividends: 15% tax for everyone incl. benchmarks (`dividend_tax_rate`, locked after launch); each student chooses Reinvest (default) or Cash per holding (private, append-only `dividend_choices`; the last choice before the ex-date close counts).
  - Dashboard: Portfolio mix pie, "since purchase" gains (% <-> $), "Class" in Compare with. Portfolio: Since purchase and Last close columns (`holding_costs`, `price_changes`).
  - Website in Singapore next to the database; faster security search and login check (5 Dec).
  - Tests: 313 Python (plus 11 live checks), 36 unit and 29 browser tests.
- **In progress:** the trial with one organizer and two players.
- **Next:** check after the 1 Dec 00:30 UTC run that the catalog stored the daily traded values (`security_quotes.avg_daily_value_usd`) and that `keep-jobs-enabled` is green; the user copies `BACKUP_PASSPHRASE` from `.env` into a password manager; the user changes the database password (letters and digits only) in Supabase, `.env` and the GitHub secret, and removes the old `DATABASE_URL` from the terminal profile; the Fudan/EMF logo file.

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
| 2026-11-24 | Trading any time replaces monthly windows for new competitions (`trading_mode`); windows stay available | User's request; the demo history keeps windows |
| 2026-11-24 | Orders fill at the first close strictly after submission, no cut-off; trades appear ~1 h after the close | User's rules. Closes count 45 min after the bell (was 2 h); later Yahoo corrections go through the correction rules |
| 2026-11-24 | Buys are a USD amount, sells a number of shares (fractions allowed) or "sell all" | User's choice |
| 2026-11-24 | Fee 0.05% of the trade, rounded up, capped at USD 10 | User's choice: like a real broker, discourages churn |
| 2026-11-24 | A buy may use pending sells whose market closes before or at the same close; at the same close sells go first; a short buy uses all available cash | User's choice |
| 2026-11-24 | Continuous trades convert at the latest ECB rate already published at the close (Asia: previous business day) | Without it, the same trade would get a different rate at 1 h vs the next morning |
| 2026-11-24 | Blocked securities can always be sold (eligibility only stops buys) | A holder must never be stuck with a position; the CLI already promised it |
| 2026-11-24 | Catalog: stocks >= USD 1B + all ETFs on the supported exchanges, via Yahoo's screener, refreshed daily, only ever adds | User's choice; ~160 requests, ~3 min |
| 2026-11-24 | Leveraged/inverse ETFs included, marked `LEVERAGED_ETF` (Yahoo category, or clear name markers) | User's choice; organizers can switch the type off |
| 2026-11-24 | Full price history only for held or ordered securities; the catalog keeps a daily snapshot for display | Keeps the daily job fast with 31,000 securities |
| 2026-11-24 | Students request missing securities; organizers approve; the morning job validates and adds | User's choice |
| 2026-11-24 | Branch `feature/trading-and-catalog` from `feature/web-app` | main has no milestones yet |
| 2026-11-25 | Classmates' holdings and trades visible after 7 days (`holdings_visibility = DELAYED`, `holdings_delay_days = 7`, the new default) | User's request: learn from each other without copying in real time |
| 2026-11-25 | Class portfolio = all students' portfolios added together; return live, holdings with the same delay; computed in SQL from stored valuations | User's choice; a display figure like the leaderboard views |
| 2026-11-25 | Clicking a competitor on the leaderboard opens their page (live performance, delayed holdings and trades) | User's request |
| 2026-11-25 | 8 market benchmarks (S&P 500, Nasdaq 100, MSCI World, CSI 300, Hang Seng, MSCI EM, Euro Stoxx 50, ASX 200), each an ETF-holding system participant: unranked rows + chart lines, several chosen at once (cookie, default S&P 500 + Nasdaq 100) | User's request: see who beats each market |
| 2026-11-25 | No separate initial portfolio with trading any time: trading starts launch Monday 00:00 Beijing, every order at the next close; benchmarks start at the launch-day close (`NEXT_CLOSE`) | User's request: everyone starts with the normal rule |
| 2026-11-25 | Class portfolio holdings always shown with the delay, even if classmates' holdings are private | User's request; the class total is anonymous |
| 2026-11-25 | These changes made directly on main | User's explicit instruction |
| 2026-11-25 | Two delays: classmates' holdings and trades after 14 days (`holdings_delay_days`), class portfolio composition after 7 (`class_delay_days`) | User's request |
| 2026-11-25 | The Rules page is one page with four sections (no boxes, no "settings version" line) | User's request |
| 2026-11-25 | Supabase pg_cron + pg_net start the GitHub workflows (workflow_dispatch) at the scheduled times; GitHub's cron stays as backup; the fine-grained token (Actions read/write, this repo only) lives only in Supabase Vault | GitHub's timer skipped/delayed runs; free and reliable; a doubled run is harmless (locked, idempotent) |
| 2026-11-25 | The order job has a catch-up window (`--lookback-hours`, max 20) for manual runs | Orders always fill at the right close, even when a run is missed |
| 2026-11-30 | Repository public; backup artifacts encrypted (gpg AES256, `BACKUP_PASSPHRASE`), the job refuses to run without it; daily job re-enables the scheduled workflows | Free unlimited Actions minutes for 100 students; the code has no secrets; public artifacts are downloadable; GitHub disables schedules in public repos after 60 days without commits |
| 2026-11-30 | Buys need a minimum average daily traded value (default USD 1M, 3-month volume x price x FX); no figure = allowed; sells never checked | User's choice: realistic prices; removes 11% of stocks and most thinly traded European ETF listings |
| 2026-11-30 | London `0xxx.L` copies removed from the catalog and refused when added | No real London close on Yahoo (Will's 0QZI.L fill depended on the job time); 369 of 457 are listed on their home market |
| 2026-11-30 | Dividend tax 15% for everyone incl. benchmarks, locked after launch; Reinvest (default) or Cash per holding, private; the choice made before the ex-date close counts | User's choice; 15% is the usual treaty rate; fair comparison with the ETF benchmarks; deterministic |
| 2026-11-30 | Gain since purchase = value - average cost (database `holding_costs`, own ledger only); reinvested dividends count as a purchase; includes FX | User's request; display figures computed by the database like the class portfolio |
| 2026-11-30 | Portfolio pie: 4 largest holdings + Other + Cash, colours validated with the dataviz checker | User asked for a pie; more slices become unreadable and indistinguishable |
| 2026-12-05 | Vercel functions run in Singapore (`sin1`, `web/vercel.json`) | Same region as the Supabase database; also closest to the students in Shanghai |
| 2026-12-05 | The website identifies the user with `getClaims` (signature checked locally with the project's public key) instead of `getUser` (a call to the login server) | One login-server call less per click; the database checks the same token itself; a logged-out token stays readable until it expires (1 h), as it already did for the database |
