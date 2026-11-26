# Security Policy

## Reporting a vulnerability

Please open a [GitHub Security Advisory](../../security/advisories/new) instead of a public
issue. Include a description, reproduction steps and affected files. You'll get a response
within a few days.

## Design notes (what protects your keys)

- **Credentials are encrypted at rest** with AES-256-GCM (`worker/reelflow_worker/crypto.py`),
  each ciphertext bound to its row id via additional authenticated data.
- The **service_role key is server-side only** — it bypasses row-level security and must
  never be exposed to the browser. Only the anon key (designed to be public) is in the
  client bundle.
- Row-level security scopes every table to the owning user; the web API routes run with
  the caller's JWT, not the service role.
- `ENCRYPTION_KEY` supports rotation via `ENCRYPTION_KEY_PREVIOUS` (see CONFIGURATION.md).

## Scope

Self-hosted deployments inherit the security of the host and the Supabase project.
Keep `SUPABASE_SERVICE_ROLE_KEY` and `ENCRYPTION_KEY` secret; if either leaks, rotate
immediately and re-save every stored credential.
