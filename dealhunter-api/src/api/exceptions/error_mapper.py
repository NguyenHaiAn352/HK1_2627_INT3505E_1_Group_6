"""Map framework and application exceptions to the central ApiError type."""

from connexion.exceptions import (
    ExtraParameterProblem,
    NonConformingResponseBody,
    ProblemException,
    TypeValidationError,
    UnsupportedMediaTypeProblem,
)
from starlette.exceptions import HTTPException as StarletteHTTPException
from werkzeug.exceptions import HTTPException as WerkzeugHTTPException

from api.exceptions.error_codes import ErrorCode, HTTP_STATUS_TO_CODE
from api.exceptions.exceptions import ApiError
from api.request_validation import RequestSchemaValidationProblem


CONNEXION_EXCEPTION_MAPPINGS = {
    NonConformingResponseBody: ErrorCode.INTERNAL_SERVER_ERROR,
    RequestSchemaValidationProblem: ErrorCode.UNPROCESSABLE_CONTENT,
    ExtraParameterProblem: ErrorCode.UNPROCESSABLE_CONTENT,
    TypeValidationError: ErrorCode.UNPROCESSABLE_CONTENT,
    UnsupportedMediaTypeProblem: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
}

# Applications may add domain/library exception mappings during startup.
REGISTERED_EXCEPTION_MAPPINGS = {}


def register_exception_mapping(exception_type, error_code):
    """Register a non-HTTP exception class with a public API error code."""
    if not isinstance(exception_type, type) or not issubclass(exception_type, BaseException):
        raise TypeError("exception_type must be an Exception class")
    REGISTERED_EXCEPTION_MAPPINGS[exception_type] = ErrorCode(error_code)


def _exception_headers(error):
    headers = getattr(error, "headers", None) or {}
    if not headers and isinstance(error, WerkzeugHTTPException):
        headers = error.get_response().headers
    return {
        name: value
        for name, value in dict(headers).items()
        if name.lower() not in {"content-type", "content-length", "x-request-id"}
    }


def _connexion_mapping(error):
    for exception_type, code in CONNEXION_EXCEPTION_MAPPINGS.items():
        if isinstance(error, exception_type):
            # Response validation details can include generated values and schema
            # internals. Keep those in the server log, but never in the client error.
            detail = (
                error.detail
                if isinstance(error, ProblemException)
                and code is not ErrorCode.INTERNAL_SERVER_ERROR
                else None
            )
            return ApiError(code, detail, headers=_exception_headers(error))
    return None


def _http_mapping(error):
    if not isinstance(error, (StarletteHTTPException, WerkzeugHTTPException)):
        return None

    status = (
        getattr(error, "status_code", None)
        or getattr(error, "code", None)
        or getattr(error, "status", None)
    )
    if not isinstance(status, int) or not 400 <= status <= 599:
        return ApiError(ErrorCode.INTERNAL_SERVER_ERROR)

    code = HTTP_STATUS_TO_CODE.get(status)
    if code is None:
        code = ErrorCode.BAD_REQUEST if status < 500 else ErrorCode.INTERNAL_SERVER_ERROR

    # Connexion ProblemException details are already formatted for clients.
    # Do not expose exception descriptions or details from server errors.
    detail = None
    if status < 500 and isinstance(error, ProblemException):
        detail = error.detail
    return ApiError(code, detail, headers=_exception_headers(error))


def map_exception(error):
    """Return an ApiError using specific mappings before safe fallbacks."""
    if isinstance(error, ApiError):
        return error

    mapped = _connexion_mapping(error)
    if mapped is not None:
        return mapped

    mapped = _http_mapping(error)
    if mapped is not None:
        return mapped

    for exception_type, code in REGISTERED_EXCEPTION_MAPPINGS.items():
        if isinstance(error, exception_type):
            return ApiError(code)

    return ApiError(ErrorCode.INTERNAL_SERVER_ERROR)
