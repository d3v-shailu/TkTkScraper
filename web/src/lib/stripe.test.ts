import { createHmac } from "node:crypto";
import { beforeAll, describe, expect, it } from "vitest";
import { verifyStripeSignature } from "./stripe";

beforeAll(() => {
  process.env.SUPABASE_URL ??= "https://abc.supabase.co";
  process.env.SUPABASE_ANON_KEY ??= "a".repeat(40);
  process.env.SUPABASE_SERVICE_ROLE_KEY ??= "s".repeat(40);
  process.env.NEXT_PUBLIC_SUPABASE_URL ??= "https://abc.supabase.co";
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ??= "a".repeat(40);
  process.env.ENCRYPTION_KEY ??= "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=";
});

const SECRET = "whsec_test";
const event = { type: "checkout.session.completed", data: { object: { id: "cs_1" } } };

function signedHeader(payload: string, secret: string, timestamp: number): string {
  const mac = createHmac("sha256", secret).update(`${timestamp}.${payload}`).digest("hex");
  return `t=${timestamp},v1=${mac}`;
}

describe("verifyStripeSignature", () => {
  it("accepts a fresh, correctly signed event", () => {
    const payload = JSON.stringify(event);
    const header = signedHeader(payload, SECRET, Math.floor(Date.now() / 1000));
    const parsed = verifyStripeSignature(payload, header, SECRET);
    expect(parsed?.type).toBe("checkout.session.completed");
    expect(parsed?.data.object.id).toBe("cs_1");
  });

  it("rejects tampered payloads, wrong secrets and stale timestamps", () => {
    const payload = JSON.stringify(event);
    const header = signedHeader(payload, SECRET, Math.floor(Date.now() / 1000));
    expect(verifyStripeSignature(`${payload} `, header, SECRET)).toBeNull();
    expect(verifyStripeSignature(payload, header, "whsec_other")).toBeNull();
    expect(
      verifyStripeSignature(payload, signedHeader(payload, SECRET, Math.floor(Date.now() / 1000) - 4000), SECRET),
    ).toBeNull();
    expect(verifyStripeSignature(payload, null, SECRET)).toBeNull();
    expect(verifyStripeSignature(payload, "v1=deadbeef", SECRET)).toBeNull();
  });
});
