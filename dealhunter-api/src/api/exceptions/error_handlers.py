"""Flask and Connexion error adapters returning OpenAPI ProblemDetails."""

import json
import logging
from uuid import uuid4

from werkzeug.exceptions import HTTPException

from api.exceptions.error_codes import ErrorCode, HTTP_STATUS_TO_CODE
from api.exceptions.exceptions import ApiError, problem_document


def _request_metadata():
    """Return one request id and URI reference for Flask request handlers."""
    from flask import g, has_request_context, request

    if has_request_context():
        request_id = getattr(g, "request_id", None)
        if request_id is None:
            request_id = str(uuid4())
            g.request_id = request_id
        return request_id, request.path
    return str(uuid4()), None


def _problem_headers(error, request_id):
    headers = {
        name: value
        for name, value in error.headers.items()
        if name.lower() not in {"content-type", "content-length", "x-request-id"}
    }
    headers["Content-Type"] = "application/problem+json"
    headers["X-Request-ID"] = request_id
    return headers


def problem_response(code, detail=None, *, headers=None):
    """Return a Connexion-compatible response tuple for a controller error."""
    error = code if isinstance(code, ApiError) else ApiError(code, detail, headers=headers)
    request_id, instance = _request_metadata()
    return (
        problem_document(error, request_id=request_id, instance=instance),
        error.status,
        _problem_headers(error, request_id),
    )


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
        request_id, instance = _request_metadata()
        return (
            problem_document(error, request_id=request_id, instance=instance),
            error.status,
            _problem_headers(error, request_id),
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        api_error = _from_http_exception(error)
        request_id, instance = _request_metadata()
        headers = dict(error.get_response().headers)
        headers.pop("Content-Length", None)
        headers.update(_problem_headers(api_error, request_id))
        return (
            problem_document(api_error, request_id=request_id, instance=instance),
            api_error.status,
            headers,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        from flask import current_app
        request_id, instance = _request_metadata()
        current_app.logger.exception("Unhandled API error (request_id=%s)", request_id)
        api_error = ApiError(ErrorCode.INTERNAL_SERVER_ERROR)
        return (
            problem_document(api_error, request_id=request_id, instance=instance),
            api_error.status,
            _problem_headers(api_error, request_id),
        )


def connexion_error_handler(connexion_request, error):
    """Normalize errors raised by Connexion's ASGI middleware pipeline."""
    from connexion.lifecycle import ConnexionResponse

    if isinstance(error, ApiError):
        api_error = error
    else:
        api_error = _from_http_exception(error)

    request_id = str(uuid4())
    request_path = getattr(connexion_request, "path", None)
    if request_path is None:
        request_url = getattr(connexion_request, "url", None)
        request_path = getattr(request_url, "path", None)
    if api_error.status >= 500 and not isinstance(error, ApiError):
        logging.getLogger("api").error(
            "Unhandled Connexion error (request_id=%s)", request_id,
            exc_info=(type(error), error, error.__traceback__),
        )
    response_headers = {
        name: value
        for name, value in api_error.headers.items()
        if name.lower() not in {"content-type", "content-length", "x-request-id"}
    }
    response_headers["X-Request-ID"] = request_id
    return ConnexionResponse(
        status_code=api_error.status,
        content_type="application/problem+json",
        body=json.dumps(
            problem_document(
                api_error,
                request_id=request_id,
                instance=request_path,
            ),
            ensure_ascii=False,
        ),
        headers=response_headers,
    )
