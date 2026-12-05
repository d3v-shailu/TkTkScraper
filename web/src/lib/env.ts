import { z } from "zod";
import { CryptoError, parseKey } from "./crypto";

const keyField = z.string().superRefine((value, ctx) => {
  try {
    parseKey(value);
  } catch (e) {
    ctx.addIssue({ code: "custom", message: e instanceof CryptoError ? e.message : "invalid key" });
  }
});

const optionalToken = z
  .string()
  .trim()
  .optional()
  .transform((v) => (v && v.trim() ? v : undefined));

const schema = z.object({
  SUPABASE_URL: z
    .string()
    .trim()
    .transform((v) => v.replace(/\/+$/, "").replace(/\/rest\/v1$/, ""))
    .refine((v) => /^https?:\/\/.{3,}/.test(v), "must be a full URL such as https://abcdxyz.supabase.co"),
  SUPABASE_ANON_KEY: z.string().trim().min(20, "looks too short; use the anon/public key"),
  SUPABASE_SERVICE_ROLE_KEY: z.string().trim().min(20, "looks too short; use the service_role key"),
  // Public (browser) values: the anon key is designed to be public; RLS protects the data.
  NEXT_PUBLIC_SUPABASE_URL: z
    .string()
    .trim()
    .refine((v) => /^https?:\/\/.{3,}/.test(v), "must be a full URL such as https://abcdxyz.supabase.co"),
  NEXT_PUBLIC_SUPABASE_ANON_KEY: z.string().trim().min(20, "looks too short; use the anon/public key"),
  ENCRYPTION_KEY: keyField,
  ENCRYPTION_KEY_PREVIOUS: z
    .string()
    .optional()
    .transform((v) => (v && v.trim() ? v : undefined))
    .superRefine((v, ctx) => {
      if (!v) return;
      for (const part of v.split(",")) {
        try {
          parseKey(part);
        } catch (e) {
          ctx.addIssue({ code: "custom", message: e instanceof CryptoError ? e.message : "invalid key" });
        }
      }
    }),
  // --- OAuth connect flows (optional: when unset, the dashboard falls back to manual tokens) ---
  GOOGLE_CLIENT_ID: optionalToken,
  GOOGLE_CLIENT_SECRET: optionalToken,
  META_APP_ID: optionalToken,
  META_APP_SECRET: optionalToken,
  // --- Stripe billing (optional: when unset, the billing page shows plan info only) ---
  STRIPE_SECRET_KEY: optionalToken,
  STRIPE_WEBHOOK_SECRET: optionalToken,
  STRIPE_PRICE_PRO: optionalToken,
  STRIPE_PRICE_BUSINESS: optionalToken,
  // Public storage bucket used for self-uploaded videos (defaults to 'videos').
  STORAGE_BUCKET: optionalToken,
});

export type ServerEnv = z.infer<typeof schema>;

export class EnvError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EnvError";
  }
}

/** Validate environment variables; the error lists every problem and never echoes values. */
export function parseEnv(source: Record<string, string | undefined>): ServerEnv {
  const result = schema.safeParse(source);
  if (result.success) return result.data;
  const lines = result.error.issues.map((issue) => {
    const name = String(issue.path[0] ?? "env");
    const missing = issue.code === "invalid_type" && source[name] === undefined;
    return `  - ${name}: ${missing ? "is required but not set" : issue.message}`;
  });
  throw new EnvError(`Invalid configuration:\n${lines.join("\n")}`);
}

let cached: ServerEnv | undefined;
export function serverEnv(): ServerEnv {
  cached ??= parseEnv(process.env);
  return cached;
}
