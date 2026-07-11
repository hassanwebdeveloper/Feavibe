from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.feature_counts import feature_data_counts, get_feature_data_info
from app.core.database import get_db
from app.models import Project, Feature, Component
from app.schemas import SearchResults, SearchResultItem
from app.analysis.search_index import SearchIndex

router = APIRouter()


@router.get("/{project_id}/search", response_model=SearchResults)
def search(project_id: int, q: str, limit: int = 25, db: Session = Depends(get_db)):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    query = (q or "").strip()
    if not query:
        return SearchResults(query=query, results=[])

    counts = feature_data_counts(db, project_id)
    features_by_slug = {
        f.slug: f
        for f in db.query(Feature).filter(Feature.project_id == project_id).all()
    }

    results: list[SearchResultItem] = []
    seen: set[tuple] = set()

    def add(item: SearchResultItem):
        key = (item.kind, item.title, item.file_path)
        if key in seen:
            return
        seen.add(key)
        results.append(item)

    def feature_data_for_slug(slug: str | None) -> FeatureDataInfo | None:
        if not slug:
            return None
        feat = features_by_slug.get(slug)
        if feat is None:
            return None
        info = get_feature_data_info(counts, feat.id)
        if not any((info.api_count, info.service_count, info.model_count, info.page_count)):
            return None
        return info

    # 1) Semantic search (fastembed + Qdrant), best-effort.
    for hit in SearchIndex.search(project_id, query, limit=limit):
        slug = hit.get("feature_slug")
        kind = hit.get("kind", "file")
        add(SearchResultItem(
            kind=kind,
            title=hit.get("title", ""),
            subtitle=hit.get("subtitle"),
            feature_slug=slug,
            file_path=hit.get("file_path"),
            score=float(hit.get("score", 0.0)),
            data_info=feature_data_for_slug(slug) if kind == "feature" else None,
        ))

    # 2) Keyword fallback / augmentation over the DB.
    like = f"%{query}%"
    for f in (
        db.query(Feature)
        .filter(Feature.project_id == project_id)
        .filter(or_(Feature.name.ilike(like), Feature.description.ilike(like)))
        .limit(limit)
        .all()
    ):
        add(SearchResultItem(
            kind="feature", title=f.name, subtitle=f.description,
            feature_slug=f.slug, file_path=None, score=0.4,
            data_info=get_feature_data_info(counts, f.id),
        ))

    for c in (
        db.query(Component)
        .filter(Component.project_id == project_id)
        .filter(or_(Component.name.ilike(like), Component.detail.ilike(like)))
        .limit(limit)
        .all()
    ):
        feat = db.get(Feature, c.feature_id) if c.feature_id else None
        add(SearchResultItem(
            kind=c.kind, title=c.name, subtitle=c.detail or c.file_path,
            feature_slug=feat.slug if feat else None, file_path=c.file_path, score=0.3,
        ))

    results.sort(key=lambda r: r.score, reverse=True)
    return SearchResults(query=query, results=results[:limit])
