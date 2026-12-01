"""Application factory used by Flask CLI and scripts."""

import os
from importlib import import_module
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask
from sqlalchemy.exc import SQLAlchemyError

from src.api.extensions import db, jwt, migrate
from src.modules.http import error_response


def create_app(test_config: dict[str, object] | None = None) -> Flask:
    load_dotenv()

    max_pages = os.getenv("ACCESSTRADE_MAX_PAGES")
    app = Flask(__name__)
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.getenv(
            "DATABASE_URL", "postgresql+psycopg2://localhost/dealhunter"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY"),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=30),
        ACCESSTRADE_PAGE_SIZE=int(os.getenv("ACCESSTRADE_PAGE_SIZE", "100")),
        ACCESSTRADE_MAX_PAGES=int(max_pages) if max_pages else None,
    )
    if test_config is not None:
        app.config.update(test_config)

    db.init_app(app)

    # Register mapped classes before Flask-Migrate inspects db.metadata.
    import_module("src.api.models")

    jwt.init_app(app)
    migrate.init_app(app, db, directory="alembic", compare_type=True)

    @jwt.unauthorized_loader
    def missing_jwt(reason: str):
        return error_response("AUTH_REQUIRED", reason, 401)

    @jwt.invalid_token_loader
    def invalid_jwt(reason: str):
        return error_response("INVALID_TOKEN", reason, 401)

    @jwt.expired_token_loader
    def expired_jwt(_header: dict[str, object], _payload: dict[str, object]):
        return error_response("TOKEN_EXPIRED", "Access token has expired.", 401)

    @app.errorhandler(SQLAlchemyError)
    def handle_database_error(error: SQLAlchemyError):
        db.session.rollback()
        app.logger.exception("Database request failed", exc_info=error)
        return error_response(
            "DATABASE_ERROR", "A database operation failed.", 500
        )

    from src.modules.collection_jobs.routes import collection_jobs_bp
    from src.modules.platforms.routes import platforms_bp
    from src.modules.vouchers.routes import vouchers_bp

    app.register_blueprint(platforms_bp)
    app.register_blueprint(vouchers_bp)
    app.register_blueprint(collection_jobs_bp)
    return app