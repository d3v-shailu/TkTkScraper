/** Schedule helpers: posting times, timezone choices, queue-mode labels. */

export const TIMEZONES = [
  "UTC",
  "Asia/Kolkata",
  "Asia/Karachi",
  "Asia/Dhaka",
  "Asia/Dubai",
  "Europe/London",
  "Europe/Berlin",
  "Europe/Istanbul",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "Australia/Sydney",
] as const;

/** "HH:MM" 24h format, validated. */
export function isValidPostingTime(value: string): boolean {
  return /^([01]\d|2[0-3]):[0-5]\d$/.test(value.trim());
}

export function normalizePostingTimes(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  for (const item of raw) {
    const value = String(item).trim();
    if (isValidPostingTime(value)) {
      seen.add(value);
    }
  }
  return [...seen].sort();
}

export function formatPostingTimes(times: string[]): string {
  if (times.length === 0) return "—";
  return times
    .map((t) => {
      const [h = 0, m = 0] = t.split(":").map(Number);
      const suffix = h < 12 ? "AM" : "PM";
      const hour = h % 12 === 0 ? 12 : h % 12;
      return `${hour}:${String(m).padStart(2, "0")} ${suffix}`;
    })
    .join(", ");
}

export const QUEUE_MODES = [
  { value: "newest_first", label: "Newest first", hint: "Fresh scrapes jump the queue" },
  { value: "oldest_first", label: "Oldest first", hint: "Strict FIFO by discovery" },
] as const;

export const PLATFORMS = [
  { value: "youtube", label: "YouTube" },
  { value: "instagram", label: "Instagram" },
  { value: "facebook", label: "Facebook" },
  { value: "tiktok", label: "TikTok" },
] as const;

export type PlatformValue = (typeof PLATFORMS)[number]["value"];

export function isPlatform(value: string): value is PlatformValue {
  return PLATFORMS.some((p) => p.value === value);
}
