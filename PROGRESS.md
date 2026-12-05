# Progress

Newest entries first.

## 2026-12-05 (afternoon) · branch: fix/faster-search-and-login
- Security search rewritten (migration 20261205000001): same results in the same order (224 searches compared to the old version on the full 30,866-security catalog), only the filters asked for are in the query so the trigram indexes are used; company size by GROUP BY and a top-N sort instead of window functions. Local timings: 3+ letters 65 ms -> 1-5 ms; one letter 170 -> 72 ms; browse all 150 -> 54 ms (online is ~2.5x slower).
- Login check: `getClaims` instead of `getUser` in `proxy.ts` and `getUser()`: the token's signature is checked on the website server with the project's public key (ES256, cached 10 min), no call to the login server on each click. Checked: a token with changed contents or a bad signature is sent to /login.
- New test (company ranked by its largest listing, home market first, type filter, total and paging); deliberate-bug checks 10/10 (3 were missed before the test).
- Mistake: `python -m engine.db.local_env` (run for the browser tests) replaced the online `DATABASE_URL` in `.env` with the local one; and a command meant to show only the database host printed the start of the old password. The user is changing the database password anyway.
- Tests: 313 Python, 36 unit, 29 browser.

## 2026-12-05 · branch: fix/website-speed
- Investigated "the website is slow". Cause: Vercel ran the server code in Washington (`iad1`, its default) while the database is in Singapore, so each of the ~8 database steps of a page crossed the Pacific. Measured: live home page 2.8 s to first byte vs 1.05 s for a static file; database time itself under 5 ms for the dashboard's queries.
- Fix: `web/vercel.json` runs the server code in Singapore (`sin1`, free on Hobby); the dashboard loads only the benchmark lines, not every student's full history (which grows daily).
- Found, not fixed yet: the security search (`search_securities`) takes 0.15-0.4 s warm, up to 1 s cold (the search word arrives as a parameter, so the index is skipped; "browse all" sorts all 32,000 securities).
- Tests: 36 unit, 29 browser.
- Next: merge with the user's OK, then re-time the live site; decide on the search fix.

## 2026-11-30 (afternoon) · branches: feature/min-volume, feature/dividend-tax, feature/holdings-gains (all merged)
- Minimum volume: buys need USD 1M average daily traded value (organizer setting); counted first: 11% of stocks, 60% of ETFs would go. London `0xxx.L` copies removed (456), 0QZI.L blocked.
- Dividends: 15% tax for everyone (benchmarks too), locked after launch; Reinvest/Cash switch per holding on the Portfolio page (private history).
- Dashboard: Portfolio mix pie, gain since purchase (% <-> $), "Class" comparison line. Portfolio: Since purchase and Last close columns.
- Scheduler token renewed by the user (GitHub answered 204 at 07:35 UTC).
- Tests: 312 Python, 36 unit, 29 browser; deliberate-bug checks: volume 13/14 (the miss is equivalent), dividends 13/13, gains 7/7. Two real bugs found by tests (search hid "no figure" securities; a figure lost without a price).
- Next: check the 1 Dec morning run stored the volume figures.

