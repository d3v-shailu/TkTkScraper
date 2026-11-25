import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { Cipher, CryptoError, connectionAad, generateKey, keyId, parseKey } from "./crypto";

const vectors = JSON.parse(readFileSync(path.resolve(__dirname, "../../../test-vectors/crypto-v1.json"), "utf8")) as {
  key: string;
  previous_key: string;
  vectors: { name: string; connection_id: string; plaintext: string; nonce: string; token: string; token_old_key: string }[];
};
const AAD = connectionAad("11111111-2222-4333-8444-555555555555");

describe("crypto", () => {
  it("round-trips with a random nonce", () => {
    const c = new Cipher(parseKey(generateKey()));
    const a = c.encrypt("secret ✓", AAD);
    expect(a).not.toEqual(c.encrypt("secret ✓", AAD));
    expect(a.startsWith("v1.")).toBe(true);
    expect(c.decrypt(a, AAD)).toBe("secret ✓");
  });

  it("rejects the wrong row, tampering and malformed tokens", () => {
    const c = new Cipher(parseKey(generateKey()));
    const token = c.encrypt("x", AAD);
    expect(() => c.decrypt(token, connectionAad("99999999-2222-4333-8444-555555555555"))).toThrow(CryptoError);
    const i = token.lastIndexOf(".") + 3;
    const flipped = token.slice(0, i) + (token[i] === "A" ? "B" : "A") + token.slice(i + 1);
    expect(() => c.decrypt(flipped, AAD)).toThrow(CryptoError);
    for (const bad of ["", "v1", "v1.a.b", "v2.a.b.c", "v1.a.b.c.d", "not a token"]) {
      expect(() => c.decrypt(bad, AAD)).toThrow(CryptoError);
    }
  });

  it("validates keys", () => {
    expect(parseKey(generateKey())).toHaveLength(32);
    expect(() => parseKey("c2hvcnQ=")).toThrow(/32 bytes/);
    expect(() => parseKey("  ")).toThrow(CryptoError);
    expect(() => parseKey("!!!not base64!!!")).toThrow(CryptoError);
    const std = generateKey();
    expect(parseKey(std)).toEqual(parseKey(std.replace(/\+/g, "-").replace(/\//g, "_")));
  });

  it("supports key rotation", () => {
    const oldKey = parseKey(generateKey());
    const token = new Cipher(oldKey).encrypt("keep me", AAD);
    expect(() => new Cipher(parseKey(generateKey())).decrypt(token, AAD)).toThrow(/no matching encryption key/);
    expect(new Cipher(parseKey(generateKey()), [oldKey]).decrypt(token, AAD)).toBe("keep me");
  });

  it.each(vectors.vectors)("matches the Python implementation: $name", (v) => {
    const active = parseKey(vectors.key);
    const c = new Cipher(active, [parseKey(vectors.previous_key)]);
    const aad = connectionAad(v.connection_id);
    expect(c.decrypt(v.token, aad)).toBe(v.plaintext);
    expect(c.decrypt(v.token_old_key, aad)).toBe(v.plaintext);
    expect(c.encryptWithNonce(v.plaintext, aad, Buffer.from(v.nonce, "hex"))).toBe(v.token);
    expect(v.token.split(".")[1]).toBe(keyId(active));
  });
});
