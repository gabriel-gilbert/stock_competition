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

  const facts = [
    { title: "Real global markets", text: "Stocks and ETFs from the US, Europe and Asia, valued at their real official closing prices every morning." },
    { title: `${usd(settings?.starting_capital ?? 1000000, { decimals: 0 })} each`, text: `${settings?.trading_mode === "WINDOWS" ? "An initial portfolio, then one trading window a month" : "Trade at any time from launch day"}. Up to ${settings?.max_holdings ?? 10} holdings, no short selling.` },
    { title: "Fair by design", text: "You never type a price: every order fills at the first market close after you submit it." },
    { title: "Three leaderboards", text: "Total return, a risk-adjusted score, and the two combined, with market benchmarks to beat." },
  ];

  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <span className="text-[15px] leading-tight font-bold text-ink">Fudan EMF<span className="hidden font-normal text-muted sm:inline"> · Global Investment Challenge</span></span>
        <nav className="flex items-center gap-2">
          {user ? (
            <Link href="/dashboard" className={btn.primary}>Open dashboard</Link>
          ) : (
            <>
              <Link href="/login" className={btn.ghost}>Log in</Link>
              <Link href="/signup" className={btn.primary}>Create account</Link>
            </>
          )}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
        <section className="grid items-center gap-10 py-10 sm:py-16 lg:grid-cols-[1.1fr_1fr]">
          <div>
            <h1 className="text-[34px] leading-[1.1] font-bold tracking-[-0.02em] text-ink text-balance sm:text-5xl">
              {real?.name ?? "Fudan EMF Global Investment Challenge"}
            </h1>
            <p className="mt-4 max-w-xl text-[17px] leading-relaxed text-ink-2">
              A virtual stock trading competition for the Fudan University EMF program. Build a global portfolio with
              virtual dollars, trade once a month, and see how your return and risk compare with your classmates.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href={user ? "/join" : "/signup"} className={btn.primary + " h-11 px-5 text-[15px]"}>
                Join with an invite code <ArrowRight aria-hidden className="size-4" />
              </Link>
              {!user && <Link href="/login" className={btn.secondary + " h-11 px-5 text-[15px]"}>Log in</Link>}
            </div>
            <p className="mt-6 flex items-start gap-2 text-sm text-ink-2">
              <CalendarClock aria-hidden className="mt-0.5 size-4 shrink-0 text-accent" />
              {settings ? (
                <span>
                  {settings.trading_mode === "CONTINUOUS"
                    ? <>Launch {day(settings.launch_date)}: trading opens <strong className="font-semibold text-ink">{beijing(settings.initial_deadline)}</strong>, every order at the next close.{" "}</>
                    : <>Initial portfolio due <strong className="font-semibold text-ink">{beijing(settings.initial_deadline)}</strong>, launch {day(settings.launch_date)}.{" "}</>}
                  {open ? <>Trading window open until {beijing(open.closes_at)}.</> : next ? <>Next trading window: {beijing(next.opens_at)}.</> : null}
                </span>
              ) : (
                <span>The organizers will announce the dates and the invite code to the class.</span>
              )}
            </p>
          </div>

          <figure className="rounded-2xl bg-surface p-5 shadow-card ring-1 ring-line/60 sm:p-6" aria-label="Preview of the dashboard with sample data">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[13px] text-muted">Portfolio value</p>
                <p className="num mt-0.5 text-[30px] leading-tight font-bold tracking-[-0.02em] text-ink">$1,026,193.38</p>
                <p className="num mt-0.5 text-sm"><span className="font-semibold text-gain">+$26,193.38 (+2.62%)</span> <span className="text-muted">since launch</span></p>
              </div>
              <span className="rounded-full bg-warn-soft px-2.5 py-0.5 text-xs font-semibold text-warn">Sample data</span>
            </div>
            <svg viewBox="0 0 400 140" className="mt-4 h-auto w-full" aria-hidden>
              <line x1="0" y1="92" x2="400" y2="92" stroke="var(--line)" />
              <polyline fill="none" stroke="var(--chart-bench)" strokeWidth="2" strokeDasharray="5 5"
                points="0,92 25,98 50,104 75,112 100,118 125,110 150,116 175,104 200,96 225,100 250,88 275,84 300,94 325,90 350,104 375,100 400,96" />
              <polyline fill="none" stroke="var(--gain)" strokeWidth="2.5" strokeLinejoin="round"
                points="0,92 25,88 50,90 75,80 100,84 125,74 150,78 175,66 200,70 225,60 250,64 275,52 300,58 325,46 350,52 375,40 400,44" />
            </svg>
            <figcaption className="mt-3 grid grid-cols-3 gap-3 border-t border-line pt-3 text-[13px]">
              <span><span className="block text-muted">Rank</span><span className="num font-semibold text-ink">3 of 42</span></span>
              <span><span className="block text-muted">Volatility</span><span className="num font-semibold text-ink">7.9%</span></span>
              <span><span className="block text-muted">Sharpe</span><span className="num font-semibold text-ink">0.44</span></span>
            </figcaption>
          </figure>
        </section>

        <section aria-labelledby="how" className="border-t border-line pt-8">
          <h2 id="how" className="text-xl font-bold tracking-tight text-ink">How it works</h2>
          <dl className="mt-5 grid gap-x-10 gap-y-6 sm:grid-cols-2">
            {facts.map(({ title, text }) => (
              <div key={title}>
                <dt className="text-[15px] font-semibold text-ink">{title}</dt>
                <dd className="mt-1 max-w-prose text-sm leading-relaxed text-muted">{text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="mt-12">
          <h2 className="text-xl font-bold tracking-tight text-ink">How to join</h2>
          <ol className="mt-4 grid gap-4 sm:grid-cols-3">
            {[
              ["Create an account", "With your email and a password."],
              ["Enter your invite code", "From the organizers, with the name classmates will see."],
              ["Get approved", "An organizer approves you and your virtual capital is credited."],
            ].map(([t, d], i) => (
              <li key={t} className="flex gap-3">
                <span className="num grid size-7 shrink-0 place-items-center rounded-full bg-accent-soft text-sm font-bold text-accent-ink">{i + 1}</span>
                <span><span className="block text-[15px] font-semibold text-ink">{t}</span><span className="block text-sm text-muted">{d}</span></span>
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
