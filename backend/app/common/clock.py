"""One clock for the whole application.

Tests can freeze time with ``set_test_clock``. No test waits for a real
15-minute or 12-hour interval. Production code always calls ``now()``.
"""

from datetime import datetime, timedelta, timezone

from flask import current_app, has_app_context


def now() -> datetime:
    if has_app_context():
        frozen = current_app.config.get("TEST_CLOCK")
        if frozen is not None:
            return frozen
    return datetime.now(timezone.utc)


def set_test_clock(app, value: datetime) -> None:
    app.config["TEST_CLOCK"] = value


def advance(app, **kwargs) -> datetime:
    current = app.config.get("TEST_CLOCK") or now()
    app.config["TEST_CLOCK"] = current + timedelta(**kwargs)
    return app.config["TEST_CLOCK"]


def clear_test_clock(app) -> None:
    app.config.pop("TEST_CLOCK", None)
