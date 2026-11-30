# Market data

Where every number comes from, how it's checked, and what organizers need to do (very little).

## Sources (all free)
| Data | Source | Notes |
|---|---|---|
| Daily closes, dividends, splits, ETF distributions | **Yahoo Finance** via `yfinance` | Unofficial. ⚠️ Yahoo's terms cover *personal* use. A closed class competition is low risk but not clearly permitted. Raw prices are only visible to logged-in users. Replace with a licensed provider (e.g. EODHD, about USD 20/month) by writing one class in `engine/providers/`. |
| Exchange rates | **European Central Bank** reference rates via Frankfurter | One official rate per currency per business day, around 16:00 CET. Stored as *USD per 1 unit of the currency*. |
| TWD and other currencies the ECB doesn't publish | Yahoo `XXXUSD=X` | Used automatically, and labeled `YAHOO-FX`. |
| Risk-free rate | **US Treasury** daily 13-week T-bill rate (coupon equivalent) | Official. Fallback: FRED DTB3. |
| Trading days, holidays, early closes | `exchange_calendars` library | Separates "market closed" from "data missing". |

Every stored value records its **source** and **download time**.

## Daily schedule (GitHub Actions, `.github/workflows/daily.yml`)
Runs at **08:30 Beijing time, Tuesday to Saturday**, after the last market (New York) has closed:
1. **Catalog** (`engine/db/catalog.py`): add the securities organizers approved, then refresh the catalog (see below). A failure here never stops the next steps.
2. **Download** (`engine/db/market_update.py`): the last 10 days for every security someone **holds or has an open order in**, plus FX and the risk-free rate. Re-checking 10 days catches late corrections. A security ordered for the first time is backfilled automatically.
3. **Valuation** (`engine/db/jobs.py`): execute orders, apply dividends and splits, calculate every portfolio's value, statistics and leaderboards. This is the final run of each day.

## After each market close (`.github/workflows/intraday.yml`)
With trading open all the time, orders fill at their market's next close and appear about an hour later. Runs (UTC, Monday–Friday): **07:35** Tokyo, Seoul, Taipei, Sydney · **08:05** Shanghai, Shenzhen · **09:05** Hong Kong · **16:35 / 17:35** Europe (summer/winter) · **21:05 / 22:05** New York (summer/winter).
- A first step (no installation, a few seconds) checks which exchanges closed 45 minutes to 4 hours ago and stops if none did.
- Otherwise `python -m engine.db.intraday` downloads those exchanges' new closes and runs the valuation job. It's safe to repeat; GitHub sometimes starts scheduled runs 5–30 minutes late.

If it fails, it retries once 10 minutes later. Both steps are safe to repeat. GitHub emails the repository owner when a run fails.

⚠️ GitHub only runs scheduled workflows from the **main** branch, and only once the online database exists (milestone 5, secret `DATABASE_URL`). Until then, the workflow does nothing.

## How raw data is cleaned
- Prices arrive as binary floats (342.55999755859375) and are rounded to 4 decimals.
- **As-traded prices:** Yahoo rewrites old prices after a split. We store the price that actually traded, and record the split separately. The engine then multiplies holdings, so a split never creates a gain or loss.
- **Today's unfinished price is never stored:** a close is accepted only 45 minutes after the exchange's official close (so trades can appear about an hour after the close; later corrections by Yahoo go through the correction rules).
- London (pence), Johannesburg and Tel Aviv minor units are converted to GBP, ZAR and ILS.
- ETF capital-gains distributions are added to that day's dividend.

## Automatic checks (problems go to the admin page, `data_exceptions`)
| Check | What happens |
|---|---|
| Provider corrects an old close by ≤ 10% | Applied. The old value is kept in `price_revisions`, and portfolios are recalculated from that date (audited). |
| Correction > 10% | **Not applied.** `LARGE_REVISION`: an admin must check. |
| Day-to-day move > 40% without a split | `SUSPICIOUS_MOVE` flag (the price is kept). |
| Dividend-adjusted price from Yahoo disagrees with our dividends by > 1% | `ADJ_MISMATCH`: usually a missing or wrong dividend. |
| Expected trading day missing | Orders on that security **wait**, and the snapshot stays provisional (`MISSING_PRICE`). After 4 days: if no security on that exchange has the day, it's recorded as an **inferred holiday** (`INFERRED_HOLIDAY`, please confirm). Otherwise it's a **no-trade day** for that security, and the last close is carried forward. |
| Download fails (rate limit, network) | `FETCH_FAILED`. Other securities are unaffected, and the next run tries again. |
| Currency from Yahoo ≠ stored currency | Not stored (`CURRENCY_MISMATCH`). |
| ECB changes a stored rate | Kept as is (`FX_REVISED`). |

