import sys
import logging
from pathlib import Path

import connexion
from connexion.datastructures import MediaTypeDict
from connexion.exceptions import ProblemException
from connexion.options import SwaggerUIOptions
from connexion.validators import VALIDATOR_MAP
from dotenv import load_dotenv
from connexion.middleware import MiddlewarePosition
from starlette.middleware.cors import CORSMiddleware

from api.config import Config
from api.exceptions import (
    ApiError,
    connexion_error_handler,
    register_flask_error_handlers,
)
from api.extensions import db, jwt, limiter, migrate
from api.services.saved_voucher_services import SavedVoucherService
from api.services.notification_services import NotificationService
from api.services.auth_service import AuthService
from api.services.google_oauth_service import GoogleOAuthService
from api.services.catalog_service import CatalogService
from api.services.collection_service import CollectionService
from api.services.interaction_service import InteractionService
from api.services.preference_service import PreferenceService
from api.services.recommendation_service import RecommendationService
from api.services.user_service import UserService
from api.services.voucher_services import VoucherService
from api.services.extension_match_service import ExtensionMatchService
from api.services.billing_service import BillingService
from api.ml.recommender import VoucherRecommender
from api.request_validation import UnprocessableJSONRequestBodyValidator
from flask_limiter.errors import RateLimitExceeded
from flask import g, jsonify, request, send_from_directory
from flask_jwt_extended import decode_token

import api.models


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OPENAPI_FILE = PROJECT_ROOT / "openapi" / "openapi.yaml"
OPENAPI_V2_FILE = (
    PROJECT_ROOT / "openapi" / "openapi_v2.yaml"
)

SOURCE_ROOT = PROJECT_ROOT / "src"
LOGGER = logging.getLogger(__name__)

if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


