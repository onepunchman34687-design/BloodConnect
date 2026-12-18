"""Database models.

Import every model here so that Flask-Migrate sees all tables.

The ``sessions`` table is not defined here: Flask-Session owns it and creates
its model when the session store starts. The migration creates the table, and
``migrations/env.py`` tells Alembic to leave it alone.
"""

from .audit import AuditLog, ContactAccessLog, DonationOutcome
from .camp import CampRegistration, DonationCamp
from .community import AwarenessCampaign
from .content import EducationalArticle
from .donation import DonationRecord
from .donor import ConsentRecord, DonorProfile
from .hospital import (
    BloodStockRequest,
    Hospital,
    HospitalBloodStock,
    HospitalDocument,
    HospitalVerification,
)
from .notification import Notification, NotificationDelivery, NotificationSubscription
from .request import (
    BloodRequest,
    DonorMatch,
    DonorResponse,
    MobilisationRound,
    RequestEvent,
)
from .settings import SystemSetting
from .user import Role, User, UserStatus
from .visit import DonationVisit

__all__ = [
    "AuditLog",
    "BloodRequest",
    "BloodStockRequest",
    "ConsentRecord",
    "ContactAccessLog",
    "DonationRecord",
    "DonationOutcome",
    "DonationVisit",
    "DonorMatch",
    "EducationalArticle",
    "DonorProfile",
    "DonorResponse",
    "Hospital",
    "HospitalBloodStock",
    "HospitalDocument",
    "HospitalVerification",
    "MobilisationRound",
    "Notification",
    "NotificationDelivery",
    "NotificationSubscription",
    "RequestEvent",
    "Role",
    "SystemSetting",
    "User",
    "UserStatus",
]
