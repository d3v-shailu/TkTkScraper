import { describe, expect, it } from "vitest";
import { generateKey } from "./crypto";
import { EnvError, parseEnv } from "./env";

const good = {
  SUPABASE_URL: "https://abc.supabase.co/",
  SUPABASE_ANON_KEY: "a".repeat(40),
  SUPABASE_SERVICE_ROLE_KEY: "s".repeat(40),
  NEXT_PUBLIC_SUPABASE_URL: "https://abc.supabase.co",
  NEXT_PUBLIC_SUPABASE_ANON_KEY: "a".repeat(40),
  ENCRYPTION_KEY: generateKey(),
};

describe("parseEnv", () => {
  it("accepts valid config and normalises the URL", () => {
    expect(parseEnv(good).SUPABASE_URL).toBe("https://abc.supabase.co");
    expect(parseEnv({ ...good, SUPABASE_URL: "https://abc.supabase.co/rest/v1/" }).SUPABASE_URL).toBe("https://abc.supabase.co");
    expect(parseEnv({ ...good, ENCRYPTION_KEY_PREVIOUS: "  " }).ENCRYPTION_KEY_PREVIOUS).toBeUndefined();
  });

  it("lists every problem without echoing values", () => {
    try {
      parseEnv({ ENCRYPTION_KEY: "c2hvcnQ=", SUPABASE_URL: "nope" });
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(EnvError);
      const text = (e as Error).message;
      expect(text).toContain("SUPABASE_ANON_KEY: is required but not set");
      expect(text).toContain("SUPABASE_SERVICE_ROLE_KEY: is required but not set");
      expect(text).toContain("SUPABASE_URL: must be a full URL");
      expect(text).toContain("ENCRYPTION_KEY: encryption key must decode to 32 bytes");
      expect(text).not.toContain("c2hvcnQ=");
    }
  });

  it("validates previous keys", () => {
    expect(() => parseEnv({ ...good, ENCRYPTION_KEY_PREVIOUS: `${generateKey()},nonsense!` })).toThrow(/ENCRYPTION_KEY_PREVIOUS/);
    expect(parseEnv({ ...good, ENCRYPTION_KEY_PREVIOUS: `${generateKey()},${generateKey()}` }).ENCRYPTION_KEY_PREVIOUS).toBeTruthy();
  });
});
