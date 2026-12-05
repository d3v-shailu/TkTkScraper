import Link from "next/link";

const SECTIONS: { title: string; body: string[] }[] = [
  {
    title: "1. The service",
    body: [
      "ReelFlow automates cross-posting: it scrapes TikTok profiles you configure, generates titles and descriptions with your AI provider, and publishes the videos to the platforms you connected (YouTube, Instagram, Facebook, TikTok), on a schedule you control.",
    ],
  },
  {
    title: "2. Your responsibilities",
    body: [
      "Only automate content you own or are licensed to republish. Re-publishing other creators' videos can violate copyright and the platforms' \"reused or unoriginal content\" policies.",
      "You are responsible for your own platform credentials and for complying with each platform's terms, quotas and audit requirements (e.g. Google's API audit, TikTok's app audit, Meta's app review).",
      "You are responsible for the content the service publishes under your accounts, and for keeping your API keys and billing relationship in good standing.",
    ],
  },
  {
    title: "3. Plans, billing and trials",
    body: [
      "Paid plans are billed monthly through Stripe. New workspaces start on a 30-day Pro trial; when it lapses without an active subscription the workspace falls back to the free plan limits.",
      "Plan limits (brands, profiles, videos per day) apply to new creations; existing rows are not deleted when a plan downgrades.",
      "Subscriptions can be managed or cancelled any time via the billing portal. Cancellation takes effect at the end of the billing period.",
    ],
  },
  {
    title: "4. Availability",
    body: [
      "The service is provided \"as is\", without warranties of any kind. Publishing depends on third-party APIs whose quotas, outages and policy changes are outside the operator's control.",
      "Live service health is published at /status.",
    ],
  },
  {
    title: "5. Liability and termination",
    body: [
      "To the maximum extent permitted by law, the operator is not liable for indirect or consequential damages, lost content, or platform enforcement actions (strikes, restrictions, account suspensions) arising from content you chose to publish.",
      "Either side may end the agreement at any time. You can delete your account and all of its data self-serve at any time from Settings → Danger zone.",
    ],
  },
];

export const metadata = { title: "Terms of service — ReelFlow" };

export default function TermsPage() {
  return (
    <article className="mx-auto max-w-2xl px-4 py-14 text-sm leading-relaxed text-muted">
      <h1 className="text-2xl font-semibold text-text">Terms of service</h1>
      <p className="mt-1 text-xs">Placeholder document — adapt it to your jurisdiction and entity before going live.</p>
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
        See also our <Link href="/legal/privacy" className="text-accent hover:underline">privacy policy</Link>.
      </p>
    </article>
  );
}
