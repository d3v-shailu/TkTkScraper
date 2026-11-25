import asyncio
import bcrypt
from sqlalchemy import select
from app.db import SessionLocal, init_db
from app.models import Agency, User, Membership
from app.core.config import settings


async def main():
    if settings.app_env == "production":
        raise RuntimeError("Bootstrap script is disabled in production.")
    await init_db()
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == settings.bootstrap_admin_email.lower()))
        if user:
            print("Bootstrap user already exists; no changes made.")
            return
        agency = Agency(name=settings.bootstrap_agency_name)
        user = User(
            email=settings.bootstrap_admin_email.lower(),
            password_hash=hash_password(settings.bootstrap_admin_password),
            full_name="Agency Owner",
        )
        db.add_all([agency, user])
        await db.flush()
        db.add(Membership(agency_id=agency.id, user_id=user.id, role="owner"))
        await db.commit()
        print(f"Created agency {agency.name} and owner {user.email}. Change the bootstrap password.")


asyncio.run(main())