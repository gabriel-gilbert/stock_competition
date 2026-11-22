import { describe, expect, it } from "vitest";
import { initialOpen, nextWindow, openWindow, windowState } from "@/lib/windows";

const w = (label: string, opens: string, closes: string) => ({ id: label, label, opens_at: opens, closes_at: closes });
const feb = w("2026-02", "2026-02-01T16:00:00Z", "2026-02-03T00:00:00Z");
const mar = w("2026-03", "2026-03-01T16:00:00Z", "2026-03-03T00:00:00Z");

describe("trading windows", () => {
  it("is upcoming before, open during, closed after", () => {
    expect(windowState(feb, new Date("2026-02-01T15:59:59Z"))).toBe("upcoming");
    expect(windowState(feb, new Date("2026-02-01T16:00:00Z"))).toBe("open");
    expect(windowState(feb, new Date("2026-02-02T23:59:59Z"))).toBe("open");
    expect(windowState(feb, new Date("2026-02-03T00:00:00Z"))).toBe("closed"); // closing time is exclusive, like the database
  });
  it("finds the open and the next window", () => {
    const now = new Date("2026-02-15T00:00:00Z");
    expect(openWindow([feb, mar], now)).toBeNull();
    expect(nextWindow([mar, feb], now)?.label).toBe("2026-03");
    expect(openWindow([feb, mar], new Date("2026-03-02T00:00:00Z"))?.label).toBe("2026-03");
    expect(nextWindow([feb, mar], new Date("2026-05-01T00:00:00Z"))).toBeNull();
  });
  it("allows the initial portfolio only before the deadline", () => {
    expect(initialOpen("2026-01-04T23:00:00Z", new Date("2026-01-04T22:59:00Z"))).toBe(true);
    expect(initialOpen("2026-01-04T23:00:00Z", new Date("2026-01-04T23:00:00Z"))).toBe(false);
    expect(initialOpen(null, new Date())).toBe(false);
  });
});
