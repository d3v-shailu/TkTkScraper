from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.deps import current_claims
from app.models import User, Membership


router = APIRouter(prefix="/memberships", tags=["memberships"])


@router.post("/invite", status_code=status.HTTP_201_CREATED)
async def invite_member(
    body: dict,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Invite a team member to the agency."""
    if claims.get("role") not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Agency admin role required")
    
    email = body.get("email", "").lower()
    role = body.get("role", "member")
    
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    
    # Check if user with this email already exists
    existing_user = await db.scalar(select(User).where(User.email == email))
    
    if not existing_user:
        raise HTTPException(
            status_code=404, 
            detail="User with this email not found. They may need to register first."
        )
    
    # Check if already a member
    existing_membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == existing_user.id,
            Membership.agency_id == claims["tenant_id"],
        )
    )
    if existing_membership:
        raise HTTPException(
            status_code=400, 
            detail="User is already a member of this agency"
        )
    
    # Validate role
    valid_roles = ("owner", "admin", "manager", "editor", "viewer")
    if role not in valid_roles:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid role. Must be one of: {', '.join(valid_roles)}"
        )
    
    membership = Membership(
        agency_id=claims["tenant_id"],
        user_id=existing_user.id,
        role=role,
    )
    db.add(membership)
    await db.commit()
    await db.refresh(membership)
    return {
        "id": membership.id,
        "agency_id": membership.agency_id,
        "user_id": membership.user_id,
        "role": membership.role,
    }


@router.get("")
async def list_members(claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    """List all members of the agency."""
    rows = await db.scalars(
        select(Membership, User)
        .join(User, Membership.user_id == User.id)
        .where(Membership.agency_id == claims["tenant_id"])
    )
    members = []
    for membership, user in rows:
        members.append({
            "id": membership.id,
            "user_id": membership.user_id,
            "email": user.email,
            "full_name": user.full_name,
            "role": membership.role,
            "created_at": membership.created_at.isoformat() if membership.created_at else None,
        })
    return members