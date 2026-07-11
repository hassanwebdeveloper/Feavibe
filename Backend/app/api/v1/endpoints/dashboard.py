from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.analysis.file_paths import filter_file_paths, file_path_count
from app.api.feature_counts import feature_data_counts, get_feature_data_info, sub_feature_counts
from app.core.database import get_db
from app.models import Project, Feature, TechItem
from app.schemas import (
    DashboardOut,
    DashboardSummary,
    ProjectOut,
    FeatureCard,
    TechItemOut,
)

router = APIRouter()


@router.get("/{project_id}/dashboard", response_model=DashboardOut)
def get_dashboard(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    features = (
        db.query(Feature)
        .filter(Feature.project_id == project_id, Feature.parent_id.is_(None))
        .order_by(Feature.sort_order)
        .all()
    )
    tech = db.query(TechItem).filter(TechItem.project_id == project_id).all()

    stats = project.stats_json or {}
    languages = list((project.languages_json or {}).keys())
    frameworks = [t.name for t in tech if t.category in ("backend_framework", "frontend_framework")]

    summary = DashboardSummary(
        project=ProjectOut.model_validate(project),
        languages=languages,
        frameworks=frameworks,
        total_features=len(features),
        total_modules=stats.get("modules", 0),
        total_apis=stats.get("apis", 0),
        total_models=stats.get("database_tables", 0),
        total_services=stats.get("services", 0),
        total_tests=stats.get("tests", 0),
    )

    counts = feature_data_counts(db, project_id)
    sub_counts = sub_feature_counts(db, project_id)

    feature_cards = [
        FeatureCard(
            slug=f.slug,
            name=f.name,
            description=f.description,
            file_count=file_path_count(f.file_paths),
            file_paths=filter_file_paths(f.file_paths),
            complexity=f.complexity,
            data_info=get_feature_data_info(counts, f.id),
            sub_feature_count=sub_counts.get(f.id, 0),
        )
        for f in features
    ]

    return DashboardOut(
        summary=summary,
        architecture=project.architecture_json or {"layers": []},
        features=feature_cards,
        tech_stack=[TechItemOut.model_validate(t) for t in tech],
        stats=stats,
    )
