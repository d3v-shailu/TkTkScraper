import { describe, expect, it } from "vitest";
import {
  formatPostingTimes,
  isPlatform,
  isValidPostingTime,
  normalizePostingTimes,
} from "./schedule";

describe("posting times", () => {
  it("accepts valid 24h times only", () => {
    expect(isValidPostingTime("09:00")).toBe(true);
    expect(isValidPostingTime("23:59")).toBe(true);
    expect(isValidPostingTime("24:00")).toBe(false);
    expect(isValidPostingTime("9:00")).toBe(false);
    expect(isValidPostingTime("abc")).toBe(false);
  });

  it("normalizes, dedupes and sorts", () => {
    expect(normalizePostingTimes(["18:00", " 09:00 ", "09:00", "bogus"])).toEqual(["09:00", "18:00"]);
    expect(normalizePostingTimes("nope")).toEqual([]);
    expect(normalizePostingTimes([])).toEqual([]);
  });

  it("formats for display", () => {
    expect(formatPostingTimes(["09:00", "18:30"])).toBe("9:00 AM, 6:30 PM");
    expect(formatPostingTimes(["00:15"])).toBe("12:15 AM");
    expect(formatPostingTimes([])).toBe("—");
  });
});

describe("platforms", () => {
  it("validates platform values", () => {
    expect(isPlatform("youtube")).toBe(true);
    expect(isPlatform("tiktok")).toBe(true);
    expect(isPlatform("twitter")).toBe(false);
  });
});
