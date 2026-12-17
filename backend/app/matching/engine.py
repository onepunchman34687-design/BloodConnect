"""Preliminary donor filtering and ranking.

The engine answers one question: "who could we reasonably ask?". It never
answers "who may donate". Every filter below is a software filter that a
qualified professional can review and change:

1. Active account, consent granted, available, alerts on.
2. The component rule set (only when a reviewed set exists).
3. Age between 18 and 65.
4. Donation interval, only when a reviewed interval exists.
5. Unknown donation history excluded, unless policy says otherwise.
6. Distance within the current radius.
7. Fewer than the configured number of alerts in the last 7 days.
8. Not already alerted, and not declined, for this request.

Ranking is by distance only.
"""

from datetime import datetime, timedelta

import sqlalchemy as sa

from ..common.geo import haversine_km
from ..common.settings_service import get_setting
from ..extensions import db
from ..models import (
    BloodRequest,
    DonorMatch,
    DonorProfile,
    DonorResponse,
    NotificationDelivery,
    User,
    UserStatus,
)
from ..models.enums import ConsentStatus, DeliveryStatus, RequestStatus, ResponseState
from .rules import donor_groups_for, matching_enabled


def _age_at(date_of_birth, today) -> int:
    return (
        today.year
        - date_of_birth.year
        - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))
    )


def _within_donation_interval(profile, component, today) -> bool:
    intervals = get_setting("donation_interval_days")
    interval = intervals.get(component.value)
    if interval is None:
        # No reviewed interval for this component: exclude, never guess.
        return False
    if profile.last_donation_date is None:
        # Unknown history is not proof of eligibility.
        return get_setting("unknown_history_policy") != "exclude"
    return profile.last_donation_date <= today - timedelta(days=int(interval))


def _recent_alerts(profile_id, now: datetime) -> int:
    since = now - timedelta(days=7)
    return int(
        db.session.scalar(
            sa.select(sa.func.count(sa.distinct(DonorMatch.request_id)))
            .select_from(DonorMatch)
            .where(DonorMatch.donor_id == profile_id, DonorMatch.created_at >= since)
        )
        or 0
    )


def _donor_pool(groups: set[str]) -> list[DonorProfile]:
    """All active, consented, available donors in the given blood groups."""
    if not groups:
        return []
    return db.session.scalars(
        sa.select(DonorProfile)
        .join(User, User.id == DonorProfile.user_id)
        .where(
            User.status == UserStatus.ACTIVE,
            DonorProfile.consent_status == ConsentStatus.GRANTED,
            DonorProfile.is_available.is_(True),
            DonorProfile.alerts_enabled.is_(True),
            DonorProfile.blood_group.in_([g for g in groups]),
            DonorProfile.date_of_birth.isnot(None),
            DonorProfile.latitude.isnot(None),
            DonorProfile.longitude.isnot(None),
        )
    ).all()


def eligible_donors(
    request: BloodRequest, radius_km: float, *, now: datetime
) -> list[tuple[DonorProfile, float]]:
    """Return every donor the engine could ask now, nearest first.

    This compares the request with the donor pool only. It ignores donors who
    were already asked about this request, so a hospital can use the count to
    show whether donors are available nearby.
    """
    if not matching_enabled():
        return []

    hospital = request.hospital
    if hospital is None or hospital.latitude is None or hospital.longitude is None:
        return []

    allowed_groups = donor_groups_for(request.component, request.blood_group)
    if allowed_groups is None:
        return []

    age_range = get_setting("age_range")
    alert_limit = int(get_setting("alert_limit_per_7_days"))
    today = now.date()

    ranked: list[tuple[DonorProfile, float]] = []
    for profile in _donor_pool(set(allowed_groups)):
        age = _age_at(profile.date_of_birth, today)
        if not (int(age_range["min"]) <= age <= int(age_range["max"])):
            continue
        if not _within_donation_interval(profile, request.component, today):
            continue
        distance = haversine_km(
            float(hospital.latitude),
            float(hospital.longitude),
            float(profile.latitude),
            float(profile.longitude),
        )
        if distance > radius_km:
            continue
        if _recent_alerts(profile.id, now) >= alert_limit:
            continue
        ranked.append((profile, round(distance, 2)))

    ranked.sort(key=lambda item: item[1])
    return ranked


