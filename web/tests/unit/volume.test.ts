import { describe, expect, it } from "vitest";
import { lowVolume } from "@/lib/volume";

describe("low volume (same rule as the database)", () => {
  it("refuses under the minimum, allows exactly the minimum and above", () => {
    expect(lowVolume({ avg_daily_value_usd: 999_999.99 }, 1_000_000)).toBe(true);
    expect(lowVolume({ avg_daily_value_usd: 1_000_000 }, 1_000_000)).toBe(false);
    expect(lowVolume({ avg_daily_value_usd: 50_000_000 }, "1000000")).toBe(false);
  });
  it("no figure means allowed; 0 switches the rule off", () => {
    expect(lowVolume({ avg_daily_value_usd: null }, 1_000_000)).toBe(false);
    expect(lowVolume(null, 1_000_000)).toBe(false);
    expect(lowVolume({ avg_daily_value_usd: 10 }, 0)).toBe(false);
    expect(lowVolume({ avg_daily_value_usd: 10 }, null)).toBe(false);
  });
});
