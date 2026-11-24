import { describe, expect, it } from "vitest";
import { DEFAULT_BENCHMARKS, benchName, parseBenchmarks, serializeBenchmarks } from "@/lib/benchmarks";

describe("benchmark choice", () => {
  it("defaults to S&P 500 and Nasdaq 100 when nothing is stored", () => {
    expect(parseBenchmarks(undefined)).toEqual(DEFAULT_BENCHMARKS);
    expect(DEFAULT_BENCHMARKS).toEqual(["S&P 500", "Nasdaq 100"]);
  });
  it("keeps several choices, in display order, and drops unknown names", () => {
    const v = serializeBenchmarks(["Hang Seng", "S&P 500", "Dow Jones"]);
    expect(v).toBe("S&P 500|Hang Seng");
    expect(parseBenchmarks(v)).toEqual(["S&P 500", "Hang Seng"]);
  });
  it("can show none at all", () => {
    expect(parseBenchmarks(serializeBenchmarks([]))).toEqual([]);
  });
  it("shows the index name without the word benchmark", () => {
    expect(benchName("MSCI World benchmark")).toBe("MSCI World");
  });
});
