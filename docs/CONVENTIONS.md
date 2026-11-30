# Financial conventions

This document describes how the engine (`engine/`) calculates everything. Organizers can point students here when they ask "how is my number calculated?".

## Money and rounding
- All amounts use exact decimal arithmetic (Python `Decimal`), never floating point.
- Cash is held **only in USD**. A trade converts at the execution day's FX rate (monthly windows), or at the latest ECB rate already published at the trade's close (trading any time, see below).
- Rounding never gives a participant extra money:
  - Purchase costs and fees are rounded **up** to the cent.
  - Sale proceeds are rounded **down** to the cent.
  - Share quantities are rounded **down**: to whole shares by default, or to 0.000001 if fractional shares are enabled.

## Time
- All timestamps are stored in UTC. The website shows Beijing time (Asia/Shanghai).
- Exchange close times use each exchange's own time zone, so daylight-saving changes are handled automatically (see `engine/reference.py`).
- A **global trading day** is Monday–Friday. Every participant gets one NAV per global trading day.

## Initial portfolio (launch) — monthly windows only
- **Trading any time (the default) has no separate initial portfolio** (decided 2026-11-25): trading starts on the launch
  Monday at 00:00 Beijing (`initial_deadline` = "trading starts"), and every order, from the first one, fills at its market's
  next close. Orders before that are rejected (`TRADING_NOT_STARTED`).
- With monthly windows, students submit weights before the deadline. A weight times USD 1,000,000 gives the USD amount to invest.
- **Default (requested rule):** fill at the **previous Friday's official close**, with Friday FX rates. Everyone gets the same price.
  - ⚠️ **Fairness warning:** Friday's closes are already known at submission time. Students can react to weekend news (look-ahead). The admin page shows this warning.
  - Alternative setting `NEXT_CLOSE`: fill at the first close on or after launch Monday.
- If a security has no close within 5 trading days before the reference Friday, the order is **rejected**. No price is ever invented.

## Trading any time (default for new competitions, `trading_mode = CONTINUOUS`)
- Students can trade **at any moment** from the moment trading starts (launch day) until the end of the competition.
- A **buy** is a USD amount (fractional shares). A **sell** is a number of shares (fractions allowed) or "sell all". Students never enter a price.
- **Execution price:** the first official close of the security's exchange **strictly after** the order was submitted. One minute before the close counts; at or after the bell, the order fills at the next trading day's close. Weekends, holidays and early closes are respected.
- The trade appears about **one hour after that close** (a run after each group of markets closes; see `docs/MARKET_DATA.md`).
- **Fee:** 0.05% of the trade value, rounded up to the cent, **at most USD 10** per trade (settings `transaction_cost_bps = 5`, `transaction_cost_cap_usd = 10`).
- **FX:** the latest ECB rate **already published at the close**. The ECB publishes around 16:00 Frankfurt time, so a Seoul or Tokyo close (morning in Europe) uses the previous business day's rate, while Europe and New York use the same day's. This gives the same result whether the trade is processed an hour later or the next morning.
- **Cash rule:** a buy may count on money from a pending sell whose market closes **before or at the same close** as the buy. Otherwise only current cash counts.
  - Example: sell Apple and buy NVIDIA at the same New York close: allowed; the sell goes first.
  - Example: on Monday at 10:00 Beijing, Alice sells Apple and buys Samsung. Seoul closes Monday 14:30 Beijing, New York only on Tuesday 05:00 Beijing: Seoul closes **first**, so the Apple money can't pay for Samsung (only her current cash counts). The other way round (sell Samsung, buy Apple) works. The order page shows each market's next close.
- **Execution order:** per participant, by close time, then sells before buys, then submission order. If an earlier close is still missing its price, later orders wait, so the result never depends on download order.
- If a buy finds less cash than ordered at its close, it executes with **all the cash available** at that moment.
- An order can be cancelled until its market closes.
- Blocked securities can't be **bought**, but holders can always **sell** them.
- **Minimum volume:** a buy is refused (`LOW_VOLUME`) when the security's average daily traded value (3 months, in USD, from the morning catalog) is under `min_daily_value_usd` (default USD 1,000,000; 0 = off). Exactly the minimum is allowed; no figure is allowed; sells are never checked. The figure used is the latest snapshot at submission time.

## Monthly trading windows (`trading_mode = WINDOWS`, the demo)
- Orders are accepted only while a window is open. The server's clock decides, not the student's browser.
- A **buy** is a USD amount. A **sell** is a share quantity or "sell all". Students can never enter a price.
- **Execution price (default `NEXT_CLOSE`):** the first official close of the security's exchange that happens *after* the order was submitted. A close that was already known when the order was placed can never be used.
  - Alternative `DESIGNATED_DAY_CLOSE`: the close on the window's designated day. It must still be after submission, unless the admin enables historical-price mode, which shows a warning.
- **Batch rule:** a participant's window orders execute together only once every one of them has a known price. Then they run in time order of their closes; at the same close, sells go before buys.
- **When sale proceeds become available:** at the moment of the sale's close. A buy that fills earlier (for example, Tokyo closes before New York) cannot use them. When submitting, enter sells before the buys they fund.
- A buy larger than the available cash is **reduced** to the available cash. Cash can never go negative.
- At most **10 securities** may be held after any trade (cash does not count). Selling a whole position frees a slot.
- No short selling: you cannot sell more shares than you hold.
- If no execution price arrives within 5 trading days after the window closes, the order is rejected and admins are alerted.

