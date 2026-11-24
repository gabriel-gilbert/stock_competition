# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- **Students** (about 20–50) in the Fudan University EMF program. Each manages a virtual USD 1,000,000 portfolio of real global stocks and ETFs. Jobs: submit an initial portfolio, search the catalog and place orders at any time (each fills at its market's next close), follow their NAV, risk and rank, and compare with classmates. They use the site equally on phone (quick checks of rank and value) and laptop (research and placing orders).
- **Organizers** (two students) administer the competition: approve participants, issue invite codes, set rules, approve security requests and block securities if needed, resolve data problems, request recalculations. They need to see that everything is fair and auditable.

## Product Purpose
The Fudan EMF Global Investment Challenge (working title) is a free, automated virtual trading competition at real closing prices. Success: students trust the numbers, understand why their orders filled as they did, and engage with three leaderboards. Organizers run the whole competition with minimal manual work.

## Positioning
A closed class competition whose fairness rules are enforced by the database, not by the website: no price or time field on orders, fills at the first close after submission, sells before buys, append-only ledger, locked rules after launch. Every number (NAV, volatility, Sharpe, risk-adjusted score) is calculated by one auditable engine with exact decimals and documented conventions (`docs/CONVENTIONS.md`).

## Operating Context
- An initial portfolio before launch (filled at the previous Friday close), then trading at any time. Monthly windows remain a setting (the demo uses them).
- A daily job (08:30 Beijing, Tue–Sat) downloads prices, FX and rates, then values every portfolio. Data shown is end-of-day, never live.
- Orders are executed later, at their market's next close, and appear about an hour after it. Students must see when an order will fill, pending vs executed vs rejected, the fee and the reason for a rejection.
- The catalog holds ~31,000 securities (stocks >= USD 1B, all ETFs): choosing one is a search, never a long list.
- Free data sources can have gaps. Some days are flagged, and orders may wait.
- Join = invite code + organizer approval. The leaderboard requires login.

## Capabilities and Constraints
- Stack (already decided): Next.js + TypeScript + Tailwind on Vercel Hobby, Supabase (Postgres, Auth, row-level security). Everything must stay free.
- The website never calculates money or decides whether an order is allowed. It calls the database's secure functions and reads views that row-level security filters.
- Cash is USD only; trades convert at the execution-day FX rate. Max 10 holdings, no short selling, no crypto or futures.
- Classmates see each other's performance (value, return, volatility, Sharpe, rank, number of holdings) but not holdings by default (`holdings_visibility`).
- Three leaderboards: absolute return, risk-adjusted score (R − λ·σ·√(T/252)), and combined (average of the two ranks). Risk-adjusted and combined need at least 63 daily returns. Sharpe and volatility are shown as statistics.
- Language: English only.
- Yahoo data licensing: prices are shown only to logged-in users.

## Brand Commitments
- Name: "Fudan EMF Global Investment Challenge" (working title).
- Official Fudan University / EMF branding is approved for use. The logo file has not been supplied yet; never recreate or approximate it.
- Visual standing preference (chosen 2026-11-22): the category standard, a familiar brokerage-app layout, played straight. The quality bar is Robinhood and Futu moomoo.
- Gain/loss colour convention is a per-user setting: red = up (China) or green = up (West). A + / − sign is always shown.

## Evidence on Hand
- Demo competition (synthetic data) with students Alice, Ben, Chen, Divya and admins admin1/admin2 (`engine/demo.py`, `engine/db/seed_demo.py`).
- A real-data trial competition that matched an independent NAV recalculation.
- No testimonials, participant counts, results or press exist. Do not invent any.

## Product Principles
1. **Trust through transparency:** every number can be traced to its source (price, FX rate, date, rule).
2. **Fairness is visible:** show the rules, when each order fills and why an order was rejected, plainly.
3. **End-of-day calm:** this is a monthly-decision game, not a live trading terminal; avoid urgency theatre.
4. **Privacy by default:** classmates' strategies stay private unless the organizers change the setting.
5. **Low organizer effort:** admin screens surface what needs action (approvals, data exceptions) first.
