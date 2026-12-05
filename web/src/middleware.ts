import { type NextRequest } from "next/server";
import { updateSession } from "@/lib/supabase/middleware";
import { rateLimit } from "@/lib/rate-limit";

// Requests per minute per IP per bucket. Generous defaults: real dashboards
// poll a handful of endpoints; abusers hit everything.
const GENERAL_LIMIT = 120;
const SENSITIVE_LIMIT = 20;
const SENSITIVE = ["/api/uploads", "/api/billing/checkout", "/api/billing/portal"];

export async function middleware(request: NextRequest) {
  const path = request.nextUrl.pathname;
  if (path.startsWith("/api/")) {
    const isSensitive = SENSITIVE.some((p) => path.startsWith(p));
    const limit = isSensitive ? SENSITIVE_LIMIT : GENERAL_LIMIT;
    const result = rateLimit(`${isSensitive ? "s" : "g"}:${request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || request.headers.get("x-real-ip") || "local"}`, limit, 60_000);
    if (!result.ok) {
      return new Response(
        JSON.stringify({ error: "too many requests - slow down" }),
        {
          status: 429,
          headers: {
            "content-type": "application/json",
            "retry-after": String(result.retryAfterSeconds),
          },
        },
      );
    }
  }
  return updateSession(request);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|txt)).*)"],
};
