import sys
from pathlib import Path

import connexion
from dotenv import load_dotenv

from api.config import Config
from api.exceptions import (
    ApiError,
    connexion_error_handler,
    register_flask_error_handlers,
)
from api.extensions import db, jwt, migrate
from api.services.saved_voucher_services import SavedVoucherService
from api.services.notification_services import NotificationService

import api.models


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OPENAPI_FILE = PROJECT_ROOT / "openapi" / "openapi.yaml"

SOURCE_ROOT = PROJECT_ROOT / "src"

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

    register_flask_error_handlers(flask_app)

    api.add_error_handler(ApiError, connexion_error_handler)
    api.add_error_handler(Exception, connexion_error_handler)

    Path(flask_app.instance_path).mkdir(
        parents=True, exist_ok=True
    )

    db.init_app(flask_app)
    migrate.init_app(flask_app, db)
    jwt.init_app(flask_app)

    flask_app.extensions["saved_voucher_service"] = (
        SavedVoucherService()
    )

    flask_app.extensions["notification_service"] = (
        NotificationService()
    )

    from api.controllers.auth import configure_security_app

    configure_security_app(flask_app)

    api.add_api(
        str(OPENAPI_FILE),
        validate_responses=True,
        strict_validation=True,
        pythonic_params=True,
        resolver_error=501,
    )

    if flask_app.config.get("AUTO_CREATE_DB"):
        with flask_app.app_context():
            db.create_all()

    return api