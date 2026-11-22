import { describe, expect, it } from "vitest";
import { colourFor, parseUpDown } from "@/lib/updown";

describe("gain/loss colour convention", () => {
  it("China: red means up, green means down", () => {
    expect(colourFor("up", "cn")).toBe("red");
    expect(colourFor("down", "cn")).toBe("green");
  });
  it("West: green means up, red means down", () => {
    expect(colourFor("up", "west")).toBe("green");
    expect(colourFor("down", "west")).toBe("red");
  });
  it("no change is neutral in both", () => {
    expect(colourFor("flat", "cn")).toBe("neutral");
    expect(colourFor("flat", "west")).toBe("neutral");
  });
  it("falls back to the default for unknown cookie values", () => {
    expect(parseUpDown("west")).toBe("west");
    expect(parseUpDown("cn")).toBe("cn");
    expect(parseUpDown("<script>")).toBe("cn");
    expect(parseUpDown(undefined)).toBe("cn");
  });
});
