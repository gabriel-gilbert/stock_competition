import Link from "next/link";
import { ShieldAlert } from "lucide-react";
import {
  getAudit, getCurrent, getExceptions, getInvites, getJobRuns, getParticipants, getRecomputes, getSecurityRequests,
  searchSecurities,
  getSettings, getSettingsHistory, getWindows,
} from "@/lib/data";
import {
  approveParticipant, createInvite, decideSecurityRequest, requestRecompute, resolveException, setEligibility, upsertWindow,
  updateSettings,
} from "@/lib/actions";
import { beijing, day } from "@/lib/format";
import { windowState } from "@/lib/windows";
import { ActionForm, Submit } from "@/components/form";
import { Badge, Card, Empty, Field, Notice, PageHeader, Table, btn, cx, field, td, th } from "@/components/ui";

export const metadata = { title: "Organizer" };

const TABS = [
  { id: "participants", label: "Participants" },
  { id: "invites", label: "Invites" },
  { id: "settings", label: "Settings" },
  { id: "windows", label: "Windows" },
  { id: "securities", label: "Securities" },
  { id: "requests", label: "Requests" },
  { id: "issues", label: "Data issues" },
  { id: "jobs", label: "Job runs" },
  { id: "audit", label: "Audit log" },
  { id: "recompute", label: "Recalculate" },
];

