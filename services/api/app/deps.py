from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jwt import PyJWKClient  # noqa
from jwt import decode as jwt_decode
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError as JWTError
from app.core.config import settings

bearer = HTTPBearer(auto_error=False)

async def current_claims(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt_decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        if not payload.get("sub") or not payload.get("tenant_id"):
            raise ValueError("Missing claims")
        return payload
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

def tenant_id(claims=Depends(current_claims)):
    return claims["tenant_id"]
