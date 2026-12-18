"""Shared enumerations.

PostgreSQL enum types are created from these classes. Values are stored as the
lower-case, human-readable strings, so a database row reads well to a human.
"""

import enum


def enum_column(py_enum, name):
    """Build a PostgreSQL enum column type that stores enum *values*."""
    import sqlalchemy as sa

    return sa.Enum(py_enum, name=name, values_callable=lambda e: [m.value for m in e])


class BloodGroup(str, enum.Enum):
    A_POS = "A+"
    A_NEG = "A-"
    B_POS = "B+"
    B_NEG = "B-"
    AB_POS = "AB+"
    AB_NEG = "AB-"
    O_POS = "O+"
    O_NEG = "O-"


class Component(str, enum.Enum):
    WHOLE_BLOOD = "WHOLE_BLOOD"
    PACKED_RED_CELLS = "PACKED_RED_CELLS"
    PLATELETS = "PLATELETS"
    PLASMA = "PLASMA"


class Urgency(str, enum.Enum):
    ROUTINE = "ROUTINE"
    URGENT = "URGENT"
    CRITICAL = "CRITICAL"


class RequestStatus(str, enum.Enum):
    OPEN = "OPEN"
    ALERTING = "ALERTING"
    PARTIALLY_ACCEPTED = "PARTIALLY_ACCEPTED"
    ACCEPTED = "ACCEPTED"
    FULFILLED = "FULFILLED"
    NO_DONOR_FOUND = "NO_DONOR_FOUND"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


FINAL_REQUEST_STATUSES = {
    RequestStatus.FULFILLED,
    RequestStatus.CANCELLED,
    RequestStatus.EXPIRED,
}


class ResponseState(str, enum.Enum):
    ALERTED = "ALERTED"
    ACCEPTED = "ACCEPTED"
    CONTACTED = "CONTACTED"
    ARRIVAL_CONFIRMED = "ARRIVAL_CONFIRMED"
    DONATION_COMPLETED = "DONATION_COMPLETED"
    DECLINED = "DECLINED"
    WITHDRAWN = "WITHDRAWN"
    DID_NOT_ARRIVE = "DID_NOT_ARRIVE"
    DONATION_NOT_COMPLETED = "DONATION_NOT_COMPLETED"


# These states fill one acceptance slot. Withdrawn, Declined, Did Not Arrive,
# Donation Not Completed and Alerted do not.
SLOT_STATES = {
    ResponseState.ACCEPTED,
    ResponseState.CONTACTED,
    ResponseState.ARRIVAL_CONFIRMED,
    ResponseState.DONATION_COMPLETED,
}

# The donor can still change these states.
OPEN_RESPONSE_STATES = {ResponseState.ALERTED, ResponseState.ACCEPTED, ResponseState.CONTACTED}


class ConsentStatus(str, enum.Enum):
    GRANTED = "GRANTED"
    WITHDRAWN = "WITHDRAWN"


class HospitalStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class DocumentType(str, enum.Enum):
    LICENCE = "LICENCE"
    REQUISITION = "REQUISITION"


class RoundStatus(str, enum.Enum):
    RUNNING = "RUNNING"
    ENDED = "ENDED"


class RoundEndReason(str, enum.Enum):
    DEADLINE = "DEADLINE"
    TARGET_REACHED = "TARGET_REACHED"
    CANCELLED = "CANCELLED"
    FULFILLED = "FULFILLED"
    EXPIRED = "EXPIRED"
    REPLACED = "REPLACED"


class Channel(str, enum.Enum):
    IN_APP = "IN_APP"
    PUSH = "PUSH"
    EMAIL = "EMAIL"


class DeliveryStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class DeliveryPurpose(str, enum.Enum):
    MOBILISATION = "MOBILISATION"
    REQUEST_UPDATE = "REQUEST_UPDATE"


class DonationSource(str, enum.Enum):
    UNKNOWN = "UNKNOWN"
    DONOR = "DONOR"
    HOSPITAL = "HOSPITAL"


class VisitStatus(str, enum.Enum):
    REQUESTED = "REQUESTED"
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


# Visits that still block a second request to the same hospital.
OPEN_VISIT_STATUSES = {VisitStatus.REQUESTED, VisitStatus.SCHEDULED}


class DonationOutcomeType(str, enum.Enum):
    ARRIVED = "ARRIVED"
    COMPLETED = "COMPLETED"
    NOT_COMPLETED = "NOT_COMPLETED"


class CampStatus(str, enum.Enum):
    UPCOMING = "UPCOMING"
    ONGOING = "ONGOING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class CampRegistrationStatus(str, enum.Enum):
    REGISTERED = "REGISTERED"
    CANCELLED = "CANCELLED"


class CampaignStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class StockRequestStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
