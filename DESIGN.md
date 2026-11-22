---
name: Fudan EMF Global Investment Challenge
description: A consumer-brokerage-grade virtual trading competition for Fudan EMF students, at Robinhood / Futu moomoo finish.
colors:
  ground: "#f3f4f6"
  surface: "#ffffff"
  surface-2: "#f9fafb"
  ink: "#111827"
  ink-2: "#374151"
  muted: "#6b7280"
  line: "#e5e7eb"
  line-strong: "#d1d5db"
  accent: "#2563eb"
  accent-hover: "#1d4ed8"
  accent-soft: "#eff6ff"
  accent-ink: "#1e40af"
  on-accent: "#ffffff"
  warn: "#92400e"
  warn-soft: "#fef3c7"
  info-soft: "#e0ecff"
  neutral-soft: "#f3f4f6"
  market-red: "#c81e1e"
  market-red-soft: "#fdecec"
  market-green: "#15803d"
  market-green-soft: "#e8f6ed"
  chart-bench: "#9ca3af"
typography:
  display:
    fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, PingFang SC, Hiragino Sans GB, Microsoft YaHei, sans-serif"
    fontSize: "44px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
  headline:
    fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, PingFang SC, Hiragino Sans GB, Microsoft YaHei, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.33
    letterSpacing: "-0.025em"
  metric:
    fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, PingFang SC, Hiragino Sans GB, Microsoft YaHei, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
    fontFeature: "tnum"
  title:
    fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, PingFang SC, Hiragino Sans GB, Microsoft YaHei, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.5
  body:
    fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, PingFang SC, Hiragino Sans GB, Microsoft YaHei, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, PingFang SC, Hiragino Sans GB, Microsoft YaHei, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: "6px"
  md: "8px"
  card: "12px"
  sheet: "16px"
  pill: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  2xl: "24px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-secondary-hover:
    backgroundColor: "{colors.surface-2}"
  button-ghost:
    textColor: "{colors.ink-2}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  button-ghost-hover:
    backgroundColor: "{colors.neutral-soft}"
  button-small:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "32px"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
    padding: "20px"
  kpi:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.metric}"
    rounded: "{rounded.card}"
    padding: "20px"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "40px"
  badge-neutral:
    backgroundColor: "{colors.neutral-soft}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  badge-info:
    backgroundColor: "{colors.info-soft}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  badge-warn:
    backgroundColor: "{colors.warn-soft}"
    textColor: "{colors.warn}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  nav-item:
    textColor: "{colors.ink-2}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "40px"
  nav-item-active:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-ink}"
  window-card-open:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    rounded: "{rounded.card}"
    padding: "20px"
---

# Design System: Fudan EMF Global Investment Challenge

## Overview

**Creative North Star: "The Brokerage App, Played Straight"**

This is the category standard on purpose. The students chose the consumer brokerage world (Robinhood and Futu moomoo are the quality bar) and the system plays it straight at their finish: the portfolio value leads, one chart tells the story, and every other job is one tap away. It refuses both a novelty world and the dense trading terminal. Nothing here is decorative; the craft is in the finish of ordinary parts.

The material is simple: white cards on a cool grey ground, ink text, soft low shadows, and a single blue accent kept for primary actions, selection, and the current nav item. Gain and loss colour is not the brand's to decide; it belongs to each user (red-up for the China convention, green-up for the Western one) and every signed number also carries a + or − so colour is never the only signal. Light and dark follow the system.

Density is comfortable consumer, not terminal: 15px body, 16px gaps, 20px card padding, tabular figures everywhere a number appears. Motion is state transitions only (150 ms colour and shadow changes), and all of it collapses under reduced motion.

**Key Characteristics:**
- One headline number per screen, set large in tabular figures.
- White 12px-radius cards with a hairline ring and a soft ambient shadow on a grey ground.
- One blue accent; gain/loss colour set by the user, always paired with a sign.
- System sans (with CJK fallbacks), no display face, no logo mark yet: a two-line text wordmark.
- Desktop 240px sidebar; phone bottom tab bar with "More" sheet.

## Colors

A neutral cool-grey canvas carrying one blue voice, with two market colours whose meaning the user assigns.

### Primary
- **Brokerage Blue** (accent): primary buttons, the open-trading-window card, selection, focus rings, caret, the current nav item's icon, holdings weight bars, text links. Hover deepens to **Pressed Blue** (accent-hover). **Blue Wash** (accent-soft) is the active nav row and selected option background; **Deep Blue Ink** (accent-ink) is text on blue washes and info notices. In dark mode the accent lifts to a brighter periwinkle and on-accent text turns near-black.

### Secondary
- **Market Red** (market-red, `--red`) and **Market Green** (market-green, `--green`), each with a soft wash. They are never used directly by components; components use `--gain` / `--loss`, which `html[data-updown="cn"]` (default) maps to red-up / green-down and `html[data-updown="west"]` maps to green-up / red-down.

