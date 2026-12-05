import { beforeAll, describe, expect, it } from "vitest";
import { generateKey } from "./crypto";
import { signState, verifyState } from "./oauth";

beforeAll(() => {
  // serverEnv() reads process.env; the required values are validated in env.test.ts.
  process.env.SUPABASE_URL ??= "https://abc.supabase.co";
  process.env.SUPABASE_ANON_KEY ??= "a".repeat(40);
  process.env.SUPABASE_SERVICE_ROLE_KEY ??= "s".repeat(40);
  process.env.NEXT_PUBLIC_SUPABASE_URL ??= "https://abc.supabase.co";
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ??= "a".repeat(40);
  process.env.ENCRYPTION_KEY ??= generateKey();
});

describe("oauth state", () => {
  it("round-trips and binds the provider + user", () => {
    const state = signState({ p: "google", u: "user-1", a: "brand-1" });
    const payload = verifyState(state, "google");
    expect(payload?.u).toBe("user-1");
    expect(payload?.a).toBe("brand-1");
    expect(verifyState(state, "meta")).toBeNull(); // wrong provider
  });

  it("rejects tampered and garbage states", () => {
    const state = signState({ p: "meta", u: "user-1", a: null });
    const [body, mac] = state.split(".") as [string, string];
    expect(verifyState(`${body}.${"A".repeat(mac.length)}`, "meta")).toBeNull();
    expect(verifyState("nonsense", "meta")).toBeNull();
    expect(verifyState(null, "meta")).toBeNull();
  });
});
