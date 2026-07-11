from __future__ import annotations

import logging
import traceback
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.core.database import session_scope
from app.models import Project, AnalysisRun, Feature, Component, TechItem, ProjectSettings
from app.analysis.scanner import scan_repository
from app.analysis import registry
from app.analysis.base import (
    FileAnalysis,
    KIND_API,
    KIND_SERVICE,
    KIND_MODEL,
    KIND_PAGE,
    KIND_CONTROLLER,
    KIND_REPOSITORY,
)
from app.analysis.tech_detector import detect_tech
from app.analysis.stats import compute_stats, compute_languages
from app.analysis.feature_detector import detect_features, ComponentRecord
from app.analysis.search_index import SearchIndex
from app.analysis.cursor_feature_extractor import (
    build_heuristic_enrichment,
    extract_features_with_cursor_sdk,
    drill_single_feature_with_cursor_sdk,
    INFRA_SLUG,
    DRILL_PENDING,
    DRILL_DRILLED,
    DRILL_NO_SUB_FEATURES,
)
from app.analysis.file_paths import filter_file_paths, file_path_count
from app.analysis.work_cancel import (
    WorkCancelledError,
    assert_project_work_active,
    begin_project_work,
    was_project_cancelled,
)

MAX_COMPONENTS_PER_FEATURE = 400


def _check_work(project_id: int, generation: int | None) -> None:
    if generation is not None:
        assert_project_work_active(project_id, generation)


def _mark_work_cancelled(project_id: int) -> None:
    """Mark in-flight runs cancelled only when explicitly cancelled (not superseded)."""
    if not was_project_cancelled(project_id):
        return
    with session_scope() as db:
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
            db.add(run)
        db.commit()


def _set_progress(db: Session, run: AnalysisRun, progress: int, step: str) -> None:
    run.progress = progress
    run.step = step
    run.status = "running"
    db.add(run)
    db.commit()