### Tertiary
- **Amber Caution** (warn on warn-soft): rejected orders, warning notices, the "Demo · synthetic data" pill and banner, "Sample data" tags.
- **Info Wash** (info-soft with accent-ink): neutral status notices, accepted-order badges, success form results.

### Neutral
- **Cool Ground** (ground, `--bg`): the page behind every card, and the translucent sticky header.
- **Paper White** (surface): cards, sidebar, inputs, tab bar.
- **Faint Grey** (surface-2): hover on secondary buttons and disabled inputs.
- **Ink** / **Soft Ink** (ink, ink-2): headings and figures / body and nav labels.
- **Muted Grey** (muted): labels, sub-lines, axis text, inactive tab icons.
- **Hairline** / **Strong Hairline** (line, line-strong): table rules, card rings, dividers / input and secondary-button rings, chart crosshair.
- **Benchmark Grey** (chart-bench): the dashed S&P 500 line.

### Named Rules
**The One Blue Rule.** The accent marks what you can act on or where you are: primary action, selection, focus, current page. It never colours a gain, a loss, or a decorative surface.

**The User Owns Up Rule.** Components never reference red or green directly for performance; they use `--gain` / `--loss`. The only place the raw colours appear is the setting that previews the two conventions.

**The Sign Always Rule.** Every change shows a + or − (true minus, U+2212) in addition to its colour; zero is muted with no sign colour.

## Typography

**Display Font:** system sans (-apple-system, Segoe UI, Roboto, Helvetica Neue) with PingFang SC / Hiragino Sans GB / Microsoft YaHei for Chinese
**Body Font:** the same stack
**Label/Mono Font:** none distinct; figures use tabular numerals of the same stack

**Character:** The operating-system face, set tight and bold for numbers and plain for prose, so the app feels native on every phone and laptop the students carry.

### Hierarchy
- **Display** (700, 44px desktop / 34px phone, -0.02em): the portfolio value inside the dashboard chart card. The landing hero heading uses the same voice at 48px / 34px.
- **Headline** (700, 24px, tight tracking): page titles in the page header.
- **Metric** (700, 26px desktop / 22px phone, tight tracking, tabular): KPI values and the rank figure.
- **Title** (600, 15px): card titles, list-row primaries, empty-state titles.
- **Body** (400, 15px, 1.5): running text; long copy is held to `max-w-prose` / `max-w-xl`.
- **Label** (400–500, 13px): KPI labels, field labels, sub-lines, chart legends; tab-bar labels drop to 11px; badges are 12px semibold.

### Named Rules
**The Tabular Figures Rule.** Every number (tables, KPIs, inputs with decimal input mode, anything marked `.num`) uses tabular numerals so columns and scrubbing values never jitter.

**The Sentence Case Rule.** Labels sit above values in sentence case, 13px muted. There are no uppercase tracked eyebrows or kickers anywhere in the system.

## Layout

Desktop (≥1024px) has a fixed 240px left sidebar (wordmark, nav, user block with log out at the foot) and a main column capped at 1152px with 24px side padding beneath a 56px translucent sticky header (competition picker, demo pill, user name). Below 1024px the sidebar disappears and a 64px bottom tab bar (four everyday pages plus "More") takes over, with safe-area padding; the main column reserves 112px at the bottom for it. Side gutters are 16px on phone, 24px from 640px.

The spacing rhythm is a 4px base: 16px between cards and grid cells, 20px inside cards (16px for KPI tiles on phone), 12px list-row padding, 20px below the page header.

The dashboard composition is the reference layout: a 3-column grid where the chart card spans two columns with the portfolio value as its headline (scrubbing updates value and date), and the trading-window card and rank card stack beside it; a 4-up row of secondary KPIs (volatility, Sharpe, cash, holdings; 2-up on phone) follows, then holdings (two columns) beside orders. Tables scroll sideways inside their card on a phone rather than breaking the page.

## Elevation & Depth

Hybrid and quiet: every resting surface is a white plane lifted by a hairline ring (line at 60%) plus a soft ambient shadow. A larger diffuse shadow appears only for things that float (the More sheet) or as a hover response on clickable cards. The sticky header and tab bar use translucency with backdrop blur rather than shadow. Dark mode swaps to plain black shadows and relies more on the lighter surface tone.

### Shadow Vocabulary
- **Card** (`box-shadow: 0 1px 2px rgb(16 24 40 / 0.06), 0 1px 3px rgb(16 24 40 / 0.04)`): every card, KPI tile, the selected chart-range segment.
- **Pop** (`box-shadow: 0 8px 24px rgb(16 24 40 / 0.12), 0 2px 6px rgb(16 24 40 / 0.06)`): the More sheet; hover state of linked cards (rank card).

### Named Rules
**The Soft Lift Rule.** Shadows are offset downward, blurred, and low-opacity. No hard offset shadows, no coloured glows.

## Shapes

