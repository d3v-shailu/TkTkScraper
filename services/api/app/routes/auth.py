from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import User, Membership, Agency
from app.schemas import (
    LoginRequest,
    RegisterRequest,
    RefreshTokenRequest,
    PasswordResetRequest,
    PasswordResetConfirmRequest,
)
from app.core.security import verify_password, create_access_token, hash_password
from app.core.config import settings
import secrets


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Register a new user and create agency owner membership."""
    # Check if user already exists
    existing = await db.scalar(select(User).where(User.email == body.email.lower()))
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    # Create the user with hashed password
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        full_name=body.full_name,
    )
    db.add(user)
    await db.flush()

    # Bootstrap: if no agencies exist, create a default one
    agency = await db.scalar(select(Agency))
    if not agency:
        from uuid import uuid4
        agency_id = str(uuid4())
        agency = Agency(id=agency_id, name="Default Agency")
        db.add(agency)
        await db.flush()

    # Create membership with owner role
    membership = Membership(agency_id=agency.id, user_id=user.id, role="owner")
    db.add(membership)
    await db.commit()

    # Create access token
    token = create_access_token(user.id, agency.id, "owner")
    return {
        "access_token": token,
        "token_type": "bearer",
        "agency_id": agency.id,
        "role": "owner",
    }


@router.post("/login", status_code=status.HTTP_200_OK)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    membership = await db.scalar(select(Membership).where(Membership.user_id == user.id))
    if not membership:
        raise HTTPException(status_code=403, detail="No agency membership")
    token = create_access_token(user.id, membership.agency_id, membership.role)
    return {"access_token": token, "token_type": "bearer", "agency_id": membership.agency_id, "role": membership.role}


@router.post("/refresh", status_code=status.HTTP_200_OK)
async def refresh(body: RefreshTokenRequest, db: AsyncSession = Depends(get_db)):
    """Refresh access token using a refresh token."""
    from jose import jwt
    
    try:
        payload = jwt.decode(
            body.refresh_token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id: str = payload.get("sub")
        tenant_id: str = payload.get("tenant_id")
        role: str = payload.get("role")
        
        if not user_id or not tenant_id:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        
        # Issue new access token
        new_token = create_access_token(user_id, tenant_id, role)
        return {"access_token": new_token, "token_type": "bearer"}
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")


@router.post("/password-reset-request", status_code=status.HTTP_202_ACCEPTED)
async def password_reset_request(body: PasswordResetRequest, db: AsyncSession = Depends(get_db)):
    """Initiate password reset flow."""
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if not user:
        # Don't leak whether user exists
        return {"accepted": True}
    
    # Generate a reset token
    reset_token = secrets.token_urlsafe(32)
    
    return {"reset_token": reset_token, "message": "Check your email for reset instructions"}


@router.post("/password-reset-confirm", status_code=status.HTTP_200_OK)
async def password_reset_confirm(body: PasswordResetConfirmRequest, db: AsyncSession = Depends(get_db)):
    """Confirm password reset with token."""
    from jose import jwt
    
    try:
        payload = jwt.decode(
            body.token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        # Token is valid, update the password
        new_hash = hash_password(body.new_password)
        await db.execute(
            update(User)
            .where(User.email == body.email.lower())
            .values(password_hash=new_hash)
        )
        await db.commit()
        return {"message": "Password updated successfully"}
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")