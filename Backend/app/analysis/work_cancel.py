"""Cooperative cancellation for per-project background analysis work."""
from __future__ import annotations

import threading

_lock = threading.Lock()
_cancelled_projects: set[int] = set()
_work_generation: dict[int, int] = {}


class WorkCancelledError(Exception):
    """Raised when background work for a project was cancelled or superseded."""


def begin_project_work(project_id: int) -> int:
    """Mark a new work session for this project (clears cancel flag, bumps generation)."""
    with _lock:
        _cancelled_projects.discard(project_id)
        generation = _work_generation.get(project_id, 0) + 1
        _work_generation[project_id] = generation
        return generation


def cancel_project_work(project_id: int) -> None:
    """Request cancellation of any in-flight work for this project."""
    with _lock:
        _cancelled_projects.add(project_id)


def assert_project_work_active(project_id: int, generation: int) -> None:
    """Raise WorkCancelledError if this work session is no longer active."""
    with _lock:
        if project_id in _cancelled_projects:
            raise WorkCancelledError(f"Work cancelled for project {project_id}")
        if _work_generation.get(project_id) != generation:
            raise WorkCancelledError(f"Work superseded for project {project_id}")


def is_project_work_active(project_id: int, generation: int) -> bool:
    try:
        assert_project_work_active(project_id, generation)
        return True
    except WorkCancelledError:
        return False


def was_project_cancelled(project_id: int) -> bool:
    with _lock:
        return project_id in _cancelled_projects