export default async function Admin({ searchParams }: {
  searchParams: Promise<{ tab?: string; done?: string; error?: string; q?: string; page?: string }>;
}) {
  const comp = (await getCurrent())!;
  if (!comp.isAdmin) {
    return (
      <>
        <PageHeader title="Organizer" />
        <Card>
          <div className="flex flex-col items-center py-8 text-center">
            <ShieldAlert aria-hidden className="mb-3 size-8 text-muted" />
            <p className="text-[15px] font-semibold text-ink">You are not an organizer of this competition</p>
            <p className="mt-1.5 text-sm text-muted">Only the organizers can open these tools. The database refuses their actions for anyone else.</p>
          </div>
        </Card>
      </>
    );
  }
  const { tab: t, done, error, q, page } = await searchParams;
  const tab = TABS.find((x) => x.id === t)?.id ?? "participants";
  const [participants, exceptions, current] = await Promise.all([getParticipants(comp.id), getExceptions(comp.id), getSettings(comp.id)]);
  const tabs = current?.trading_mode === "CONTINUOUS" ? TABS.filter((x) => x.id !== "windows") : TABS;
  const pendingCount = participants.filter((p) => p.status === "PENDING").length;
  const requests = await getSecurityRequests(false);
  const pendingRequests = requests.filter((r) => r.status === "PENDING").length;
  const openIssues = exceptions.filter((e) => e.status === "OPEN").length;

  return (
    <>
      <PageHeader title="Organizer" sub={comp.name} />
      {(pendingCount > 0 || openIssues > 0 || pendingRequests > 0) && (
        <div className="mb-4 flex flex-wrap gap-2">
          {pendingCount > 0 && <Link href="/admin?tab=participants"><Badge tone="info">{pendingCount} waiting for approval</Badge></Link>}
          {pendingRequests > 0 && <Link href="/admin?tab=requests"><Badge tone="info">{pendingRequests} security request{pendingRequests === 1 ? "" : "s"} to review</Badge></Link>}
          {openIssues > 0 && <Link href="/admin?tab=issues"><Badge tone="warn">{openIssues} open data issue{openIssues === 1 ? "" : "s"}</Badge></Link>}
        </div>
      )}
      {(done || error) && <div className="mb-4"><Notice tone={error ? "warn" : "info"}>{error ?? done}</Notice></div>}
      <nav aria-label="Organizer sections" className="mb-4 -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <div className="flex w-max gap-1 rounded-lg bg-neutral-soft p-1">
          {tabs.map((x) => (
            <Link key={x.id} href={`/admin?tab=${x.id}`} aria-current={x.id === tab ? "page" : undefined}
              className={cx("flex h-9 items-center rounded-md px-3.5 text-sm font-semibold whitespace-nowrap transition-colors duration-150",
                x.id === tab ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink")}>
              {x.label}
            </Link>
          ))}
        </div>
      </nav>

      {tab === "participants" && <Participants rows={participants} />}
      {tab === "invites" && <Invites competitionId={comp.id} />}
      {tab === "settings" && <SettingsTab competitionId={comp.id} />}
      {tab === "windows" && <Windows competitionId={comp.id} />}
      {tab === "securities" && <SecuritiesTab dataset={comp.dataset} q={q} page={Number(page) || 1} />}
      {tab === "requests" && <Requests rows={requests} />}
      {tab === "issues" && <Issues rows={exceptions} />}
      {tab === "jobs" && <Jobs competitionId={comp.id} />}
      {tab === "audit" && <Audit competitionId={comp.id} />}
      {tab === "recompute" && <Recompute competitionId={comp.id} />}
    </>
  );
}

function Participants({ rows }: { rows: Awaited<ReturnType<typeof getParticipants>> }) {
  const sorted = [...rows].sort((a, b) => (a.status === "PENDING" ? -1 : 0) - (b.status === "PENDING" ? -1 : 0));
  return (
    <Card title={`Participants (${rows.length})`}>
      {rows.length === 0 ? <Empty title="Nobody has joined yet">Create an invite code and share it with the class.</Empty> : (
        <Table>
          <thead><tr><th className={th}>Name</th><th className={th}>Joined</th><th className={th}>Status</th><th className={th + " text-right"}>Action</th></tr></thead>
          <tbody>
            {sorted.map((p) => (
              <tr key={p.id}>
                <td className={td + " font-semibold text-ink"}>{p.display_name}</td>
                <td className={td + " text-[13px] text-ink-2"}>{beijing(p.joined_at)}</td>
                <td className={td}>
                  {p.status === "PENDING" ? <Badge tone="info">Waiting for approval</Badge>
                    : p.status === "APPROVED" ? <Badge>Approved {p.approved_at ? day(p.approved_at.slice(0, 10)) : ""}</Badge> : <Badge>{p.status}</Badge>}
                </td>
                <td className={td + " text-right"}>
                  {p.status === "PENDING" && (
                    <form action={approveParticipant}>
                      <input type="hidden" name="participant" value={p.id} />
                      <input type="hidden" name="name" value={p.display_name} />
                      <Submit variant="small" pendingText="Approving…">Approve</Submit>
                    </form>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  );
}

async function Invites({ competitionId }: { competitionId: string }) {
  const invites = await getInvites(competitionId);
  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card title="New invite code" className="lg:col-span-2">
        <ActionForm action={createInvite} className="space-y-4">
          <input type="hidden" name="competition" value={competitionId} />
          <Field label="Code" htmlFor="code" hint="At least 6 characters. Students type it exactly.">
            <input id="code" name="code" required minLength={6} autoComplete="off" spellCheck={false} className={field.input} />
          </Field>
          <Field label="Maximum uses" htmlFor="max_uses">
            <input id="max_uses" name="max_uses" type="number" min={1} defaultValue={50} required className={field.input} />
          </Field>
          <Field label="Valid until (optional)" htmlFor="expires" hint="Ends at 23:59 Beijing time on that day.">
            <input id="expires" name="expires" type="date" className={field.input} />
          </Field>
          <Submit pendingText="Creating…">Create invite</Submit>
        </ActionForm>
      </Card>
      <Card title="Invite codes" className="lg:col-span-3">
        {invites.length === 0 ? <Empty title="No invite codes yet" /> : (
          <Table className="min-w-[440px]">
            <thead><tr><th className={th}>Code</th><th className={th}>Used</th><th className={th}>Expires</th></tr></thead>
            <tbody>
              {invites.map((i) => (
                <tr key={i.code}>
                  <td className={td + " font-mono text-[14px] font-semibold text-ink"}>{i.code}</td>
                  <td className={td + " num"}>{i.uses} of {i.max_uses}</td>
                  <td className={td + " text-[13px] text-ink-2"}>{i.expires_at ? beijing(i.expires_at) : "Never"}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </div>
  );
}

function toLocalInput(iso: string | null) {
  if (!iso) return "";
  const d = new Date(new Date(iso).getTime() + 8 * 3600 * 1000);
  return d.toISOString().slice(0, 16);
}

async function SettingsTab({ competitionId }: { competitionId: string }) {
  const [s, history] = await Promise.all([getSettings(competitionId), getSettingsHistory(competitionId)]);
  if (!s) return <Card><Empty title="No settings found" /></Card>;
  const locked = new Date() >= new Date(s.initial_deadline!);
  const original = {
    launch_date: s.launch_date, initial_deadline: s.initial_deadline, end_date: s.end_date, starting_capital: s.starting_capital,
    max_holdings: s.max_holdings, max_position_weight: s.max_position_weight, fractional_shares: s.fractional_shares,
    transaction_cost_bps: s.transaction_cost_bps, transaction_cost_cap_usd: s.transaction_cost_cap_usd, trading_mode: s.trading_mode,
    initial_price_mode: s.initial_price_mode, window_price_mode: s.window_price_mode,
    allow_historical_prices: s.allow_historical_prices, max_stale_days: s.max_stale_days, max_fill_delay_days: s.max_fill_delay_days,
    risk_penalty_lambda: s.risk_penalty_lambda, min_risk_observations: s.min_risk_observations, annualization_days: s.annualization_days,
    allowed_kinds: s.allowed_kinds, holdings_visibility: s.holdings_visibility, holdings_delay_days: s.holdings_delay_days, class_delay_days: s.class_delay_days, leaderboard_public: s.leaderboard_public,
    min_daily_value_usd: s.min_daily_value_usd, dividend_tax_rate: s.dividend_tax_rate,
  };
  const num = (name: keyof typeof original, label: string, hint?: string, step = "any") => (
    <Field label={label} htmlFor={name} hint={hint}>
      <input id={name} name={name} type="number" step={step} defaultValue={String(original[name] ?? "")} className={field.input} />
    </Field>
  );
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title={`Settings · version ${s.version}`} className="lg:col-span-2">
        <ActionForm action={updateSettings} className="space-y-6" resultFirst>
          <input type="hidden" name="competition" value={competitionId} />
          <input type="hidden" name="__original" value={JSON.stringify(original)} />
          {s.trading_mode !== "CONTINUOUS" && s.initial_price_mode === "PREVIOUS_FRIDAY_CLOSE" && (
            <Notice tone="warn" title="Fairness warning">
              Initial portfolios fill at the previous Friday close, which students already know when they submit. Safer: fill at the next close.
            </Notice>
          )}
          {s.allow_historical_prices && (
            <Notice tone="warn" title="Fairness warning">Historical-price mode is on: orders may fill at closes that were already known.</Notice>
          )}
          <fieldset className="grid gap-4 sm:grid-cols-2" disabled={locked}>
            <legend className="mb-3 text-sm font-semibold text-ink">Launch {locked && <span className="font-normal text-muted">· locked, the competition has started</span>}</legend>
            <Field label="Launch date (a Monday)" htmlFor="launch_date">
              <input id="launch_date" name="launch_date" type="date" defaultValue={s.launch_date ?? ""} className={field.input} />
            </Field>
            <Field label={s.trading_mode === "CONTINUOUS" ? "Trading starts (Beijing time)" : "Initial deadline (Beijing time)"} htmlFor="initial_deadline">
              <input id="initial_deadline" name="initial_deadline" type="datetime-local" defaultValue={toLocalInput(s.initial_deadline)} className={field.input} />
            </Field>
            {num("starting_capital", "Starting capital (USD)")}
            {num("dividend_tax_rate", "Dividend tax", "A fraction: 0.15 = 15% withheld from every dividend, benchmarks included.")}
            <Field label="Trading" htmlFor="trading_mode">
              <select id="trading_mode" name="trading_mode" defaultValue={s.trading_mode ?? "CONTINUOUS"} className={field.input}>
                <option value="CONTINUOUS">Any time (fills at each market&apos;s next close)</option>
                <option value="WINDOWS">Monthly trading windows</option>
              </select>
            </Field>
            <Field label={s.trading_mode === "CONTINUOUS" ? "Benchmarks start at" : "Initial portfolio price"} htmlFor="initial_price_mode">
              <select id="initial_price_mode" name="initial_price_mode" defaultValue={s.initial_price_mode ?? ""} className={field.input}>
                <option value="PREVIOUS_FRIDAY_CLOSE">Previous Friday close</option>
                <option value="NEXT_CLOSE">Next close after submission (safer)</option>
              </select>
            </Field>
          </fieldset>
          <fieldset className="grid gap-4 sm:grid-cols-2">
            <legend className="mb-3 text-sm font-semibold text-ink">Trading</legend>
            <Field label="Final valuation day" htmlFor="end_date">
              <input id="end_date" name="end_date" type="date" defaultValue={s.end_date ?? ""} className={field.input} />
            </Field>
            {num("max_holdings", "Maximum holdings", undefined, "1")}
            {num("max_position_weight", "Maximum weight of one position", "A fraction, e.g. 0.25 for 25%. Empty = no limit.")}
            {num("transaction_cost_bps", "Transaction cost (basis points)", "5 bps = 0.05% of the trade value.")}
            {num("transaction_cost_cap_usd", "Maximum fee per trade (USD)", "Empty = no maximum.")}
            {num("min_daily_value_usd", "Minimum traded per day (USD)", "Securities that trade less (3-month average) can't be bought; selling is always allowed. 0 = off.", "1")}
            <div className="sm:col-span-2">
              <p className={field.label}>Allowed security types</p>
              <div className="flex flex-wrap gap-4">
                {["EQUITY", "ETF", "LEVERAGED_ETF", "FUND"].map((k) => (
                  <label key={k} className="flex items-center gap-2 text-sm text-ink">
                    <input type="checkbox" name="allowed_kinds" value={k} defaultChecked={(s.allowed_kinds ?? []).includes(k as never)} className="size-4" />
                    {k.replace("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase())}
                  </label>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm text-ink sm:col-span-2">
              <input type="checkbox" name="fractional_shares" defaultChecked={!!s.fractional_shares} className="size-4" /> Allow fractional shares
            </label>
          </fieldset>
          <fieldset className="grid gap-4 sm:grid-cols-2">
            <legend className="mb-3 text-sm font-semibold text-ink">Scoring and privacy</legend>
            {num("risk_penalty_lambda", "Risk penalty λ")}
            {num("holdings_delay_days", "Delay before classmates see holdings and trades (days)", "Used with \"After a delay\". 14 = two weeks.", "1")}
            {num("class_delay_days", "Delay before the class portfolio's holdings are shown (days)", "Its return is always live. 7 = one week.", "1")}
            {num("min_risk_observations", "Daily returns before risk ranking", undefined, "1")}
            <Field label="Classmates can see holdings" htmlFor="holdings_visibility">
              <select id="holdings_visibility" name="holdings_visibility" defaultValue={s.holdings_visibility ?? ""} className={field.input}>
                <option value="PRIVATE">Never (performance only)</option>
                <option value="DELAYED">After a delay (days below)</option>
                <option value="AFTER_WINDOW">After each window closes</option>
                <option value="PUBLIC">Always, without delay</option>
              </select>
            </Field>
            <label className="flex items-center gap-2 self-end pb-2 text-sm text-ink">
              <input type="checkbox" name="leaderboard_public" defaultChecked={!!s.leaderboard_public} className="size-4" /> Leaderboard visible without login
            </label>
          </fieldset>
          <input type="hidden" name="window_price_mode" value={s.window_price_mode ?? "NEXT_CLOSE"} />
          <input type="hidden" name="annualization_days" value={String(s.annualization_days)} />
          <input type="hidden" name="max_stale_days" value={String(s.max_stale_days)} />
          <input type="hidden" name="max_fill_delay_days" value={String(s.max_fill_delay_days)} />
          {s.allow_historical_prices && <input type="hidden" name="allow_historical_prices" value="on" />}
          <Submit pendingText="Saving…">Save as new version</Submit>
          <p className="text-[13px] text-muted">Each save creates a new version; old versions are kept and every change is in the audit log.</p>
        </ActionForm>
      </Card>
      <Card title="Version history">
        <ol className="-mx-5 divide-y divide-line/70">
          {history.map((h) => (
            <li key={h.id} className="px-5 py-2.5 text-sm">
              <span className="font-semibold text-ink">Version {h.version}</span>
              <span className="block text-[13px] text-muted">{beijing(h.created_at)}</span>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}

async function Windows({ competitionId }: { competitionId: string }) {
  const windows = await getWindows(competitionId);
  const now = new Date();
  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card title="New trading window" className="lg:col-span-2">
        <ActionForm action={upsertWindow} className="space-y-4">
          <input type="hidden" name="competition" value={competitionId} />
          <Field label="Label" htmlFor="label" hint="For example 2027-02.">
            <input id="label" name="label" required className={field.input} />
          </Field>
          <Field label="Opens (Beijing time)" htmlFor="opens_at">
            <input id="opens_at" name="opens_at" type="datetime-local" required className={field.input} />
          </Field>
          <Field label="Closes (Beijing time)" htmlFor="closes_at">
            <input id="closes_at" name="closes_at" type="datetime-local" required className={field.input} />
          </Field>
          <Submit pendingText="Saving…">Create window</Submit>
          <p className="text-[13px] text-muted">Windows must open in the future. Once a window has opened it can&apos;t be changed.</p>
        </ActionForm>
      </Card>
      <Card title="Windows" className="lg:col-span-3">
        {windows.length === 0 ? <Empty title="No windows yet" /> : (
          <Table className="min-w-[480px]">
            <thead><tr><th className={th}>Window</th><th className={th}>Opens → closes (Beijing)</th><th className={th + " text-right"}>Status</th></tr></thead>
            <tbody>
              {windows.map((w) => {
                const st = windowState(w, now);
                return (
                  <tr key={w.id}>
                    <td className={td + " font-semibold text-ink"}>{w.label}</td>
                    <td className={td + " text-[13px] text-ink-2"}>{beijing(w.opens_at)} → {beijing(w.closes_at)}</td>
                    <td className={td + " text-right"}><Badge tone={st === "open" ? "accent" : st === "upcoming" ? "info" : "neutral"}>{st === "open" ? "Open" : st === "upcoming" ? "Upcoming" : "Closed"}</Badge></td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>
    </div>
  );
}

async function SecuritiesTab({ dataset, q, page }: { dataset: string; q?: string; page: number }) {
  const r = await searchSecurities({ dataset, q, page, pageSize: 25 });
  const pages = Math.max(1, Math.ceil(r.total / r.pageSize));
  const link = (p: number) => `/admin?tab=securities&${new URLSearchParams({ ...(q && { q }), page: String(p) })}`;
  return (
    <Card title={`Securities (${r.total.toLocaleString("en-US")})`}>
      <p className="-mt-1 mb-3 text-sm text-muted">
        The catalog is refreshed every morning (every stock worth at least USD 1B and every ETF). Blocking stops new buys in
        every competition; holders can still sell. The refresh never re-allows a blocked security.
      </p>
      <form className="mb-3 flex gap-2" role="search">
        <input type="hidden" name="tab" value="securities" />
        <label htmlFor="admin-q" className="sr-only">Search</label>
        <input id="admin-q" name="q" type="search" defaultValue={q} placeholder="Name or symbol" className={field.input} />
        <button type="submit" className={btn.secondary}>Search</button>
      </form>
      <Table>
        <thead><tr><th className={th}>Security</th><th className={th}>Exchange</th><th className={th + " text-right"}>Allowed</th></tr></thead>
        <tbody>
          {r.rows.map((s) => (
            <tr key={s.id}>
              <td className={td}><p className="font-semibold text-ink">{s.name}</p><p className="text-[13px] text-muted">{s.symbol} · {s.kind.replace("_", " ").toLowerCase()}</p></td>
              <td className={td + " text-ink-2"}>{s.exchanges?.name ?? s.mic}</td>
              <td className={td + " text-right"}>
                <ActionForm action={setEligibility} className="inline-flex flex-col items-end gap-2">
                  <input type="hidden" name="security" value={s.id} />
                  <input type="hidden" name="eligible" value={String(!s.eligible)} />
                  <span className="flex items-center gap-2">
                    {s.eligible ? <Badge tone="info">Allowed</Badge> : <Badge>Blocked</Badge>}
                    <Submit variant="small" pendingText="…">{s.eligible ? "Block" : "Allow"}</Submit>
                  </span>
                </ActionForm>
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
      {pages > 1 && (
        <nav aria-label="Pages" className="mt-4 flex items-center justify-between gap-2 text-[13px]">
          {page > 1 ? <Link href={link(page - 1)} className={btn.small}>Previous</Link> : <span />}
          <span className="num text-muted">Page {page} of {pages.toLocaleString("en-US")}</span>
          {page < pages ? <Link href={link(page + 1)} className={btn.small}>Next</Link> : <span />}
        </nav>
      )}
    </Card>
  );
}

function Requests({ rows }: { rows: Awaited<ReturnType<typeof getSecurityRequests>> }) {
  const label: Record<string, string> = { PENDING: "To review", APPROVED: "Approved: added next morning", ADDED: "Added",
    REJECTED: "Rejected", FAILED: "Could not be added" };
  return (
    <Card title="Security requests from students">
      <p className="-mt-1 mb-3 text-sm text-muted">
        Approve a request to add it: the next morning&apos;s job checks the symbol (supported exchange, stocks and ETFs only) and
        adds it, even under USD 1B. The student sees your note.
      </p>
      {rows.length === 0 ? <Empty title="No requests yet" /> : (
        <ul className="-mx-5 divide-y divide-line/70">
          {rows.map((r) => (
            <li key={r.id} className="grid gap-3 px-5 py-4 lg:grid-cols-[1fr_380px]">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
                  {r.symbol}
                  <Badge tone={r.status === "PENDING" ? "info" : r.status === "FAILED" || r.status === "REJECTED" ? "warn" : "neutral"}>{label[r.status] ?? r.status}</Badge>
                </p>
                <p className="mt-1 text-[13px] text-muted">
                  Requested {beijing(r.created_at)}{r.note && ` · “${r.note}”`}{r.reason && ` · ${r.reason}`}
                </p>
              </div>
              {r.status === "PENDING" && (
                <form action={decideSecurityRequest} className="flex flex-wrap gap-2">
                  <input type="hidden" name="request" value={r.id} />
                  <label htmlFor={`req-note-${r.id}`} className="sr-only">Note to the student</label>
                  <input id={`req-note-${r.id}`} name="note" placeholder="Note to the student (optional)" className={field.input + " min-w-0 flex-1"} />
                  <button type="submit" name="decision" value="approve" className={btn.small}>Approve</button>
                  <button type="submit" name="decision" value="reject" className={btn.small}>Reject</button>
                </form>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Issues({ rows }: { rows: Awaited<ReturnType<typeof getExceptions>> }) {
  return (
    <Card title="Data issues">
      {rows.length === 0 ? <Empty title="No data issues">The daily job reports missing prices, gaps and large corrections here.</Empty> : (
        <ul className="-mx-5 divide-y divide-line/70">
          {rows.map((e) => (
            <li key={e.id} className="grid gap-3 px-5 py-4 lg:grid-cols-[1fr_360px]">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
                  {e.status === "OPEN" ? <Badge tone="warn">Open</Badge> : <Badge>Resolved</Badge>}
                  {e.kind.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase())}
                  {e.security_id && <span className="font-normal text-muted">· {e.security_id}</span>}
                  {e.date && <span className="font-normal text-muted">· {day(e.date)}</span>}
                </p>
                <p className="mt-1 text-sm text-ink-2">{e.message}</p>
                <p className="mt-1 text-[13px] text-muted">
                  Seen {e.occurrences}× · last {beijing(e.last_seen)}{!e.competition_id && " · affects all competitions"}
                  {e.resolution_note && ` · Resolution: ${e.resolution_note}`}
                </p>
              </div>
              {e.status === "OPEN" && (
                <ActionForm action={resolveException} className="flex flex-col gap-2">
                  <input type="hidden" name="exception" value={e.id} />
                  <label htmlFor={`note-${e.id}`} className="sr-only">Resolution note</label>
                  <div className="flex gap-2">
                    <input id={`note-${e.id}`} name="note" placeholder="What did you check or decide?" required className={field.input} />
                    <Submit variant="secondary" pendingText="…">Resolve</Submit>
                  </div>
                </ActionForm>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

async function Jobs({ competitionId }: { competitionId: string }) {
  const runs = await getJobRuns(competitionId);
  return (
    <Card title="Daily job runs">
      {runs.length === 0 ? <Empty title="No runs yet">The daily job runs every morning at 08:30 Beijing time, Tuesday to Saturday.</Empty> : (
        <Table>
          <thead><tr><th className={th}>Started</th><th className={th}>Job</th><th className={th}>Valuation day</th><th className={th}>Result</th></tr></thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id}>
                <td className={td + " text-[13px] text-ink-2"}>{beijing(r.started_at)}</td>
                <td className={td}>{r.job}</td>
                <td className={td}>{r.run_date ? day(r.run_date) : "—"}</td>
                <td className={td}>
                  <Badge tone={r.status === "FAILED" ? "warn" : r.status === "RUNNING" ? "info" : "neutral"}>{r.status.toLowerCase().replace(/^./, (c) => c.toUpperCase())}</Badge>
                  {r.status === "FAILED" && (r.detail as { error?: string })?.error && (
                    <p className="mt-1 max-w-md text-[13px] text-warn">{String((r.detail as { error?: string }).error)}</p>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  );
}

async function Audit({ competitionId }: { competitionId: string }) {
  const rows = await getAudit(competitionId);
  return (
    <Card title="Audit log">
      <p className="-mt-1 mb-3 text-sm text-muted">Every order and every organizer action, newest first. Entries can never be edited or deleted.</p>
      {rows.length === 0 ? <Empty title="Nothing logged yet" /> : (
        <Table className="min-w-[640px]">
          <thead><tr><th className={th}>When</th><th className={th}>Action</th><th className={th}>Details</th></tr></thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id}>
                <td className={td + " text-[13px] whitespace-nowrap text-ink-2"}>{beijing(a.at)}</td>
                <td className={td + " font-medium text-ink"}>{a.action.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase())}</td>
                <td className={td + " max-w-[420px] truncate font-mono text-[12px] text-muted"} title={JSON.stringify(a.detail)}>{JSON.stringify(a.detail)}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  );
}

async function Recompute({ competitionId }: { competitionId: string }) {
  const rows = await getRecomputes(competitionId);
  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card title="Recalculate from a date" className="lg:col-span-2">
        <ActionForm action={requestRecompute} className="space-y-4">
          <input type="hidden" name="competition" value={competitionId} />
          <Field label="From date" htmlFor="from"><input id="from" name="from" type="date" required className={field.input} /></Field>
          <Field label="Reason" htmlFor="reason" hint="Kept in the audit log.">
            <input id="reason" name="reason" required className={field.input} />
          </Field>
          <Submit pendingText="Requesting…">Request recalculation</Submit>
          <p className="text-[13px] text-muted">The next daily job recalculates every value from that date. Previous values are kept in the history.</p>
        </ActionForm>
      </Card>
      <Card title="Requests" className="lg:col-span-3">
        {rows.length === 0 ? <Empty title="No requests yet" /> : (
          <ul className="-mx-5 divide-y divide-line/70">
            {rows.map((r) => (
              <li key={r.id} className="flex items-start justify-between gap-3 px-5 py-3 text-sm">
                <div><p className="font-semibold text-ink">From {day(r.from_date)}</p><p className="text-[13px] text-muted">{r.reason} · {beijing(r.requested_at)}</p></div>
                {r.processed_at ? <Badge>Done</Badge> : <Badge tone="info">Waiting for job</Badge>}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export const dynamic = "force-dynamic";
