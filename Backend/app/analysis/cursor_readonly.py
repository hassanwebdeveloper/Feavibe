"""Read-only guardrails for Cursor SDK feature extraction.

Feavibe must never let the Cursor agent create, edit, or delete project files.
We enforce this in three layers:
1. Plan mode (explore-only, no implementation)
2. Explicit read-only instructions on every prompt
3. Verify the workspace hash snapshot is unchanged after each agent turn
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

READ_ONLY_PREAMBLE = """\
MANDATORY READ-ONLY MODE — You are an analysis assistant only.
- Do NOT create, edit, delete, rename, or move any file or directory
- Do NOT run shell/terminal commands that modify the filesystem
- Do NOT apply patches or suggest code changes to disk
- ONLY read/search the codebase and return structured JSON in your final reply
- Use read and search tools only; treat this like Cursor Ask mode
"""

_IGNORED_DIR_NAMES = frozenset({
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".next",
    ".turbo",
    "coverage",
    ".cursor",
    "data",
})


class ReadOnlyViolationError(RuntimeError):
    """Raised when the agent caused a filesystem mutation."""


def wrap_readonly_prompt(message: str) -> str:
    return f"{READ_ONLY_PREAMBLE}\n\n{message}"


class WorkspaceGuard:
    """Snapshot workspace file metadata before/after an agent turn."""

    def __init__(self, root_path: str) -> None:
        self.root = os.path.abspath(root_path)
        self._before: dict[str, tuple[int, int]] = {}

    def capture(self) -> None:
        self._before = self._scan()

    def assert_unchanged(self) -> None:
        after = self._scan()
        before = self._before

        added = set(after) - set(before)
        removed = set(before) - set(after)
        modified = [
            path
            for path in set(before) & set(after)
            if before[path] != after[path]
        ]

        if not added and not removed and not modified:
            return

        parts: list[str] = []
        if added:
            parts.append(f"added: {added[:5]}")
        if removed:
            parts.append(f"removed: {removed[:5]}")
        if modified:
            parts.append(f"modified: {modified[:5]}")
        detail = "; ".join(parts)
        logger.error("Workspace mutation detected after Cursor agent run: %s", detail)
        raise ReadOnlyViolationError(
            "Cursor agent violated read-only mode (filesystem changes detected). "
            f"{detail}"
        )

    def _scan(self) -> dict[str, tuple[int, int]]:
        out: dict[str, tuple[int, int]] = {}
        root = Path(self.root)
        if not root.is_dir():
            return out

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                d
                for d in dirnames
                if d not in _IGNORED_DIR_NAMES and not d.startswith(".")
            ]
            for filename in filenames:
                if filename.startswith("."):
                    continue
                full = Path(dirpath) / filename
                try:
                    stat = full.stat()
                except OSError:
                    continue
                rel = full.relative_to(root).as_posix()
                out[rel] = (int(stat.st_mtime_ns), int(stat.st_size))
        return out
