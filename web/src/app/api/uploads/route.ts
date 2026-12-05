import { randomUUID } from "node:crypto";
import { badRequest, dbErrorMessage, requireUser, resolveActor, serverError, unauthorized } from "@/lib/api";
import { serverEnv } from "@/lib/env";

export const dynamic = "force-dynamic";

const ALLOWED = new Map([
  ["mp4", "video/mp4"],
  ["mov", "video/quicktime"],
  ["webm", "video/webm"],
]);
const DEFAULT_MAX_MB = 100;

/** POST (multipart): upload a user video into the queue of a brand.
 *  Form fields: account_id, file, title?, description?.
 *  The file lands in the public storage bucket; the queue row is created with
 *  the same enqueue_video RPC the scraper uses, so scheduling is identical. */
export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const actor = await resolveActor(auth);

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return badRequest("expected multipart/form-data");
  }
  const accountId = String(form.get("account_id") ?? "");
  const file = form.get("file");
  const title = String(form.get("title") ?? "").trim().slice(0, 300);
  const description = String(form.get("description") ?? "").trim().slice(0, 2000);
  if (!accountId) return badRequest("account_id is required");
  if (!(file instanceof File)) return badRequest("file is required");

  const extension = (file.name.split(".").pop() ?? "").toLowerCase();
  const contentType = ALLOWED.get(extension);
  if (!contentType) return badRequest("only .mp4, .mov and .webm files are supported");
  const env = serverEnv();
  const maxMb = Number(process.env.UPLOAD_MAX_MB ?? DEFAULT_MAX_MB);
  if (file.size === 0) return badRequest("the file is empty");
  if (file.size > maxMb * 1024 * 1024) {
    return badRequest(`the file is larger than the ${maxMb} MB limit`);
  }

  // the brand must belong to this org (RLS-checked with the user client)
  const { data: account } = await auth.db
    .from("accounts")
    .select("id")
    .eq("id", accountId)
    .maybeSingle();
  if (!account) return badRequest("unknown brand for this user");

  const bucket = env.STORAGE_BUCKET ?? "videos";
  const objectPath = `${actor.ownerId}/uploads/${randomUUID()}.${extension}`;
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { error: uploadError } = await admin.storage
    .from(bucket)
    .upload(objectPath, Buffer.from(await file.arrayBuffer()), { contentType });
  if (uploadError) return serverError(dbErrorMessage(uploadError));

  const videoUrl = `${env.SUPABASE_URL}/storage/v1/object/public/${bucket}/${objectPath}`;
  const { data: enqueued, error: enqueueError } = await admin.rpc("enqueue_video", {
    p_user_id: actor.ownerId,
    p_account_id: accountId,
    p_tiktok_profile_id: null,
    p_tiktok_video_id: null,
    p_video_url: videoUrl,
    p_title: title || file.name.replace(/\.[^.]+$/, "").slice(0, 300),
    p_description: description,
  });
  if (enqueueError) {
    // best-effort cleanup so an orphaned file never lingers
    await admin.storage.from(bucket).remove([objectPath]);
    return serverError(dbErrorMessage(enqueueError));
  }
  const queued = (enqueued as { video_id: string; queue_rank: number }[] | null)?.[0] ?? null;
  return Response.json({ video: queued, object_path: objectPath }, { status: 201 });
}
