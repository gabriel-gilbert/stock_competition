# Progress

Newest entries first.

## 2026-11-21 · branch: feature/engine-core
- Revised the organizers' brief into a 5-milestone plan (free stack: Next.js + Supabase + Vercel + GitHub Actions + yfinance).
- Built milestone 1: the financial engine in `engine/`. Covers the append-only ledger, order validation and execution, previous-Friday launch pricing, monthly windows, dividends (reinvested) and splits, FX, daily NAV with final/provisional status, volatility, Sharpe, risk-adjusted score, three leaderboards, S&P 500 benchmark and audit log.
- 53 automated tests pass, plus deliberate-bug checks on key rules. Demo (`python -m engine.demo`) runs Alice, Ben, Chen and Divya on clearly labeled SYNTHETIC data.
- Wrote `docs/CONVENTIONS.md` (how every number is calculated) and a GitHub Actions CI workflow that runs the tests.
- Next: approve merging `feature/engine-core` into main, then milestone 2 (`feature/database`).

## 2026-11-21 · branch: main
- Project created
- Next: first task (basic app: sign up, buy/sell with pretend cash, portfolio page)
