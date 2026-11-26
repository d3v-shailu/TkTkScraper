import { describe, expect, it } from "vitest";
import { pct, timeAgo, truncate } from "./format";

describe("timeAgo", () => {
  const now = Date.parse("2026-01-01T12:00:00Z");

  it("handles nullish and invalid values", () => {
    expect(timeAgo(null)).toBe("never");
    expect(timeAgo("garbage")).toBe("never");
  });

  it("renders relative units", () => {
    expect(timeAgo(new Date(now - 30_000).toISOString(), now)).toBe("just now");
    expect(timeAgo(new Date(now - 5 * 60_000).toISOString(), now)).toBe("5m ago");
    expect(timeAgo(new Date(now - 3 * 3600_000).toISOString(), now)).toBe("3h ago");
    expect(timeAgo(new Date(now - 2 * 86_400_000).toISOString(), now)).toBe("2d ago");
  });
});

describe("misc", () => {
  it("truncates long strings", () => {
    expect(truncate("short", 80)).toBe("short");
    expect(truncate("x".repeat(100), 10)).toBe("xxxxxxxxx…");
  });

  it("formats percentages safely", () => {
    expect(pct(1, 4)).toBe("25%");
    expect(pct(0, 0)).toBe("—");
  });
});