## 2026-11-30 · branch: fix/public-repo (merged)
- Audited all 35 trial orders (Gab 19, Will 16) against the official exchange calendars, a fresh Yahoo download, ECB rates and the fee rule: 32 of 33 fills exact, both rejections correct. Will's 0QZI.L buy used 593.09; Yahoo later corrected it to 592.85 (~USD 40). Cause: London "0xxx.L" lines follow New York and have no final London close.
- Checked the free limits for 100 students for a year: Supabase (39 MB of 500 MB), Vercel Hobby and GitHub are enough; email confirmation was switched off by the user (Supabase's built-in email sends only a few per hour).
- Made the repository public (unlimited free Actions minutes). Before that: backups encrypted (tested round trip, wrong passphrase, missing passphrase, unreachable database), the old unencrypted backup deleted, the history checked for secrets (none), and a daily step that re-enables the scheduled workflows.
- Next: decision on the 0xxx.L lines; passphrase into a password manager; GitHub token expiry.

## 2026-11-25 (evening) · branches: fix/fx-duplicate (merged), fix/reliable-schedule
- Fix (merged into main with the user's OK): the exchange-rate update crashed when the ECB source (Frankfurter) also returned the business day before a weekend start date; it then tried to store a rate twice. This broke the online runs of 24 Nov 20:04 UTC and 25 Nov 08:55 UTC.
- GitHub's schedule was unreliable: the morning run started 8.5 h late and the three Asia runs of 25 Nov never started, so a student's SK hynix order waited. A catch-up run (`--lookback-hours 12`, started by hand from the branch) executed the 4 waiting Asian orders at the correct 25 Nov close (000660 at KRW 1,030,000, checked against Yahoo).
- New: catch-up option for the order job (`python -m engine.db.intraday --lookback-hours 12`, also a field in GitHub's "Run workflow"). Supabase's timer (pg_cron + pg_net) now starts the GitHub jobs at the scheduled times; the token lives only in Supabase Vault; GitHub's timer stays as a backup. Setup in `docs/DEPLOY.md` step 4b.
- Tests: 272 Python; deliberate-bug checks (undo the FX fix, let the website start jobs, change one timer) all caught.
- Merged into main with the user's OK; migration pushed online; the GitHub token is in Vault and a test start through Supabase worked (GitHub 204, green run on main). DEPLOY.md now uses a `PASTE-TOKEN-HERE` placeholder (the first attempt put the token in the unencrypted name field).
- Next: check that tomorrow's 00:30 UTC run and the Asia runs start on time.

## 2026-11-25 (later) · branch: main (user's instruction)
- Two delays: classmates' holdings and trades after 14 days, the class portfolio's composition after 7 (new setting `class_delay_days`, organizer field). Texts on Rules, Leaderboard and competitor pages follow them.
- Rules page: one page with four sections; removed the "settings version" line and "You never type a price…". Fixed bullets with bold words being split into columns.
- Class page: removed "The first holdings appear once a valuation is old enough."
- Tests: 262 Python, 28 unit, 25 browser; deliberate-bug check (class composition on the 14-day delay) caught.

## 2026-11-25 · branch: main (user's instruction)
- 8 market benchmarks (S&P 500, Nasdaq 100, MSCI World, CSI 300, Hang Seng, MSCI Emerging Markets, Euro Stoxx 50, ASX 200): unranked rows on the leaderboard, lines on the charts, "you vs each market" on the dashboard; students pick several at once. Engine supports several benchmarks; `python -m engine.db.benchmarks add` adds missing ones.
- No separate initial portfolio with trading any time: trading starts on launch day, every order at the next close. Schedule, Orders, Dashboard, Rules and home page updated.
- Text clean-up on Orders, Leaderboard and Class; the class portfolio's holdings are always shown with the 7-day delay.
- Tests: 260 Python, 28 unit, 24 browser; deliberate-bug checks (benchmark ranked again, initial orders let through) both caught.

## 2026-11-25 · branch: feature/class-view (from fix/connection-url)
- Online: the Supabase project is set up (all migrations pushed, catalog filled by the first GitHub run), the website is live on Vercel, the `DATABASE_URL` secret works, and main holds everything. A trial competition (`trial-2026`, invite code `TRIAL-2026`) was created online with `setup_competition`.
- Fix: the database address is now read with the driver's own parser and errors never echo it (a password with special characters made Python print part of it once).
- New: classmates' holdings and trades become visible after 7 days; the class portfolio (all students added together) with a live return and delayed holdings; a Class page; clicking a name on the leaderboard opens that competitor's page; a "Class portfolio" line on the leaderboard chart; organizer setting for the delay.
- Tests: 253 Python, 24 unit, 21 browser. Deliberate-bug checks: removing the delay and removing the membership check both make tests fail.
- Next: merge into main (with the user's OK), `supabase db push --remote`, then switch the trial to "After a delay" in Organizer → Settings.

## 2026-11-24 (later) · branch: feature/trading-and-catalog (milestone 5 prepared)
- `docs/DEPLOY.md`: step-by-step guide to go online for free (Supabase project, `supabase db push`, Vercel with root `web`, the `DATABASE_URL` secret using the Session pooler, merge to main, first catalog run, creating the competition, checks).
- `engine/db/setup_competition.py`: creates the REAL competition (name, dates, organizers by email, invite code, S&P 500 benchmark) with the agreed default rules; `--dry-run` first. 6 tests.
- GitHub actions updated to v7 (GitHub is retiring the Node 20 versions). `securities list` no longer prints the whole catalog (the CI summary page has a 1 MB limit).
- Tests: 244 Python, 24 unit, 18 browser; CI green.
- Next: the user creates the Supabase project and Vercel import, adds the `DATABASE_URL` secret, and approves the merge into main.

## 2026-11-24 · branch: feature/trading-and-catalog
- **Trading any time** replaces the monthly windows for new competitions (the demo keeps windows). Every order fills at the first official close of its market strictly after submission, with no cut-off, and appears about an hour later. Buys are a USD amount, sells a number of shares (fractional) or "sell all". Fee 0.05%, rounded up, capped at USD 10.
  - Cash rule: a buy may use pending sells whose market closes before or at the same close; sells go first at the same close; a short buy uses all available cash.
  - New exchange-rate rule: continuous trades use the latest ECB rate already published at the close, so results don't depend on when the job runs. Checked on a real Samsung trade (Friday's KRW rate for a Monday Seoul close).
  - Engine, SQL and parity test (14 new scenarios), new `next_close` calendar functions, an `intraday` job and GitHub schedule about an hour after each market group closes. Closes now count 45 minutes after the bell.
  - Bug fixed on the way: blocked securities could not be SOLD. Eligibility now only stops buys.
- **Securities catalog**: every stock with a market cap of at least USD 1B and every ETF on the 17 supported exchanges, from Yahoo's screener. First real run: 31,298 securities (about 9,700 stocks, 21,600 ETFs, ~1,970 marked leveraged/inverse), 160 requests, 2 min 40 s. Refreshed every morning; it only ever adds, and never undoes an organizer's block.
  - Full price history is downloaded only for held or ordered securities.
  - Ranked database search (exact symbol first, then companies by size with their home listing first), about 70–160 ms over 31,000 rows.
  - Website: searchable Securities page with paging, market cap and last price, a Buy link, a search box in the order and initial-portfolio forms, "Request a security" with "My requests". Organizer: Requests tab (approve/reject with a note) and a searchable Securities tab.
- Tests: 238 Python, 24 unit, 18 browser. Deliberate-bug checks: fill strictly after submission, sells first, fee cap, cash rule (engine and SQL), buys-only eligibility, USD 1B rule, never undo a block, pence-to-pounds. One test gap found and closed (the block check).
- Next: milestone 5 (online database and website, merge to main).

## 2026-11-22 · branch: feature/web-app (milestone 4, the website)
- Installed the Impeccable design plugin and wrote `PRODUCT.md` (who uses the site, rules it must respect, brand facts). Impeccable proposed visual directions on a choice page; the user chose the familiar "category standard" brokerage layout, with Robinhood and Futu moomoo as the quality bar. The direction is recorded in `.impeccable/surfaces/`.
- Built `web/` (Next.js 16, TypeScript, Tailwind, Supabase login): landing, log in, sign up, join with invite code, dashboard (value headline with a chart you can scrub, like Robinhood), portfolio, orders (buy in USD, sell shares or all, no price field), securities, schedule (Beijing + UTC), three leaderboards with a chart, rules filled from the live settings, settings, and the organizer area (approve, invites, settings with fairness warnings, windows, securities, data issues, job runs, audit log, recalculation). Light and dark mode; sidebar on laptop, tab bar on phone.
- Up/down colour is a per-user setting (red = up as in China by default, or green = up), with a + / − sign always shown.
- `engine/db/seed_practice.py`: a local practice competition on real prices with a window open for 7 days, so orders can be tried for real. `local_env` now also writes `web/.env.local` (public key only).
- Found and fixed a real database bug: an organizer approving a student through the web API failed ("permission denied for function ledger_kind_order") because the deferred ledger check ran with the website user's rights. New migration `20261122000001`, plus a regression test through the real API.
- Tests: 20 unit tests (Vitest), 13 browser tests (Playwright: login redirects, every page without errors, dashboard value = database value, leaderboard order = database, buy accepted, over-budget buy and oversell rejected with reasons, cancel, join → approve → USD 1,000,000, settings versioning + audit, past windows refused, colour setting, no sideways scroll at 375 px). 187 Python tests. Deliberate-bug checks: 3/3 website rules caught, and the database fix's test fails when the fix is undone. New CI job `web`.
- Network note: npm needed `NODE_EXTRA_CA_CERTS` pointing at the Mac's certificates on this machine (see web/README.md).
- Next: milestone 5 (online Supabase + Vercel, `DATABASE_URL` secret, merge to main). Nothing merged into main.

## 2026-11-21 · branch: feature/engine-core (milestone 3)
- Real market data. Yahoo provider: closes, dividends, splits and ETF distributions, rebuilt as as-traded prices, unfinished bars ignored, pence converted. ECB FX via Frankfurter (Yahoo fallback for TWD). US Treasury 13-week bill as the risk-free rate (FRED fallback; FRED was unreachable). Exchange calendars for holidays and early closes.
- Updater `engine/db/market_update.py`: one transaction per security, a 10-day re-check window, corrections ≤ 10% applied with history and recompute, larger ones held for an admin, suspicious-move and adjusted-close checks, accepted gaps after 4 days. Global data exceptions for admins.
- Admin tool `engine/db/securities.py` (refuses crypto and futures). `engine/db/daily.py` = download + valuation of REAL competitions.
- GitHub Actions: `daily.yml` (08:30 Beijing, Tue–Sat, one retry), `backup.yml` (weekly pg_dump artifact), `add-securities.yml` (for organizers), plus a CI `live-market-data` job running everything on GitHub's servers.
- Found and fixed: synthetic FX colliding with real ECB rates (now `competitions.dataset`), and fake test tickers that are real Yahoo tickers (now `securities.feed`). The large-revision safeguard caught the latter before anything was overwritten.
- Verified: real download of 9 securities (2,191 closes, 31 dividends/splits, 1,000 FX rates, 245 risk-free rates, 0 failures). A trial competition on real data: the NAV matches an independent recalculation exactly. 186 tests plus 11 live checks pass. Deliberate-bug checks on market data: 5/5 caught.
- Next: milestone 4 (website), then milestone 5 (go online and merge to main so the schedule runs). Nothing merged into main (user's request).

## 2026-11-21 · branch: feature/engine-core (milestone 2)
- Installed the Supabase CLI and ran Supabase locally with Docker (free, nothing online yet).
- Database schema with 27 tables and 4 migrations: competitions and versioned settings, participants, invites, windows, exchanges, securities, prices (with revision history), FX, risk-free rate, corporate actions, orders, executions, the append-only ledger, NAV (with history), stats, leaderboards, audit log, data exceptions, recompute requests and job runs.
- Security: RLS on every table, no direct writes for website users, 11 secure functions (4 for students, 7 for admins), append-only and ledger-invariant triggers, order status rules, row lock against double spending.
- Bridge: `engine/db/` loads a competition into the engine, runs the daily job in one locked transaction and saves only the changes. The demo seed replays the demo through the real functions, acting as each student.
- Tests: 165 total (53 engine + 112 database). They include 17 cheating attempts, a real web-API attack with Alice's login, a race-condition test, 30 Python-vs-SQL parity scenarios, and an exact demo parity check. Deliberate-bug checks on the database: 4/4 caught.
- CI: new `db-tests` job runs Supabase on GitHub's runner.
- Docs: `docs/SECURITY.md`.
- Next: user decides between the website (milestone 4) and real market data (milestone 3). Nothing merged into main (user's request).

## 2026-11-21 · branch: feature/engine-core
- Revised the organizers' brief into a 5-milestone plan (free stack: Next.js + Supabase + Vercel + GitHub Actions + yfinance).
- Built milestone 1: the financial engine in `engine/`. Covers the append-only ledger, order validation and execution, previous-Friday launch pricing, monthly windows, dividends (reinvested) and splits, FX, daily NAV with final/provisional status, volatility, Sharpe, risk-adjusted score, three leaderboards, S&P 500 benchmark and audit log.
- 53 automated tests pass, plus deliberate-bug checks on key rules. Demo (`python -m engine.demo`) runs Alice, Ben, Chen and Divya on clearly labeled SYNTHETIC data.
- Wrote `docs/CONVENTIONS.md` (how every number is calculated) and a GitHub Actions CI workflow that runs the tests.
- Next: approve merging `feature/engine-core` into main, then milestone 2 (`feature/database`).

## 2026-11-21 · branch: main
- Project created
- Next: first task (basic app: sign up, buy/sell with pretend cash, portfolio page)
