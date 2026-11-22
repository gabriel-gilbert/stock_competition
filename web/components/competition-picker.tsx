"use client";

import { useRef } from "react";
import { ChevronDown } from "lucide-react";
import { chooseCompetition } from "@/lib/actions";

export function CompetitionPicker({ current, options }: { current: string; options: { id: string; name: string }[] }) {
  const form = useRef<HTMLFormElement>(null);
  if (options.length < 2) {
    return <span className="truncate text-sm font-semibold text-ink">{options[0]?.name}</span>;
  }
  return (
    <form ref={form} action={chooseCompetition} className="relative min-w-0">
      <label htmlFor="competition" className="sr-only">Competition</label>
      <select id="competition" name="competition" defaultValue={current}
        onChange={() => form.current?.requestSubmit()}
        className="h-9 max-w-full cursor-pointer appearance-none truncate rounded-lg bg-surface py-0 pr-9 pl-3 text-sm font-semibold text-ink ring-1 ring-line-strong hover:bg-surface-2 focus:outline-none focus:ring-2 focus:ring-accent">
        {options.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
      </select>
      <ChevronDown aria-hidden className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted" />
      <noscript><button type="submit">Switch</button></noscript>
    </form>
  );
}
