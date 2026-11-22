import Link from "next/link";
import { btn } from "@/components/ui";

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-4 text-center">
      <p className="num text-sm font-semibold text-accent">404</p>
      <h1 className="mt-2 text-2xl font-bold tracking-tight text-ink">This page doesn&apos;t exist</h1>
      <p className="mt-2 max-w-sm text-sm text-muted">The link may be old, or the page has moved.</p>
      <Link href="/dashboard" className={btn.primary + " mt-6"}>Go to the dashboard</Link>
    </div>
  );
}
