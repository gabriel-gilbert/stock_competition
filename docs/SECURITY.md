# Security and data integrity

This explains, in plain language, why students can't cheat. All rules are enforced **inside the database** (`supabase/migrations/`), not by the website. Hiding a button is not security; the database says no.

## Who can do what
| Who | Can see | Can change |
|---|---|---|
| Not logged in | Competition name, rules, settings, trading windows, allowed securities | Nothing |
| Student | Their own orders, trades, ledger, holdings and daily values. Classmates' **performance only** (value, return, volatility, Sharpe, rank, number of holdings), **not their holdings** | Nothing directly. Only these functions: join with an invite code, submit an order, submit the initial portfolio, cancel their own order, request a security |
| Organizer (admin) | Everything in their competition, including the audit log and data problems | Nothing directly. Only admin functions (approve students, invite codes, settings, windows, eligibility, approve or reject security requests, resolve problems, request a recalculation). **Each one is written to the audit log** |
| Daily job | Everything | Prices, FX, trades, ledger, daily values, statistics. **Still bound by the safety rules below** |

## How orders are protected
- A student's order contains only **what** (security), **buy or sell**, and **how much**. There is no price field and no time field: the function has no way to accept them, and a test checks this.
- The time of an order is the **database server's clock**, not the student's computer.
- Checks at submission: trading open (any time after the initial deadline, or a window open in windows mode), security allowed for **buys** (a blocked security can always be **sold**), no short selling, no selling more than you hold, enough cash including pending orders, at most 10 holdings. These are the same checks as the Python engine; a parity test with 30 scenarios keeps them identical.
- **Simultaneous clicks:** each submission locks that student's record, so two orders sent at the same instant are checked one after the other and cannot both spend the same cash. Tested.
- **Double clicks:** the website sends a unique "idempotency key" with each order; repeating it returns the original order instead of creating a second one.
- Rejected orders are kept, with the reason, so students see why and admins can audit attempts.

## Safety rules that even the job and the admins can't break
- **The ledger, trades, settings history and audit log are append-only:** no edits, no deletions, ever.
- **Cash and positions can never go negative at any moment.** When the job saves, the database replays each affected student's full ledger in time order and refuses the whole save if anything would go below zero.
- **Each order can execute only once, and each dividend or split can be applied only once** (unique keys).
- **Order fields can't change after submission.** Only the status can move, and only forward (accepted → executed, rejected or cancelled).
- **Price corrections keep the old value** (`price_revisions`). **NAV recalculations keep the previous value** (`nav_snapshot_history`).
- **Settings are versioned:** a change creates a new version, and the old one stays. Launch date, deadline, starting capital and launch price rule are **locked once the competition has started**.
- Trading windows can only be created for the future, and a window that has opened can't be changed.

## Daily job safety
- It runs in **one transaction**: either the whole day is saved, or nothing is (tested with a simulated crash).
- A **lock** stops two runs from working on the same competition at once (tested).
- Re-running a day changes nothing (**idempotent**, tested).
- Every run is recorded in `job_runs`, with SUCCESS/FAILED and the error message.

## How this is tested (`engine/tests/db/`)
- Every table has row-level security, and the website roles have no write permission anywhere. This is checked automatically for all tables, including future ones.
- 17 cheating attempts as a student (change a price, give yourself cash, backdate an order, make yourself admin, …) are refused. 6 of them are also refused for admins.
- **Real web API attack:** log in as Alice through Supabase and try to write prices, orders, the ledger and settings over HTTP. All are refused.
- Deliberate-bug checks: weakening a policy, a trigger, the row lock or a permission each makes a test fail.
- **Organizer approval through the real web API** (regression test, 2026-11-22): the "never negative" ledger check is checked at COMMIT, after the secure function has returned, so it must run with the owner's rights (`security definer`). Before the fix, it ran with the website user's rights and refused every approval.

## What classmates can see
- Performance (value, return, risk, rank) is live for members of the competition.
- Holdings and executed trades only once they are old enough (default 7 days), through read-only functions
  (`classmate_holdings`, `classmate_trades`, `class_holdings`, `class_performance`) that check membership first.
  Students of another competition and visitors who aren't logged in get nothing. Tests check the delay, the
  "private" setting and outsiders, and deliberate-bug checks (no delay, no membership check) make them fail.

## Security requests
- A student can request a security that isn't in the catalog (at most 5 waiting at a time). They see only their own requests.
- Only organizers can approve or reject; each decision is in the audit log.
- Approval doesn't add anything by itself: the morning job checks the symbol with the same rules as an organizer adding it by hand, and refuses unsupported exchanges and instruments.

## The website (`web/`)
- It uses only the public anon key plus the user's own login cookie. The service key never reaches it.
- It reads through row-level security and writes only through the secure functions above, so a bug in the website cannot weaken a rule. Hidden buttons are convenience, not security.
- Browser tests check that Alice sees only her own holdings and orders, that `/admin` refuses her, and that rejected orders show the database's reason.
- Basic security headers: no framing, no MIME sniffing, a strict referrer policy.

## Known limitations
- Anyone can create a login account, but **joining needs an invite code and admin approval**.
- Security eligibility (`admin_set_security_eligibility`) is shared across competitions, so an admin of any competition can change it.
- The race-condition test commits a small test competition to the local database each time it runs (local only; `supabase db reset` clears it).
