import Link from "next/link";
import type { ReactNode } from "react";
import { direction, signedPct, signedUsd } from "@/lib/format";

// The small shared vocabulary every page is built from. One button shape, one card, one badge,
// one table style, so the same thing always looks the same.

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function Card({ children, className, title, action, pad = true }: {
  children: ReactNode; className?: string; title?: ReactNode; action?: ReactNode; pad?: boolean;
}) {
  return (
    <section className={cx("min-w-0 rounded-[var(--radius-card)] bg-surface shadow-card ring-1 ring-line/60", className)}>
      {(title || action) && (
        <header className="flex min-h-12 items-center justify-between gap-3 px-5 pt-4 pb-1">
          {title && <h2 className="text-[15px] font-semibold text-ink">{title}</h2>}
          {action}
        </header>
      )}
      <div className={pad ? "px-5 pb-5 pt-2" : ""}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, children, sub }: { title: string; children?: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-bold tracking-tight text-ink">{title}</h1>
        {sub && <p className="mt-1 text-sm text-muted">{sub}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

/** A gain or loss: always a sign, coloured by the user's red/green convention. */
export function Change({ value, kind = "pct", className, decimals }: {
  value: number | string | null | undefined; kind?: "pct" | "usd"; className?: string; decimals?: number;
}) {
  const dir = direction(value);
  const text = kind === "pct" ? signedPct(value, decimals) : signedUsd(value, decimals);
  return (
    <span
      data-dir={dir}
      className={cx("num whitespace-nowrap font-medium", dir === "up" && "text-gain", dir === "down" && "text-loss",
        dir === "flat" && "text-muted", className)}
    >
      {text}
    </span>
  );
}

export function Kpi({ label, value, sub, className }: { label: string; value: ReactNode; sub?: ReactNode; className?: string }) {
  return (
    <div className={cx("rounded-[var(--radius-card)] bg-surface p-4 shadow-card ring-1 ring-line/60 sm:p-5", className)}>
      <div className="text-[13px] text-muted">{label}</div>
      <div className="num mt-1.5 text-[22px] font-bold tracking-tight text-ink sm:text-[26px]">{value}</div>
      {sub && <div className="mt-0.5 text-[13px] text-muted">{sub}</div>}
    </div>
  );
}

type Tone = "neutral" | "info" | "accent" | "warn" | "gain" | "loss";
const TONES: Record<Tone, string> = {
  neutral: "bg-neutral-soft text-ink-2",
  info: "bg-info-soft text-accent-ink",
  accent: "bg-accent text-on-accent",
  warn: "bg-warn-soft text-warn",
  gain: "bg-gain-soft text-gain",
  loss: "bg-loss-soft text-loss",
};

export function Badge({ children, tone = "neutral", className }: { children: ReactNode; tone?: Tone; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap", TONES[tone], className)}>
      {children}
    </span>
  );
}

const ORDER_TONE: Record<string, Tone> = { ACCEPTED: "info", EXECUTED: "neutral", REJECTED: "warn", CANCELLED: "neutral", PENDING: "info" };
const ORDER_LABEL: Record<string, string> = {
  ACCEPTED: "Waiting for close", EXECUTED: "Executed", REJECTED: "Rejected", CANCELLED: "Cancelled", PENDING: "Pending",
};
export function OrderStatus({ status }: { status: string }) {
  return <Badge tone={ORDER_TONE[status] ?? "neutral"}>{ORDER_LABEL[status] ?? status}</Badge>;
}

export const btn = {
  primary:
    "inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-accent px-4 text-sm font-semibold text-on-accent transition-colors duration-150 hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50",
  secondary:
    "inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-surface px-4 text-sm font-semibold text-ink ring-1 ring-line-strong transition-colors duration-150 hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-50",
  ghost:
    "inline-flex h-9 items-center justify-center gap-1.5 rounded-lg px-3 text-sm font-medium text-ink-2 transition-colors duration-150 hover:bg-neutral-soft disabled:opacity-50",
  small:
    "inline-flex h-8 items-center justify-center gap-1.5 rounded-md bg-surface px-3 text-[13px] font-semibold text-ink ring-1 ring-line-strong transition-colors duration-150 hover:bg-surface-2 disabled:opacity-50",
};

export const field = {
  label: "mb-1.5 block text-[13px] font-medium text-ink-2",
  input:
    "h-10 w-full rounded-lg bg-surface px-3 text-[15px] text-ink ring-1 ring-line-strong transition-shadow duration-150 placeholder:text-muted focus:outline-none focus:ring-2 focus:ring-accent disabled:bg-surface-2 disabled:text-muted",
  hint: "mt-1.5 text-[13px] text-muted",
};

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: ReactNode; children: ReactNode; htmlFor?: string }) {
  return (
    <div>
      <label htmlFor={htmlFor} className={field.label}>{label}</label>
      {children}
      {hint && <p className={field.hint}>{hint}</p>}
    </div>
  );
}

/** A table that scrolls sideways inside its card on a phone instead of breaking the page. */
export function Table({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className="-mx-5 overflow-x-auto px-5">
      <table className={cx("w-full border-collapse text-sm", className?.includes("min-w-") ? className : cx("min-w-[560px]", className))}>{children}</table>
    </div>
  );
}
export const th = "border-b border-line py-2.5 pr-4 text-left text-[13px] font-medium text-muted last:pr-0";
export const thr = th + " text-right";
export const td = "border-b border-line/70 py-3 pr-4 align-middle last:pr-0";
export const tdr = td + " num text-right";

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-4 py-10 text-center">
      <p className="text-[15px] font-semibold text-ink">{title}</p>
      {children && <div className="mt-1.5 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Notice({ tone = "info", children, title }: { tone?: "info" | "warn"; children: ReactNode; title?: string }) {
  return (
    <div role={tone === "warn" ? "alert" : "status"}
      className={cx("rounded-[var(--radius-card)] px-4 py-3 text-sm", tone === "warn" ? "bg-warn-soft text-warn" : "bg-info-soft text-accent-ink")}>
      {title && <p className="font-semibold">{title}</p>}
      <div className={title ? "mt-0.5" : ""}>{children}</div>
    </div>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return <Link href={href} className="font-medium text-accent hover:underline">{children}</Link>;
}