## Display figures (not used for rankings)
- **Gain since purchase** (Dashboard and Portfolio, click to switch % / USD) = today's value - the holding's cost, in USD, so it includes currency moves. Cost uses the **average-cost method**, computed by the database from the student's own ledger (`holding_costs`): a buy adds its amount and its fee; a sell removes the same share of the cost as of the shares; a reinvested dividend counts as a purchase at the ex-date close; a split changes the shares, not the cost; cash dividends change nothing.
- **Last close** (Portfolio) = the security's change between its last two stored closes, adjusted for a split between them (`price_changes`).
- **Portfolio mix** pie: the 4 largest holdings, the rest as "Other", then cash.

## Dividends and splits
- **Tax:** `dividend_tax_rate` (default **15%**, the usual tax-treaty rate on dividends) is withheld from every dividend, for everyone **including the benchmarks**. Locked once the competition has started (a dividend is recorded once, never recalculated). On the ex-date the value therefore drops by exactly the tax.
- **Choice per holding** (decided 2026-11-30): the net dividend is **reinvested** in the same security at the ex-date close (the default), or **paid as USD cash**. Benchmarks always reinvest.
  - The choice that counts is the last one made **strictly before the ex-date close** (server clock). The result is the same whenever the job runs, and nobody can switch after seeing later prices.
  - Choices are a history (append-only table `dividend_choices`) and private: only the student and the organizers can read them.
  - Entitlement: shares held at the end of the day *before* the ex-date. Buying at the ex-date close does not earn the dividend. Selling at the ex-date close does.
  - If you sold the entire position at the ex-date close, the dividend is paid in USD cash whatever the choice, so a sold position is never recreated.
  - Reinvested shares are fractional (8 decimals, rounded down; no fee). The tiny leftover goes to cash. Cash is rounded down to the cent.
  - Dividends recorded before 30 Nov 2026 (2 in the trial) were gross; they are not changed.
- Splits multiply the shares you hold. The value doesn't change.
- Each dividend or split is recorded once per participant. Re-running the daily job can never pay it twice.
- The provider's dividend-adjusted close is used only as a **cross-check**: a mismatch above 0.5% raises an admin alert.

## Daily valuation (NAV)
- NAV(D) = Σ shares × latest close on or before D × latest FX (USD per unit) on or before D, plus USD cash.
- If an exchange was closed on D (holiday), its last close is carried forward and the snapshot stays FINAL.
- If data is missing for another reason, or not downloaded yet, the snapshot is **PROVISIONAL** and admins are alerted. It becomes FINAL once the data arrives.
- A price older than 5 trading days raises a STALE_PRICE alert.
- Every NAV can be rebuilt from the ledger plus the stored prices. A recalculation after a data correction is written to the audit log.

## Seeing classmates and the class portfolio
- Setting `holdings_visibility` (default for new competitions: `DELAYED`, with `holdings_delay_days = 14`):
  - **Holdings:** each classmate's positions as of their latest valuation dated at least 14 days before today (Beijing calendar days).
  - **Trades:** a classmate's executed trades with a fill date at least 14 days ago. Pending or rejected orders are never shown.
  - Other options: never (`PRIVATE`), after each window closes (`AFTER_WINDOW`), always without delay (`PUBLIC`).
- **Class portfolio** = every approved student's portfolio added together (benchmarks are not students).
  - **Return, live:** total value of all students ÷ (number of students × starting capital) − 1, on every valuation day. Everyone starts with the same capital, so this equals the return of one big combined portfolio.
  - **Holdings (composition):** its own delay, `class_delay_days = 7`, as of the latest valuation day that is old enough: per security, the summed USD value, its weight in the class total, and how many students hold it. Always shown, even when each classmate's holdings are private (the class total is anonymous).

## Market benchmarks
- S&P 500 (SPY), Nasdaq 100 (QQQ), MSCI World (URTH), CSI 300 (510300.SS), Hang Seng (2800.HK), MSCI Emerging Markets (EEM),
  Euro Stoxx 50 (FEZ), ASX 200 (STW.AX). Each is a system participant that puts the whole starting capital into its ETF,
  with an initial order one second before trading starts, so all start from the same close (`NEXT_CLOSE`: launch-day close).
- Valued and given statistics like a student, but **never ranked**: on the Return and Risk-adjusted leaderboards each chosen
  benchmark is a row placed where its figure falls, without a rank number.
- Students choose which benchmarks they see (several at once; default S&P 500 + Nasdaq 100), remembered in a cookie.
- Add them to an existing competition: `python -m engine.db.benchmarks add --competition <slug>` (adds only missing ones).

## Statistics
| Statistic | Formula |
|---|---|
| Cumulative return | NAV / 1,000,000 − 1 |
| Daily return | NAV(t) / NAV(t−1) − 1 (the first one uses 1,000,000) |
| Annualized volatility | sample standard deviation of daily returns × √252 |
| Sharpe ratio | mean(daily return − rf) / sample std(daily return − rf) × √252, with rf = 3-month T-bill / 252 |
| Risk-adjusted score | cumulative return − λ × annualized vol × √(T / 252), where T = number of daily returns ("horizon-scaled"), λ = 0.5 |
| Max drawdown | worst fall from a previous NAV peak |

- The risk-adjusted and combined rankings only start once a participant has **63 daily returns**. Both λ and 63 are editable.
- A statistic that can't be computed (fewer than 2 returns, or zero volatility for Sharpe) is shown as "n/a" instead of dividing by zero.
- Ties share a rank (1, 1, 3).
