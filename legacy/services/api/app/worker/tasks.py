import json
import time
import asyncio
from celery import shared_task
from sqlalchemy import select
from app.db import SessionLocal
from app.models import PublishingJob, ContentItem, SocialAccount, AuditEvent
from app.core.config import settings
import httpx


# Exponential backoff helper
def calculate_backoff(attempt: int) -> float:
    """Calculate exponential backoff delay in seconds."""
    base = getattr(settings, "publish_backoff_base", 2.0)
    max_delay = getattr(settings, "publish_backoff_max", 60.0)
    delay = min(base * (2 ** (attempt - 1)), max_delay)
    return delay


# Provider-specific publishing adapters (sync wrappers that run async code)
async def _tiktok_publish(account_credential: str, content_title: str, content_description: str, hashtags: list) -> dict:
    """Publish to TikTok via its official API."""
    async with httpx.AsyncClient() as client:
        try:
            headers = {
                "Authorization": f"Bearer {account_credential}" if account_credential else "",
                "Content-Type": "application/json",
            }
            payload = {
                "title": content_title,
                "description": content_description,
                "tags": hashtags,
            }
            resp = await client.post("https://open.tiktok.com/video/post", headers=headers, json=payload, timeout=30)
            
            if resp.status_code == 200:
                result = resp.json()
                return {
                    "success": True,
                    "post_id": result.get("id") or result.get("external_post_id"),
                    "external_post_id": result.get("id"),
                    "platform": "tiktok",
                }
            else:
                return {
                    "success": False,
                    "error": resp.text[:200],
                    "platform": "tiktok",
                }
        except httpx.RequestError as e:
            return {
                "success": False,
                "error": str(e)[:200],
                "platform": "tiktok",
            }


async def _instagram_publish(credential: str, ig_account_id: str, media_url: str, caption: str) -> dict:
    """Publish to Instagram via its official API."""
    async with httpx.AsyncClient() as client:
        try:
            if not credential or not ig_account_id:
                return {
                    "success": False,
                    "error": "Instagram token or account ID not available",
                    "platform": "instagram",
                }
            
            payload = {
                "image_url": media_url,
                "caption": caption,
            }
            resp = await client.post(
                f"https://graph.instagram.com/me/media?access_token={credential}",
                data=payload,
                timeout=30,
            )
            
            if resp.status_code == 200:
                result = resp.json()
                return {
                    "success": True,
                    "post_id": result.get("id"),
                    "external_post_id": result.get("id"),
                    "platform": "instagram",
                }
            else:
                return {
                    "success": False,
                    "error": resp.text[:200],
                    "platform": "instagram",
                }
        except httpx.RequestError as e:
            return {
                "success": False,
                "error": str(e)[:200],
                "platform": "instagram",
            }


async def _facebook_publish(fb_token: str, fb_account_id: str, description: str) -> dict:
    """Publish to Facebook via its official API."""
    async with httpx.AsyncClient() as client:
        try:
            if not fb_token or not fb_account_id:
                return {
                    "success": False,
                    "error": "Facebook token or account ID not available",
                    "platform": "facebook",
                }
            
            payload = {
                "access_token": fb_token,
                "description": description,
            }
            resp = await client.post(
                f"https://graph.facebook.com/{fb_account_id}/videos",
                data=payload,
                timeout=30,
            )
            
            if resp.status_code == 200:
                result = resp.json()
                return {
                    "success": True,
                    "post_id": result.get("id"),
                    "external_post_id": result.get("id"),
                    "platform": "facebook",
                }
            else:
                return {
                    "success": False,
                    "error": resp.text[:200],
                    "platform": "facebook",
                }
        except httpx.RequestError as e:
            return {
                "success": False,
                "error": str(e)[:200],
                "platform": "facebook",
            }


async def _youtube_publish(youtube_credential: str) -> dict:
    """Publish to YouTube via its official API (resumable upload)."""
    async with httpx.AsyncClient() as client:
        try:
            # YouTube publishing requires OAuth 2.0 and resumable upload
            # This is a complex workflow - for now, return not-implemented
            return {
                "success": False,
                "error": "YouTube publishing requires resumable upload OAuth flow - not yet implemented",
                "platform": "youtube",
            }
        except httpx.RequestError as e:
            return {
                "success": False,
                "error": str(e)[:200],
                "platform": "youtube",
            }