def create_app(test_config=None):
    load_dotenv(PROJECT_ROOT / ".env")

    api = connexion.FlaskApp(
        __name__,
        specification_dir=str(OPENAPI_FILE.parent),
        strict_validation=True,
        validate_responses=True,
        pythonic_params=True,
    )
    flask_app = api.app
    flask_app.config.from_object(Config)

    if test_config:
        flask_app.config.update(test_config)

    frontend_dist = PROJECT_ROOT / "frontend" / "dist"
    if frontend_dist.is_dir():
        @flask_app.route("/", defaults={"path": ""})
        @flask_app.route("/<path:path>")
        def serve_frontend(path):
            if path.startswith("api/") or path.startswith("ui/") or path.startswith("openapi"):
                return jsonify({
                    "success": False,
                    "error": {"code": "NOT_FOUND", "message": "Không tìm thấy tài nguyên."},
                }), 404
            requested = frontend_dist / path
            if path and requested.is_file():
                return send_from_directory(frontend_dist, path)
            return send_from_directory(frontend_dist, "index.html")
    extension_origins = flask_app.config.get("CHROME_EXTENSION_ORIGINS", [])
    allowed_extension_origins = {
        origin.strip()
        for origin in extension_origins
        if origin.strip()
    }
    web_origins = {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://hk1-2627-int3505e-1-group-6.onrender.com",
    }
    api.add_middleware(
        CORSMiddleware,
        position=MiddlewarePosition.BEFORE_EXCEPTION,
        allow_origins=[
            *allowed_extension_origins,
            *web_origins,
        ],
        allow_origin_regex=r"^chrome-extension://[a-p]{32}$"
        if flask_app.config.get("TESTING")
        else None,
        allow_methods=["POST", "GET", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["content-type", "authorization", "accept"],
        max_age=600,
    )

    if not flask_app.config.get("TESTING"):
        weak_secrets = {
            "development-only-change-me-use-env-in-prod",
            "dealhunter-secret-key",
            "dealhunter-jwt-secret",
        }
        if (
            not flask_app.config.get("SECRET_KEY")
            or flask_app.config["SECRET_KEY"] in weak_secrets
            or not flask_app.config.get("JWT_SECRET_KEY")
            or flask_app.config["JWT_SECRET_KEY"] in weak_secrets
        ):
            raise RuntimeError(
                "SECRET_KEY and JWT_SECRET_KEY must be strong environment-specific values"
            )

    @flask_app.errorhandler(RateLimitExceeded)
    def rate_limit_handler(exc):
        return jsonify({
            "success": False,
            "error": {
                "code": "RATE_LIMITED",
                "message": "Too many requests.",
            },
        }), 429

    register_flask_error_handlers(flask_app)

    api.add_error_handler(ApiError, connexion_error_handler)
    api.add_error_handler(ProblemException, connexion_error_handler)
    api.add_error_handler(Exception, connexion_error_handler)

    Path(flask_app.instance_path).mkdir(
        parents=True, exist_ok=True
    )

    db.init_app(flask_app)
    migrate.init_app(flask_app, db, directory=str(PROJECT_ROOT / "alembic"))
    jwt.init_app(flask_app)
    limiter.init_app(flask_app)
    billing = BillingService()
    flask_app.extensions["billing_service"] = billing
    
    @flask_app.before_request
    def enforce_api_monthly_quota():
        path = request.path
        if (
            request.method == "OPTIONS"
            or not path.startswith("/api/")
            or path.startswith("/api/v1/auth/")
            or path.startswith("/api/v1/billing/")
            or path in {"/openapi.json", "/ui"}
        ):
            return None
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        try:
            claims = decode_token(header.removeprefix("Bearer ").strip())
            subject = claims.get("sub")
            if not subject:
                return None
            billing.check_quota(subject)
            g.billing_subject = str(subject)
        except ApiError:
            raise
        except Exception:
            return None
        return None

    @flask_app.after_request
    def record_api_usage(response):
        subject = getattr(g, "billing_subject", None)
        if subject and 200 <= response.status_code < 400:
            try:
                billing.record_successful_request(subject)
            except Exception:
                LOGGER.warning("Could not record API usage.", exc_info=True)
        return response

    if flask_app.config.get("AUTO_CREATE_DB"):
        with flask_app.app_context():
            db.create_all()
            billing.ensure_default_plans()
    elif not flask_app.config.get("TESTING"):
        with flask_app.app_context():
            try:
                billing.ensure_default_plans()
            except Exception:
                LOGGER.warning(
                    "Billing plan seed skipped; database migration may be pending.",
                    exc_info=True,
                )

    flask_app.extensions["saved_voucher_service"] = (
        SavedVoucherService()
    )

    flask_app.extensions["notification_service"] = (
        NotificationService()
    )
    flask_app.extensions["auth_service"] = AuthService()
    flask_app.extensions["google_oauth_service"] = GoogleOAuthService()
    flask_app.extensions["catalog_service"] = CatalogService()
    flask_app.extensions["voucher_service"] = VoucherService()
    flask_app.extensions["preference_service"] = PreferenceService()
    flask_app.extensions["user_service"] = UserService()
    flask_app.extensions["collection_service"] = CollectionService()
    recommender = VoucherRecommender()
    flask_app.extensions["voucher_recommender"] = recommender
    flask_app.extensions["recommendation_service"] = RecommendationService(
        recommender
    )
    flask_app.extensions["extension_match_service"] = ExtensionMatchService(
        recommender
    )
    if not flask_app.config.get("TESTING"):
        import threading

        def warm_up_recommender():
            with flask_app.app_context():
                recommender.warm_up()

        threading.Thread(
            target=warm_up_recommender,
            name="voucher-recommender-warmup",
            daemon=True,
        ).start()
    flask_app.extensions["interaction_service"] = InteractionService()

    from api.controllers.auth import configure_security_app

    configure_security_app(flask_app)

    body_validators = MediaTypeDict(VALIDATOR_MAP["body"])
    body_validators["*/*json"] = UnprocessableJSONRequestBodyValidator

    api.add_api(
        str(OPENAPI_FILE),
        validate_responses=True,
        strict_validation=True,
        pythonic_params=True,
        resolver_error=501,
        validator_map={"body": body_validators},
        swagger_ui_options=SwaggerUIOptions(
            swagger_ui=True,
            swagger_ui_path="/ui",
            spec_path="/openapi.json",
        ),
    )

    api.add_api(
        str(OPENAPI_V2_FILE),
        validate_responses=True,
        strict_validation=True,
        pythonic_params=True,
        resolver_error=501,
        validator_map={"body": body_validators},
        swagger_ui_options=SwaggerUIOptions(
            swagger_ui=True,
            swagger_ui_path="/ui",
            spec_path="/openapi.json",
        ),
    )

    if flask_app.config.get("AUTO_CREATE_DB"):
        with flask_app.app_context():
            db.create_all()

    return api
