import { describe, expect, it } from "vitest";
import { safeNext, validateEmail, validatePassword, validateUsername } from "@/lib/validation";

describe("validation", () => {
  it("accepts usernames the backend accepts", () => {
    expect(validateUsername("striker_9")).toBeNull();
    expect(validateUsername("ab")).not.toBeNull();
    expect(validateUsername("has space")).not.toBeNull();
    expect(validateUsername("a".repeat(21))).not.toBeNull();
  });

  it("mirrors the backend password rules", () => {
    expect(validatePassword("correct-horse-battery")).toBeNull();
    expect(validatePassword("short")).toMatch(/10 characters/);
    expect(validatePassword("1234567890")).toMatch(/digits/);
    expect(validatePassword("aaaaaaaaaaab")).toMatch(/repetitive/);
  });

  it("checks e-mail shape", () => {
    expect(validateEmail("fan@example.com")).toBeNull();
    expect(validateEmail("not-an-email")).not.toBeNull();
  });

  it("only allows same-site relative redirects", () => {
    expect(safeNext("/daily/easy?x=1")).toBe("/daily/easy?x=1");
    expect(safeNext("//evil.example")).toBe("/dashboard");
    expect(safeNext("/\\evil.example")).toBe("/dashboard");
    expect(safeNext("https://evil.example")).toBe("/dashboard");
    expect(safeNext(null)).toBe("/dashboard");
  });
});