def availability_for_requests(
    hospital, requests, *, now: datetime
) -> dict[str, dict | None]:
    """Count the donors the engine could ask for each open request.

    One donor query and one alert-count query serve every request. Finished
    requests, and requests that ended without a donor, get ``None``, so the UI
    shows no badge for them.
    """

    result: dict[str, dict | None] = {str(row.id): None for row in requests}
    open_requests = [
        row
        for row in requests
        if not row.is_final and row.status != RequestStatus.NO_DONOR_FOUND
    ]
    if not open_requests:
        return result

    if not matching_enabled():
        for row in open_requests:
            result[str(row.id)] = {
                "status": "UNKNOWN",
                "donors_available": None,
                "radius_km": row.current_radius_km,
            }
        return result

    if hospital is None or hospital.latitude is None or hospital.longitude is None:
        for row in open_requests:
            result[str(row.id)] = {
                "status": "NONE",
                "donors_available": 0,
                "radius_km": row.current_radius_km,
            }
        return result

    groups_by_request = {
        str(row.id): set(donor_groups_for(row.component, row.blood_group) or [])
        for row in open_requests
    }
    pool = _donor_pool(set().union(*groups_by_request.values()))
    if not pool:
        for row in open_requests:
            result[str(row.id)] = {
                "status": "NONE",
                "donors_available": 0,
                "radius_km": row.current_radius_km,
            }
        return result

    age_range = get_setting("age_range")
    alert_limit = int(get_setting("alert_limit_per_7_days"))
    today = now.date()
    components = {row.component for row in open_requests}

    since = now - timedelta(days=7)
    recent_alerts = dict(
        db.session.execute(
            sa.select(
                DonorMatch.donor_id,
                sa.func.count(sa.distinct(DonorMatch.request_id)),
            )
            .where(
                DonorMatch.donor_id.in_([profile.id for profile in pool]),
                DonorMatch.created_at >= since,
            )
            .group_by(DonorMatch.donor_id)
        ).all()
    )

    askable: list[tuple[str | None, float, dict]] = []
    for profile in pool:
        age = _age_at(profile.date_of_birth, today)
        if not (int(age_range["min"]) <= age <= int(age_range["max"])):
            continue
        if recent_alerts.get(profile.id, 0) >= alert_limit:
            continue
        distance = haversine_km(
            float(hospital.latitude),
            float(hospital.longitude),
            float(profile.latitude),
            float(profile.longitude),
        )
        intervals = {
            component: _within_donation_interval(profile, component, today)
            for component in components
        }
        group = profile.blood_group.value if profile.blood_group else None
        askable.append((group, distance, intervals))

    for row in open_requests:
        groups = groups_by_request[str(row.id)]
        count = sum(
            1
            for group, distance, intervals in askable
            if group in groups
            and distance <= row.current_radius_km
            and intervals[row.component]
        )
        if count == 0:
            status = "NONE"
        elif count < row.acceptance_target:
            status = "FEW"
        else:
            status = "AVAILABLE"
        result[str(row.id)] = {
            "status": status,
            "donors_available": count,
            "radius_km": row.current_radius_km,
        }
    return result


def select_donors(
    request: BloodRequest, radius_km: float, limit: int, *, now: datetime
) -> list[tuple[DonorProfile, float]]:
    """Return up to ``limit`` donors, nearest first. Empty when rules are off."""
    if not matching_enabled():
        return []

    already_alerted = set(
        db.session.scalars(
            sa.select(DonorMatch.donor_id).where(DonorMatch.request_id == request.id)
        ).all()
    )
    declined = set(
        db.session.scalars(
            sa.select(DonorResponse.donor_id).where(
                DonorResponse.request_id == request.id,
                DonorResponse.state == ResponseState.DECLINED,
            )
        ).all()
    )
    ranked = [
        item
        for item in eligible_donors(request, radius_km, now=now)
        if item[0].id not in already_alerted and item[0].id not in declined
    ]
    return ranked[:limit]


def active_delivery_count(donor_id, now: datetime) -> int:
    since = now - timedelta(days=7)
    return int(
        db.session.scalar(
            sa.select(sa.func.count())
            .select_from(NotificationDelivery)
            .where(
                NotificationDelivery.donor_id == donor_id,
                NotificationDelivery.created_at >= since,
                NotificationDelivery.status != DeliveryStatus.FAILED,
            )
        )
        or 0
    )
