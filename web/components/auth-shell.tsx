import Link from "next/link";
import type { ReactNode } from "react";

/** The frame for login, sign-up and join: the name, one card, nothing else. */
export function AuthShell({ title, sub, children, footer }: { title: string; sub?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center px-4 py-10 sm:justify-center">
      <Link href="/" className="mb-8 text-center">
        <span className="block text-lg font-bold text-ink">Fudan EMF</span>
        <span className="block text-sm text-muted">Global Investment Challenge</span>
      </Link>
      <div className="w-full max-w-[400px] rounded-2xl bg-surface p-6 shadow-card ring-1 ring-line/60 sm:p-8">
        <h1 className="text-xl font-bold tracking-tight text-ink">{title}</h1>
        {sub && <p className="mt-1.5 text-sm text-muted">{sub}</p>}
        <div className="mt-6">{children}</div>
      </div>
      {footer && <div className="mt-6 text-center text-sm text-muted">{footer}</div>}
    </div>
  );
}
