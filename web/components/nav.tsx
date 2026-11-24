"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeftRight, BookOpen, CalendarDays, LayoutDashboard, Menu, PieChart, Search, Settings, ShieldCheck, Trophy, Users, X,
} from "lucide-react";
import { cx } from "@/components/ui";

const MAIN = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/portfolio", label: "Portfolio", icon: PieChart },
  { href: "/orders", label: "Orders", icon: ArrowLeftRight },
  { href: "/leaderboard", label: "Leaderboard", icon: Trophy },
  { href: "/class", label: "Class", icon: Users },
  { href: "/securities", label: "Securities", icon: Search },
  { href: "/schedule", label: "Schedule", icon: CalendarDays },
  { href: "/rules", label: "Rules", icon: BookOpen },
];
const SETTINGS = { href: "/settings", label: "Settings", icon: Settings };
const ADMIN = { href: "/admin", label: "Organizer", icon: ShieldCheck };

function active(path: string, href: string) {
  return path === href || path.startsWith(href + "/");
}

export function SideNav({ isAdmin }: { isAdmin: boolean }) {
  const path = usePathname();
  const items = [...MAIN, SETTINGS, ...(isAdmin ? [ADMIN] : [])];
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {items.map(({ href, label, icon: Icon }) => {
        const on = active(path, href);
        return (
          <Link key={href} href={href} aria-current={on ? "page" : undefined}
            className={cx("flex h-10 items-center gap-3 rounded-lg px-3 text-[14px] font-medium transition-colors duration-150",
              on ? "bg-accent-soft text-accent-ink" : "text-ink-2 hover:bg-neutral-soft")}>
            <Icon aria-hidden className={cx("size-[18px]", on ? "text-accent" : "text-muted")} strokeWidth={2} />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

/** Phone: the four everyday pages as a bottom tab bar, everything else behind "More". */
export function TabBar({ isAdmin }: { isAdmin: boolean }) {
  const path = usePathname();
  // The menu belongs to the page it was opened on, so navigating closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === path;
  const setOpen = (v: boolean | ((o: boolean) => boolean)) => setOpenOn((typeof v === "function" ? v(open) : v) ? path : null);
  const sheet = useRef<HTMLDivElement>(null);
  const tabs = MAIN.slice(0, 4);
  const more = [...MAIN.slice(4), SETTINGS, ...(isAdmin ? [ADMIN] : [])];
  const moreActive = more.some((m) => active(path, m.href));

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpenOn(null);
    window.addEventListener("keydown", onKey);
    sheet.current?.querySelector("a")?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      {open && (
        <div className="fixed inset-0 z-40 bg-black/30 lg:hidden" onClick={() => setOpen(false)} aria-hidden />
      )}
      {open && (
        <div ref={sheet} id="more-menu" role="dialog" aria-label="More pages"
          className="fixed inset-x-2 bottom-[calc(64px+env(safe-area-inset-bottom)+8px)] z-50 rounded-2xl bg-surface p-2 shadow-pop ring-1 ring-line lg:hidden">
          {more.map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href} aria-current={active(path, href) ? "page" : undefined}
              className={cx("flex h-12 items-center gap-3 rounded-xl px-3 text-[15px] font-medium",
                active(path, href) ? "bg-accent-soft text-accent-ink" : "text-ink")}>
              <Icon aria-hidden className="size-5 text-muted" />
              {label}
            </Link>
          ))}
        </div>
      )}
      <nav aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden">
        <div className="grid h-16 grid-cols-5">
          {tabs.map(({ href, label, icon: Icon }) => {
            const on = active(path, href);
            return (
              <Link key={href} href={href} aria-current={on ? "page" : undefined}
                className={cx("flex flex-col items-center justify-center gap-1 text-[11px] font-medium", on ? "text-accent" : "text-muted")}>
                <Icon aria-hidden className="size-[22px]" strokeWidth={on ? 2.25 : 1.75} />
                {label}
              </Link>
            );
          })}
          <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-controls="more-menu"
            className={cx("flex flex-col items-center justify-center gap-1 text-[11px] font-medium", open || moreActive ? "text-accent" : "text-muted")}>
            {open ? <X aria-hidden className="size-[22px]" /> : <Menu aria-hidden className="size-[22px]" />}
            More
          </button>
        </div>
      </nav>
    </>
  );
}
