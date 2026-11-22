// Trading-window state, always decided with the SERVER's clock (never the browser's).

export type WindowRow = { id: string; label: string; opens_at: string; closes_at: string; designated_date?: string | null };
export type WindowState = "open" | "upcoming" | "closed";

export function windowState(w: Pick<WindowRow, "opens_at" | "closes_at">, now: Date): WindowState {
  const t = now.getTime();
  if (t < new Date(w.opens_at).getTime()) return "upcoming";
  if (t < new Date(w.closes_at).getTime()) return "open";
  return "closed";
}

/** The window open right now, if any. */
export function openWindow<W extends WindowRow>(windows: W[], now: Date): W | null {
  return windows.find((w) => windowState(w, now) === "open") ?? null;
}

/** The next window that has not opened yet. */
export function nextWindow<W extends WindowRow>(windows: W[], now: Date): W | null {
  return [...windows]
    .filter((w) => windowState(w, now) === "upcoming")
    .sort((a, b) => new Date(a.opens_at).getTime() - new Date(b.opens_at).getTime())[0] ?? null;
}

/** Can students submit their initial portfolio? Only before the deadline. */
export function initialOpen(deadline: string | null | undefined, now: Date): boolean {
  return !!deadline && now.getTime() < new Date(deadline).getTime();
}