def _read_source(abs_path: str) -> str:
    try:
        with open(abs_path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


def _build_architecture(tech: list[dict], stats: dict, has_frontend_files: bool) -> dict:
    categories = {t["category"] for t in tech}
    by_cat: dict[str, list[str]] = {}
    for t in tech:
        by_cat.setdefault(t["category"], []).append(t["name"])

    layers = []

    frontend_present = "frontend_framework" in categories or has_frontend_files
    layers.append({
        "key": "frontend", "label": "Frontend", "present": frontend_present,
        "detail": ", ".join(by_cat.get("frontend_framework", [])) or ("UI" if frontend_present else ""),
    })

    api_present = stats.get("apis", 0) > 0 or "backend_framework" in categories
    layers.append({
        "key": "api", "label": "API Layer", "present": api_present,
        "detail": ", ".join(by_cat.get("backend_framework", []))
        or (f"{stats.get('apis', 0)} endpoints" if api_present else ""),
    })

    logic_present = stats.get("services", 0) > 0
    layers.append({
        "key": "logic", "label": "Business Logic", "present": logic_present,
        "detail": f"{stats.get('services', 0)} services" if logic_present else "",
    })

    data_present = "orm" in categories or stats.get("database_tables", 0) > 0
    layers.append({
        "key": "data", "label": "Data Layer", "present": data_present,
        "detail": ", ".join(by_cat.get("orm", [])) or (f"{stats.get('database_tables', 0)} models" if data_present else ""),
    })

    db_present = "database" in categories
    layers.append({
        "key": "database", "label": "Database", "present": db_present,
        "detail": ", ".join(by_cat.get("database", [])),
    })

    return {"layers": layers}


def run_analysis(project_id: int, work_generation: int | None = None) -> None:
    """Full high-level analysis pipeline. Runs in a background worker thread."""
    _check_work(project_id, work_generation)
    with session_scope() as db:
        project = db.get(Project, project_id)
        if project is None:
            return
        run = AnalysisRun(project_id=project_id, status="running", progress=0, step="Starting")
        db.add(run)
        db.commit()
        run_id = run.id
        root_path = project.path
        project_name = project.name
        settings_row = db.query(ProjectSettings).filter_by(project_id=project_id).first()
        extra_ignore_dirs = settings_row.ignore_folders if settings_row else None
        extra_ignore_files = settings_row.excluded_files if settings_row else None

    try:
        # 1. Scan
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            _set_progress(db, run, 8, "Scanning files")
        _check_work(project_id, work_generation)
        scan = scan_repository(root_path, extra_ignore_dirs, extra_ignore_files)

        # 2. Per-file analysis
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            _set_progress(db, run, 25, "Analyzing source code")
        _check_work(project_id, work_generation)
        analyses: list[FileAnalysis] = []
        has_frontend_files = False
        for f in scan.files:
            if f.ext in (".tsx", ".jsx", ".vue", ".svelte"):
                has_frontend_files = True
            analyzer = registry.get_analyzer_for(f)
            if analyzer is None:
                continue
            source = _read_source(f.abs_path)
            if not source:
                continue
            try:
                analyses.append(analyzer.analyze(f, source))
            except Exception:
                continue

        # 3. Tech + stats + languages
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            _set_progress(db, run, 55, "Detecting technologies")
        _check_work(project_id, work_generation)
        tech = detect_tech(scan)
        stats = compute_stats(scan, analyses)
        languages = compute_languages(scan)
        top_dirs = {
            f.rel_path.replace("\\", "/").split("/")[0]
            for f in scan.files
            if "/" in f.rel_path.replace("\\", "/")
        }
        stats["modules"] = len(top_dirs)

        # 4. Business features (Cursor SDK or heuristic fallback)
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            _set_progress(db, run, 68, "Discovering business features")
        frameworks = [t["name"] for t in tech if t["category"] in ("backend_framework", "frontend_framework")]

        def _sdk_status(msg: str) -> None:
            with session_scope() as db:
                r = db.get(AnalysisRun, run_id)
                if r:
                    r.step = msg
                    db.add(r)
                    db.commit()

        _check_work(project_id, work_generation)
        if settings.cursor_sdk_enabled:
            features, enrichment_obj = extract_features_with_cursor_sdk(
                root_path,
                scan,
                analyses,
                frameworks,
                languages,
                project_name=project_name,
                on_status=_sdk_status,
                auto_drill=False,
            )
            enrichment = {
                "description": enrichment_obj.description,
                "features": enrichment_obj.features,
            }
        else:
            features = detect_features(scan, analyses)
            enrichment_obj = build_heuristic_enrichment(
                project_name,
                list(languages.keys()),
                frameworks,
                features,
            )
            enrichment = {
                "description": enrichment_obj.description,
                "features": enrichment_obj.features,
            }

        _check_work(project_id, work_generation)
        stats["features"] = len([f for f in features if not f.parent_slug])
        architecture = _build_architecture(tech, stats, has_frontend_files)

        # 6. Persist
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            _set_progress(db, run, 92, "Saving results")
            project = db.get(Project, project_id)

            db.execute(delete(Component).where(Component.project_id == project_id))
            db.execute(delete(Feature).where(Feature.project_id == project_id))
            db.execute(delete(TechItem).where(TechItem.project_id == project_id))
            db.flush()

            primary_language = next(iter(languages), None)
            project.primary_language = primary_language
            project.description = enrichment.get("description")
            project.languages_json = languages
            project.architecture_json = architecture
            project.stats_json = stats
            project.last_analyzed_at = datetime.utcnow()

            for t in tech:
                db.add(TechItem(project_id=project_id, category=t["category"], name=t["name"], version=t.get("version")))

            search_docs: list[dict] = []
            doc_id = 1
            parent_id_by_slug: dict[str, int] = {}
            top_level = [f for f in features if not f.parent_slug]
            sub_level = [f for f in features if f.parent_slug]

            def _drill_status_for(feat: DetectedFeature, parent_id: int | None) -> str:
                if parent_id is not None:
                    return DRILL_PENDING
                return DRILL_PENDING

            def _persist_feature(feat: DetectedFeature, order: int, parent_id: int | None) -> None:
                nonlocal doc_id
                fe = enrichment.get("features", {}).get(feat.slug, {})
                description = fe.get("purpose")
                paths = filter_file_paths(feat.file_paths)[:200]
                feature_row = Feature(
                    project_id=project_id,
                    parent_id=parent_id,
                    slug=feat.slug,
                    name=feat.name,
                    description=description,
                    purpose=fe.get("purpose"),
                    business_flow_steps=fe.get("business_flow_steps") or [],
                    database_details=fe.get("database_details") or [],
                    frontend_items=fe.get("frontend_items") or [],
                    complexity=feat.complexity,
                    file_count=len(paths),
                    file_paths=paths,
                    dependencies=feat.dependencies,
                    sort_order=order,
                    drill_status=_drill_status_for(feat, parent_id),
                )
                db.add(feature_row)
                db.flush()
                parent_id_by_slug[feat.slug] = feature_row.id

                search_docs.append({
                    "id": doc_id,
                    "text": f"{feat.name}. {description or ''} {' '.join(fe.get('business_flow_steps') or [])}",
                    "payload": {
                        "kind": "feature",
                        "title": feat.name,
                        "subtitle": description or "",
                        "feature_slug": feat.slug,
                        "file_path": None,
                    },
                })
                doc_id += 1

                for c in feat.components[:MAX_COMPONENTS_PER_FEATURE]:
                    db.add(Component(
                        project_id=project_id,
                        feature_id=feature_row.id,
                        kind=c.kind,
                        name=c.name,
                        file_path=c.file_path,
                        language=c.language,
                        detail=c.detail,
                    ))
                    if c.kind in (KIND_API, KIND_SERVICE, KIND_MODEL, KIND_CONTROLLER, KIND_REPOSITORY, KIND_PAGE):
                        search_docs.append({
                            "id": doc_id,
                            "text": f"{c.name} {c.detail or ''} {c.kind} in {feat.name}",
                            "payload": {
                                "kind": c.kind,
                                "title": c.name,
                                "subtitle": c.detail or feat.name,
                                "feature_slug": feat.slug,
                                "file_path": c.file_path,
                            },
                        })
                        doc_id += 1

            for order, feat in enumerate(top_level):
                _persist_feature(feat, order, None)

            for order, feat in enumerate(sub_level):
                parent_id = parent_id_by_slug.get(feat.parent_slug or "")
                if parent_id is None:
                    logger.warning(
                        "Skipping sub-feature %s: parent slug %r not found",
                        feat.slug,
                        feat.parent_slug,
                    )
                    continue
                _persist_feature(feat, len(top_level) + order, parent_id)
            db.commit()

        # 7. Build semantic search index (best effort)
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            _set_progress(db, run, 96, "Building search index")
        SearchIndex.index_documents(project_id, search_docs)

        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            run.status = "completed"
            run.progress = 100
            run.step = "Complete"
            run.finished_at = datetime.utcnow()
            db.add(run)
            db.commit()

    except WorkCancelledError:
        _mark_work_cancelled(project_id)
        return
    except Exception as exc:  # noqa: BLE001
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            if run:
                run.status = "failed"
                run.error = f"{exc}\n{traceback.format_exc()}"
                run.finished_at = datetime.utcnow()
                db.add(run)
                db.commit()


def run_analysis_with_background_drills(project_id: int) -> None:
    """Run high-level analysis, then drill each top-level feature in the background."""
    generation = begin_project_work(project_id)
    try:
        run_analysis(project_id, generation)
        _check_work(project_id, generation)
        run_background_drill_queue(project_id, generation)
    except WorkCancelledError:
        logger.info("Background work cancelled for project %s", project_id)
        _mark_work_cancelled(project_id)


def run_background_drill_queue(project_id: int, work_generation: int | None = None) -> None:
    """Sequentially drill every pending top-level feature (background queue)."""
    _check_work(project_id, work_generation)
    if not settings.cursor_sdk_enabled:
        return

    with session_scope() as db:
        pending = (
            db.query(Feature)
            .filter(
                Feature.project_id == project_id,
                Feature.parent_id.is_(None),
                Feature.drill_status == DRILL_PENDING,
            )
            .order_by(Feature.sort_order)
            .all()
        )
        pending = [f for f in pending if f.slug != INFRA_SLUG]
        if not pending:
            return

        run = AnalysisRun(
            project_id=project_id,
            status="running",
            progress=0,
            step="Starting drill-down queue",
        )
        db.add(run)
        db.commit()
        run_id = run.id
        queue = [(f.slug, f.name) for f in pending]
        root_path = db.get(Project, project_id).path
        settings_row = db.query(ProjectSettings).filter_by(project_id=project_id).first()
        extra_ignore_dirs = settings_row.ignore_folders if settings_row else None
        extra_ignore_files = settings_row.excluded_files if settings_row else None

    total = len(queue)
    try:
        for index, (feature_slug, feature_name) in enumerate(queue, start=1):
            _check_work(project_id, work_generation)
            with session_scope() as db:
                run = db.get(AnalysisRun, run_id)
                if run:
                    progress = min(95, int(5 + (90 * index / total)))
                    _set_progress(db, run, progress, f"Drilling {feature_name} ({index}/{total})")

            try:
                _execute_feature_drill(
                    project_id,
                    feature_slug,
                    run_id=run_id,
                    root_path=root_path,
                    extra_ignore_dirs=extra_ignore_dirs,
                    extra_ignore_files=extra_ignore_files,
                    work_generation=work_generation,
                )
            except WorkCancelledError:
                raise
            except Exception as exc:
                logger.warning("Background drill failed for %s: %s", feature_slug, exc)
                with session_scope() as db:
                    feature = (
                        db.query(Feature)
                        .filter(Feature.project_id == project_id, Feature.slug == feature_slug)
                        .first()
                    )
                    if feature and feature.drill_status == DRILL_PENDING:
                        feature.drill_status = DRILL_NO_SUB_FEATURES
                        db.add(feature)
                        db.commit()
    except WorkCancelledError:
        _mark_work_cancelled(project_id)
        return

    with session_scope() as db:
        run = db.get(AnalysisRun, run_id)
        if run:
            run.status = "completed"
            run.progress = 100
            run.step = "Drill-down complete"
            run.finished_at = datetime.utcnow()
            db.add(run)
            db.commit()


def _execute_feature_drill(
    project_id: int,
    feature_slug: str,
    *,
    run_id: int | None = None,
    root_path: str | None = None,
    extra_ignore_dirs: list[str] | None = None,
    extra_ignore_files: list[str] | None = None,
    work_generation: int | None = None,
) -> None:
    """Drill one feature into sub-features. Used by on-demand and background queue."""
    _check_work(project_id, work_generation)
    if not settings.cursor_sdk_enabled:
        raise RuntimeError("Cursor SDK is not configured")

    with session_scope() as db:
        project = db.get(Project, project_id)
        if project is None:
            return
        feature = (
            db.query(Feature)
            .filter(Feature.project_id == project_id, Feature.slug == feature_slug)
            .first()
        )
        if feature is None:
            return
        child_count = (
            db.query(Feature)
            .filter(Feature.project_id == project_id, Feature.parent_id == feature.id)
            .count()
        )
        if feature.drill_status == DRILL_NO_SUB_FEATURES or child_count > 0:
            return
        if feature.drill_status != DRILL_PENDING:
            return

        if run_id is None:
            run = AnalysisRun(
                project_id=project_id,
                status="running",
                progress=0,
                step=f"Drilling {feature.name}",
            )
            db.add(run)
            db.commit()
            run_id = run.id
            standalone_run = True
        else:
            standalone_run = False

        root_path = root_path or project.path
        parent_id = feature.id
        parent_name = feature.name
        parent_purpose = feature.purpose or feature.description or ""
        parent_paths = filter_file_paths(feature.file_paths or [])
        parent_component_rows = (
            db.query(Component)
            .filter(Component.feature_id == feature.id)
            .all()
        )
        parent_components = [
            ComponentRecord(
                kind=c.kind,
                name=c.name,
                file_path=c.file_path,
                language=c.language,
                detail=c.detail,
            )
            for c in parent_component_rows
        ]

    with session_scope() as db:
        run = db.get(AnalysisRun, run_id)
        if run:
            _set_progress(db, run, 15, f"Scanning files for {parent_name}")

    _check_work(project_id, work_generation)
    scan = scan_repository(root_path, extra_ignore_dirs, extra_ignore_files)

    _check_work(project_id, work_generation)
    with session_scope() as db:
        run = db.get(AnalysisRun, run_id)
        if run:
            _set_progress(db, run, 35, f"Analyzing code for {parent_name}")

    analyses: list[FileAnalysis] = []
    for f in scan.files:
        analyzer = registry.get_analyzer_for(f)
        if analyzer is None:
            continue
        source = _read_source(f.abs_path)
        if not source:
            continue
        try:
            analyses.append(analyzer.analyze(f, source))
        except Exception:
            continue

    tech = detect_tech(scan)
    languages = compute_languages(scan)
    frameworks = [t["name"] for t in tech if t["category"] in ("backend_framework", "frontend_framework")]

    def _drill_status(msg: str) -> None:
        _check_work(project_id, work_generation)
        with session_scope() as db:
            r = db.get(AnalysisRun, run_id)
            if r:
                r.step = f"{parent_name}: {msg}"
                r.progress = max(r.progress, 55)
                db.add(r)
                db.commit()

    _check_work(project_id, work_generation)
    sub_features, sub_enrichment = drill_single_feature_with_cursor_sdk(
        root_path,
        feature_slug,
        parent_name,
        parent_purpose,
        parent_paths,
        parent_components,
        scan,
        analyses,
        frameworks,
        languages,
        on_status=_drill_status,
    )

    with session_scope() as db:
        run = db.get(AnalysisRun, run_id)
        if run:
            _set_progress(db, run, 85, f"Saving sub-features for {parent_name}")
        parent = db.get(Feature, parent_id)
        if parent is None:
            return

        if sub_features:
            parent.drill_status = DRILL_DRILLED
            max_order = (
                db.query(Feature.sort_order)
                .filter(Feature.project_id == project_id)
                .order_by(Feature.sort_order.desc())
                .limit(1)
                .scalar()
            ) or 0

            for order, feat in enumerate(sub_features, start=max_order + 1):
                fe = sub_enrichment.get(feat.slug, {})
                description = fe.get("purpose")
                paths = filter_file_paths(feat.file_paths)[:200]
                child_row = Feature(
                    project_id=project_id,
                    parent_id=parent_id,
                    slug=feat.slug,
                    name=feat.name,
                    description=description,
                    purpose=fe.get("purpose"),
                    business_flow_steps=fe.get("business_flow_steps") or [],
                    database_details=fe.get("database_details") or [],
                    frontend_items=fe.get("frontend_items") or [],
                    complexity=feat.complexity,
                    file_count=len(paths),
                    file_paths=paths,
                    dependencies=feat.dependencies,
                    sort_order=order,
                    drill_status=DRILL_PENDING,
                )
                db.add(child_row)
                db.flush()

                for c in feat.components[:MAX_COMPONENTS_PER_FEATURE]:
                    db.add(Component(
                        project_id=project_id,
                        feature_id=child_row.id,
                        kind=c.kind,
                        name=c.name,
                        file_path=c.file_path,
                        language=c.language,
                        detail=c.detail,
                    ))
        else:
            parent.drill_status = DRILL_NO_SUB_FEATURES

        db.add(parent)
        db.commit()

    if standalone_run and run_id is not None:
        with session_scope() as db:
            run = db.get(AnalysisRun, run_id)
            if run:
                run.status = "completed"
                run.progress = 100
                run.step = "Drill complete"
                run.finished_at = datetime.utcnow()
                db.add(run)
                db.commit()


def run_feature_drill(project_id: int, feature_slug: str) -> None:
    """On-demand drill: discover sub-features for one feature via Cursor agent."""
    generation = begin_project_work(project_id)
    try:
        _execute_feature_drill(project_id, feature_slug, work_generation=generation)
    except WorkCancelledError:
        _mark_work_cancelled(project_id)
        return
    except Exception as exc:  # noqa: BLE001
        with session_scope() as db:
            run = (
                db.query(AnalysisRun)
                .filter(AnalysisRun.project_id == project_id)
                .order_by(AnalysisRun.id.desc())
                .first()
            )
            if run and run.status == "running":
                run.status = "failed"
                run.error = f"{exc}\n{traceback.format_exc()}"
                run.finished_at = datetime.utcnow()
                db.add(run)
                db.commit()
