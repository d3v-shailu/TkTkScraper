from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.deps import current_claims
from app.models import ContentItem
from app.schemas import ContentCreate
import httpx
import os
import json
import time


router = APIRouter(prefix="/ai", tags=["ai"])


OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-3-haiku-20240307")
API_BASE = "https://openrouter.ai/api/v1"


@router.get("/models")
async def list_models(claims=Depends(current_claims), db: AsyncSession = Depends(get_db)):
    """List available AI models through OpenRouter."""
    if not OPENROUTER_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="OpenRouter API key not configured. Set OPENROUTER_API_KEY environment variable.",
        )
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(
                f"{API_BASE}/models",
                headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
                timeout=30,
            )
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"OpenRouter API error: {resp.text[:200]}",
                )
            models = resp.json()
            # Return user-configured model plus a few popular ones
            curated = []
            for m in models.get("data", []):
                name = m.get("name", "")
                if any(
                    x in name.lower()
                    for x in ["claude", "gpt-4", "gpt-3.5", "gemini", "llama"]
                ):
                    curated.append(
                        {
                            "id": m.get("id"),
                            "name": name,
                            "provider": m.get("provider", {}).get("name", ""),
                            "context": m.get("context", 0),
                        }
                    )
            return {"models": curated}
        except httpx.RequestError as e:
            raise HTTPException(
                status_code=502,
                detail=f"OpenRouter API request failed: {str(e)[:200]}",
            )


@router.post("/caption", response_model=dict)
async def generate_caption(
    content_id: str,
    tone: str = "neutral",
    platform: str = "tiktok",
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Generate a caption for content using OpenRouter."""
    item = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")

    if not OPENROUTER_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="OpenRouter API key not configured. Set OPENROUTER_API_KEY environment variable.",
        )

    # Build the prompt based on content details
    prompt = f"""
Create an engaging social media caption for the following content:

Title: {item.title or ''}
Description: {item.description or ''}
Source: {item.source_url}

Platform: {platform}
Tone: {tone}

 requirements:
- Keep it concise (under 200 characters)
- Include 3-5 relevant hashtags
- Make it platform-appropriate for {platform}
- Include a call-to-action
- Do not include any markdown formatting
- Return ONLY the caption and hashtags, no explanatory text
"""

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{API_BASE}/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": OPENROUTER_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 300,
                },
                timeout=60,
            )
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"OpenRouter API error: {resp.text[:300]}",
                )

            data = resp.json()
            choices = data.get("choices", [])
            if not choices or not choices[0].get("message"):
                raise HTTPException(
                    status_code=502,
                    detail="OpenRouter API returned no choices",
                )

            caption_text = choices[0]["message"]["content"].strip()

            # Extract caption and hashtags
            lines = caption_text.split()
            hashtags = [w for w in lines if w.startswith("#")]
            caption_text_no_hashtags = " ".join([w for w in lines if not w.startswith("#")])

            # If no hashtags found, add some default ones based on platform
            if not hashtags:
                if platform == "tiktok":
                    hashtags = ["#fyp", "#viral", "#tiktok"]
                elif platform == "instagram":
                    hashtags = ["#explore", "#reels", "#instagood"]
                elif platform == "facebook":
                    hashtags = ["#share", "#connect", "#fb"]
                else:
                    hashtags = []

            # Limit to 5 hashtags
            hashtags = hashtags[:5]

            # Ensure caption is not empty
            if not caption_text_no_hashtags:
                caption_text_no_hashtags = f"Check out this great content! #{' '.join(hashtags)}"

            result = {
                "caption": caption_text_no_hashtags,
                "hashtags": hashtags,
                "model": OPENROUTER_MODEL,
                "success": True,
            }

            # Track AI generation (basic)
            item.metadata_json = {
                **(item.metadata_json or {}),
                "ai_generations": (item.metadata_json or {}).get("ai_generations", 0) + 1,
                "last_ai_generation": time.time(),
                "last_ai_model": OPENROUTER_MODEL,
                "last_ai_success": True,
            }
            db.add(item)
            await db.commit()

            return result

        except httpx.RequestError as e:
            # Log the error but don't fabricate a successful response
            item.metadata_json = {
                **(item.metadata_json or {}),
                "ai_generations": (item.metadata_json or {}).get("ai_generations", 0) + 1,
                "last_ai_generation": time.time(),
                "last_ai_model": OPENROUTER_MODEL,
                "last_ai_success": False,
                "last_ai_error": str(e)[:200],
            }
            db.add(item)
            await db.commit()
            raise HTTPException(
                status_code=502,
                detail=f"OpenRouter API request failed: {str(e)[:200]}",
            )


@router.post("/hashtags", response_model=dict)
async def generate_hashtags(
    content_id: str,
    platform: str = "tiktok",
    claims=Depends(current_claims),
    db: AsyncSession = Depends(get_db),
):
    """Generate hashtags for content using OpenRouter."""
    item = await db.scalar(
        select(ContentItem)
        .where(
            ContentItem.id == content_id,
            ContentItem.agency_id == claims["tenant_id"],
        )
    )
    if not item:
        raise HTTPException(status_code=404, detail="Content not found")

    if not OPENROUTER_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="OpenRouter API key not configured. Set OPENROUTER_API_KEY environment variable.",
        )

    prompt = f"""
Generate 5-8 relevant hashtags for the following content on {platform}:

Title: {item.title or ''}
Description: {item.description or ''}

Return ONLY the hashtags (words starting with #), separated by spaces. 
Do not include any explanatory text or commentary.
"""

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{API_BASE}/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": OPENROUTER_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.5,
                    "max_tokens": 100,
                },
                timeout=60,
            )
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"OpenRouter API error: {resp.text[:300]}",
                )

            data = resp.json()
            choices = data.get("choices", [])
            if not choices or not choices[0].get("message"):
                raise HTTPException(
                    status_code=502,
                    detail="OpenRouter API returned no choices",
                )

            caption_text = choices[0]["message"]["content"].strip()

            # Extract hashtags (words starting with #)
            hashtags = [w for w in caption_text.split() if w.startswith("#")]

            # If no hashtags found, provide platform-specific defaults
            if not hashtags:
                if platform == "tiktok":
                    hashtags = ["#fyp", "#viral", "#tiktok", "#page", "#foryou"]
                elif platform == "instagram":
                    hashtags = ["#explore", "#reels", "#instagood", "#photooftheday"]
                elif platform == "facebook":
                    hashtags = ["#share", "#connect", "#fb", "#photo"]
                else:
                    hashtags = []

            hashtags = hashtags[:8]

            return {
                "hashtags": hashtags,
                "model": OPENROUTER_MODEL,
                "success": True,
            }

        except httpx.RequestError as e:
            raise HTTPException(
                status_code=502,
                detail=f"OpenRouter API request failed: {str(e)[:200]}",
            )