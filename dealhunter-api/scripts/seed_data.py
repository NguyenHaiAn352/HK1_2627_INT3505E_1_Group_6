"""Idempotently seed the default administrator and supported platforms."""

import os

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from src.api.extensions import db
from src.api.factory import create_app
from src.api.models import Platform, User

ADMIN_EMAIL = "admin@dealhunter.vn"
PLATFORMS = (
    ("Shopee", "shopee", "https://shopee.vn"),
    ("Tiki", "tiki", "https://tiki.vn"),
    ("Lazada", "lazada", "https://www.lazada.vn"),
)


def seed_data() -> None:
    app = create_app()
    with app.app_context():
        admin = db.session.scalar(select(User).where(User.email == ADMIN_EMAIL))
        if admin is None:
            password = os.getenv("DEALHUNTER_ADMIN_PASSWORD")
            if not password:
                raise RuntimeError(
                    "Set DEALHUNTER_ADMIN_PASSWORD before creating the default admin."
                )
            username_taken = db.session.scalar(
                select(User.id).where(User.username == "admin")
            )
            if username_taken is not None:
                raise RuntimeError(
                    "Username 'admin' is already used by another account."
                )
            admin = User()
            admin.username = "admin"
            admin.email = ADMIN_EMAIL
            admin.password_hash = generate_password_hash(password)
            admin.role = "ADMIN"
            db.session.add(admin)
        elif admin.role != "ADMIN":
            raise RuntimeError(
                f"Account {ADMIN_EMAIL} exists but does not have the ADMIN role."
            )

        for name, slug, base_url in PLATFORMS:
            platform = db.session.scalar(
                select(Platform).where(Platform.slug == slug)
            )
            if platform is None:
                platform = Platform()
                platform.name = name
                platform.slug = slug
                platform.base_url = base_url
                platform.status = "ACTIVE"
                db.session.add(platform)

        db.session.commit()


if __name__ == "__main__":
    seed_data()
