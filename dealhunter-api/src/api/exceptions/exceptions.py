"""Application exceptions used to carry a stable public API error code."""

from api.exceptions.error_codes import ERROR_CATALOG, ErrorCode


class ApiError(Exception):
    """Expected API error. ``detail`` is public and must not contain secrets."""

    def __init__(self, code, detail=None, *, headers=None, errors=None):
        try:
            self.code = ErrorCode(code)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unknown API error code: {code!r}") from exc

        definition = ERROR_CATALOG[self.code]
        self.status = definition.status
        self.title = definition.title
        self.detail = detail or definition.default_detail
        self.headers = dict(headers or {})
        self.errors = list(errors) if errors is not None else None
        super().__init__(self.detail)


def problem_document(error, *, request_id=None, instance=None):
    """Build exactly the ProblemDetails shape documented by OpenAPI."""
    if not isinstance(error, ApiError):
        error = ApiError(error)
    document = {
        "type": "about:blank",
        "title": error.title,
        "status": error.status,
        "detail": error.detail,
        "code": error.code.value,
    }
    if instance:
        document["instance"] = instance
    if request_id:
        document["request_id"] = str(request_id)
    if error.errors is not None:
        document["errors"] = error.errors
    return document
