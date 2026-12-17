"""Awareness content helpers and seed data."""

import re
from datetime import datetime, timezone

from ..common.errors import ApiError
from ..extensions import db
from ..models import EducationalArticle, User


def slugify(value: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    return value[:120] or "article"


def create_article(data: dict, author_id=None) -> EducationalArticle:
    title = str(data.get("title") or "").strip()
    if not 3 <= len(title) <= 200:
        raise ApiError("Enter a title between 3 and 200 characters.", 400, "invalid_input")
    body = str(data.get("body") or "").strip()
    if len(body) < 10:
        raise ApiError("Enter the article body.", 400, "invalid_input")
    slug = str(data.get("slug") or "").strip() or slugify(title)
    if EducationalArticle.query.filter_by(slug=slug).first() is not None:
        raise ApiError("That slug is already in use.", 409, "duplicate_slug")
    category = str(data.get("category") or "awareness").strip()[:60] or "awareness"
    article = EducationalArticle(
        slug=slug,
        title=title,
        category=category,
        summary=(str(data.get("summary") or "").strip() or None),
        body=body,
        is_published=bool(data.get("is_published", True)),
        author_user_id=author_id,
    )
    db.session.add(article)
    db.session.commit()
    return article


def update_article(article: EducationalArticle, data: dict) -> EducationalArticle:
    if "title" in data:
        title = str(data.get("title") or "").strip()
        if not 3 <= len(title) <= 200:
            raise ApiError("Enter a title between 3 and 200 characters.", 400, "invalid_input")
        article.title = title
    if "slug" in data:
        slug = slugify(str(data.get("slug") or ""))
        existing = EducationalArticle.query.filter(
            EducationalArticle.slug == slug, EducationalArticle.id != article.id
        ).first()
        if existing is not None:
            raise ApiError("That slug is already in use.", 409, "duplicate_slug")
        article.slug = slug
    if "category" in data:
        article.category = str(data.get("category") or "awareness").strip()[:60] or "awareness"
    if "summary" in data:
        article.summary = str(data.get("summary") or "").strip() or None
    if "body" in data:
        body = str(data.get("body") or "").strip()
        if len(body) < 10:
            raise ApiError("Enter the article body.", 400, "invalid_input")
        article.body = body
    if "is_published" in data:
        article.is_published = bool(data.get("is_published"))
    db.session.commit()
    return article


def seed_awareness_content() -> int:
    """Insert starter educational content if it is missing."""
    items = [
        {
            "slug": "blood-groups-abo-rh",
            "title": "Blood groups: ABO and Rh",
            "category": "blood_groups",
            "summary": "How the ABO and Rh systems describe blood groups.",
            "body": (
                "Blood groups are described by two systems. The ABO system looks at "
                "antigens on red blood cells: A, B, both (AB) or neither (O). The Rh "
                "system looks at the Rh (D) antigen: positive means it is present, "
                "negative means it is not. Together they give the eight common groups: "
                "A+, A-, B+, B-, AB+, AB-, O+ and O-. Blood grouping matters because "
                "a transfusion must be compatible. Only qualified blood-bank "
                "professionals decide compatibility and transfusion."
            ),
        },
        {
            "slug": "blood-components",
            "title": "Parts of blood",
            "category": "blood_components",
            "summary": "Red cells, white cells, platelets and plasma.",
            "body": (
                "Whole blood contains several parts. Red blood cells carry oxygen. "
                "White blood cells are part of the immune system. Platelets help blood "
                "clot. Plasma is the liquid part that carries cells, nutrients and "
                "clotting factors. Hospitals may request different components for "
                "different medical situations. BloodConnect does not decide which "
                "component a patient needs."
            ),
        },
        {
            "slug": "donation-myths-facts",
            "title": "Blood donation: myths and facts",
            "category": "myths_facts",
            "summary": "Common misconceptions about donating blood.",
            "body": (
                "Myth: blood donation causes permanent weakness. Fact: blood banks "
                "assess donors before donation and give post-donation guidance; ask the "
                "blood bank about recovery. Myth: donating blood reduces immunity. "
                "Fact: blood banks screen donors and decide whether donation is "
                "appropriate; ask them about any health concerns. Myth: people with "
                "tattoos can never donate. Fact: blood banks apply their own eligibility "
                "criteria; ask the blood bank. Myth: blood donation is always painful. "
                "Fact: experiences vary; ask the blood bank what to expect. Myth: only "
                "rare groups are needed. Fact: hospitals may request different blood "
                "groups; blood banks decide eligibility and need. Final eligibility is "
                "decided by qualified professionals."
            ),
        },
        {
            "slug": "donation-process",
            "title": "The donation journey",
            "category": "donation_process",
            "summary": "Registration, screening, donation and recovery.",
            "body": (
                "A typical donation visit has these steps: registration; screening by "
                "blood bank staff; medical assessment by trained staff; donation if "
                "cleared; rest and post-donation guidance from the blood bank. The "
                "hospital can explain how much time to allow. BloodConnect helps a "
                "willing donor reach a verified hospital. It does not replace medical "
                "screening."
            ),
        },
        {
            "slug": "donation-faq",
            "title": "Frequently asked questions",
            "category": "faq",
            "summary": "Common questions about donation.",
            "body": (
                "How often can I donate? Ask the blood bank; intervals depend on their "
                "assessment and applicable guidance. Can I donate if I feel unwell? "
                "Tell the blood bank staff and they will decide. Does donation take "
                "long? The visit includes screening and recovery; ask the hospital how "
                "much time to allow. Is it safe? Ask the blood bank about its safety "
                "procedures and any concerns. BloodConnect does not provide medical "
                "assurance and never declares a donor medically eligible or "
                "compatible."
            ),
        },
    ]
    created = 0
    for item in items:
        if EducationalArticle.query.filter_by(slug=item["slug"]).first() is None:
            article = EducationalArticle(**item, is_published=True)
            db.session.add(article)
            created += 1
    db.session.commit()
    return created