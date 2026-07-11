from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project, ProjectSettings
from app.schemas import SettingsOut, SettingsUpdate

router = APIRouter()


def _get_or_create_settings(db: Session, project_id: int) -> ProjectSettings:
    row = db.query(ProjectSettings).filter_by(project_id=project_id).first()
    if row is None:
        row = ProjectSettings(project_id=project_id, ignore_folders=[], excluded_files=[], analysis_prefs={})
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/{project_id}/settings", response_model=SettingsOut)
def get_settings(project_id: int, db: Session = Depends(get_db)):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    row = _get_or_create_settings(db, project_id)
    return SettingsOut(
        display_name=row.display_name,
        ignore_folders=row.ignore_folders or [],
        excluded_files=row.excluded_files or [],
        analysis_prefs=row.analysis_prefs or {},
    )


@router.put("/{project_id}/settings", response_model=SettingsOut)
def update_settings(project_id: int, payload: SettingsUpdate, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    row = _get_or_create_settings(db, project_id)
    if payload.display_name is not None:
        row.display_name = payload.display_name
        project.name = payload.display_name or project.name
    if payload.ignore_folders is not None:
        row.ignore_folders = payload.ignore_folders
    if payload.excluded_files is not None:
        row.excluded_files = payload.excluded_files
    if payload.analysis_prefs is not None:
        row.analysis_prefs = payload.analysis_prefs
    db.add(row)
    db.commit()
    db.refresh(row)
    return SettingsOut(
        display_name=row.display_name,
        ignore_folders=row.ignore_folders or [],
        excluded_files=row.excluded_files or [],
        analysis_prefs=row.analysis_prefs or {},
    )
