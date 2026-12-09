import { describe, expect, it } from "vitest";
import { fmtDuration } from "@/lib/format";

describe("fmtDuration", () => {
  it("formats sub-hour delays", () => {
    expect(fmtDuration(45)).toBe("45 min");
  });
  it("formats hour + minutes", () => {
    expect(fmtDuration(85)).toBe("1 h 25 min");
  });
  it("formats whole hours", () => {
    expect(fmtDuration(120)).toBe("2 h");
  });
});