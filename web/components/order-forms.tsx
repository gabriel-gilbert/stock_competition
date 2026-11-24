"use client";

import { useActionState, useMemo, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { submitInitialPortfolio, submitOrder } from "@/lib/actions";
import { Result, Submit } from "@/components/form";
import { btn, cx, field } from "@/components/ui";
import { beijing, shares as fmtShares, usd } from "@/lib/format";
import { estimateFee, type FeeRule } from "@/lib/fees";

export type SecOption = { id: string; name: string; currency: string; exchange: string; mic: string; lastClose?: string };
export type PosOption = { id: string; name: string; shares: number; mic: string };
export type CloseInfo = Record<string, { name: string; next_close: string }>;
function feeText(fee: FeeRule) {
  if (!fee.bps) return "No transaction cost.";
  return `Fee ${(fee.bps / 100).toFixed(2)}% of the trade${fee.cap !== null ? `, at most ${usd(fee.cap)}` : ""}.`;
}

/** "Fills at the Nasdaq close, Tue 25 Nov 2026, 05:00 Beijing" */
function FillsAt({ mic, closes }: { mic?: string; closes: CloseInfo }) {
  const c = mic ? closes[mic] : undefined;
  if (!c) return null;
  return (
    <p className="rounded-lg bg-info-soft px-3 py-2 text-[13px] text-accent-ink" data-testid="fills-at">
      Fills at the <strong className="font-semibold">{c.name}</strong> close, {beijing(c.next_close, { weekday: true })}.
    </p>
  );
}

function newKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Date.now() + Math.random());
}

