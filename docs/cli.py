/**
 * AES-256-GCM for stored credentials. Format-compatible with worker/reelflow_worker/crypto.py
 * (shared vectors in /test-vectors):
 *
 *   v1.<key id>.<nonce>.<ciphertext+tag>      (base64url, no padding)
 *
 * The AAD binds a ciphertext to its database row, so one copied to another row fails to decrypt.
 */
import { createCipheriv, createDecipheriv, createHash, randomBytes } from "node:crypto";

export class CryptoError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "CryptoError";
  }
}

const VERSION = "v1";
const NONCE_LEN = 12;
const KEY_LEN = 32;
const TAG_LEN = 16;
const MAX_PLAINTEXT_BYTES = 64 * 1024;
const B64_ALPHABET = /^[A-Za-z0-9+/_-]*={0,2}$/;

function strictBase64Decode(text: string): Buffer {
  if (!B64_ALPHABET.test(text)) throw new CryptoError("malformed base64");
  return Buffer.from(text.replace(/-/g, "+").replace(/_/g, "/"), "base64");
}

export function parseKey(raw: string): Buffer {
  const text = raw.trim();
  if (!text) throw new CryptoError("encryption key is empty");
  const key = strictBase64Decode(text);
  if (key.length !== KEY_LEN) {
    throw new CryptoError(
      `encryption key must decode to ${KEY_LEN} bytes (got ${key.length}); generate one with: openssl rand -base64 32`,
    );
  }
  return key;
}

export function keyId(key: Buffer): string {
  return createHash("sha256")
    .update(Buffer.concat([Buffer.from("reelflow-key-id:"), key]))
    .digest("hex")
    .slice(0, 8);
}

export function connectionAad(connectionId: string): Buffer {
  return Buffer.from(`reelflow:${VERSION}:connection:${connectionId.trim().toLowerCase()}`);
}

export function generateKey(): string {
  return randomBytes(KEY_LEN).toString("base64");
}

export class Cipher {
  private readonly keys = new Map<string, Buffer>();

  constructor(
    private readonly active: Buffer,
    previous: Buffer[] = [],
  ) {
    for (const key of [...previous, active]) {
      if (key.length !== KEY_LEN) throw new CryptoError(`encryption key must be ${KEY_LEN} bytes`);
      this.keys.set(keyId(key), key);
    }
  }

  get activeKeyId(): string {
    return keyId(this.active);
  }

  encrypt(plaintext: string, aad: Buffer): string {
    return this.encryptWithNonce(plaintext, aad, randomBytes(NONCE_LEN));
  }

  /** Deterministic variant for test vectors only. Never reuse a nonce with a key. */
  encryptWithNonce(plaintext: string, aad: Buffer, nonce: Buffer): string {
    const data = Buffer.from(plaintext, "utf8");
    if (data.length > MAX_PLAINTEXT_BYTES) throw new CryptoError("value too large to encrypt");
    const cipher = createCipheriv("aes-256-gcm", this.active, nonce, { authTagLength: TAG_LEN });
    cipher.setAAD(aad);
    const sealed = Buffer.concat([cipher.update(data), cipher.final(), cipher.getAuthTag()]);
    return [VERSION, this.activeKeyId, nonce.toString("base64url"), sealed.toString("base64url")].join(".");
  }

  decrypt(token: string, aad: Buffer): string {
    const parts = token.split(".");
    if (parts.length !== 4 || parts[0] !== VERSION) throw new CryptoError("unsupported or malformed encrypted value");
    const [, kid, nonceB64, sealedB64] = parts as [string, string, string, string];
    const key = this.keys.get(kid);
    if (!key) {
      throw new CryptoError(
        "no matching encryption key (was ENCRYPTION_KEY changed without ENCRYPTION_KEY_PREVIOUS?)",
      );
    }
    const nonce = strictBase64Decode(nonceB64);
    const sealed = strictBase64Decode(sealedB64);
    if (nonce.length !== NONCE_LEN || sealed.length < TAG_LEN) throw new CryptoError("malformed encrypted value");
    try {
      const decipher = createDecipheriv("aes-256-gcm", key, nonce, { authTagLength: TAG_LEN });
      decipher.setAAD(aad);
      decipher.setAuthTag(sealed.subarray(sealed.length - TAG_LEN));
      const plain = Buffer.concat([decipher.update(sealed.subarray(0, sealed.length - TAG_LEN)), decipher.final()]);
      return new TextDecoder("utf-8", { fatal: true }).decode(plain);
    } catch {
      throw new CryptoError("decryption failed (wrong key, tampered data or wrong row)");
    }
  }
}