## Demo and test data never mix with real data
- Each security has a **feed**: `YAHOO` (downloaded), `SYNTHETIC` (demo) or `TEST`. Only `YAHOO` securities are downloaded, even when a fake ticker like "AAA" happens to exist on Yahoo.
- Each competition has a **data set** (`REAL`, `SYNTHETIC`, `TEST`), and exchange rates and risk-free rates are stored per data set. The daily schedule only runs `REAL` competitions.

## The securities catalog (`engine/db/catalog.py`)
Every **stock with a market cap of at least USD 1 billion** and **every ETF** on the supported exchanges: about 31,000 securities (about 9,700 stocks and 21,600 ETFs in the first real run, 24 Nov 2026).
- Source: Yahoo's screener (`yfinance.screen`), 250 securities per request, about **160 requests and under 3 minutes** for the whole catalog.
- The USD 1B test uses the stored ECB rates (Yahoo's own filter is in local currency and only a loose pre-filter). London prices quoted in pence are stored in pounds.
- Leveraged and inverse ETFs (Yahoo category, or clear name markers like "3x", "Inverse", "Bear") are stored as `LEVERAGED_ETF`, so organizers can switch them off in Settings. Words like "Short" or "Ultra" alone are ignored: they also describe ordinary short-term bond funds.
- The refresh **only adds**. A security that falls below USD 1B stays tradable, and an organizer's block is never undone.
- **No London copies:** the `0xxx.L` lines (foreign stocks and ETFs on the LSE international order book, e.g. 0QZI.L = Meta in USD) are never added, by the catalog, by hand or by a student request. Yahoo has no real London close for them (the day's value keeps moving for hours after 16:30 and follows New York), and almost all are listed on their home market. The 456 never traded were removed on 30 Nov 2026; 0QZI.L stays for the trial's history: blocked for buys (search shows it as "Not allowed"), its holder can sell.
- **Daily traded value:** each snapshot keeps the 3-month average volume × price × ECB rate, in USD (`security_quotes.avg_daily_value_usd`). Buys of securities under the competition's minimum (`min_daily_value_usd`, default USD 1M) are refused; no figure (about 15% of the catalog, including some giants like Kweichow Moutai) = allowed. On 30 Nov 2026, USD 1M left about 89% of stocks and 40% of ETFs buyable, counting those without a figure (most European ETF listings trade very little).
- Each security has a **snapshot** (last price, its time, market cap) for the website only. Fills always use the official close.
- **Full price history** is downloaded only for securities someone holds or has ordered. That's enough: an order only needs closes after it was submitted, and history can always be fetched later.
- **Requests:** a student asks for a missing symbol on the Securities page, an organizer approves it in the Organizer → Requests tab, and the next morning's job checks it (supported exchange, stocks and ETFs only) and adds it, or marks it "could not be added" with the reason.

## Organizers: adding securities by hand (rarely needed now)
GitHub → **Actions** → **Add tradable securities** → **Run workflow**, then type Yahoo symbols, e.g. `AAPL 005930.KS 2330.TW MC.PA SPY SSO:LEVERAGED_ETF`.
- Add `:LEVERAGED_ETF` yourself; Yahoo can't tell these apart from normal ETFs.
- Refused automatically: crypto (`BTC-USD`), futures (`ES=F`), options, indices, and exchanges we don't support.
- The price history is downloaded right away.

Locally: `python -m engine.db.securities add …`, `… list`, `… disable XNAS:AAPL` (holders keep and can still sell).

Supported exchanges: NYSE, Nasdaq, NYSE Arca, Cboe BZX, Korea (KOSPI/KOSDAQ), Taiwan, Tokyo, Hong Kong, Shanghai, Shenzhen, Paris, Amsterdam, Xetra, London, SIX Swiss, ASX.

## Known limitations
- Yahoo is unofficial: it can change, rate-limit or block without notice. The weekly CI job `live-market-data` tests it from GitHub's servers.
- Yahoo's London dividends are sometimes inconsistent with its own adjusted prices (`ADJ_MISMATCH` on VOD.L in testing). Treat these as "please check", not automatically wrong.
- The ECB fixes rates at about 16:00 CET. With trading any time, an Asian trade converts at the previous business day's ECB rate (the latest published at its close). Daily portfolio values use the same day's rate. It's the same for everyone and can't be exploited, but it isn't an exact close-time rate.
- With closes accepted 45 minutes after the bell, Yahoo occasionally corrects a close later. Corrections of up to 10% are applied automatically with recalculation, and the old value is kept.
- Yahoo's screener is unofficial too. If it fails, yesterday's catalog stays, the failure shows in Job runs, and valuation still runs.
- Dividends are gross (no withholding tax). Dividends paid in a different currency than the listing are assumed to be in the listing currency, because Yahoo doesn't say.
