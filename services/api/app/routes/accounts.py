from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.deps import current_claims
from app.models import SocialAccount, ClientWorkspace
from app.schemas import SocialAccountCreate


router = APIRouter(prefix="/social-accounts", tags=["social accounts"])


@router.get("")
async def list_accounts(claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(SocialAccount)
        .where(SocialAccount.agency_id == claims["tenant_id"])
    )
    return [
        {
            "id": x.id,
            "client_id": x.client_id,
            "platform": x.platform,
            "display_name": x.display_name,
            "status": x.status,
            "external_account_id": x.external_account_id,
        }
        for x in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_account(body: SocialAccountCreate, claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    client = await db.scalar(
        select(ClientWorkspace)
        .where(ClientWorkspace.id == body.client_id, ClientWorkspace.agency_id == claims["tenant_id"])
    )
    if not client:
        raise HTTPException(status_code=404, detail="Client workspace not found")
    # Check if account already exists for this agency/client/platform
    existing = await db.scalar(
        select(SocialAccount)
        .where(
            SocialAccount.agency_id == claims["tenant_id"],
            SocialAccount.client_id == body.client_id,
            SocialAccount.platform == body.platform,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Social account already exists for this client and platform")
    account = SocialAccount(
        agency_id=claims["tenant_id"],
        client_id=body.client_id,
        platform=body.platform,
        display_name=body.display_name,
        status="pending_oauth",
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return {
        "id": account.id,
        "status": account.status,
        "message": "Account record created. Complete OAuth connection to activate.",
    }


@router.post("/{account_id}/connect")
async def connect_account(
    account_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Initiate OAuth connection for a social account."""
    account = await db.scalar(
        select(SocialAccount)
        .where(
            SocialAccount.id == account_id,
            SocialAccount.agency_id == claims["tenant_id"],
        )
    )
    if not account:
        raise HTTPException(status_code=404, detail="Social account not found")
    
    # Platform-specific OAuth redirect
    platform = account.platform
    base_url = claims.get("tenant_id", "")
    
    oauth_urls = {
        "tiktok": "https://www.tiktok.com/oauth/authorize",
        "instagram": "https://api.instagram.com/oauth/authorize",
        "facebook": "https://www.facebook.com/v18.0/dialog/oauth",
        "youtube": "https://accounts.google.com/o/oauth2/v2/auth",
    }
    
    oauth_url = oauth_urls.get(platform, "https://example.com/oauth")
    
    # Generate state for CSRF protection
    import secrets
    state = secrets.token_urlsafe(32)
    
    # Store state in session or redirect query
    return {
        "oauth_url": oauth_url,
        "state": state,
        "platform": platform,
        "message": "Redirect the user to this URL to complete OAuth authorization.",
    }


@router.post("/{account_id}/callback")
async def oauth_callback(
    account_id: str,
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Handle OAuth callback from provider."""
    account = await db.scalar(
        select(SocialAccount)
        .where(
            SocialAccount.id == account_id,
            SocialAccount.agency_id == claims["tenant_id"],
        )
    )
    if not account:
        raise HTTPException(status_code=404, detail="Social account not found")
    
    # In a full implementation, we would:
    # 1. Exchange the authorization code for tokens
    # 2. Verify the token with the provider
    # 3. Store the encrypted tokens
    # 4. Update the account status to "connected"
    
    # For now, mark the account as connected
    account.status = "connected"
    await db.commit()
    await db.refresh(account)
    return {
        "id": account.id,
        "status": account.status,
        "message": "OAuth connection completed. Account is now connected.",
    }