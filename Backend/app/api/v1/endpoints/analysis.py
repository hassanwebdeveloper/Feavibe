from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import Project, AnalysisRun
from app.schemas import AnalysisStatus, AnalysisStartRequest
from app.analysis.orchestrator import run_analysis_with_background_drills, run_feature_drill
from app.services.project_service import cancel_running_analysis, clear_derived_data, is_analysis_running

router = APIRouter()


@router.post("/{project_id}/analyze", response_model=AnalysisStatus)
def start_analysis(
    project_id: int,
    background_tasks: BackgroundTasks,
    body: AnalysisStartRequest | None = None,
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if is_analysis_running(db, project_id):
        raise HTTPException(status_code=409, detail="Analysis is already in progress")

    background_tasks.add_task(run_analysis_with_background_drills, project_id)
    return AnalysisStatus(status="running", progress=0, step="Queued", error=None)


@router.post("/{project_id}/regenerate", response_model=AnalysisStatus)
def regenerate_project(
    project_id: int,
    background_tasks: BackgroundTasks,
    body: AnalysisStartRequest | None = None,
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    cancel_running_analysis(db, project_id)
    clear_derived_data(db, project_id)
    background_tasks.add_task(run_analysis_with_background_drills, project_id)
    return AnalysisStatus(status="running", progress=0, step="Queued", error=None)


@router.post("/{project_id}/features/{slug}/drill", response_model=AnalysisStatus)
def drill_feature(
    project_id: int,
    slug: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if not settings.cursor_sdk_enabled:
        raise HTTPException(status_code=400, detail="Cursor SDK is not configured")
    if is_analysis_running(db, project_id):
        raise HTTPException(status_code=409, detail="Analysis is already in progress")

    from app.models import Feature

    feature = (
        db.query(Feature)
        .filter(Feature.project_id == project_id, Feature.slug == slug)
        .first()
    )
    if feature is None:
        raise HTTPException(status_code=404, detail="Feature not found")

    child_count = (
        db.query(Feature)
        .filter(Feature.project_id == project_id, Feature.parent_id == feature.id)
        .count()
    )
    if feature.drill_status == "no_sub_features":
        raise HTTPException(
            status_code=409,
            detail="This feature has no drillable sub-features (already checked).",
        )
    if child_count > 0:
        raise HTTPException(status_code=409, detail="This feature already has sub-features.")
    if feature.drill_status != "pending":
        raise HTTPException(status_code=409, detail="This feature cannot be drilled.")

    background_tasks.add_task(run_feature_drill, project_id, slug)
    return AnalysisStatus(status="running", progress=0, step=f"Drilling {feature.name}", error=None)


@router.get("/{project_id}/status", response_model=AnalysisStatus)
def analysis_status(project_id: int, db: Session = Depends(get_db)):
    run = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.project_id == project_id)
        .order_by(AnalysisRun.id.desc())
        .first()
    )
    if run is None:
        return AnalysisStatus(status="idle", progress=0, step="Not started", error=None)
    return AnalysisStatus(status=run.status, progress=run.progress, step=run.step, error=run.error)
