import type { Slice } from "@/lib/gains";
import { pct, usd } from "@/lib/format";

const fill = (t: Slice["tone"]) => (typeof t === "number" ? `var(--pie-${t + 1})` : `var(--pie-${t})`);
const ink = (t: Slice["tone"]) => (typeof t === "number" ? `var(--pie-text-${t + 1})` : `var(--pie-text-${t})`);

const R = 96, C = 100;

/** Each slice's path and label position, clockwise from 12 o'clock. */
function layout(slices: Slice[], total: number) {
  const out = [];
  let a0 = -Math.PI / 2;
  for (const s of slices) {
    const share = s.value / total;
    const a1 = a0 + share * 2 * Math.PI;
    const mid = (a0 + a1) / 2;
    const p = (a: number) => `${(C + R * Math.cos(a)).toFixed(2)} ${(C + R * Math.sin(a)).toFixed(2)}`;
    const d = share >= 0.9999
      ? `M ${C - R} ${C} a ${R} ${R} 0 1 0 ${2 * R} 0 a ${R} ${R} 0 1 0 ${-2 * R} 0 Z`
      : `M ${C} ${C} L ${p(a0)} A ${R} ${R} 0 ${share > 0.5 ? 1 : 0} 1 ${p(a1)} Z`;
    const label = share >= 0.06 ? { x: C + R * 0.62 * Math.cos(mid), y: C + R * 0.62 * Math.sin(mid) } : null;
    out.push({ s, share, d, label });
    a0 = a1;
  }
  return out;
}

/** Portfolio as a pie: each slice is a holding (4 largest, then "Other"), plus cash. The ticker is printed
 *  inside each slice big enough to hold it; the legend underneath lists every slice with its weight. */
export function PortfolioPie({ slices }: { slices: Slice[] }) {
  const total = slices.reduce((s, x) => s + x.value, 0);
  if (total <= 0) return null;
  const parts = layout(slices, total);
  return (
    <figure className="m-0">
      <svg viewBox="0 0 200 200" role="img" className="mx-auto block w-full max-w-[220px]"
        aria-label={`Portfolio: ${parts.map((x) => `${x.s.label} ${pct(x.share, 0)}`).join(", ")}`}>
        {parts.map(({ s, share, d, label }) => (
          <g key={s.key}>
            <path d={d} fill={fill(s.tone)} stroke="var(--surface)" strokeWidth={2} strokeLinejoin="round">
              <title>{`${s.label} · ${s.name} · ${pct(share, 1)} · ${usd(s.value, { decimals: 0 })}`}</title>
            </path>
            {label && (
              <text x={label.x} y={label.y} textAnchor="middle" dominantBaseline="central" fill={ink(s.tone)}
                className="pointer-events-none text-[11px] font-semibold" style={{ fontSize: share < 0.1 ? 9 : 11 }}>
                {s.label.length > 7 ? s.label.slice(0, 6) + "…" : s.label}
              </text>
            )}
          </g>
        ))}
      </svg>
      <figcaption className="sr-only">Share of each holding and of cash in the portfolio value</figcaption>
      <ul className="mt-4 space-y-1.5 text-[13px]" data-testid="pie-legend">
        {parts.map(({ s, share }) => (
          <li key={s.key} className="flex items-center gap-2">
            <i aria-hidden className="size-2.5 shrink-0 rounded-sm" style={{ background: fill(s.tone) }} />
            <span className="font-semibold text-ink">{s.label}</span>
            <span className="min-w-0 flex-1 truncate text-muted">{s.name}</span>
            <span className="num text-ink-2">{pct(share, 1)}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
