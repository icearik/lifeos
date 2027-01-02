import { describe, it, expect } from "vitest";
import { money, previousMonth, validMonth, monthLabel } from "./format";
describe("financial display", () => {
  it("does not confuse missing evidence and zero", () => {
    expect(money(null)).toBe("—");
    expect(money("0.00")).toBe("$0.00");
  });
  it("preserves NUMERIC precision and signs", () => {
    expect(money("9999999999999999.99")).toBe("$9,999,999,999,999,999.99");
    expect(money("-23.4")).toBe("−$23.40");
    expect(money("NaN")).toBe("—");
  });
  it("handles year boundary and invalid months", () => {
    expect(previousMonth("2026-01")).toBe("2025-12");
    expect(previousMonth("2026-12")).toBe("2026-11");
    expect(previousMonth("0001-01")).toBe("");
    expect(validMonth("2026-13")).toBe(false);
    expect(validMonth("0000-01")).toBe(false);
    expect(monthLabel("2026-01")).toBe("January 2026");
  });
});
