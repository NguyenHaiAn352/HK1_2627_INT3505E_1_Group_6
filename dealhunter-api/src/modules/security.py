"""JWT-backed role checks for protected API routes."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable, TypeVar, cast
from uuid import UUID

from flask.typing import ResponseReturnValue
from flask_jwt_extended import get_jwt_identity, jwt_required

from src.api.extensions import db
from src.api.models import User
from src.modules.http import error_response

ViewFunction = TypeVar("ViewFunction", bound=Callable[..., ResponseReturnValue])


def role_required(role: str) -> Callable[[ViewFunction], ViewFunction]:
    def decorator(view: ViewFunction) -> ViewFunction:
        @wraps(view)
        @jwt_required()
        def wrapped(*args: Any, **kwargs: Any) -> ResponseReturnValue:
            identity = get_jwt_identity()
            try:
                user_id = UUID(str(identity))
            except (TypeError, ValueError):
                return error_response("INVALID_TOKEN", "Invalid token identity.", 401)

            user = db.session.get(User, user_id)
            if user is None or user.role != role:
                return error_response(
                    "FORBIDDEN", "You do not have permission for this operation.", 403
                )
            return view(*args, **kwargs)

        return cast(ViewFunction, wrapped)

    return decorator
