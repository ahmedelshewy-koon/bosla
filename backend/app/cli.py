"""Management CLI: `python -m app.cli <command>`.

Commands:
    seed        create the bootstrap admin + seed status mappings (idempotent)
    demo        generate a demo Excel file and import it end-to-end
    createdb    create all tables directly (dev shortcut, bypasses alembic)
"""

from __future__ import annotations

import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.constants import DEFAULT_STATUS_MAP, UserRole
from app.core.security import hash_password
from app.database.session import Base, SessionLocal, engine
from app.models.status_mapping import StatusMapping
from app.models.user import User


def createdb() -> None:
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    print("[OK] tables created")


def seed() -> None:
    import app.models  # noqa: F401
    db = SessionLocal()
    try:
        admin = db.execute(
            select(User).where(User.email == settings.FIRST_ADMIN_EMAIL)
        ).scalar_one_or_none()
        if not admin:
            db.add(User(
                name=settings.FIRST_ADMIN_NAME,
                email=settings.FIRST_ADMIN_EMAIL,
                password_hash=hash_password(settings.FIRST_ADMIN_PASSWORD),
                role=UserRole.ADMIN.value,
                is_active=True,
            ))
            print(f"[OK] admin created: {settings.FIRST_ADMIN_EMAIL}")
        else:
            print("[--] admin already exists")

        existing = {r[0] for r in db.execute(select(StatusMapping.original_value)).all()}
        added = 0
        for original, normalized in DEFAULT_STATUS_MAP.items():
            if original not in existing:
                db.add(StatusMapping(original_value=original, normalized_status=normalized))
                added += 1
        db.commit()
        print(f"[OK] status mappings seeded (+{added})")
    finally:
        db.close()


def demo() -> None:
    from app.services.demo_data import generate_and_import
    generate_and_import()


COMMANDS = {"seed": seed, "demo": demo, "createdb": createdb}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(f"usage: python -m app.cli [{'|'.join(COMMANDS)}]")
        raise SystemExit(1)
    COMMANDS[sys.argv[1]]()


if __name__ == "__main__":
    main()
