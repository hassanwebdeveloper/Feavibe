from __future__ import annotations

import os

from app.analysis.scanner import CONFIG_FILE_NAMES, LANGUAGE_BY_EXT

_CONFIG_LOWER = {name.lower() for name in CONFIG_FILE_NAMES}

_SOURCE_EXTENSIONS = set(LANGUAGE_BY_EXT.keys()) | {
    ".json",
    ".md",
    ".mdx",
    ".txt",
    ".xml",
    ".csv",
    ".sql",
    ".graphql",
    ".proto",
    ".lock",
    ".svg",
    ".ico",
    ".wasm",
    ".gradle",
    ".properties",
}


def _normalize(path: str) -> str:
    return path.replace("\\", "/").strip().rstrip("/")


def is_file_path(path: str) -> bool:
    """Return True when ``path`` points to a file, not a directory."""
    normalized = _normalize(path)
    if not normalized:
        return False
    name = normalized.rsplit("/", 1)[-1]
    lower = name.lower()
    if lower in _CONFIG_LOWER:
        return True
    if lower.startswith(".env"):
        return True
    _root, ext = os.path.splitext(name)
    if not ext:
        return False
    return ext.lower() in _SOURCE_EXTENSIONS


def _drop_directory_prefixes(paths: list[str]) -> list[str]:
    """Remove paths that are parent directories of other paths in the list."""
    if len(paths) < 2:
        return paths
    normed = [_normalize(p) for p in paths]
    keep: list[str] = []
    for i, path in enumerate(normed):
        if any(i != j and other.startswith(path + "/") for j, other in enumerate(normed)):
            continue
        keep.append(paths[i])
    return keep


def filter_file_paths(paths: list[str] | None) -> list[str]:
    """Drop directory-only paths and duplicates; keep sorted file paths."""
    if not paths:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for path in paths:
        if not is_file_path(path):
            continue
        norm = _normalize(path)
        if norm in seen:
            continue
        seen.add(norm)
        out.append(norm)
    return sorted(_drop_directory_prefixes(out))


def file_path_count(paths: list[str] | None) -> int:
    return len(filter_file_paths(paths))
