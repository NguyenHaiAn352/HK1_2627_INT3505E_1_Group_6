"""PostgreSQL session and transaction helpers using the shared extension."""
from contextlib import contextmanager

from sqlalchemy.dialects.postgresql import insert as pg_insert

from api.extensions import db


def get_session():
    return db.session


@contextmanager
def transaction():
    """Own a request-level write transaction; collector owns its own transaction."""
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise


def insert_for(table):
    if get_session().get_bind().dialect.name != "postgresql":
        raise RuntimeError("DealHunter requires PostgreSQL.")
    return pg_insert(table)
