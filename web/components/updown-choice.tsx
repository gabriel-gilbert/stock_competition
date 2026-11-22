"use client";

import { useEffect, useState, useTransition } from "react";
import { setUpDown } from "@/lib/actions";
import { UPDOWN_LABELS, type UpDown } from "@/lib/updown";
import { cx } from "@/components/ui";

/** Saves as soon as a choice is clicked; the page colours change immediately. */
export function UpDownChoice({ current }: { current: UpDown }) {
  const [value, setValue] = useState(current);
  const [saved, setSaved] = useState(false);
  const [pending, start] = useTransition();
  // Recolour the page at once, before the server confirms.
  useEffect(() => { document.documentElement.setAttribute("data-updown", value); }, [value]);

  function choose(k: UpDown) {
    setValue(k);
    setSaved(false);
    const fd = new FormData();
    fd.set("updown", k);
    start(async () => {
      await setUpDown(fd);
      setSaved(true);
    });
  }

  return (
    <fieldset className="space-y-2">
      <legend className="sr-only">Gain and loss colours</legend>
      {(Object.keys(UPDOWN_LABELS) as UpDown[]).map((k) => (
        <label key={k}
          className={cx("flex cursor-pointer items-center gap-3 rounded-xl p-3.5 ring-1 transition-colors duration-150",
            value === k ? "bg-accent-soft ring-accent" : "ring-line-strong hover:bg-surface-2")}>
          <input type="radio" name="updown" value={k} checked={value === k} onChange={() => choose(k)} className="size-4" />
          <span className="min-w-0 flex-1">
            <span className="block text-[15px] font-semibold text-ink">{UPDOWN_LABELS[k].title}</span>
            <span className="block text-[13px] text-muted">{UPDOWN_LABELS[k].detail}</span>
          </span>
          <span className="num flex flex-col items-end text-sm font-semibold" aria-hidden>
            <span style={{ color: k === "cn" ? "var(--red)" : "var(--green)" }}>+2.62%</span>
            <span style={{ color: k === "cn" ? "var(--green)" : "var(--red)" }}>−1.17%</span>
          </span>
        </label>
      ))}
      <p role="status" data-testid="updown-status" className="h-5 text-[13px] text-muted">
        {pending ? "Saving…" : saved ? "Saved." : ""}
      </p>
    </fieldset>
  );
}