# Provider router
PROVIDER_PUBLISHERS = {
    "tiktok": _tiktok_publish,
    "instagram": _instagram_publish,
    "facebook": _facebook_publish,
    "youtube": _youtube_publish,
}


def _run_async(coro):
    """Run an async coroutine from a synchronous context."""
    try:
        return asyncio.get_event_loop().run_until_complete(coro)
    except RuntimeError:
        # No event loop in this thread
        new_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(new_loop)
        return new_loop.run_until_complete(coro)


@shared_task(bind=True, max_retries=5, autoretry_for=(Exception,), retry_kwargs={"countdown": calculate_backoff})
def run_publish(self, job_id: str):
    """Execute the publishing task for a given job.
    
    This task:
    1. Retrieves the publishing job from the database
    2. Validates content and account belong to the same agency/client
    3. Calls the provider-specific publisher adapter
    4. Persists the result (success/failure, attempts, external_post_id)
    5. Updates the content state based on the result
    6. Writes an audit event
    7. Retries on transient errors only (not policy/auth failures)
    """
    from app.main import app
    
    with app.app_context():
        with SessionLocal() as db:
            job = db.get(PublishingJob, job_id)
            if not job:
                return {"error": "Job not found"}
            
            # Validate content belongs to the same agency
            content = db.query(ContentItem).get(job.content_id)
            if not content or content.agency_id != job.agency_id:
                # Update job with error
                job.last_error = "Content not found or access denied"
                job.attempts += 1
                job.status = "failed"
                db.commit()
                return {"error": "Content not found or access denied"}
            
            # Validate social account belongs to the same agency
            account = db.query(SocialAccount).get(job.social_account_id)
            if not account or account.agency_id != job.agency_id:
                job.last_error = "Social account not found or access denied"
                job.attempts += 1
                job.status = "failed"
                db.commit()
                return {"error": "Social account not found or access denied"}
            
            # Check for rate limiting / quota exceeded
            if job.attempts >= settings.publish_max_retries:
                job.last_error = "Max retry attempts exceeded"
                job.status = "failed"
                
                # Write audit event
                audit = AuditEvent(
                    agency_id=job.agency_id,
                    action="publishing_job_failed_max_retries",
                    resource_type="publishing_job",
                    resource_id=job.id,
                    details={"platform": job.platform, "attempts": job.attempts},
                )
                db.add(audit)
                db.commit()
                return {"error": "Max retry attempts exceeded"}
            
            # Call provider-specific publisher
            publisher = PROVIDER_PUBLISHERS.get(job.platform)
            if not publisher:
                job.last_error = f"No publisher adapter for platform: {job.platform}"
                job.attempts += 1
                job.status = "failed"
                db.commit()
                return {"error": f"No publisher adapter for platform: {job.platform}"}
            
            # Extract publisher parameters
            credential = account.credential_ref or ""
            media_url = content.media_asset_ref or content.source_url
            
            # Run the async publisher in a sync context
            result = _run_async(
                publisher(
                    credential,
                    account.external_account_id or "",
                    media_url,
                    content.title or "",
                )
            )
            
            # Persist the result
            job.attempts += 1
            
            if result.get("success"):
                job.external_post_id = result.get("external_post_id")
                job.status = "published"
                
                # Update content state to published
                content.state = "published"
                
                # Write audit event for successful publish
                audit = AuditEvent(
                    agency_id=job.agency_id,
                    action="content_published",
                    resource_type="content_item",
                    resource_id=content.id,
                    details={
                        "platform": job.platform,
                        "post_id": job.external_post_id,
                        "job_id": job.id,
                    },
                )
                db.add(audit)
                db.commit()
                return {"success": True, "post_id": job.external_post_id}
            else:
                error_msg = result.get("error", "Unknown publishing error")
                job.last_error = error_msg[:500]
                
                # Decide whether to retry
                # Don't retry authentication/policy failures
                error_lower = error_msg.lower()
                if "authentication" in error_lower or "policy" in error_lower:
                    job.status = "failed"
                else:
                    job.status = "processing"
                
                # Write audit event for publishing attempt
                audit = AuditEvent(
                    agency_id=job.agency_id,
                    action="publishing_job_attempt",
                    resource_type="publishing_job",
                    resource_id=job.id,
                    details={
                        "platform": job.platform,
                        "error": error_msg[:200],
                        "attempts": job.attempts,
                    },
                )
                db.add(audit)
                db.commit()
                return {"success": False, "error": error_msg}