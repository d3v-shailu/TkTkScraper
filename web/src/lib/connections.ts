/** Connection kind metadata + secret/metadata validation for the dashboard forms.
 *  The secret values themselves are encrypted server-side and never returned to the browser. */

export type ConnectionKind =
  | "apify"
  | "openrouter"
  | "nvidia"
  | "telegram"
  | "youtube"
  | "facebook"
  | "instagram"
  | "tiktok";

export interface KindSpec {
  kind: ConnectionKind;
  title: string;
  /** where the value comes from */
  secretKind: "token" | "json";
  /** fields of the JSON secret, in form order */
  secretFields: { name: string; label: string; placeholder: string }[];
  /** non-secret metadata fields */
  metadataFields: { name: string; label: string; placeholder: string }[];
  /** account-wide (false) vs per-brand (true) */
  perAccount: boolean;
  help: string;
}

export const CONNECTION_KINDS: KindSpec[] = [
  {
    kind: "apify",
    title: "Apify",
    secretKind: "token",
    secretFields: [{ name: "token", label: "API token", placeholder: "apify_api_..." }],
    metadataFields: [],
    perAccount: false,
    help: "Apify Console → Settings → API. Used to scrape your TikTok profiles.",
  },
  {
    kind: "openrouter",
    title: "OpenRouter",
    secretKind: "token",
    secretFields: [{ name: "token", label: "API key", placeholder: "sk-or-v1-..." }],
    metadataFields: [],
    perAccount: false,
    help: "Used to write titles and descriptions. openrouter.ai/keys",
  },
  {
    kind: "nvidia",
    title: "NVIDIA NIM",
    secretKind: "token",
    secretFields: [{ name: "token", label: "API key", placeholder: "nvapi-..." }],
    metadataFields: [],
    perAccount: false,
    help: "Alternative AI provider. build.nvidia.com → get API key.",
  },
  {
    kind: "youtube",
    title: "YouTube",
    secretKind: "json",
    secretFields: [
      { name: "refresh_token", label: "Refresh token", placeholder: "1//..." },
      { name: "client_id", label: "Client ID", placeholder: "xxxx.apps.googleusercontent.com" },
      { name: "client_secret", label: "Client secret", placeholder: "GOCSPX-..." },
    ],
    metadataFields: [{ name: "channel_title", label: "Channel name (optional)", placeholder: "My channel" }],
    perAccount: true,
    help: "From your own Google Cloud project (YouTube Data API v3, OAuth client). Uploads from unaudited projects may be forced private by Google.",
  },
  {
    kind: "facebook",
    title: "Facebook",
    secretKind: "json",
    secretFields: [{ name: "access_token", label: "Page access token", placeholder: "EAAB..." }],
    metadataFields: [{ name: "page_id", label: "Page ID", placeholder: "1234567890" }],
    perAccount: true,
    help: "A page token with publish_video permission from your own Meta app.",
  },
  {
    kind: "instagram",
    title: "Instagram",
    secretKind: "json",
    secretFields: [{ name: "access_token", label: "Access token", placeholder: "IGQV..." }],
    metadataFields: [{ name: "ig_user_id", label: "Instagram business account ID", placeholder: "1784..." }],
    perAccount: true,
    help: "Instagram Business/Creator account linked to your Facebook page; token from your Meta app.",
  },
  {
    kind: "tiktok",
    title: "TikTok",
    secretKind: "json",
    secretFields: [
      { name: "refresh_token", label: "Refresh token", placeholder: "rt..." },
      { name: "client_key", label: "Client key", placeholder: "aw..." },
      { name: "client_secret", label: "Client secret", placeholder: "..." },
    ],
    metadataFields: [{ name: "tiktok_username", label: "TikTok username (optional)", placeholder: "mybrand" }],
    perAccount: true,
    help: "From your own TikTok app (Content Posting API, video.publish scope). Access tokens refresh automatically; apps that have not passed TikTok's audit can only post privately (SELF_ONLY) until audited.",
  },
  {
    kind: "telegram",
    title: "Telegram",
    secretKind: "token",
    secretFields: [{ name: "token", label: "Bot token", placeholder: "123456:ABC..." }],
    metadataFields: [{ name: "chat_id", label: "Chat ID (optional)", placeholder: "-100..." }],
    perAccount: false,
    help: "Bot notifications. Create a bot with @BotFather, put its token here and your chat id in the metadata — the worker then sends upload/scrape results to that chat.",
  },
];

export function kindSpec(kind: string): KindSpec | undefined {
  return CONNECTION_KINDS.find((k) => k.kind === kind);
}

export interface SecretBuildResult {
  ok: true;
  secret: string;
  metadata: Record<string, string>;
}

export interface SecretBuildError {
  ok: false;
  error: string;
}

/** Build the (still plaintext) secret payload + metadata from raw form values. */
export function buildConnectionPayload(
  kind: string,
  values: Record<string, string>,
): SecretBuildResult | SecretBuildError {
  const spec = kindSpec(kind);
  if (!spec) return { ok: false, error: `unknown connection kind ${kind}` };
  const metadata: Record<string, string> = {};
  for (const field of spec.metadataFields) {
    const value = (values[field.name] ?? "").trim();
    if (value) metadata[field.name] = value;
  }
  if (spec.secretKind === "token") {
    const token = (values.token ?? "").trim();
    if (!token) return { ok: false, error: `${spec.title}: token is required` };
    return { ok: true, secret: token, metadata };
  }
  const parts: string[] = [];
  for (const field of spec.secretFields) {
    const value = (values[field.name] ?? "").trim();
    if (!value) return { ok: false, error: `${spec.title}: ${field.label} is required` };
    parts.push(`"${field.name}": ${JSON.stringify(value)}`);
  }
  let parsed: Record<string, string>;
  try {
    parsed = JSON.parse(`{${parts.join(",")}}`) as Record<string, string>;
  } catch {
    return { ok: false, error: "could not build the secret payload" };
  }
  return { ok: true, secret: JSON.stringify(parsed), metadata };
}
