from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.analysis.feature_format import parse_business_flow_steps
from app.analysis.file_paths import filter_file_paths
from app.api.feature_counts import feature_data_counts, get_feature_data_info, sub_feature_counts
from app.core.config import settings
from app.core.database import get_db
from app.models import Project, Feature, Component
from app.schemas import (
    FeatureCard,
    FeatureDetail,
    FeatureDataInfo,
    ComponentOut,
    DatabaseDetailOut,
    FrontendItemOut,
)
from app.analysis.base import KIND_API, KIND_SERVICE, KIND_MODEL, KIND_PAGE, KIND_REPOSITORY

from app.analysis.cursor_feature_extractor import DRILL_PENDING, DRILL_NO_SUB_FEATURES

router = APIRouter()


def _drill_message(feature, child_count: int) -> str | None:
    if child_count > 0:
        return None
    if feature.drill_status == DRILL_NO_SUB_FEATURES:
        return "No distinct sub-features were found for this capability in the codebase."
    if not settings.cursor_sdk_enabled:
        return "Configure Cursor API key to enable feature drill-down."
    if feature.drill_status == DRILL_PENDING:
        return None
    return None


def _can_drill(feature, child_count: int) -> bool:
    return False


def _feature_card(
    f: Feature,
    counts: dict[int, FeatureDataInfo],
    sub_counts: dict[int, int] | None = None,
) -> FeatureCard:
    paths = filter_file_paths(f.file_paths)
    return FeatureCard(
        slug=f.slug,
        name=f.name,
        description=f.description,
        file_count=len(paths),
        file_paths=paths,
        complexity=f.complexity,
        data_info=get_feature_data_info(counts, f.id),
        sub_feature_count=(sub_counts or {}).get(f.id, 0),
    )


def _database_details(feature: Feature) -> list[DatabaseDetailOut]:
    raw = feature.database_details or []
    out: list[DatabaseDetailOut] = []
    for item in raw:
        if isinstance(item, dict) and item.get("name"):
            out.append(DatabaseDetailOut.model_validate(item))
    return out


def _frontend_items(feature: Feature) -> list[FrontendItemOut]:
    raw = feature.frontend_items or []
    out: list[FrontendItemOut] = []
    for item in raw:
        if isinstance(item, dict) and item.get("name"):
            out.append(FrontendItemOut.model_validate(item))
    return out


@router.get("/{project_id}/features", response_model=list[FeatureCard])
def list_features(project_id: int, db: Session = Depends(get_db)):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    features = (
        db.query(Feature)
        .filter(Feature.project_id == project_id, Feature.parent_id.is_(None))
        .order_by(Feature.sort_order)
        .all()
    )
    counts = feature_data_counts(db, project_id)
    sub_counts = sub_feature_counts(db, project_id)
    return [_feature_card(f, counts, sub_counts) for f in features]


@router.get("/{project_id}/features/{slug}", response_model=FeatureDetail)
def get_feature(project_id: int, slug: str, db: Session = Depends(get_db)):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    feature = (
        db.query(Feature)
        .filter(Feature.project_id == project_id, Feature.slug == slug)
        .first()
    )
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature not found")

    components = db.query(Component).filter(Component.feature_id == feature.id).all()

    def pick(kind: str) -> list[ComponentOut]:
        seen = set()
        out = []
        for c in components:
            if c.kind != kind:
                continue
            key = (c.name, c.file_path)
            if key in seen:
                continue
            seen.add(key)
            out.append(ComponentOut.model_validate(c))
        return out

    apis = pick(KIND_API)
    services = pick(KIND_SERVICE)
    models = pick(KIND_MODEL)
    repositories = pick(KIND_REPOSITORY)
    pages = pick(KIND_PAGE)
    database_details = _database_details(feature)
    frontend_items = _frontend_items(feature)
    flow_steps = feature.business_flow_steps or parse_business_flow_steps(feature.business_flow)

    paths = filter_file_paths(feature.file_paths)

    parent_slug: str | None = None
    parent_name: str | None = None
    if feature.parent_id:
        parent = db.get(Feature, feature.parent_id)
        if parent:
            parent_slug = parent.slug
            parent_name = parent.name

    children = (
        db.query(Feature)
        .filter(Feature.project_id == project_id, Feature.parent_id == feature.id)
        .order_by(Feature.sort_order)
        .all()
    )
    counts = feature_data_counts(db, project_id)
    sub_features = [_feature_card(c, counts) for c in children]

    return FeatureDetail(
        slug=feature.slug,
        name=feature.name,
        description=feature.description,
        purpose=feature.purpose,
        business_flow=feature.business_flow,
        business_flow_steps=flow_steps,
        complexity=feature.complexity,
        file_count=len(paths),
        file_paths=paths,
        dependencies=feature.dependencies or [],
        parent_slug=parent_slug,
        parent_name=parent_name,
        sub_features=sub_features,
        drill_status=feature.drill_status or DRILL_PENDING,
        can_drill=_can_drill(feature, len(children)),
        drill_message=_drill_message(feature, len(children)),
        data_info=FeatureDataInfo(
            api_count=len(apis),
            service_count=len(services),
            model_count=len(database_details),
            page_count=len(frontend_items),
        ),
        database_details=database_details,
        frontend_items=frontend_items,
        apis=apis,
        services=services,
        models=models,
        repositories=repositories,
        pages=pages,
    )
