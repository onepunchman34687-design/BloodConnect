"""Consistent JSON errors.

Rules:
* The browser never sees a stack trace or an internal detail.
* Every error has a short machine code so the frontend can react to it.
"""

import logging

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


class ApiError(Exception):
    """An expected error that becomes a JSON response."""

    def __init__(
        self,
        message: str,
        status: int = 400,
        code: str = "bad_request",
        fields: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.fields = fields or {}

    def to_response(self):
        payload = {"error": self.message, "code": self.code}
        if self.fields:
            payload["fields"] = self.fields
        return jsonify(payload), self.status


def register_error_handlers(app: Flask) -> None:
    from flask_wtf.csrf import CSRFError

    @app.errorhandler(ApiError)
    def _api_error(err: ApiError):
        return err.to_response()

    @app.errorhandler(CSRFError)
    def _csrf_error(err: CSRFError):
        # The frontend fetches a fresh token and retries once.
        return (
            jsonify(
                error="Security token missing or invalid. Please try again.",
                code="csrf_failed",
            ),
            400,
        )

    @app.errorhandler(HTTPException)
    def _http_error(err: HTTPException):
        return (
            jsonify(
                error=err.description or "Request failed.",
                code=(err.name or "error").lower().replace(" ", "_"),
            ),
            err.code or 500,
        )

    @app.errorhandler(Exception)
    def _unexpected_error(err: Exception):
        log.exception("Unhandled error: %s", err)
        return (
            jsonify(
                error="Something went wrong on our side. Please try again.",
                code="server_error",
            ),
            500,
        )