Gently rounded and consistent: 12px for cards, tiles, and notices; 8px for buttons, inputs, nav rows, and form results; 6px for small buttons, range-segment buttons, and the focus outline; 16px for floating sheets and the stand-alone auth and landing preview panels; full pills for badges, step numbers, and progress bars. Borders are rings, not strokes: 1px rings for cards and inputs, a 2px accent ring on focus. Hairline dividers separate list rows.

## Components

### Buttons
Plain, solid, and native-feeling.
- **Shape:** gently rounded (8px), 40px tall, 14px semibold, icon gap 8px.
- **Primary:** Brokerage Blue fill with white text; landing CTAs enlarge to 44px tall, 20px padding, 15px text.
- **Hover / Focus:** 150ms colour transition to Pressed Blue; focus shows a 2px accent outline offset 2px. Disabled is 50% opacity with a not-allowed cursor. Pending submits show a spinning loader and optional pending text.
- **Secondary:** white with a strong hairline ring; hover fills Faint Grey.
- **Ghost:** 36px, Soft Ink text, no fill until hover (neutral wash). Used for log in / log out.
- **Small:** 32px, 6px radius, 13px; for table-row actions.

### Chips (Badges)
- **Style:** full pill, 12px semibold, 2px × 10px, soft wash background with matching ink: neutral, info, warn, gain, loss, plus a solid accent variant.
- **State:** order status maps to tone: waiting for close and pending are info, rejected is warn, executed and cancelled are neutral.

### Cards / Containers
- **Corner Style:** 12px.
- **Background:** Paper White on Cool Ground.
- **Shadow Strategy:** Card shadow plus a 60% hairline ring (see Elevation).
- **Border:** ring only.
- **Internal Padding:** 20px; the optional header row is at least 48px with a 15px semibold title on the left and a text link or action on the right.

### KPI Tile
A card holding a 13px muted label, a 26px bold tabular value, and an optional 13px muted sub-line. Used in a 4-up row (2-up on phone) and for non-open window states.

### Inputs / Fields
- **Style:** 40px, white, 8px radius, strong hairline ring, 15px text, muted placeholder; label 13px medium Soft Ink above, hint 13px muted below.
- **Focus:** the ring thickens to 2px accent (150ms shadow transition), no outline.
- **Error / Disabled:** disabled fills Faint Grey with muted text; server results appear as an 8px-radius block underneath (info wash on success, amber on failure).

### Navigation
- **Sidebar:** 40px rows, 14px medium, 18px line icons. Default Soft Ink with muted icon; hover neutral wash; current page Blue Wash with Deep Blue Ink text and blue icon.
- **Tab bar (phone):** five equal cells, 22px icons over 11px labels; current tab turns blue and its icon stroke thickens. "More" opens a 16px-radius floating sheet with 48px rows above a dimming scrim; Escape or navigation closes it.

### Performance Hero (signature)
The dashboard's chart card: "Portfolio value" label, the display-size value, then the signed USD and percentage change in gain/loss colour with "since launch" and the S&P 500 comparison. Top right, a segmented range control (1W, 1M, 3M, All) on a neutral wash with the selected segment raised white. Below, a 240px line chart: your line in the gain or loss colour (2px), the benchmark dashed in Benchmark Grey, horizontal gridlines only, a magnet crosshair with a single vertical line, no scroll or zoom. Scrubbing (hover, or drag on a phone) rewrites the headline to that day's value and date. Classmate lines in comparison charts use a fixed set of non-blue, non-red, non-green hues so they never read as "you" or as gain/loss.

### Trading Window Card
When a window is open, the one solid-blue card on the dashboard: clock icon and window label, "Open now" at 22px bold, closing time, and a white "Place order" button. Closed and upcoming states fall back to a standard KPI tile.

### Gain/Loss Setting
Two selectable rows (12px radius), each previewing "+2.62%" and "−1.17%" in its convention; the selected row takes the Blue Wash with an accent ring, and the page recolours immediately.

## Do's and Don'ts

### Do:
- **Do** make the portfolio value the largest thing on the dashboard, inside the chart card, and let scrubbing update it.
- **Do** colour performance only through `--gain` / `--loss`, and always print the + or − sign.
- **Do** set every figure in tabular numerals (`.num`).
- **Do** build screens from the shared vocabulary: Card, KPI tile, Badge, the four button styles, Field, Table, Empty, Notice.
- **Do** keep transitions to 150ms colour or shadow changes, and let reduced motion cancel them.
- **Do** mark synthetic data with the amber "Demo · synthetic data" pill or "Sample data" tag.

### Don't:
- **Don't** use the blue accent for gains, losses, or decoration; it is for actions, selection, focus, and the current page.
- **Don't** hard-code red or green for performance, or show a change by colour alone.
- **Don't** add uppercase tracked eyebrows or kickers above headings.
- **Don't** introduce a display or web font; the system stack is the type.
- **Don't** use hard offset shadows or coloured glows.
- **Don't** drift toward a dense terminal look (tiny type, borders everywhere, many accent colours).
