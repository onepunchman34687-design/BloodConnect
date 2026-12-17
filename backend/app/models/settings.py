"""Operational settings, stored in the database (not hardcoded).

The scheduler, the matching engine and the request rules read these values.
Changing a value needs no code change and no redeploy.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from ..extensions import db


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(JSONB, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )
