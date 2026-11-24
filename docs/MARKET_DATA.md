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
1. **Download** (`engine/db/market_update.py`): the last 10 days for every tradable or held security, plus FX and the risk-free rate. Re-checking 10 days catches late corrections.
2. **Valuation** (`engine/db/jobs.py`): execute orders, apply dividends and splits, calculate every portfolio's value, statistics and leaderboards.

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

## Organizers: adding securities
GitHub → **Actions** → **Add tradable securities** → **Run workflow**, then type Yahoo symbols, e.g. `AAPL 005930.KS 2330.TW MC.PA SPY SSO:LEVERAGED_ETF`.
- Add `:LEVERAGED_ETF` yourself; Yahoo can't tell these apart from normal ETFs.
- Refused automatically: crypto (`BTC-USD`), futures (`ES=F`), options, indices, and exchanges we don't support.
- The price history is downloaded right away.

Locally: `python -m engine.db.securities add …`, `… list`, `… disable XNAS:AAPL` (holders keep and can still sell).

Supported exchanges: NYSE, Nasdaq, NYSE Arca, Cboe BZX, Korea (KOSPI/KOSDAQ), Taiwan, Tokyo, Hong Kong, Shanghai, Shenzhen, Paris, Amsterdam, Xetra, London, SIX Swiss, ASX.

## Known limitations
- Yahoo is unofficial: it can change, rate-limit or block without notice. The weekly CI job `live-market-data` tests it from GitHub's servers.
- Yahoo's London dividends are sometimes inconsistent with its own adjusted prices (`ADJ_MISMATCH` on VOD.L in testing). Treat these as "please check", not automatically wrong.
- The ECB fixes rates at about 16:00 CET. Asian closes happen earlier the same day, so their USD values use a rate from a few hours later. It's the same for everyone and can't be exploited, but it isn't an exact close-time rate.
- Dividends are gross (no withholding tax). Dividends paid in a different currency than the listing are assumed to be in the listing currency, because Yahoo doesn't say.
