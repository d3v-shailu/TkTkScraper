# Security baseline and production gate

## Included foundation
- Environment-based configuration; no provider credentials in source.
- `.gitignore` excludes `.env`, credentials, tokens and local state.
- JWT claims include agency context and role.
- API examples scope client/content/account lookups to the authenticated agency.
- Unique constraints provide basic deduplication and publishing idempotency.
- Audit-event schema is present for security-relevant actions.

## Must complete before production
1. Rotate all secrets ever committed to either legacy repository. Purge history after revocation.
2. Replace development bootstrap/login with reviewed OIDC identity provider, MFA, invitation flow, password reset and session revocation.
3. Encrypt OAuth refresh/access tokens using KMS or a secrets manager; never store plaintext tokens.
4. Enforce PostgreSQL RLS and tenant-isolation tests.
5. Add rate limiting, CSRF protections where cookie auth is used, secure headers, strict CORS, input validation and abuse controls.
6. Put uploads in private object storage with signed URLs, malware scanning and lifecycle deletion.
7. Add audit retention, backups, restore drills, monitoring, alerting and incident response.
8. Complete platform OAuth app review and use only official APIs and authorized content.
9. Add privacy controls, client data export/deletion, retention policy and terms/consent flows.
10. Run dependency, SAST, secret and container scans in CI.
