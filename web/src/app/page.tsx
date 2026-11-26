import { supabaseServer } from "@/lib/supabase/server";
import Landing from "@/components/landing";

export const dynamic = "force-dynamic";

/** Public animated landing page. Signed-in users get dashboard CTAs. */
export default async function Home() {
  const db = await supabaseServer();
  const {
    data: { user },
  } = await db.auth.getUser();
  return <Landing loggedIn={Boolean(user)} />;
}
