"""Read and write the operational settings stored in PostgreSQL."""

from ..extensions import db
from ..models import SystemSetting

# Fallbacks only. The database values are authoritative and are seeded by the
# migration.
DEFAULTS = {
    "wave_interval_minutes": {"CRITICAL": 15, "URGENT": 30, "ROUTINE": 120},
    "round_deadline_minutes": {"CRITICAL": 45, "URGENT": 180, "ROUTINE": 720},
    "radius_sequence_km": [5, 10, 20],
    "wave_size": 10,
    "alert_limit_per_7_days": 2,
    "donation_interval_days": {
        "WHOLE_BLOOD": 120,
        "PACKED_RED_CELLS": 120,
        "PLATELETS": None,
        "PLASMA": None,
    },
    "age_range": {"min": 18, "max": 65},
    "unknown_history_policy": "exclude",
}


def get_setting(key: str):
    row = db.session.get(SystemSetting, key)
    if row is None:
        if key not in DEFAULTS:
            raise KeyError(f"Unknown system setting: {key}")
        return DEFAULTS[key]
    return row.value


def set_setting(key: str, value) -> SystemSetting:
    row = db.session.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=value)
        db.session.add(row)
    else:
        row.value = value
    db.session.commit()
    return row


def all_settings() -> dict:
    return {row.key: row.value for row in db.session.scalars(db.select(SystemSetting)).all()} or dict(
        DEFAULTS
    )
