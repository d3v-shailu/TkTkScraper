import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, Index
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.deps import current_claims
from app.models import ContentItem, SocialAccount, PublishingJob
from app.schemas import PublishRequest
from app.worker.tasks import run_publish
import re


router = APIRouter(prefix="/publishing-jobs", tags=["publishing"])


@router.get("")
async def list_jobs(claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(PublishingJob)
        .where(PublishingJob.agency_id == claims["tenant_id"])
        .order_by(PublishingJob.created_at.desc())
        .limit(200)
    )
    return [
        {
            "id": x.id,
            "content_id": x.content_id,
            "platform": x.platform,
            "status": x.status,
            "attempts": x.attempts,
            "scheduled_at": x.scheduled_at.isoformat() if x.scheduled_at else None,
            "external_post_id": x.external_post_id,
        }
        for x in rows
    ]


@router.post("/{content_id}", status_code=202)
async def queue_publish(
    content_id: str,
    body: PublishRequest,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Queue a content item for publishing to a social account."""
    # Validate content exists and belongs to the agency
    content = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not content:
        raise HTTPException(status_code=404, detail="Content not found for this agency")

    # Validate social account exists and belongs to the same agency/client
    account = await db.scalar(
        select(SocialAccount)
        .where(
            SocialAccount.id == body.social_account_id,
            SocialAccount.agency_id == claims["tenant_id"],
        )
    )
    if not account:
        raise HTTPException(status_code=404, detail="Social account not found for this agency")

    # Validate content and account belong to the same client
    if content.client_id != account.client_id:
        raise HTTPException(
            status_code=400,
            detail="Content and social account must belong to the same client workspace",
        )

    # Generate idempotency key
    scheduled_str = body.scheduled_at.isoformat() if body.scheduled_at else "now"
    idempotency_key = f"{content.id}:{account.id}:{scheduled_str}"

    # Check for existing job with same idempotency key (duplicate prevention)
    existing = await db.scalar(
        select(PublishingJob)
        .where(PublishingJob.idempotency_key == idempotency_key)
    )
    if existing:
        return {
            "job_id": existing.id,
            "status": existing.status,
            "message": "A publishing job with this idempotency key already exists.",
        }

    job = PublishingJob(
        agency_id=claims["tenant_id"],
        client_id=content.client_id,
        content_id=content.id,
        social_account_id=account.id,
        platform=account.platform,
        scheduled_at=body.scheduled_at,
        idempotency_key=idempotency_key,
        status="queued",
        attempts=0,
    )
    db.add(job)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        # Check if a job with this key was created concurrently
        existing = await db.scalar(
            select(PublishingJob).where(PublishingJob.idempotency_key == idempotency_key)
        )
        if existing:
            return {
                "job_id": existing.id,
                "status": existing.status,
            }
        raise

    await db.refresh(job)

    # Enqueue background publishing task
    if not body.scheduled_at:
        run_publish.delay(job.id)

    return {"job_id": job.id, "status": job.status}