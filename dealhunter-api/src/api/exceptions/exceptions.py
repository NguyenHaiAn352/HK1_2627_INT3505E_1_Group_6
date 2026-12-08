"""Application exceptions carrying a stable public API error code."""

from api.exceptions.error_codes import ERROR_CATALOG, ErrorCode


class ApiError(Exception):
    """Expected API error. ``detail`` is public and must not contain secrets."""

    def __init__(self, code, detail=None, *, headers=None, errors=None):
        try:
            self.code = ErrorCode(getattr(code, "value", code))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Unknown API error code: {code!r}") from exc

        definition = ERROR_CATALOG[self.code]
        self.status = definition.status
        self.title = definition.title
        self.detail = detail if detail is not None else definition.default_detail
        self.headers = dict(headers or {})
        self.errors = list(errors) if errors is not None else None
        super().__init__(self.detail)


from api.exceptions.problem_details import problem_document


__all__ = ["ApiError", "problem_document"]
