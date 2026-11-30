import { describe, expect, it } from "vitest";
import { gainSincePurchase, pieSlices, ticker } from "@/lib/gains";

describe("gain since purchase", () => {
  it("is value minus cost, in dollars and percent", () => {
    expect(gainSincePurchase(110_000, 100_000)).toEqual({ usd: 10_000, pct: expect.closeTo(0.1, 12) });
    expect(gainSincePurchase("95000", "100000")).toEqual({ usd: -5_000, pct: expect.closeTo(-0.05, 12) });
  });
  it("is unknown without a cost", () => {
    expect(gainSincePurchase(100, undefined)).toBeNull();
    expect(gainSincePurchase(100, 0)).toBeNull();
    expect(gainSincePurchase(null, 100)).toBeNull();
  });
});

describe("pie slices", () => {
  const h = (id: string, value: number) => ({ id, label: id, name: id, value });
  it("keeps the 4 largest holdings, folds the rest into Other, then cash", () => {
    const s = pieSlices([h("A", 10), h("B", 50), h("C", 30), h("D", 20), h("E", 5), h("F", 1)], 7);
    expect(s.map((x) => x.label)).toEqual(["B", "C", "D", "A", "Other", "Cash"]);
    expect(s.map((x) => x.tone)).toEqual([0, 1, 2, 3, "other", "cash"]);
    expect(s[4].value).toBe(6);
    expect(s[4].name).toBe("2 more holdings");
  });
  it("a single extra holding is named; no cash slice when there is none", () => {
    const s = pieSlices([h("A", 4), h("B", 3), h("C", 2), h("D", 1), h("E", 1)], 0);
    expect(s.map((x) => x.label)).toEqual(["A", "B", "C", "D", "Other"]);
    expect(s[4].name).toBe("E");
  });
  it("never more than 6 slices, and empty holdings are left out", () => {
    expect(pieSlices(Array.from({ length: 20 }, (_, i) => h(`S${i}`, i)), 1).length).toBe(6);
    expect(pieSlices([h("A", 0)], 100).map((x) => x.label)).toEqual(["Cash"]);
  });
});

describe("tickers", () => {
  it("drops the exchange suffix or prefix", () => {
    expect(ticker("005930.KS", "XKRX:005930")).toBe("005930");
    expect(ticker("NVDA", "XNAS:NVDA")).toBe("NVDA");
    expect(ticker(null, "XNAS:NVDA")).toBe("NVDA");
  });
});
