from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.deps import current_claims
from app.models import ContentItem, ClientWorkspace
from app.schemas import ContentCreate


router = APIRouter(prefix="/content", tags=["content"])


@router.get("")
async def list_content(claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(ContentItem)
        .where(ContentItem.agency_id == claims["tenant_id"])
        .order_by(ContentItem.created_at.desc())
        .limit(200)
    )
    return [
        {
            "id": x.id,
            "client_id": x.client_id,
            "title": x.title,
            "source_url": x.source_url,
            "state": x.state,
            "source_platform": x.source_platform,
        }
        for x in rows
    ]


@router.post("", status_code=201)
async def create_content(body: ContentCreate, claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    client = await db.scalar(
        select(ClientWorkspace)
        .where(ClientWorkspace.id == body.client_id, ClientWorkspace.agency_id == claims["tenant_id"])
    )
    if not client:
        raise HTTPException(status_code=404, detail="Client workspace not found")
    item = ContentItem(
        agency_id=claims["tenant_id"],
        client_id=body.client_id,
        source_video_id=body.source_video_id,
        source_url=str(body.source_url),
        title=body.title,
        description=body.description,
    )
    db.add(item)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="This source video already exists in this agency")
    await db.refresh(item)
    return {"id": item.id, "state": item.state}


@router.put("/{content_id}/approve")
async def approve_content(
    content_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Approve content, transitioning it from REVIEW to APPROVED."""
    item = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")
    
    valid_transitions_from = {"discovered", "in_review"}
    if item.state not in valid_transitions_from:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve content in state '{item.state}'. Valid transitions from: {valid_transitions_from}",
        )
    
    item.state = "approved"
    await db.commit()
    await db.refresh(item)
    return {"id": item.id, "state": item.state}


@router.put("/{content_id}/reject")
async def reject_content(
    content_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Reject content, moving it to REJECTED state."""
    item = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")
    
    if item.state == "approved":
        raise HTTPException(
            status_code=400,
            detail="Cannot reject already approved content. Use the rejection workflow for review.",
        )
    
    item.state = "rejected"
    await db.commit()
    await db.refresh(item)
    return {"id": item.id, "state": item.state}


@router.put("/{content_id}/draft")
async def save_draft(
    content_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Save content as a draft."""
    item = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")
    
    valid_transitions_from = {"approved", "in_review", "discovered"}
    if item.state not in valid_transitions_from:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot save draft from state '{item.state}'.",
        )
    
    item.state = "draft"
    await db.commit()
    await db.refresh(item)
    return {"id": item.id, "state": item.state}


@router.put("/{content_id}/schedule")
async def schedule_content(
    content_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Schedule content for publishing."""
    item = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")
    
    if item.state != "approved":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot schedule content in state '{item.state}'. Content must be approved first.",
        )
    
    item.state = "scheduled"
    await db.commit()
    await db.refresh(item)
    return {"id": item.id, "state": item.state}