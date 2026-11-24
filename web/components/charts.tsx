"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ColorType, CrosshairMode, LineSeries, LineStyle, createChart, type IChartApi, type ISeriesApi, type Time,
} from "lightweight-charts";
import { cx } from "@/components/ui";
import { day, signedPct, signedUsd, usd } from "@/lib/format";

export type Point = { date: string; value: number };
export type Line = { id: string; name: string; points: Point[]; emphasis?: "me" | "bench" | "class" | "other"; colour?: string };
export type BenchLine = { id: string; name: string; colour: string; points: Point[] };

const resolve = (c: string) => (c.startsWith("var(") ? css(c.slice(4, -1), "#9ca3af") : c);

function css(name: string, fallback: string) {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

/** Re-render when the system switches light/dark, so the chart picks up the new colours. */
function useScheme() {
  const [scheme, setScheme] = useState(0);
  useEffect(() => {
    const m = window.matchMedia("(prefers-color-scheme: dark)");
    const on = () => setScheme((s) => s + 1);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return scheme;
}

// Classmates: no blues (blue is "you") and no pure red/green (those mean gain/loss).
const OTHER_COLOURS = ["#8b5cf6", "#f59e0b", "#ec4899", "#14b8a6", "#a16207", "#d946ef", "#64748b", "#f97316"];

function baseChart(el: HTMLElement, height: number): IChartApi {
  return createChart(el, {
    height,
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: "transparent" },
      textColor: css("--muted", "#6b7280"),
      fontFamily: getComputedStyle(document.body).fontFamily,
      fontSize: 12,
      attributionLogo: false,
    },
    grid: { vertLines: { visible: false }, horzLines: { color: css("--line", "#e5e7eb") } },
    rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.15, bottom: 0.12 } },
    timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true, lockVisibleTimeRangeOnResize: true },
    crosshair: {
      mode: CrosshairMode.Magnet,
      vertLine: { color: css("--line-strong", "#d1d5db"), width: 1, style: LineStyle.Solid, labelVisible: false },
      horzLine: { visible: false, labelVisible: false },
    },
    handleScroll: false,
    handleScale: false,
    localization: { priceFormatter: (p: number) => (Math.abs(p) < 0.05 ? "0.0%" : `${p > 0 ? "+" : "−"}${Math.abs(p).toFixed(1)}%`) },
  });
}

const RANGES = [
  { id: "1W", days: 7 },
  { id: "1M", days: 31 },
  { id: "3M", days: 92 },
  { id: "All", days: Infinity },
] as const;

function sliceRange<T extends { date: string }>(pts: T[], days: number) {
  if (!Number.isFinite(days) || pts.length === 0) return pts;
  const last = new Date(pts[pts.length - 1].date).getTime();
  return pts.filter((p) => last - new Date(p.date).getTime() <= days * 86400000);
}

/**
 * The dashboard's headline: portfolio value and change since launch, with the value history
 * underneath. Scrubbing the chart (hover, or drag on a phone) shows the value on that day.
 */
