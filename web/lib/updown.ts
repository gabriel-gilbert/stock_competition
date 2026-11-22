// Which colour means "went up"? A per-user choice, stored in a cookie so the server renders
// the right colours immediately (no flash). The + / − sign is always shown as well.

export const UPDOWN_COOKIE = "updown";
export type UpDown = "cn" | "west";
export const DEFAULT_UPDOWN: UpDown = "cn";

export function parseUpDown(v: string | undefined | null): UpDown {
  return v === "west" ? "west" : v === "cn" ? "cn" : DEFAULT_UPDOWN;
}

/** The colour family a gain or loss is drawn in, for a given convention. */
export function colourFor(dir: "up" | "down" | "flat", convention: UpDown): "red" | "green" | "neutral" {
  if (dir === "flat") return "neutral";
  const upIsRed = convention === "cn";
  return (dir === "up") === upIsRed ? "red" : "green";
}

export const UPDOWN_LABELS: Record<UpDown, { title: string; detail: string }> = {
  cn: { title: "Red = up", detail: "As in Chinese markets: rising prices are red, falling prices green." },
  west: { title: "Green = up", detail: "As in US and European markets: rising prices are green, falling prices red." },
};
