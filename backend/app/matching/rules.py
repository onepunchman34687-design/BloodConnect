"""Component matching rules.

*** PENDING REVIEW BY A QUALIFIED BLOOD-BANK MEDICAL OFFICER ***

The production rule set is deliberately empty. With no reviewed rules the
matching engine sends no donor alerts at all. This is a safety gate, not a bug.

A separate synthetic set exists for development and automated tests. It is
labelled DEMO/TEST ONLY, is never described as medically approved, and is only
loaded when MATCHING_MODE is "demo".
"""

from flask import current_app

from ..models.enums import BloodGroup, Component

REVIEW_MARKER = "PENDING REVIEW BY A QUALIFIED BLOOD-BANK MEDICAL OFFICER"

PRODUCTION_REVIEW_STATUS = REVIEW_MARKER
DEMO_REVIEW_STATUS = "DEMO/TEST ONLY - synthetic data, not medically reviewed"

# No reviewed rule set exists yet, so production matching stays off.
PRODUCTION_RULES: dict[str, dict[str, list[str]]] | None = None

# DEMO/TEST ONLY. Same-group matching for every component, so the notification
# flow can be exercised. It is not a medical claim and must not be used to
# decide who may donate.
_DEMO_GROUPS = [group.value for group in BloodGroup]
DEMO_RULES: dict[str, dict[str, list[str]]] = {
    component.value: {group: [group] for group in _DEMO_GROUPS}
    for component in Component
}


def matching_enabled() -> bool:
    return current_app.config.get("MATCHING_MODE") in {"demo"}


def rules_for(component: Component) -> dict[str, list[str]] | None:
    """Return the recipient-to-donor map, or None when no reviewed set exists."""
    if not matching_enabled():
        return None
    return DEMO_RULES.get(component.value)


def donor_groups_for(component: Component, recipient: BloodGroup) -> list[str] | None:
    rules = rules_for(component)
    if rules is None:
        return None
    return rules.get(recipient.value)


def review_status() -> str:
    return DEMO_REVIEW_STATUS if matching_enabled() else PRODUCTION_REVIEW_STATUS


def describe() -> dict:
    """What the API and the UI show about the current rule set."""
    return {
        "mode": "demo" if matching_enabled() else "disabled",
        "rules_active": matching_enabled(),
        "review_status": review_status(),
        "disclaimer": (
            "BloodConnect confirms willingness to respond only. Medical eligibility, "
            "compatibility and transfusion decisions are made solely by licensed "
            "blood-bank professionals."
        ),
        "components_without_rules": [
            component.value
            for component in Component
            if component.value not in (DEMO_RULES if matching_enabled() else {})
        ],
    }
