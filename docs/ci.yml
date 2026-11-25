import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { serverEnv } from "../env";

let client: SupabaseClient | undefined;

/** Service-role client. SERVER ONLY: bypasses RLS. Never import from a client component. */
export function supabaseAdmin(): SupabaseClient {
  const env = serverEnv();
  client ??= createClient(env.SUPABASE_URL, env.SUPABASE_SERVICE_ROLE_KEY, {
    auth: { persistSession: false, autoRefreshToken: false },
  });
  return client;
}
