import Link from "next/link";

const SECTIONS: { title: string; body: string[] }[] = [
  {
    title: "1. What we collect",
    body: [
      "Account data: your email address and authentication identifiers, provided by the sign-up flow.",
      "Workspace data: the brands, TikTok profiles, queued videos, publishing statuses, run history and logs you create while using ReelFlow.",
      "Connection metadata: non-secret details of the platforms you connect (page ids, channel titles). Platform tokens and API keys are stored encrypted (AES-256-GCM) and are never displayed again after entry.",
      "Usage data: counters shown on your billing page (uploads this month) and standard web server logs.",
    ],
  },
  {
    title: "2. What we do not do",
    body: [
      "We do not sell your data, and we do not share it with advertisers.",
      "We do not read your stored platform tokens; they are only used by the worker to publish on your behalf.",
      "We do not post anything anywhere except to the platforms and brands you explicitly configured.",
    ],
  },
  {
    title: "3. Third parties",
    body: [
      "Supabase (database, authentication, file storage), your own Apify account (profile scraping), your chosen AI provider (descriptions), Stripe (billing) and the publishing platforms (YouTube, Instagram, Facebook, TikTok APIs). Each receives only the data needed to provide its function.",
      "You bring your own keys: scraping and AI calls are made with your credentials, not ours.",
    ],
  },
  {
    title: "4. Your rights (GDPR)",
    body: [
      "Export: Settings → Danger zone → 'Export my data' downloads every row associated with your account as JSON.",
      "Erasure: Settings → Danger zone → 'Delete my account' immediately and irreversibly deletes your account and all associated data (including encrypted tokens and uploaded videos). This cannot be undone.",
      "You may also contact the operator of this deployment for any request; self-hosted operators are the data controllers of their own instance.",
    ],
  },
  {
    title: "5. Security",
    body: [
      "Credentials are encrypted at rest with AES-256-GCM; the encryption key never leaves the server environment.",
      "Row level security restricts every database row to its organization. Sensitive actions (connections, team changes, deletions, billing) are written to an append-only audit log.",
      "Report security issues responsibly — see SECURITY.md in the project repository.",
    ],
  },
  {
    title: "6. Changes",
    body: [
      "Material changes to this policy will be announced in the dashboard before they take effect.",
    ],
  },
];

export const metadata = { title: "Privacy policy — ReelFlow" };

export default function PrivacyPage() {
  return (
    <article className="mx-auto max-w-2xl px-4 py-14 text-sm leading-relaxed text-muted">
      <h1 className="text-2xl font-semibold text-text">Privacy policy</h1>
      <p className="mt-1 text-xs">Placeholder document — the operator of this deployment is the data controller. Replace the contact details before going live.</p>
      <div className="mt-8 space-y-8">
        {SECTIONS.map((section) => (
          <section key={section.title}>
            <h2 className="text-base font-medium text-text">{section.title}</h2>
            <ul className="mt-2 list-disc space-y-1.5 pl-5">
              {section.body.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <p className="mt-10 text-xs">
        See also our <Link href="/legal/terms" className="text-accent hover:underline">terms of service</Link>.
      </p>
    </article>
  );
}
