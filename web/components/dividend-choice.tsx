"use client";

import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { setDividendChoice } from "@/lib/actions";
import { cx } from "@/components/ui";

const MODES = [{ id: "REINVEST", label: "Reinvest" }, { id: "CASH", label: "Cash" }] as const;

function Buttons({ mode, name }: { mode: string; name: string }) {
  const { pending, data } = useFormStatus();
  const shown = pending ? String(data?.get("mode") ?? mode) : mode;  // switch at once, confirm on reload
  return (
    <div role="group" aria-label={`Dividends of ${name}`} className="inline-flex rounded-lg bg-neutral-soft p-0.5">
      {MODES.map((m) => (
        <button key={m.id} type="submit" name="mode" value={m.id} aria-pressed={shown === m.id}
          disabled={pending || shown === m.id}
          className={cx("h-7 rounded-md px-2.5 text-[12px] font-semibold transition-colors duration-150 disabled:cursor-default",
            shown === m.id ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink")}>
          {m.label}
        </button>
      ))}
    </div>
  );
}

/** Per holding: what happens to its next dividends. Applies to dividends whose ex-date close is after the change. */
export function DividendChoice({ securityId, name, mode }: { securityId: string; name: string; mode: string }) {
  const [state, run] = useActionState(setDividendChoice, null);
  return (
    <form action={run} data-testid={`dividend-${securityId}`}>
      <input type="hidden" name="security" value={securityId} />
      <Buttons mode={state?.ok && state.message ? state.message : mode} name={name} />
      {state && !state.ok && <p role="alert" className="mt-1 text-[12px] text-warn">{state.message}</p>}
    </form>
  );
}
