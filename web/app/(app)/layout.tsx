import Link from "next/link";
import { redirect } from "next/navigation";
import { LogOut } from "lucide-react";
import { getCompetitions, getCurrent, getUser } from "@/lib/data";
import { logout } from "@/lib/actions";
import { SideNav, TabBar } from "@/components/nav";
import { CompetitionPicker } from "@/components/competition-picker";
import { Badge, btn } from "@/components/ui";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await getUser();
  if (!user) redirect("/login");
  const [comps, current] = await Promise.all([getCompetitions(), getCurrent()]);
  if (!current) redirect("/join");

  const name = current.participant?.display_name ?? user.email?.split("@")[0] ?? "";
  const demo = current.dataset === "SYNTHETIC";

  return (
    <div className="min-h-dvh lg:pl-60">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-60 flex-col border-r border-line bg-surface px-3 py-5 lg:flex">
        <Link href="/dashboard" className="mb-6 block px-3">
          <span className="block text-[15px] leading-tight font-bold text-ink">Fudan EMF</span>
          <span className="block text-[13px] leading-tight text-muted">Global Investment Challenge</span>
        </Link>
        <SideNav isAdmin={current.isAdmin} />
        <div className="mt-auto border-t border-line px-3 pt-4">
          <p className="truncate text-sm font-semibold text-ink">{name}</p>
          <p className="truncate text-[13px] text-muted">{user.email}</p>
          <form action={logout} className="mt-3">
            <button type="submit" className={btn.ghost + " -ml-3"}>
              <LogOut aria-hidden className="size-4" /> Log out
            </button>
          </form>
        </div>
      </aside>

      <header className="sticky top-0 z-10 border-b border-line bg-bg/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-3 px-4 sm:px-6">
          <Link href="/dashboard" className="hidden shrink-0 text-[15px] font-bold text-ink sm:block lg:hidden">Fudan EMF</Link>
          <div className="flex min-w-0 flex-1 items-center gap-2 lg:flex-none">
            <CompetitionPicker current={current.id} options={comps.map((c) => ({ id: c.id, name: c.name }))} />
          </div>
          {demo && <span className="hidden sm:block"><Badge tone="warn">Demo · synthetic data</Badge></span>}
          <span className="ml-auto hidden text-sm text-muted sm:block">{name}</span>
        </div>
        {demo && (
          <p className="bg-warn-soft px-4 py-1.5 text-center text-xs font-semibold text-warn sm:hidden">
            Demo · synthetic data, not real prices
          </p>
        )}
      </header>

      <main className="mx-auto max-w-6xl px-4 pt-5 pb-28 sm:px-6 lg:pb-12">
        {current.participant?.status === "PENDING" && (
          <p role="status" className="mb-5 rounded-[var(--radius-card)] bg-info-soft px-4 py-3 text-sm text-accent-ink">
            <strong className="font-semibold">Waiting for approval.</strong> An organizer will approve your request to join;
            your USD 1,000,000 starting capital is credited then.
          </p>
        )}
        {children}
      </main>
      <TabBar isAdmin={current.isAdmin} />
    </div>
  );
}
