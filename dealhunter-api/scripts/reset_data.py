"""Remove all data while preserving schema and Alembic migration history."""

from sqlalchemy import text

from api.extensions import db
from api.factory import create_app


def reset_data() -> None:
    app = create_app()

    with app.app.app_context():
        tables = db.session.execute(
            text("""
                SELECT tablename
                FROM pg_tables
                WHERE schemaname = 'public'
                  AND tablename != 'alembic_version'
            """)
        ).scalars().all()

        if not tables:
            print("No tables found.")
            return

        quoted_tables = ", ".join(f'"{table}"' for table in tables)

        db.session.execute(
            text(
                f"TRUNCATE TABLE {quoted_tables} "
                "RESTART IDENTITY CASCADE"
            )
        )

        db.session.commit()

        print(f"Cleared {len(tables)} tables.")
        print("Schema preserved.")
        print("Alembic migration history preserved.")


if __name__ == "__main__":
    reset_data()