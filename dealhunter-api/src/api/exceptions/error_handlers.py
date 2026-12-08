"""Register Flask and Connexion adapters for centralized Problem Details."""

import json
import logging
from uuid import uuid4

from werkzeug.exceptions import HTTPException as WerkzeugHTTPException

from api.exceptions.error_codes import ErrorCode
from api.exceptions.error_mapper import map_exception
from api.exceptions.exceptions import ApiError
from api.exceptions.problem_details import problem_document

logger = logging.getLogger("api.errors")


def _request_id():
    """Return the Flask request ID, creating it once if needed."""
    from flask import g, has_request_context

    if not has_request_context():
        return str(uuid4())
    current = getattr(g, "request_id", None)
    if current is None:
        current = str(uuid4())
        g.request_id = current
    return current


def _request_path():
    from flask import has_request_context, request

    return request.path if has_request_context() else None


def _problem_headers(api_error, request_id):
    headers = dict(api_error.headers)
    headers["Content-Type"] = "application/problem+json"
    headers["X-Request-ID"] = request_id
    return headers


def _flask_problem_response(error):
    api_error = map_exception(error)
    request_id = _request_id()
    if api_error.code == ErrorCode.INTERNAL_SERVER_ERROR:
        error_info = getattr(error, "__traceback__", None)
        logger.error(
            "Internal API error (request_id=%s)",
            request_id,
            exc_info=(type(error), error, error_info) if error_info else None,
        )
    return (
        problem_document(
            api_error,
            request_id=request_id,
            instance=_request_path(),
        ),
        api_error.status,
        _problem_headers(api_error, request_id),
    )


def register_flask_error_handlers(app):
    """Register request IDs and one response adapter on the existing Flask app."""
    @app.errorhandler(400)
    def handle_bad_request(error):
     logger.warning(
        "Flask caught 400: %s.%s",
        type(error).__module__,
        type(error).__name__,
    )
    # Giữ nguyên logic xử lý hiện tại của bạn
    @app.before_request
    def assign_request_id():
        from flask import g

        if getattr(g, "request_id", None) is None:
            g.request_id = str(uuid4())

    @app.after_request
    def include_request_id(response):
        response.headers.setdefault("X-Request-ID", _request_id())
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return _flask_problem_response(error)

    @app.errorhandler(WerkzeugHTTPException)
    def handle_http_error(error):
        return _flask_problem_response(error)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        return _flask_problem_response(error)


def connexion_error_handler(connexion_request, error):
    logger.warning(
    "Connexion exception: class=%s.%s, status=%r, detail=%r",
    type(error).__module__,
    type(error).__name__,
    getattr(error, "status", None),
    getattr(error, "detail", None),
    )
    """Connexion 3 error callback; keep request IDs in body, headers and logs aligned."""
    from connexion.lifecycle import ConnexionResponse

    api_error = map_exception(error)
    request_id = str(uuid4())
    request_path = getattr(connexion_request, "path", None)
    if request_path is None:
        request_url = getattr(connexion_request, "url", None)
        request_path = getattr(request_url, "path", None)

    if api_error.code == ErrorCode.INTERNAL_SERVER_ERROR:
        logger.error(
            "Unhandled Connexion error (request_id=%s)",
            request_id,
            exc_info=(type(error), error, error.__traceback__),
        )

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
        headers=_problem_headers(api_error, request_id),
    )
