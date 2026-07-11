import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project, ProjectSettings
from app.schemas import ProjectCreate, ProjectOut
from app.services.project_service import delete_project

router = APIRouter()


def _get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("", response_model=ProjectOut)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    path = os.path.abspath(os.path.expanduser(payload.path.strip()))
    if not os.path.isdir(path):
        raise HTTPException(status_code=400, detail="Path is not an existing directory")

    existing = db.query(Project).filter(Project.path == path).first()
    if existing:
        return existing

    name = payload.name or os.path.basename(path.rstrip("/\\")) or "Project"
    project = Project(name=name, path=path)
    db.add(project)
    db.flush()
    db.add(ProjectSettings(project_id=project.id, ignore_folders=[], excluded_files=[], analysis_prefs={}))
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).order_by(Project.created_at.desc()).all()


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    return _get_project_or_404(db, project_id)


@router.delete("/{project_id}")
def delete_project_endpoint(project_id: int, db: Session = Depends(get_db)):
    _get_project_or_404(db, project_id)
    delete_project(db, project_id)
    return {"deleted": True}
