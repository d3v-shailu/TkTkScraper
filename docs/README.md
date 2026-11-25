import { Cipher, connectionAad, parseKey } from "./crypto";
import type { ServerEnv } from "./env";
import { serverEnv } from "./env";

export function buildCipher(env: Pick<ServerEnv, "ENCRYPTION_KEY" | "ENCRYPTION_KEY_PREVIOUS"> = serverEnv()): Cipher {
  const previous = env.ENCRYPTION_KEY_PREVIOUS ? env.ENCRYPTION_KEY_PREVIOUS.split(",").map(parseKey) : [];
  return new Cipher(parseKey(env.ENCRYPTION_KEY), previous);
}

/**
 * Encrypt a credential for storage. Pass the connection id you will insert the row with
 * (generate it first with crypto.randomUUID()): the id is bound into the ciphertext.
 */
export function sealSecret(cipher: Cipher, connectionId: string, plaintext: string): string {
  return cipher.encrypt(plaintext, connectionAad(connectionId));
}

export function openSecret(cipher: Cipher, connectionId: string, token: string): string {
  return cipher.decrypt(token, connectionAad(connectionId));
}
