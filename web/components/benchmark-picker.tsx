"use client";

import { useRef } from "react";
import { Check } from "lucide-react";
import { chooseBenchmarks } from "@/lib/actions";
import { benchColour } from "@/lib/benchmarks";
import { cx } from "@/components/ui";

/** Toggle chips: which market benchmarks to show (several at once). Remembered for this browser. */
export function BenchmarkPicker({ available, chosen }: { available: string[]; chosen: string[] }) {
  const form = useRef<HTMLFormElement>(null);
  if (available.length === 0) return null;
  return (
    <form ref={form} action={chooseBenchmarks}>
      <fieldset className="flex flex-wrap items-center gap-1.5">
        <legend className="sr-only">Benchmarks to compare with</legend>
        <span aria-hidden className="mr-1 text-[13px] text-muted">Compare with</span>
        {available.map((name) => {
          const on = chosen.includes(name);
          return (
            <label key={name}
              className={cx("relative inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full px-3 text-[13px] font-semibold ring-1 transition-colors duration-150",
                "has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent",
                on ? "bg-surface text-ink ring-line-strong" : "text-muted ring-line hover:text-ink")}>
              <input type="checkbox" name="benchmark" value={name} defaultChecked={on} className="sr-only"
                onChange={() => form.current?.requestSubmit()} />
              {on
                ? <Check aria-hidden className="size-3.5" style={{ color: benchColour(name) }} />
                : <i aria-hidden className="h-0 w-3 border-t-2 border-dashed" style={{ borderColor: benchColour(name) }} />}
              {name}
            </label>
          );
        })}
      </fieldset>
      <noscript><button type="submit">Update</button></noscript>
    </form>
  );
}
