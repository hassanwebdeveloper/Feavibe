from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.analysis.base import KIND_API, KIND_SERVICE
from app.models import Component, Feature
from app.schemas import FeatureDataInfo

_KIND_FIELD = {
    KIND_API: "api_count",
    KIND_SERVICE: "service_count",
}


def feature_data_counts(db: Session, project_id: int) -> dict[int, FeatureDataInfo]:
    """Aggregate component counts per feature for a project."""
    rows = (
        db.query(Component.feature_id, Component.kind, func.count(Component.id))
        .filter(
            Component.project_id == project_id,
            Component.feature_id.isnot(None),
        )
        .group_by(Component.feature_id, Component.kind)
        .all()
    )
    raw: dict[int, dict[str, int]] = {}
    for feature_id, kind, count in rows:
        if feature_id is None:
            continue
        bucket = raw.setdefault(
            feature_id,
            {"api_count": 0, "service_count": 0, "model_count": 0, "page_count": 0},
        )
        field = _KIND_FIELD.get(kind)
        if field:
            bucket[field] += int(count)

    for feature_id, database_details, frontend_items in (
        db.query(Feature.id, Feature.database_details, Feature.frontend_items)
        .filter(Feature.project_id == project_id)
        .all()
    ):
        bucket = raw.setdefault(
            feature_id,
            {"api_count": 0, "service_count": 0, "model_count": 0, "page_count": 0},
        )
        bucket["model_count"] = len(database_details or [])
        bucket["page_count"] = len(frontend_items or [])

    return {fid: FeatureDataInfo(**bucket) for fid, bucket in raw.items()}


def get_feature_data_info(
    counts: dict[int, FeatureDataInfo], feature_id: int | None
) -> FeatureDataInfo:
    if feature_id is None:
        return FeatureDataInfo()
    return counts.get(feature_id, FeatureDataInfo())


def sub_feature_counts(db: Session, project_id: int) -> dict[int, int]:
    rows = (
        db.query(Feature.parent_id, func.count(Feature.id))
        .filter(Feature.project_id == project_id, Feature.parent_id.isnot(None))
        .group_by(Feature.parent_id)
        .all()
    )
    return {parent_id: count for parent_id, count in rows if parent_id is not None}
