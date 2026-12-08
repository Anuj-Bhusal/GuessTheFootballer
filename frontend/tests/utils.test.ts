import { describe, expect, it } from "vitest";
import { displayName, formatDuration, rankBarWidth } from "@/lib/utils";

describe("utils", () => {
  it("rank bars shrink as rank grows", () => {
    const pool = 1000;
    expect(rankBarWidth(1, pool)).toBe(100);
    expect(rankBarWidth(10, pool)).toBeGreaterThan(rankBarWidth(100, pool));
    expect(rankBarWidth(pool, pool)).toBe(4);
    expect(rankBarWidth(null, pool)).toBe(4);
  });

  it("formats durations", () => {
    expect(formatDuration(5)).toBe("0:05");
    expect(formatDuration(125)).toBe("2:05");
    expect(formatDuration(3725)).toBe("1h 02m");
    expect(formatDuration(-3)).toBe("0:00");
  });

  it("prefers display names", () => {
    expect(displayName({ username: "u1", display_name: "  " })).toBe("u1");
    expect(displayName({ username: "u1", display_name: "Keeper" })).toBe("Keeper");
  });
});
