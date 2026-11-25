# Operational workflows

## Agency onboarding
1. Bootstrap creates the first agency owner.
2. Owner creates client workspaces.
3. Owner/admin invites team members and assigns roles (implementation extension).
4. Client workspaces connect authorized source and publishing accounts through OAuth.
5. Tokens are stored encrypted in a dedicated secret store; database stores references only.

## Discovery
1. User configures an authorized public profile/source.
2. API queues discovery task.
3. Worker calls the source provider adapter.
4. Normalize stable source IDs, canonical URLs, timestamps and metadata.
5. Deduplicate using `(agency_id, source_platform, source_video_id)`.
6. Persist content and scrape-run outcome.
7. Generate AI caption/hashtags as drafts; never auto-publish unreviewed drafts by default.

## Publishing
1. User approves content and selects destination account(s).
2. API validates that content and account belong to the same agency/client.
3. Create one job per destination with a unique idempotency key.
4. Worker validates media rights, file type, size, duration and provider requirements.
5. Provider adapter uploads using official API/OAuth.
6. Persist each platform result independently.
7. Retry transient errors only; do not retry policy/authentication failures blindly.
8. Reconcile ambiguous timeouts by querying provider state before creating a second post.

## Failure recovery
- Discovery runs persist cursor/run metadata.
- Publishing jobs have attempt count, last error and external post ID.
- A scheduled reconciler should recheck jobs stuck in `processing`.
- Keep a dead-letter queue and operator retry action.
