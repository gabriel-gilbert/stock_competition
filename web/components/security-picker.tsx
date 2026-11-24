"use client";

import { useEffect, useId, useRef, useState, useTransition } from "react";
import { Loader2, Search, X } from "lucide-react";
import { findSecurities, type SecurityOption } from "@/lib/actions";
import { cx, field } from "@/components/ui";
import { price } from "@/lib/format";

/**
 * Search box for the ~30,000 securities in the catalog (an accessible combobox):
 * type a name or symbol, arrow keys to move, Enter to choose, Escape to close.
 * The chosen security's id is submitted in a hidden input called `name`.
 */
export function SecurityPicker({ name, id, label, initial = null, exclude = [], onChange, required = true }: {
  name: string; id: string; label: string; initial?: SecurityOption | null; exclude?: string[];
  onChange?: (s: SecurityOption | null) => void; required?: boolean;
}) {
  const [chosen, setChosen] = useState<SecurityOption | null>(initial);
  const [text, setText] = useState(initial ? `${initial.name} · ${initial.symbol}` : "");
  const [results, setResults] = useState<SecurityOption[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pending, start] = useTransition();
  const listId = useId();
  const box = useRef<HTMLDivElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const shown = results.filter((r) => !exclude.includes(r.id) || r.id === chosen?.id);

  // Close when clicking outside.
  useEffect(() => {
    const onDown = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  function search(q: string) {
    setText(q);
    if (chosen) { setChosen(null); onChange?.(null); }
    if (timer.current) clearTimeout(timer.current);
    if (!q.trim()) { setResults([]); setOpen(false); return; }
    timer.current = setTimeout(() => start(async () => {
      const r = await findSecurities(q);
      setResults(r);
      setActive(0);
      setOpen(true);
    }), 250);
  }

  function choose(s: SecurityOption) {
    setChosen(s);
    setText(`${s.name} · ${s.symbol}`);
    setOpen(false);
    onChange?.(s);
  }

  function onKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setActive((a) => Math.min(a + 1, shown.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter" && open && shown[active]) { e.preventDefault(); choose(shown[active]); }
    else if (e.key === "Escape") setOpen(false);
  }

  return (
    <div ref={box} className="relative">
      <label htmlFor={id} className={field.label}>{label}</label>
      <div className="relative">
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
        <input id={id} type="text" role="combobox" aria-expanded={open} aria-controls={listId} aria-autocomplete="list"
          aria-activedescendant={open && shown[active] ? `${listId}-${active}` : undefined}
          value={text} onChange={(e) => search(e.target.value)} onKeyDown={onKey} onFocus={() => results.length && !chosen && setOpen(true)}
          placeholder="Search a company, ETF or symbol" autoComplete="off" spellCheck={false}
          className={field.input + " pr-9 pl-9"} />
        {pending ? <Loader2 aria-hidden className="absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin text-muted" />
          : text && (
            <button type="button" aria-label="Clear" onClick={() => { search(""); }}
              className="absolute top-1/2 right-2 grid size-6 -translate-y-1/2 place-items-center rounded text-muted hover:text-ink">
              <X aria-hidden className="size-4" />
            </button>
          )}
      </div>
      <input type="hidden" name={name} value={chosen?.id ?? ""} required={required} />
      {chosen && (
        <p className="mt-1.5 text-[13px] text-muted">
          {chosen.exchange} · {chosen.currency}
          {chosen.lastPrice !== null && <> · last price {price(chosen.lastPrice, chosen.priceCurrency ?? chosen.currency)}</>}
        </p>
      )}
      {open && (
        <ul id={listId} role="listbox" aria-label={`${label} results`}
          className="absolute inset-x-0 top-full z-30 mt-1 max-h-80 overflow-y-auto rounded-xl bg-surface p-1 shadow-pop ring-1 ring-line">
          {shown.length === 0 ? (
            <li className="px-3 py-3 text-sm text-muted" role="option" aria-selected={false} aria-disabled>
              No tradable security matches. Missing one? Request it on the Securities page.
            </li>
          ) : shown.map((s, i) => (
            <li key={s.id} id={`${listId}-${i}`} role="option" aria-selected={i === active}
              onMouseDown={(e) => { e.preventDefault(); choose(s); }} onMouseEnter={() => setActive(i)}
              className={cx("flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2",
                i === active ? "bg-accent-soft" : "")}>
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold text-ink">{s.name}</span>
                <span className="block truncate text-[12px] text-muted">{s.symbol} · {s.exchange}</span>
              </span>
              {s.lastPrice !== null && (
                <span className="num shrink-0 text-[13px] text-ink-2">{price(s.lastPrice, s.priceCurrency ?? s.currency)}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
