"""RFC 9457 Problem Details response document construction."""

from api.exceptions.error_codes import ERROR_CATALOG


def problem_document(error, *, request_id=None, instance=None):
    """Build a consistent Problem Details document for an ApiError."""
    from api.exceptions.exceptions import ApiError

    if not isinstance(error, ApiError):
        error = ApiError(error)

    document = {
        "type": "about:blank",
        "title": error.title,
        "status": error.status,
        "detail": (
            error.detail
            if error.status < 500
            else ERROR_CATALOG[error.code].default_detail
        ),
        "code": error.code.value,
    }
    if instance:
        document["instance"] = instance
    if request_id:
        document["request_id"] = str(request_id)
    if error.errors is not None:
        document["errors"] = error.errors
    return document
