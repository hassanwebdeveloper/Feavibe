from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, ConfigDict


# ---------- Projects ----------
class ProjectCreate(BaseModel):
    path: str
    name: Optional[str] = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    path: str
    description: Optional[str] = None
    primary_language: Optional[str] = None
    created_at: datetime
    last_analyzed_at: Optional[datetime] = None


# ---------- Analysis status ----------
class AnalysisStartRequest(BaseModel):
    """Optional body for analyze/regenerate (reserved for future options)."""
    pass


class AnalysisStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    progress: int
    step: str
    error: Optional[str] = None


# ---------- Dashboard ----------
class TechItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: str
    name: str
    version: Optional[str] = None


class FeatureDataInfo(BaseModel):
    api_count: int = 0
    service_count: int = 0
    model_count: int = 0
    page_count: int = 0


class DatabaseDetailOut(BaseModel):
    name: str
    storage: Optional[str] = None
    description: Optional[str] = None


class FrontendItemOut(BaseModel):
    name: str
    kind: Optional[str] = None
    path: Optional[str] = None
    description: Optional[str] = None


class FeatureCard(BaseModel):
    slug: str
    name: str
    description: Optional[str] = None
    file_count: int
    file_paths: list[str] = []
    complexity: str
    data_info: FeatureDataInfo = FeatureDataInfo()
    sub_feature_count: int = 0


class DashboardSummary(BaseModel):
    project: ProjectOut
    languages: list[str]
    frameworks: list[str]
    total_features: int
    total_modules: int
    total_apis: int
    total_models: int
    total_services: int
    total_tests: int


class DashboardOut(BaseModel):
    summary: DashboardSummary
    architecture: dict[str, Any]
    features: list[FeatureCard]
    tech_stack: list[TechItemOut]
    stats: dict[str, Any]


# ---------- Features ----------
class ComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: str
    name: str
    file_path: str
    language: Optional[str] = None
    detail: Optional[str] = None


class FeatureDetail(BaseModel):
    slug: str
    name: str
    description: Optional[str] = None
    purpose: Optional[str] = None
    business_flow: Optional[str] = None
    business_flow_steps: list[str] = []
    complexity: str
    file_count: int
    file_paths: list[str] = []
    dependencies: list[str]
    parent_slug: Optional[str] = None
    parent_name: Optional[str] = None
    sub_features: list[FeatureCard] = []
    drill_status: str = "pending"
    can_drill: bool = False
    drill_message: Optional[str] = None
    data_info: FeatureDataInfo = FeatureDataInfo()
    database_details: list[DatabaseDetailOut] = []
    frontend_items: list[FrontendItemOut] = []
    apis: list[ComponentOut]
    services: list[ComponentOut]
    models: list[ComponentOut]
    repositories: list[ComponentOut] = []
    pages: list[ComponentOut]


# ---------- Search ----------
class SearchResultItem(BaseModel):
    kind: str  # feature|class|service|file|api|model
    title: str
    subtitle: Optional[str] = None
    feature_slug: Optional[str] = None
    file_path: Optional[str] = None
    score: float = 0.0
    data_info: Optional[FeatureDataInfo] = None


class SearchResults(BaseModel):
    query: str
    results: list[SearchResultItem]


# ---------- Settings ----------
class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    display_name: Optional[str] = None
    ignore_folders: list[str] = []
    excluded_files: list[str] = []
    analysis_prefs: dict[str, Any] = {}


class SettingsUpdate(BaseModel):
    display_name: Optional[str] = None
    ignore_folders: Optional[list[str]] = None
    excluded_files: Optional[list[str]] = None
    analysis_prefs: Optional[dict[str, Any]] = None


# ---------- Filesystem browser ----------
class FsEntry(BaseModel):
    name: str
    path: str
    is_git_repo: bool = False


class FsListing(BaseModel):
    current: str
    parent: Optional[str] = None
    entries: list[FsEntry]
