"""Flask and Connexion error adapters returning OpenAPI ProblemDetails."""

import json
import logging
from uuid import uuid4

from werkzeug.exceptions import HTTPException

from api.exceptions.error_codes import ErrorCode, HTTP_STATUS_TO_CODE
from api.exceptions.exceptions import ApiError, problem_document


def problem_response(code, detail=None, *, headers=None):
    """Return a Connexion-compatible response tuple for a controller error."""
    error = code if isinstance(code, ApiError) else ApiError(code, detail, headers=headers)
    response_headers = {"Content-Type": "application/problem+json"}
    response_headers.update(error.headers)
    return problem_document(error), error.status, response_headers


def _from_http_exception(error):
    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    if not isinstance(status, int) or not 400 <= status <= 599:
        status = 500
    code = HTTP_STATUS_TO_CODE.get(status, ErrorCode.INTERNAL_SERVER_ERROR)
    return ApiError(code)


def register_flask_error_handlers(app):
    """Register consistent handlers for Flask routes and request IDs."""
    @app.before_request
    def assign_request_id():
        from flask import g
        g.request_id = str(uuid4())

    @app.after_request
    def include_request_id(response):
        from flask import g
        response.headers.setdefault("X-Request-ID", getattr(g, "request_id", str(uuid4())))
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        headers = {"Content-Type": "application/problem+json", **error.headers}
        return problem_document(error), error.status, headers

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        api_error = _from_http_exception(error)
        headers = dict(error.get_response().headers)
        headers["Content-Type"] = "application/problem+json"
        return problem_document(api_error), api_error.status, headers

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        from flask import g, current_app
        request_id = getattr(g, "request_id", str(uuid4()))
        current_app.logger.exception("Unhandled API error (request_id=%s)", request_id)
        api_error = ApiError(ErrorCode.INTERNAL_SERVER_ERROR)
        return problem_document(api_error), api_error.status, {
            "Content-Type": "application/problem+json",
            "X-Request-ID": request_id,
        }


def connexion_error_handler(connexion_request, error):
    """Normalize errors raised by Connexion's ASGI middleware pipeline."""
    from connexion.lifecycle import ConnexionResponse

    if isinstance(error, ApiError):
        api_error = error
    else:
        api_error = _from_http_exception(error)

    request_id = str(uuid4())
    if api_error.status >= 500 and not isinstance(error, ApiError):
        logging.getLogger("api").error(
            "Unhandled Connexion error (request_id=%s)", request_id,
            exc_info=(type(error), error, error.__traceback__),
        )
    return ConnexionResponse(
        status_code=api_error.status,
        content_type="application/problem+json",
        body=json.dumps(problem_document(api_error), ensure_ascii=False),
        headers={"X-Request-ID": request_id, **api_error.headers},
    )
