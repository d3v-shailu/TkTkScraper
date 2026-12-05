-- =============================================================================
-- ReelFlow  |  0005_tiktok_platform  |  add TikTok as a publishing platform
--
-- Enum values must be added in their own transaction: PostgreSQL allows
-- ALTER TYPE ... ADD VALUE inside a transaction only from v12, but the new
-- value cannot be *used* until that transaction commits. So this migration
-- only extends the enums; 0006 uses the values.
-- =============================================================================

alter type public.platform add value 'tiktok';
alter type public.connection_kind add value 'tiktok';
