"""Flask CLI entry point for Alembic migrations on the Connexion app."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from src.api.factory import create_app  # noqa: E402


# Flask CLI requires the wrapped Flask instance. Keep schema changes controlled
# by Alembic instead of calling db.create_all() while importing this module.
connexion_app = create_app({"AUTO_CREATE_DB": False})
app = connexion_app.app
