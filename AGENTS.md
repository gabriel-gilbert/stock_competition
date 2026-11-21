# AGENTS.md

## Goal
A secure, automated virtual stock trading competition for the Fudan University EMF program (working title: **Fudan EMF Global Investment Challenge**). Roughly 20–50 students each get USD 1,000,000 of virtual capital and trade real global stocks and ETFs at real closing prices: an initial portfolio, then one trading window per month. The system calculates daily NAV, volatility, Sharpe ratios and three leaderboards automatically. Two student organizers administer it. Everything must be free: no paid services, only the AI agents we already have.

Full brief: the organizers' plan, revised in the session of 2026-11-21. Calculation rules: `docs/CONVENTIONS.md`.

## Stack
- **Engine (Python 3.13, standard library only)** in `engine/`: ledger, order execution, dividends/splits, FX, NAV, statistics, leaderboards. Exact `Decimal` math.
- **Database + login: Supabase free tier** (Postgres + Auth + row-level security). *Milestone 2.*
- **Market data: yfinance** (prices, dividends, splits), **Frankfurter/ECB** (FX), **FRED DTB3** (risk-free rate), behind a provider interface (`engine/providers/base.py`). *Milestone 3.*
- **Scheduled jobs: GitHub Actions** (daily data + valuation, weekly backup). *Milestone 3.*
- **Website: Next.js + TypeScript + Tailwind on Vercel Hobby (free).** *Milestone 4.*

## How to run
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest                      # run all tests
python -m engine.demo       # demo competition on SYNTHETIC (fake) data
```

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

## Current state
- **Done:** Project setup. Milestone 1, the financial engine (`engine/`, 53 tests, demo), on branch `feature/engine-core` (not yet merged).
- **In progress:** nothing (branch: `feature/engine-core`, waiting for merge approval)
- **Next:** Milestone 2 on `feature/database`: Supabase schema, row-level security, order RPC functions, append-only ledger triggers, demo seed, tests that students can't write prices or others' data.
- **Later milestones:** 3 `feature/market-data-jobs`, 4 `feature/web-app`, 5 `feature/deploy-docs`.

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