/** One buy or sell. There is deliberately no price and no time field: the database sets both. */
export function OrderForm({ securities, positions, cash, pendingBuys, closes, fee, continuous }: {
  securities: SecOption[]; positions: PosOption[]; cash: number; pendingBuys: number;
  closes: CloseInfo; fee: FeeRule; continuous: boolean;
}) {
  const [key, setKey] = useState(newKey);
  // A fresh duplicate-protection key after every accepted order; a double click reuses the same one.
  const [state, run] = useActionState(async (prev: Parameters<typeof submitOrder>[0], fd: FormData) => {
    const r = await submitOrder(prev, fd);
    if (r?.ok) setKey(newKey());
    return r;
  }, null);
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [sellAll, setSellAll] = useState(false);
  const [sellId, setSellId] = useState(positions[0]?.id ?? "");
  const [buyId, setBuyId] = useState("");
  const [amount, setAmount] = useState("");
  const held = positions.find((p) => p.id === sellId);
  const buying = securities.find((s) => s.id === buyId);
  const amountNum = Number(amount.replace(/[,\s$]/g, ""));
  const estFee = estimateFee(amountNum, fee);
  const available = Math.max(0, cash - pendingBuys);

  return (
    <form action={run} className="space-y-4">
      <input type="hidden" name="idempotency_key" value={key} />
      <input type="hidden" name="side" value={side} />
      <div role="radiogroup" aria-label="Buy or sell" className="grid grid-cols-2 rounded-lg bg-neutral-soft p-1">
        {(["BUY", "SELL"] as const).map((s) => (
          <button key={s} type="button" role="radio" aria-checked={side === s} onClick={() => setSide(s)}
            disabled={s === "SELL" && positions.length === 0}
            className={cx("h-9 rounded-md text-sm font-semibold transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-40",
              side === s ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink")}>
            {s === "BUY" ? "Buy" : "Sell"}
          </button>
        ))}
      </div>

      {side === "BUY" ? (
        <>
          <div>
            <label htmlFor="security" className={field.label}>Security</label>
            <select id="security" name="security" required value={buyId} onChange={(e) => setBuyId(e.target.value)} className={field.input}>
              <option value="" disabled>Choose a security…</option>
              {securities.map((s) => (
                <option key={s.id} value={s.id}>{s.name} · {s.id} · {s.currency}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="amount" className={field.label}>Amount to invest (USD)</label>
            <div className="relative">
              <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted">$</span>
              <input id="amount" name="amount" inputMode="decimal" required placeholder="50,000" autoComplete="off"
                value={amount} onChange={(e) => setAmount(e.target.value)} className={field.input + " pl-7"} />
            </div>
            <p className={field.hint}>
              About {usd(available, { decimals: 0 })} available{pendingBuys > 0 && <> after {usd(pendingBuys, { decimals: 0 })} of pending buys</>}.{" "}
              {continuous
                ? "Pending sells that close before or with this buy add to it."
                : "Sells in this window add to it."}{" "}
              {estFee > 0 ? <>Fee about {usd(estFee)} ({feeText(fee).replace(/^Fee /, "").replace(/\.$/, "")}).</> : feeText(fee)}
            </p>
          </div>
          {continuous && <FillsAt mic={buying?.mic} closes={closes} />}
        </>
      ) : (
        <>
          <div>
            <label htmlFor="security-sell" className={field.label}>Security you hold</label>
            <select id="security-sell" name="security" required value={sellId} onChange={(e) => setSellId(e.target.value)} className={field.input}>
              {positions.map((p) => <option key={p.id} value={p.id}>{p.name} · {fmtShares(p.shares)} shares</option>)}
            </select>
          </div>
          <label className="flex items-center gap-2.5 text-sm font-medium text-ink">
            <input type="checkbox" name="sell_all" checked={sellAll} onChange={(e) => setSellAll(e.target.checked)} className="size-4" />
            Sell all {held ? `${fmtShares(held.shares)} shares` : "shares"}
          </label>
          {!sellAll && (
            <div>
              <label htmlFor="quantity" className={field.label}>Shares to sell</label>
              <input id="quantity" name="quantity" inputMode="decimal" required placeholder="100" autoComplete="off" className={field.input} />
              <p className={field.hint}>Fractions of a share are allowed. {feeText(fee)}</p>
            </div>
          )}
          {continuous && <FillsAt mic={held?.mic} closes={closes} />}
        </>
      )}

      <Submit className="w-full" pendingText="Sending order…">{side === "BUY" ? "Place buy order" : "Place sell order"}</Submit>
      <Result state={state} />
      <p className="text-[13px] text-muted">
        You choose what and how much. The price is the first official market close after you submit, so nobody can
        trade on prices they already know.{continuous && " The trade appears about an hour after that close."}
      </p>
    </form>
  );
}

/** The initial portfolio: up to the holdings limit, each with a weight of the starting capital. */
export function InitialPortfolioForm({ securities, maxHoldings, capital }: { securities: SecOption[]; maxHoldings: number; capital: number }) {
  const [state, run] = useActionState(submitInitialPortfolio, null);
  const [rows, setRows] = useState([{ k: 1, id: "", w: "" }]);
  const total = useMemo(() => rows.reduce((s, r) => s + (Number(r.w) || 0), 0), [rows]);
  const over = total > 100.0001;
  const chosen = new Set(rows.map((r) => r.id));

  return (
    <form action={run} className="space-y-4">
      <div className="space-y-2">
        <div className="grid grid-cols-[1fr_96px_36px] gap-2 text-[13px] font-medium text-ink-2">
          <span>Security</span><span>Weight %</span><span className="sr-only">Remove</span>
        </div>
        {rows.map((r, i) => (
          <div key={r.k} className="grid grid-cols-[1fr_96px_36px] items-center gap-2">
            <select name="security" aria-label={`Security ${i + 1}`} value={r.id} required
              onChange={(e) => setRows(rows.map((x) => (x.k === r.k ? { ...x, id: e.target.value } : x)))} className={field.input}>
              <option value="" disabled>Choose…</option>
              {securities.map((s) => (
                <option key={s.id} value={s.id} disabled={chosen.has(s.id) && s.id !== r.id}>{s.name} · {s.id}</option>
              ))}
            </select>
            <input name="weight" aria-label={`Weight ${i + 1} in percent`} inputMode="decimal" value={r.w} required placeholder="10"
              onChange={(e) => setRows(rows.map((x) => (x.k === r.k ? { ...x, w: e.target.value } : x)))} className={field.input + " text-right"} />
            <button type="button" aria-label={`Remove row ${i + 1}`} disabled={rows.length === 1}
              onClick={() => setRows(rows.filter((x) => x.k !== r.k))} className={btn.ghost + " h-10 px-0"}>
              <Trash2 aria-hidden className="size-4" />
            </button>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button type="button" className={btn.small} disabled={rows.length >= maxHoldings}
          onClick={() => setRows([...rows, { k: Date.now(), id: "", w: "" }])}>
          <Plus aria-hidden className="size-4" /> Add security
        </button>
        <p className={cx("num text-sm font-semibold", over ? "text-warn" : "text-ink")} aria-live="polite">
          Total {total.toFixed(2)}% · {usd((capital * Math.min(total, 100)) / 100, { decimals: 0 })} invested
        </p>
      </div>
      {over && <p className="text-sm text-warn">Weights add up to more than 100%.</p>}
      <p className="text-[13px] text-muted">Up to {maxHoldings} securities. Anything below 100% stays in cash.</p>
      <Submit className="w-full" pendingText="Submitting…">Submit initial portfolio</Submit>
      <Result state={state} />
    </form>
  );
}