export function PerformanceHero({ navs, benches, asOf, status }: {
  navs: { date: string; nav: number; ret: number }[];
  benches: BenchLine[];
  asOf: string | null;
  status: string | null;
}) {
  const box = useRef<HTMLDivElement>(null);
  const scheme = useScheme();
  const [range, setRange] = useState<(typeof RANGES)[number]["id"]>("All");
  const [hover, setHover] = useState<{ date: string; nav: number; ret: number } | null>(null);
  const last = navs[navs.length - 1];
  const shown = useMemo(() => sliceRange(navs, RANGES.find((r) => r.id === range)!.days), [navs, range]);

  useEffect(() => {
    if (!box.current || shown.length === 0) return;
    const chart = baseChart(box.current, 240);
    const up = shown[shown.length - 1].ret >= 0;
    const me = chart.addSeries(LineSeries, {
      color: up ? css("--gain", "#c81e1e") : css("--loss", "#15803d"), lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
      crosshairMarkerRadius: 4,
    });
    const first = shown[0].date;
    for (const b of benches) {
      const bs: ISeriesApi<"Line"> = chart.addSeries(LineSeries, {
        color: resolve(b.colour), lineWidth: 2, lineStyle: LineStyle.Dashed, priceLineVisible: false,
        lastValueVisible: false, crosshairMarkerVisible: false,
      });
      bs.setData(b.points.filter((p) => p.date >= first).map((p) => ({ time: p.date as Time, value: p.value * 100 })));
    }
    me.setData(shown.map((p) => ({ time: p.date as Time, value: p.ret * 100 })));
    chart.timeScale().fitContent();
    const byDate = new Map(shown.map((p) => [p.date, p]));
    chart.subscribeCrosshairMove((param) => {
      const t = param.time as string | undefined;
      setHover((t && byDate.get(t)) || null);
    });
    return () => chart.remove();
  }, [shown, benches, scheme]);

  if (!last) return null;
  const cur = hover ?? last;
  const benchOn = benches.flatMap((b) => {
    const v = b.points.find((p) => p.date === cur.date)?.value;
    return v === undefined ? [] : [{ name: b.name, value: v }];
  });
  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="text-[13px] text-muted">Portfolio value</p>
          <p className="num mt-0.5 text-[34px] leading-tight font-bold tracking-[-0.02em] text-ink sm:text-[44px]" aria-live="polite">
            {usd(cur.nav)}
          </p>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 text-sm">
            <span className={cx("num font-semibold", cur.ret > 0 && "text-gain", cur.ret < 0 && "text-loss", cur.ret === 0 && "text-muted")}>
              {signedUsd(cur.nav - cur.nav / (1 + cur.ret))} ({signedPct(cur.ret)})
            </span>
            <span className="text-muted">
              {hover ? `on ${day(hover.date)}` : "since launch"}
              {benchOn.map((b) => <span key={b.name}> · {b.name} <span className="num">{signedPct(b.value)}</span></span>)}
            </span>
          </p>
        </div>
        <div role="group" aria-label="Chart range" className="flex rounded-lg bg-neutral-soft p-0.5">
          {RANGES.map((r) => (
            <button key={r.id} type="button" onClick={() => setRange(r.id)} aria-pressed={range === r.id}
              className={cx("h-8 rounded-md px-3 text-[13px] font-semibold transition-colors duration-150",
                range === r.id ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink")}>
              {r.id}
            </button>
          ))}
        </div>
      </div>
      <div ref={box} className="mt-3 h-[240px] w-full touch-pan-y" role="img"
        aria-label={`Value history: ${signedPct(last.ret)} since launch${asOf ? `, as of ${day(asOf)}` : ""}`} />
      <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-muted">
        <span className="flex items-center gap-2"><i aria-hidden className={cx("h-0.5 w-4 rounded", last.ret >= 0 ? "bg-gain" : "bg-loss")} />You</span>
        {benches.map((b) => (
          <span key={b.id} className="flex items-center gap-2"><i aria-hidden className="h-0 w-4 border-t-2 border-dashed" style={{ borderColor: b.colour }} />{b.name}</span>
        ))}
        {asOf && <span className="ml-auto">Valued at the {day(asOf)} close{status === "PROVISIONAL" ? " · provisional" : ""}</span>}
      </div>
    </div>
  );
}

/** Everyone's return since launch on one chart; the viewer's own line is emphasised. */
export function ReturnsChart({ lines, height = 300 }: { lines: Line[]; height?: number }) {
  const box = useRef<HTMLDivElement>(null);
  const scheme = useScheme();
  const [hover, setHover] = useState<{ date: string; values: { name: string; value: number; colour: string }[] } | null>(null);

  const coloured = useMemo(() => {
    let i = 0;
    return lines.map((l) => ({
      ...l,
      colour: l.colour ?? (l.emphasis === "me" ? "var(--chart-me)" : l.emphasis === "bench" ? "var(--chart-bench)"
        : l.emphasis === "class" ? "var(--ink-2)" : OTHER_COLOURS[i++ % OTHER_COLOURS.length]),
    }));
  }, [lines]);

  useEffect(() => {
    if (!box.current) return;
    const chart = baseChart(box.current, height);
    const series = coloured.map((l) => {
      const colour = resolve(l.colour);
      const s = chart.addSeries(LineSeries, {
        color: colour, lineWidth: l.emphasis === "me" || l.emphasis === "class" ? 3 : 2,
        lineStyle: l.emphasis === "bench" ? LineStyle.Dashed : LineStyle.Solid,
        priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 3,
      });
      s.setData(l.points.map((p) => ({ time: p.date as Time, value: p.value * 100 })));
      return { s, l, colour };
    });
    chart.timeScale().fitContent();
    chart.subscribeCrosshairMove((param) => {
      if (!param.time) return setHover(null);
      const values = series.flatMap(({ s, l, colour }) => {
        const d = param.seriesData.get(s) as { value?: number } | undefined;
        return d?.value === undefined ? [] : [{ name: l.name, value: d.value / 100, colour }];
      }).sort((a, b) => b.value - a.value);
      setHover({ date: String(param.time), values });
    });
    return () => chart.remove();
  }, [coloured, height, scheme]);

  return (
    <div>
      <div className="mb-3 flex min-h-6 flex-wrap gap-x-4 gap-y-1.5 text-[13px]">
        {hover ? (
          <>
            <span className="font-semibold text-ink">{day(hover.date)}</span>
            {hover.values.map((v) => (
              <span key={v.name} className="flex items-center gap-1.5 text-ink-2">
                <i aria-hidden className="size-2 rounded-full" style={{ background: v.colour }} />
                {v.name} <span className="num">{signedPct(v.value)}</span>
              </span>
            ))}
          </>
        ) : (
          coloured.map((l) => (
            <span key={l.id} className={cx("flex items-center gap-1.5", l.emphasis === "me" || l.emphasis === "class" ? "font-semibold text-ink" : "text-muted")}>
              {l.emphasis === "bench"
                ? <i aria-hidden className="h-0 w-4 border-t-2 border-dashed" style={{ borderColor: l.colour }} />
                : <i aria-hidden className="h-0.5 w-4 rounded" style={{ background: l.colour }} />}
              {l.name}
            </span>
          ))
        )}
      </div>
      <div ref={box} style={{ height }} className="w-full touch-pan-y" role="img" aria-label={`Return since launch: ${lines.map((l) => l.name).join(", ")}`} />
    </div>
  );
}
