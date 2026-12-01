"""Flask CLI entry point for migration commands on the Connexion application."""

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from api.factory import create_app  # noqa: E402


# Flask CLI needs the wrapped Flask app, while Connexion owns the HTTP/ASGI app.
# Keep schema creation under Alembic control during CLI startup.
connexion_app = create_app({"AUTO_CREATE_DB": False})
app = connexion_app.app
