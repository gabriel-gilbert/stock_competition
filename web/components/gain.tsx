"use client";

import { createContext, useContext, useState, type ReactNode } from "react";
import { Change, cx } from "@/components/ui";

// "Since purchase" figures switch between % and USD with one click, for the whole table at once.
type Mode = "pct" | "usd";
const GainMode = createContext<{ mode: Mode; toggle: () => void }>({ mode: "pct", toggle: () => {} });

export function GainProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<Mode>("pct");
  return <GainMode.Provider value={{ mode, toggle: () => setMode((m) => (m === "pct" ? "usd" : "pct")) }}>{children}</GainMode.Provider>;
}

/** Column header: also switches. */
export function GainHeader({ className }: { className?: string }) {
  const { mode, toggle } = useContext(GainMode);
  return (
    <button type="button" onClick={toggle} className={cx("cursor-pointer whitespace-nowrap hover:text-ink", className)}
      title={mode === "pct" ? "Show in dollars" : "Show in percent"}>
      Since purchase <span aria-hidden className="text-accent">{mode === "pct" ? "%" : "$"}</span>
    </button>
  );
}

/** One holding's gain since purchase; click to switch % / $. */
export function GainValue({ gain, label, className }: {
  gain: { usd: number; pct: number } | null; label?: string; className?: string;
}) {
  const { mode, toggle } = useContext(GainMode);
  if (!gain) return <span className="text-muted">—</span>;
  return (
    <button type="button" onClick={toggle} data-testid="gain" data-mode={mode}
      aria-label={`${label ?? "Gain since purchase"}: ${mode === "pct" ? "show in dollars" : "show in percent"}`}
      className={cx("cursor-pointer rounded-md hover:underline focus-visible:outline-2 focus-visible:outline-accent", className)}>
      <Change value={mode === "pct" ? gain.pct : gain.usd} kind={mode} decimals={mode === "usd" ? 0 : 2} />
    </button>
  );
}
