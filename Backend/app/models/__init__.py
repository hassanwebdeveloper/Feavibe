from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Text, ForeignKey, DateTime, JSON, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(1024), unique=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    primary_language: Mapped[Optional[str]] = mapped_column(String(64), default=None)

    # Analysis output blobs.
    languages_json: Mapped[Optional[dict]] = mapped_column(JSON, default=None)
    architecture_json: Mapped[Optional[dict]] = mapped_column(JSON, default=None)
    stats_json: Mapped[Optional[dict]] = mapped_column(JSON, default=None)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_analyzed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    runs: Mapped[list["AnalysisRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    features: Mapped[list["Feature"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    components: Mapped[list["Component"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    tech_items: Mapped[list["TechItem"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    settings: Mapped[Optional["ProjectSettings"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", uselist=False
    )


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(32), default="pending")  # pending|running|completed|failed
    progress: Mapped[int] = mapped_column(Integer, default=0)
    step: Mapped[str] = mapped_column(String(255), default="Queued")
    error: Mapped[Optional[str]] = mapped_column(Text, default=None)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    project: Mapped["Project"] = relationship(back_populates="runs")


class Feature(Base):
    __tablename__ = "features"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    parent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("features.id", ondelete="CASCADE"), default=None, index=True
    )
    slug: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    purpose: Mapped[Optional[str]] = mapped_column(Text, default=None)
    business_flow: Mapped[Optional[str]] = mapped_column(Text, default=None)
    business_flow_steps: Mapped[Optional[list]] = mapped_column(JSON, default=None)
    database_details: Mapped[Optional[list]] = mapped_column(JSON, default=None)
    frontend_items: Mapped[Optional[list]] = mapped_column(JSON, default=None)
    complexity: Mapped[str] = mapped_column(String(16), default="low")  # low|medium|high
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    file_paths: Mapped[Optional[list]] = mapped_column(JSON, default=None)
    dependencies: Mapped[Optional[list]] = mapped_column(JSON, default=None)  # feature slugs
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # pending = can drill; drilled = has sub-features; no_sub_features = drill found nothing
    drill_status: Mapped[str] = mapped_column(String(24), default="pending")

    project: Mapped["Project"] = relationship(back_populates="features")
    parent: Mapped[Optional["Feature"]] = relationship(
        "Feature", remote_side="Feature.id", back_populates="children"
    )
    children: Mapped[list["Feature"]] = relationship(
        "Feature", back_populates="parent", cascade="all, delete-orphan"
    )
    components: Mapped[list["Component"]] = relationship(back_populates="feature")


class Component(Base):
    __tablename__ = "components"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    feature_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("features.id", ondelete="SET NULL"), default=None
    )
    kind: Mapped[str] = mapped_column(String(32), index=True)  # api|service|model|controller|repository|page|class|function
    name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(1024))
    language: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    detail: Mapped[Optional[str]] = mapped_column(String(512), default=None)  # e.g. "GET /users/{id}"
    meta: Mapped[Optional[dict]] = mapped_column(JSON, default=None)

    project: Mapped["Project"] = relationship(back_populates="components")
    feature: Mapped[Optional["Feature"]] = relationship(back_populates="components")


class TechItem(Base):
    __tablename__ = "tech_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(128))
    version: Mapped[Optional[str]] = mapped_column(String(64), default=None)

    project: Mapped["Project"] = relationship(back_populates="tech_items")


class ProjectSettings(Base):
    __tablename__ = "project_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), unique=True
    )
    display_name: Mapped[Optional[str]] = mapped_column(String(255), default=None)
    ignore_folders: Mapped[Optional[list]] = mapped_column(JSON, default=None)
    excluded_files: Mapped[Optional[list]] = mapped_column(JSON, default=None)
    analysis_prefs: Mapped[Optional[dict]] = mapped_column(JSON, default=None)

    project: Mapped["Project"] = relationship(back_populates="settings")


__all__ = [
    "Project",
    "AnalysisRun",
    "Feature",
    "Component",
    "TechItem",
    "ProjectSettings",
]
