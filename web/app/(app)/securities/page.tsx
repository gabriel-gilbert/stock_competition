import Link from "next/link";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { getCurrent, getExchanges, getLastCloses, getSecurityRequests, getSettings, searchSecurities } from "@/lib/data";
import { lowVolume } from "@/lib/volume";
import { beijing, day, price, usdCompact } from "@/lib/format";
import { requestSecurity } from "@/lib/actions";
import { ActionForm, Submit } from "@/components/form";
import { Badge, Card, Empty, Field, PageHeader, Table, btn, field, td, tdr, th, thr } from "@/components/ui";

export const metadata = { title: "Securities" };

const KIND_LABEL: Record<string, string> = { EQUITY: "Stock", ETF: "ETF", LEVERAGED_ETF: "Leveraged ETF", FUND: "Fund" };
const REQUEST_STATUS: Record<string, { label: string; tone: "info" | "neutral" | "warn" | "accent" }> = {
  PENDING: { label: "Waiting for an organizer", tone: "info" },
  APPROVED: { label: "Approved: added tomorrow morning", tone: "info" },
  ADDED: { label: "Added", tone: "neutral" },
  REJECTED: { label: "Rejected", tone: "warn" },
  FAILED: { label: "Could not be added", tone: "warn" },
};

type SP = { q?: string; kind?: string; exchange?: string; page?: string };

