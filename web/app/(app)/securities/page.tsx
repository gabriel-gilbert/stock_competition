import { Search } from "lucide-react";
import { getCurrent, getLastCloses, getSecurities, getSettings } from "@/lib/data";
import { day, price } from "@/lib/format";
import { Badge, Card, Empty, PageHeader, Table, btn, field, td, tdr, th, thr } from "@/components/ui";

export const metadata = { title: "Securities" };

const KIND_LABEL: Record<string, string> = { EQUITY: "Stock", ETF: "ETF", LEVERAGED_ETF: "Leveraged ETF", FUND: "Fund" };

export default async function Securities({ searchParams }: { searchParams: Promise<{ q?: string; kind?: string; exchange?: string }> }) {
  const comp = (await getCurrent())!;
  const sp = await searchParams;
  const [list, settings] = await Promise.all([getSecurities(comp.dataset), getSettings(comp.id)]);
  const kinds: string[] = settings?.allowed_kinds ?? [];
  const exchanges = [...new Set(list.map((s) => s.exchanges?.name ?? s.mic))].sort();
  const q = (sp.q ?? "").trim().toLowerCase();
  const shown = list.filter((s) =>
    (!q || s.name.toLowerCase().includes(q) || s.id.toLowerCase().includes(q) || s.symbol.toLowerCase().includes(q))
    && (!sp.kind || s.kind === sp.kind)
    && (!sp.exchange || (s.exchanges?.name ?? s.mic) === sp.exchange));
  const closes = await getLastCloses(shown.map((s) => s.id));

  return (
    <>
      <PageHeader title="Securities"
        sub={`${list.filter((s) => s.eligible && kinds.includes(s.kind)).length} securities can be traded. The organizers add new ones on request.`} />

      <Card>
        <form className="mb-4 grid gap-3 sm:grid-cols-[1fr_180px_200px_auto]" role="search">
          <div className="relative">
            <label htmlFor="q" className="sr-only">Search</label>
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
            <input id="q" name="q" type="search" defaultValue={sp.q} placeholder="Name or symbol" className={field.input + " pl-9"} />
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
              {exchanges.map((e) => <option key={e} value={e}>{e}</option>)}
            </select>
          </div>
          <button type="submit" className={btn.secondary}>Filter</button>
        </form>

        {shown.length === 0 ? (
          <Empty title="No matching securities">Try another name or symbol, or clear the filters.</Empty>
        ) : (
          <Table className="min-w-[760px]">
            <thead>
              <tr>
                <th className={th}>Security</th><th className={th}>Exchange</th><th className={th}>Type</th>
                <th className={thr}>Last close</th><th className={th + " text-right"}>Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((s) => {
                const c = closes.get(s.id);
                const allowed = s.eligible && kinds.includes(s.kind);
                return (
                  <tr key={s.id}>
                    <td className={td}>
                      <p className="font-semibold text-ink">{s.name}</p>
                      <p className="text-[13px] text-muted">{s.id} · {s.symbol}</p>
                    </td>
                    <td className={td + " text-ink-2"}>{s.exchanges?.name ?? s.mic}</td>
                    <td className={td + " text-ink-2"}>{KIND_LABEL[s.kind] ?? s.kind}</td>
                    <td className={tdr}>
                      {c ? <>{price(c.close, s.currency)}<p className="text-[12px] text-muted">{day(c.date)}</p></> : <span className="text-muted">No price yet</span>}
                    </td>
                    <td className={td + " text-right"}>{allowed ? <Badge tone="info">Allowed</Badge> : <Badge>Not allowed</Badge>}</td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}
