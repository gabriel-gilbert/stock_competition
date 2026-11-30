import Link from "next/link";
import { ArrowRight, CalendarClock } from "lucide-react";
import { getPublicCompetitions, getSettings, getUser, getWindows } from "@/lib/data";
import { beijing, day, usd } from "@/lib/format";
import { nextWindow, openWindow } from "@/lib/windows";
import { btn } from "@/components/ui";

export default async function Home() {
  const [user, comps] = await Promise.all([getUser(), getPublicCompetitions()]);
  const real = comps.find((c) => c.dataset === "REAL" && !c.slug.startsWith("practice")) ?? null;
  const [settings, windows] = real ? await Promise.all([getSettings(real.id), getWindows(real.id)]) : [null, []];
  const now = new Date();
  const open = openWindow(windows, now);
  const next = nextWindow(windows, now);
  const windowsMode = settings?.trading_mode === "WINDOWS";
  const capital = usd(settings?.starting_capital ?? 1000000, { decimals: 0 });

  const facts = [
    { title: "Real global markets", text: "Stocks and ETFs from the US, Europe and Asia, valued at their real official closing prices." },
    { title: `${capital} each`, text: `${windowsMode ? "An initial portfolio, then one trading window a month" : "Trade at any time from launch day"}. Up to ${settings?.max_holdings ?? 20} holdings, no short selling.` },
    { title: "Three leaderboards", text: "Total return, a risk-adjusted score, and the two combined, with market benchmarks to beat." },
  ];

  const steps = [
    ["Create an account", "With your email and a password."],
    ["Enter your invite code", "From the organizers, with the name classmates will see."],
    ["Get approved", "An organizer approves you and your capital is credited."],
  ];

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="leading-tight">
          <span className="block text-[15px] font-bold text-ink">Fudan EMF</span>
          <span className="block text-[13px] text-muted">Global Investment Challenge</span>
        </Link>
        <nav className="flex items-center gap-2">
          {user ? (
            <Link href="/dashboard" className={btn.primary}>Open dashboard</Link>
          ) : (
            <>
              <Link href="/login" className={btn.ghost + " whitespace-nowrap"}>Log in</Link>
              <Link href="/signup" className={btn.primary.replace("inline-flex", "hidden sm:inline-flex")}>Create account</Link>
            </>
          )}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 sm:px-6">
        <section className="grid items-center gap-12 pt-10 pb-16 sm:pt-16 lg:grid-cols-[1fr_1.1fr] lg:gap-16 lg:pt-24 lg:pb-24">
          <div>
            <h1 className="max-w-[14ch] text-[36px] leading-[1.08] font-bold tracking-[-0.03em] text-ink text-balance sm:text-[52px]">
              {real?.name ?? "Fudan EMF Global Investment Challenge"}
            </h1>
            <p className="mt-5 max-w-[46ch] text-[17px] leading-relaxed text-ink-2">
              Build a global portfolio with {capital} of virtual money, at real closing prices, and see how your
              return and risk compare with your classmates.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href={user ? "/join" : "/signup"} className={btn.primary + " h-11 px-5 text-[15px]"}>
                Join with an invite code <ArrowRight aria-hidden className="size-4" />
              </Link>
              {!user && <Link href="/login" className={btn.secondary + " h-11 px-5 text-[15px]"}>Log in</Link>}
            </div>
            <p className="mt-8 flex max-w-[52ch] items-start gap-2 text-sm leading-relaxed text-muted">
              <CalendarClock aria-hidden className="mt-0.5 size-4 shrink-0 text-ink-2" />
              {settings ? (
                <span>
                  {windowsMode
                    ? <>Initial portfolio due <strong className="font-semibold text-ink">{beijing(settings.initial_deadline)}</strong>, launch {day(settings.launch_date)}.{" "}</>
                    : <>Launch {day(settings.launch_date)}: trading opens <strong className="font-semibold text-ink">{beijing(settings.initial_deadline)}</strong>.{" "}</>}
                  {open ? <>Trading window open until {beijing(open.closes_at)}.</> : next ? <>Next trading window: {beijing(next.opens_at)}.</> : null}
                </span>
              ) : (
                <span>The organizers will announce the dates and the invite code to the class.</span>
              )}
            </p>
          </div>

          <Preview />
        </section>

        <section aria-label="About the competition" className="border-t border-line py-12 sm:py-14">
          <dl className="grid gap-8 sm:grid-cols-3 sm:gap-0">
            {facts.map(({ title, text }, i) => (
              <div key={title} className={i > 0 ? "sm:border-l sm:border-line sm:pl-8" : "sm:pr-8"}>
                <dt className="text-[15px] font-semibold text-ink">{title}</dt>
                <dd className="mt-1.5 text-sm leading-relaxed text-muted">{text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="join" className="border-t border-line py-12 sm:py-14">
          <h2 id="join" className="text-xl font-bold tracking-tight text-ink">How to join</h2>
          <ol className="mt-6 grid gap-6 sm:grid-cols-3">
            {steps.map(([t, d], i) => (
              <li key={t} className="flex gap-3">
                <span className="num grid size-7 shrink-0 place-items-center rounded-full bg-info-soft text-sm font-bold text-accent-ink">{i + 1}</span>
                <span>
                  <span className="block text-[15px] font-semibold text-ink">{t}</span>
                  <span className="mt-0.5 block text-sm text-muted">{d}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="border-t border-line">
        <p className="mx-auto max-w-6xl px-4 py-6 text-[13px] text-muted sm:px-6">
          Virtual money only; for education. Prices: Yahoo Finance end-of-day closes. FX: ECB reference rates. Risk-free rate: US Treasury 13-week bill.
        </p>
      </footer>
    </div>
  );
}

/** A still of the dashboard's chart card, with made-up figures (clearly tagged). */
function Preview() {
  return (
    <figure className="rounded-2xl bg-surface p-5 shadow-pop ring-1 ring-line/60 sm:p-7" aria-label="Preview of the dashboard with sample data">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[13px] text-muted">Portfolio value</p>
          <p className="num mt-1 text-[32px] leading-tight font-bold tracking-[-0.02em] text-ink sm:text-[40px]">$1,026,193.38</p>
          <p className="num mt-1 text-sm">
            <span className="font-semibold text-gain">+$26,193.38 (+2.62%)</span> <span className="whitespace-nowrap text-muted">since launch</span>
          </p>
        </div>
        <span className="rounded-full bg-warn-soft px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap text-warn">Sample data</span>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3 text-[13px]">
        <span className="flex items-center gap-4 text-muted">
          <span className="flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-4 rounded-full bg-gain" />You</span>
          <span className="flex items-center gap-1.5"><span aria-hidden className="w-4 border-t-2 border-dashed border-[var(--chart-bench)]" />S&amp;P 500</span>
        </span>
        <span aria-hidden className="flex rounded-lg bg-neutral-soft p-0.5 text-xs font-medium text-muted">
          {["1W", "1M", "3M", "All"].map((r) => (
            <span key={r} className={r === "All" ? "rounded-md bg-surface px-2 py-0.5 text-ink shadow-card" : "px-2 py-0.5"}>{r}</span>
          ))}
        </span>
      </div>

      <svg viewBox="0 0 400 150" className="mt-3 h-auto w-full" aria-hidden>
        {[20, 60, 100, 140].map((y) => <line key={y} x1="0" y1={y} x2="400" y2={y} stroke="var(--line)" strokeWidth="1" />)}
        <polyline fill="none" stroke="var(--chart-bench)" strokeWidth="2" strokeDasharray="5 5"
          points="0,100 25,106 50,112 75,120 100,126 125,118 150,124 175,112 200,104 225,108 250,96 275,92 300,102 325,98 350,112 375,108 400,104" />
        <polyline fill="none" stroke="var(--gain)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round"
          points="0,100 25,96 50,98 75,88 100,92 125,82 150,86 175,74 200,78 225,68 250,72 275,60 300,66 325,54 350,60 375,48 400,52" />
        <circle cx="400" cy="52" r="4" fill="var(--gain)" stroke="var(--surface)" strokeWidth="2" />
      </svg>

      <figcaption className="mt-4 grid grid-cols-3 gap-3 border-t border-line pt-4 text-[13px]">
        <span><span className="block text-muted">Rank</span><span className="num mt-0.5 block text-[15px] font-semibold text-ink">3 of 42</span></span>
        <span><span className="block text-muted">Volatility</span><span className="num mt-0.5 block text-[15px] font-semibold text-ink">7.9%</span></span>
        <span><span className="block text-muted">Sharpe</span><span className="num mt-0.5 block text-[15px] font-semibold text-ink">0.44</span></span>
      </figcaption>
    </figure>
  );
}
