"""Centralized API error codes, mapping and response handlers."""

from api.exceptions.error_codes import ERROR_CATALOG, ErrorCode
from api.exceptions.error_handlers import (
    connexion_error_handler,
    register_flask_error_handlers,
)
from api.exceptions.error_mapper import map_exception, register_exception_mapping
from api.exceptions.exceptions import ApiError
from api.exceptions.problem_details import problem_document

__all__ = [
    "ERROR_CATALOG",
    "ErrorCode",
    "ApiError",
    "map_exception",
    "register_exception_mapping",
    "problem_document",
    "register_flask_error_handlers",
    "connexion_error_handler",
]
