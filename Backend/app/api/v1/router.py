from fastapi import APIRouter

from app.api.v1.endpoints import (
    health,
    projects,
    fs,
    analysis,
    dashboard,
    features,
    search,
    settings as settings_ep,
)

api_router = APIRouter()

api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(fs.router, prefix="/fs", tags=["fs"])
api_router.include_router(analysis.router, prefix="/projects", tags=["analysis"])
api_router.include_router(dashboard.router, prefix="/projects", tags=["dashboard"])
api_router.include_router(features.router, prefix="/projects", tags=["features"])
api_router.include_router(search.router, prefix="/projects", tags=["search"])
api_router.include_router(settings_ep.router, prefix="/projects", tags=["settings"])