export default async function Securities({ searchParams }: { searchParams: Promise<SP> }) {
  const comp = (await getCurrent())!;
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page) || 1);
  const [settings, exchanges, result, requests] = await Promise.all([
    getSettings(comp.id), getExchanges(),
    searchSecurities({ dataset: comp.dataset, q: sp.q, kind: sp.kind, mic: sp.exchange, page }),
    getSecurityRequests(true),
  ]);
  const kinds: string[] = settings?.allowed_kinds ?? [];
  const minValue = Number(settings?.min_daily_value_usd ?? 0);
  const needCloses = result.rows.filter((s) => !s.security_quotes?.last_price).map((s) => s.id);
  const closes = await getLastCloses(needCloses); // demo/practice securities without a catalog snapshot
  const pages = Math.max(1, Math.ceil(result.total / result.pageSize));
  const link = (p: number) => {
    const qs = new URLSearchParams({ ...(sp.q && { q: sp.q }), ...(sp.kind && { kind: sp.kind }), ...(sp.exchange && { exchange: sp.exchange }), page: String(p) });
    return `/securities?${qs}`;
  };
  const real = comp.dataset === "REAL";

  return (
    <>
      <PageHeader title="Securities"
        sub={real
          ? "Every stock worth at least USD 1 billion and every ETF on the supported exchanges. Prices are delayed snapshots; your order always fills at the official close."
          : "The securities of this competition."} />

      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card>
          <form className="mb-4 grid gap-3 sm:grid-cols-[1fr_160px_200px_auto]" role="search">
            <div className="relative">
              <label htmlFor="q" className="sr-only">Search</label>
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
              <input id="q" name="q" type="search" defaultValue={sp.q} placeholder="Name or symbol, e.g. Samsung or 005930" className={field.input + " pl-9"} />
            </div>
            <div>
              <label htmlFor="kind" className="sr-only">Type</label>
              <select id="kind" name="kind" defaultValue={sp.kind ?? ""} className={field.input}>
                <option value="">All types</option>
                {Object.entries(KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="exchange" className="sr-only">Exchange</label>
              <select id="exchange" name="exchange" defaultValue={sp.exchange ?? ""} className={field.input}>
                <option value="">All exchanges</option>
                {exchanges.map((e) => <option key={e.mic} value={e.mic}>{e.name}</option>)}
              </select>
            </div>
            <button type="submit" className={btn.secondary}>Search</button>
          </form>

          <p className="mb-2 text-[13px] text-muted" aria-live="polite">
            {result.total.toLocaleString("en-US")} {result.total === 1 ? "security" : "securities"}
            {result.total > result.pageSize && ` · page ${page} of ${pages.toLocaleString("en-US")}`}
          </p>

          {result.rows.length === 0 ? (
            <Empty title="No matching securities">
              Try another name or symbol, or clear the filters. If it really isn&apos;t listed, request it.
            </Empty>
          ) : (
            <>
            <ul className="-mx-5 divide-y divide-line/70 sm:hidden">
              {result.rows.map((s) => {
                const q = s.security_quotes;
                const c = closes.get(s.id);
                const low = lowVolume(q, minValue);
                const allowed = s.eligible && kinds.includes(s.kind) && !low;
                return (
                  <li key={s.id} className="flex items-center gap-3 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-ink">{s.name}</p>
                      <p className="truncate text-[13px] text-muted">{s.symbol} · {s.exchanges?.name ?? s.mic}</p>
                      <p className="num text-[13px] text-ink-2">
                        {q?.last_price ? price(q.last_price, q.price_currency) : c ? price(c.close, s.currency) : ""}
                        {q?.market_cap_usd ? ` · ${usdCompact(q.market_cap_usd)}` : ""}
                        {q?.avg_daily_value_usd != null ? ` · ${usdCompact(q.avg_daily_value_usd)}/day` : ""}
                      </p>
                    </div>
                    {allowed
                      ? <Link href={`/orders?security=${encodeURIComponent(s.id)}`} className={btn.small}>Buy</Link>
                      : <Badge>{low && s.eligible && kinds.includes(s.kind) ? "Low volume" : "Not allowed"}</Badge>}
                  </li>
                );
              })}
            </ul>
            <div className="hidden sm:block">
            <Table className="min-w-[680px]">
              <thead>
                <tr>
                  <th className={th}>Security</th>
                  <th className={thr}>Market cap</th><th className={thr}>Traded / day</th><th className={thr}>Last price</th><th className={th + " text-right"}>Trade</th>
                </tr>
              </thead>
              <tbody>
                {result.rows.map((s) => {
                  const q = s.security_quotes;
                  const c = closes.get(s.id);
                  const low = lowVolume(q, minValue);
                  const allowed = s.eligible && kinds.includes(s.kind) && !low;
                  return (
                    <tr key={s.id}>
                      <td className={td}>
                        <p className="font-semibold text-ink">{s.name}</p>
                        <p className="text-[13px] text-muted">{s.symbol} · {s.exchanges?.name ?? s.mic} · {KIND_LABEL[s.kind] ?? s.kind}</p>
                      </td>
                      <td className={tdr}>{q?.market_cap_usd ? usdCompact(q.market_cap_usd) : <span className="text-muted">—</span>}</td>
                      <td className={tdr}>{q?.avg_daily_value_usd != null ? usdCompact(q.avg_daily_value_usd) : <span className="text-muted">—</span>}</td>
                      <td className={tdr}>
                        {q?.last_price ? (
                          <>{price(q.last_price, q.price_currency)}<p className="text-[12px] text-muted">{q.price_at ? beijing(q.price_at).replace(" Beijing", "") : ""}</p></>
                        ) : c ? (
                          <>{price(c.close, s.currency)}<p className="text-[12px] text-muted">close of {day(c.date)}</p></>
                        ) : <span className="text-muted">—</span>}
                      </td>
                      <td className={td + " text-right"}>
                        {allowed
                          ? <Link href={`/orders?security=${encodeURIComponent(s.id)}`} className={btn.small}>Buy</Link>
                          : <Badge>{low && s.eligible && kinds.includes(s.kind) ? "Low volume" : "Not allowed"}</Badge>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
            </div>
            </>
          )}

          {pages > 1 && (
            <nav aria-label="Pages" className="mt-4 flex items-center justify-between gap-2">
              {page > 1 ? <Link href={link(page - 1)} className={btn.small}><ChevronLeft aria-hidden className="size-4" />Previous</Link> : <span />}
              <span className="num text-[13px] text-muted">Page {page} of {pages.toLocaleString("en-US")}</span>
              {page < pages ? <Link href={link(page + 1)} className={btn.small}>Next<ChevronRight aria-hidden className="size-4" /></Link> : <span />}
            </nav>
          )}
        </Card>

        <div className="space-y-4">
          <Card title="Request a security">
            <p className="-mt-1 mb-4 text-sm text-muted">
              Not in the list? Give its Yahoo Finance symbol. An organizer reviews it; if approved, it is checked and added the next morning.
            </p>
            <ActionForm action={requestSecurity} className="space-y-3">
              <Field label="Yahoo Finance symbol" htmlFor="symbol" hint="For example AAPL, 005930.KS, MC.PA or 0700.HK">
                <input id="symbol" name="symbol" required maxLength={20} autoComplete="off" autoCapitalize="characters" spellCheck={false} className={field.input} />
              </Field>
              <Field label="Why (optional)" htmlFor="note">
                <input id="note" name="note" maxLength={300} className={field.input} />
              </Field>
              <Submit variant="secondary" pendingText="Sending…">Send request</Submit>
            </ActionForm>
          </Card>

          <Card title="My requests">
            {requests.length === 0 ? (
              <p className="text-sm text-muted">You haven&apos;t requested anything yet.</p>
            ) : (
              <ul className="-mx-5 divide-y divide-line/70">
                {requests.map((r) => {
                  const st = REQUEST_STATUS[r.status] ?? { label: r.status, tone: "neutral" as const };
                  return (
                    <li key={r.id} className="px-5 py-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink">{r.symbol}</span>
                        <Badge tone={st.tone}>{st.label}</Badge>
                      </div>
                      <p className="mt-0.5 text-[13px] text-muted">
                        {day(r.created_at.slice(0, 10))}{r.reason && ` · ${r.reason}`}
                      </p>
                      {r.status === "ADDED" && r.security_id && (
                        <Link href={`/orders?security=${encodeURIComponent(r.security_id)}`} className="text-[13px] font-medium text-accent hover:underline">Buy it</Link>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
