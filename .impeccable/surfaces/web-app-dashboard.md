---
version: 1
slug: "web-app-dashboard"
primary_target: "web/app/dashboard"
related_targets: ["web/app"]
---

# Surface brief: student app (dashboard first)

Scope: the whole logged-in web app (dashboard, portfolio, orders, securities, leaderboard, schedule, rules, settings, admin) plus landing and login. Visitor mode: Operate (landing: Persuade-lite, same world).

Audience and task: Fudan EMF students check value, rank and window status (phone and laptop equally) and place orders in the monthly window; two organizers approve, configure and resolve data issues.

Quality bar: Robinhood and Futu moomoo (user-named). Canon chosen on purpose: the category standard, played straight, at their finish.

## Direction contract
THESIS: A consumer brokerage app at Robinhood/moomoo finish: the portfolio value leads, one chart tells the story, every other job is one tap away. It refuses both a novelty world and the dense terminal.
OWN-WORLD: White cards on a cool grey ground, ink text, one blue accent for primary actions, selection and the current nav item only. Gain/loss colours come from the user's setting (red-up China / green-up West), always with a sign. A system sans with tabular figures, rounded 12 px cards, soft offset shadows. Dark mode follows the system.
STORY: Students see their value, change vs the S&P 500, rank and whether a window is open; they place or cancel an order and see why it filled or was rejected. Organizers see what needs action first.
FIRST VIEWPORT: Desktop: 240 px left sidebar (brand, nav); main column with a title row (Dashboard, name, Beijing time) and demo pill; 4 KPI cards (value, rank, Sharpe/volatility, next window); below, the performance chart vs S&P 500 beside holdings with the "Place order" primary. Phone: value and change on top, chart, KPIs, bottom tab bar; "Place order" visible when a window is open.
FORM: The category standard (canon), chosen by the user; seed:6cb783a91aa587a6. Signature interaction: scrubbing the chart updates the headline value and date (Robinhood's move). Motion grammar: 150–200 ms state transitions only.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Unresolved
- Fudan/EMF logo file not supplied yet; text wordmark until then.
