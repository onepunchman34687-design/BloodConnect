"""Public awareness content routes."""

from flask import g, jsonify, request

from ..common.errors import ApiError
from ..extensions import db
from ..models import EducationalArticle
from . import awareness_bp


@awareness_bp.get("/articles")
def list_articles():
    category = request.args.get("category")
    query = EducationalArticle.query.filter_by(is_published=True)
    if category:
        query = query.filter_by(category=category)
    rows = query.order_by(EducationalArticle.updated_at.desc()).all()
    return jsonify(articles=[row.to_dict(include_body=False) for row in rows])


@awareness_bp.get("/articles/<slug>")
def get_article(slug):
    article = EducationalArticle.query.filter_by(slug=slug, is_published=True).first()
    if article is None:
        raise ApiError("Article not found.", 404, "not_found")
    return jsonify(article=article.to_dict())