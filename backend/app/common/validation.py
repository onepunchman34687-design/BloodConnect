"""Input validation helpers.

All checks run on the server. Frontend checks only improve the user
experience; they are never trusted.
"""

import re

from flask import current_app

from .errors import ApiError

# Deliberately simple and strict. Real address correctness is proven by the
# email round trip that will be added later, not by this pattern.
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")

# Short blocklist of very common passwords. Not a full solution, but it stops
# the worst choices that are long enough to pass the length rule.
_COMMON_PASSWORDS = {
    "password123",
    "password1234",
    "qwertyuiop",
    "1234567890",
    "letmein123",
    "bloodconnect",
    "administrator",
    "welcome123",
}


def normalize_email(value: str) -> str:
    return value.strip().lower()


def require_json_body() -> dict:
    from flask import request

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object.", 400, "invalid_body")
    return data


def require_string(data: dict, key: str, label: str | None = None) -> str:
    label = label or key
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ApiError(
            f"{label} is required.", 400, "invalid_input", {key: f"{label} is required."}
        )
    return value.strip()


def validate_email(value: str) -> str:
    email = normalize_email(value)
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise ApiError(
            "Enter a valid email address.",
            400,
            "invalid_input",
            {"email": "Enter a valid email address."},
        )
    return email


def validate_password(password: str, min_length: int | None = None) -> str:
    """Apply the password policy. Returns the password unchanged."""
    min_length = min_length or current_app.config.get("PASSWORD_MIN_LENGTH", 10)
    max_length = current_app.config.get("PASSWORD_MAX_LENGTH", 128)

    problems = []
    if len(password) < min_length:
        problems.append(f"Use at least {min_length} characters.")
    if len(password) > max_length:
        problems.append(f"Use no more than {max_length} characters.")
    if not any(c.isalpha() for c in password):
        problems.append("Include at least one letter.")
    if not any(c.isdigit() for c in password):
        problems.append("Include at least one number.")
    if password.strip().lower() in _COMMON_PASSWORDS:
        problems.append("This password is too common.")

    if problems:
        raise ApiError(
            " ".join(problems), 400, "weak_password", {"password": " ".join(problems)}
        )
    return password
