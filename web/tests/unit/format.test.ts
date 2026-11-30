import { describe, expect, it } from "vitest";
import { beijing, beijingDate, day, direction, NA, pct, ratio, shares, signedPct, signedUsd, until, usd, utc } from "@/lib/format";

describe("money and percentages", () => {
  it("formats USD with two decimals and a real minus sign", () => {
    expect(usd("1026193.38")).toBe("$1,026,193.38");
    expect(usd(-3.2)).toBe("−$3.20");
    expect(usd(1000000, { decimals: 0 })).toBe("$1,000,000");
  });
  it("always signs a change", () => {
    expect(signedPct(0.0262)).toBe("+2.62%");
    expect(signedPct("-0.0482")).toBe("−4.82%");
    expect(signedPct(0)).toBe("0.00%");
    expect(signedPct(0.00001)).toBe("0.00%"); // rounds to zero: no sign
    expect(signedUsd(26193.38)).toBe("+$26,193.38");
    expect(signedUsd(-5)).toBe("−$5.00");
  });
  it("shows n/a for missing statistics", () => {
    for (const v of [null, undefined, "", "abc"]) {
      expect(usd(v as never)).toBe(NA);
      expect(pct(v as never)).toBe(NA);
      expect(ratio(v as never)).toBe(NA);
      expect(signedPct(v as never)).toBe(NA);
    }
  });
  it("gives the direction used for gain/loss colours", () => {
    expect(direction(0.01)).toBe("up");
    expect(direction("-0.5")).toBe("down");
    expect(direction(0)).toBe("flat");
    expect(direction(null)).toBe("flat");
  });
  it("formats shares and ratios", () => {
    expect(shares("1844.24114713")).toBe("1,844.2411");
    expect(shares(1412)).toBe("1,412");
    expect(ratio(-0.873)).toBe("−0.87");
  });
});

describe("Beijing time", () => {
  it("converts UTC to Beijing across a date boundary", () => {
    expect(beijing("2026-02-01T23:30:00Z")).toBe("2 Feb 2026, 07:30 Beijing");
    expect(beijingDate("2026-04-05T16:00:00Z")).toBe("6 Apr 2026");
    expect(utc("2026-04-05T16:00:00Z")).toBe("5 Apr 2026, 16:00 UTC");
  });
  it("adds the weekday when asked", () => {
    expect(beijing("2026-04-05T16:00:00Z", { weekday: true })).toBe("Mon 6 Apr 2026, 00:00 Beijing");
  });
  it("reads exchange dates without shifting them", () => {
    expect(day("2026-04-30")).toBe("30 Apr 2026");
    expect(day("2026-04-30", { year: false })).toBe("30 Apr");
  });
  it("says how long until a moment", () => {
    const now = new Date("2026-03-20T01:00:00Z");
    expect(until("2026-03-20T01:30:00Z", now)).toBe("in 30 minutes");
    expect(until("2026-03-20T06:00:00Z", now)).toBe("in 5 hours");
    expect(until("2026-04-06T01:00:00Z", now)).toBe("in 17 days");
    expect(until("2026-03-19T01:00:00Z", now)).toBe("now");
  });
});

import { estimateFee } from "@/lib/fees";

describe("fee estimate (mirrors the engine: rounded up to the cent, capped)", () => {
  const rule = { bps: 5, cap: 10 };
  it("is 0.05% rounded up, never above $10", () => {
    expect(estimateFee(10000, rule)).toBe(5);
    expect(estimateFee(1001, rule)).toBe(0.51);
    expect(estimateFee(50000, rule)).toBe(10);
    expect(estimateFee(0, rule)).toBe(0);
  });
  it("has no cap when none is set, and no fee at 0 bps", () => {
    expect(estimateFee(50000, { bps: 5, cap: null })).toBe(25);
    expect(estimateFee(50000, { bps: 0, cap: 10 })).toBe(0);
  });
});

import { usdCompact } from "@/lib/format";

describe("compact market caps", () => {
  it("uses T, B and M with sensible precision", () => {
    expect(usdCompact(2_710_000_000_000)).toBe("$2.71T");
    expect(usdCompact(1_200_000_000)).toBe("$1.20B");
    expect(usdCompact(345_000_000)).toBe("$345M");
    expect(usdCompact(12_300_000_000)).toBe("$12.3B");
    expect(usdCompact(7_575)).toBe("$7.58K");
    expect(usdCompact(250_000)).toBe("$250K");
    expect(usdCompact(999)).toBe("$999");
    expect(usdCompact(null)).toBe("n/a");
  });
});
