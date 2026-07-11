from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import Project, AnalysisRun, Feature, Component, TechItem
from app.analysis.search_index import SearchIndex
from app.analysis.work_cancel import cancel_project_work


def get_latest_analysis_run(db: Session, project_id: int) -> AnalysisRun | None:
    return (
        db.query(AnalysisRun)
        .filter(AnalysisRun.project_id == project_id)
        .order_by(AnalysisRun.id.desc())
        .first()
    )


def is_analysis_running(db: Session, project_id: int) -> bool:
    run = get_latest_analysis_run(db, project_id)
    return run is not None and run.status == "running"


def mark_stale_runs_interrupted(db: Session) -> int:
    """Mark orphaned in-flight runs as failed after a server restart."""
    runs = db.query(AnalysisRun).filter(AnalysisRun.status == "running").all()
    for run in runs:
        run.status = "failed"
        run.error = "Analysis was interrupted (server restarted or process stopped)."
        run.finished_at = datetime.utcnow()
    if runs:
        db.commit()
    return len(runs)


def cancel_running_analysis(db: Session, project_id: int) -> None:
    """Stop in-flight background work and mark active runs as cancelled."""
    cancel_project_work(project_id)
    runs = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.project_id == project_id, AnalysisRun.status == "running")
        .all()
    )
    for run in runs:
        run.status = "failed"
        run.error = "Cancelled"
        run.step = "Cancelled"
        run.finished_at = datetime.utcnow()
    if runs:
        db.commit()


def clear_derived_data(db: Session, project_id: int) -> None:
    """Remove all analysis artifacts while keeping the project record and settings."""
    project = db.get(Project, project_id)
    if project is None:
        return

    db.execute(delete(Component).where(Component.project_id == project_id))
    db.execute(delete(Feature).where(Feature.project_id == project_id))
    db.execute(delete(TechItem).where(TechItem.project_id == project_id))

    project.description = None
    project.primary_language = None
    project.languages_json = None
    project.architecture_json = None
    project.stats_json = None
    project.last_analyzed_at = None

    db.commit()
    SearchIndex.delete(project_id)


def delete_project(db: Session, project_id: int) -> None:
    project = db.get(Project, project_id)
    if project is None:
        return
    cancel_running_analysis(db, project_id)
    db.delete(project)
    db.commit()
    SearchIndex.delete(project_id)
