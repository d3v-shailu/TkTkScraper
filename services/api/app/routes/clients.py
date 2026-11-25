from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.deps import current_claims
from app.models import ClientWorkspace, Membership
from app.schemas import ClientCreate, MembershipInviteCreate


router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("")
async def list_clients(claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(ClientWorkspace)
        .where(ClientWorkspace.agency_id == claims["tenant_id"])
        .order_by(ClientWorkspace.created_at.desc())
    )
    return [{"id": x.id, "name": x.name, "status": x.status} for x in rows]


@router.post("", status_code=201)
async def create_client(body: ClientCreate, claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    if claims.get("role") not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Agency admin role required")
    item = ClientWorkspace(agency_id=claims["tenant_id"], name=body.name)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": item.id, "name": item.name, "status": item.status}


@router.put("/{client_id}")
async def update_client(
    client_id: str,
    body: ClientCreate,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Edit a client workspace name."""
    if claims.get("role") not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Agency admin role required")
    client = await db.scalar(
        select(ClientWorkspace)
        .where(ClientWorkspace.id == client_id, ClientWorkspace.agency_id == claims["tenant_id"])
    )
    if not client:
        raise HTTPException(status_code=404, detail="Client workspace not found")
    client.name = body.name
    await db.commit()
    await db.refresh(client)
    return {"id": client.id, "name": client.name, "status": client.status}


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Archive a client workspace."""
    if claims.get("role") not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Agency admin role required")
    client = await db.scalar(
        select(ClientWorkspace)
        .where(ClientWorkspace.id == client_id, ClientWorkspace.agency_id == claims["tenant_id"])
    )
    if not client:
        raise HTTPException(status_code=404, detail="Client workspace not found")
    # Soft delete: set status to archived instead of actual deletion
    client.status = "archived"
    await db.commit()
    return None