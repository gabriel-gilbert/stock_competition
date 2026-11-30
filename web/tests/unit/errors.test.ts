import { describe, expect, it } from "vitest";
import { plainError, plainReason } from "@/lib/errors";

describe("plain error messages", () => {
  it("keeps the database's own detail when there is one", () => {
    expect(plainReason("INSUFFICIENT_SHARES: you do not hold this security (short selling is not allowed)"))
      .toBe("You do not hold this security (short selling is not allowed)");
  });
  it("explains a bare code", () => {
    expect(plainError("INVALID_INVITE")).toMatch(/invite code is not valid/);
    expect(plainError("NOT_ADMIN: admin rights required")).toBe("Admin rights required.");
  });
  it("splits several reasons", () => {
    expect(plainReason("WINDOW_CLOSED: trading is only allowed during a trading window; INELIGIBLE_SECURITY"))
      .toBe("Trading is only allowed during a trading window. This security is not allowed in this competition.");
  });
  it("formats the numbers in cash, share and holdings refusals", () => {
    expect(plainReason("INSUFFICIENT_CASH: buys 100009999.00 exceed available 100843.44"))
      .toBe("You have $100,843.44 available, but your buys in this window would total $100,009,999.00.");
    expect(plainReason("INSUFFICIENT_SHARES: selling 1000000, holding 394"))
      .toBe("You hold 394 shares; your sell orders would sell 1,000,000.");
    expect(plainReason("MAX_HOLDINGS: would hold 11 securities (max 10)")).toBe("This would give you 11 holdings; the maximum is 10.");
    expect(plainReason("LOW_VOLUME: trades about USD 7,575 a day, the minimum is USD 1,000,000"))
      .toBe("This security trades only about $7,575 a day; you can only buy securities that trade at least $1,000,000 a day. You can still sell it.");
  });
  it("never returns an empty message", () => {
    expect(plainError("")).toMatch(/went wrong/);
    expect(plainReason(null)).toBe("");
  });
});
