from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

_UI_EXTS = {".tsx", ".jsx", ".vue", ".svelte", ".html"}
_UI_SCRIPT_EXTS = {".ts", ".js", ".mjs", ".cjs"}
_PAGE_SEGMENTS = {"pages", "views", "screens", "routes"}
_COMPONENT_SEGMENTS = {"components", "component", "widgets", "ui", "popup", "popups", "content", "offscreen"}
_HOOK_SEGMENTS = {"hooks", "hook"}
_EXTENSION_SEGMENTS = {"extension", "extensions", "chrome", "background", "mic-permission"}
_API_ENTRY_RE = re.compile(r"^(GET|POST|PUT|DELETE|PATCH|OPTIONS|HEAD)\b", re.I)


def parse_business_flow_steps(raw: Any) -> list[str]:
    """Normalize agent business_flow output to a list of step strings."""
    if isinstance(raw, list):
        return [str(s).strip() for s in raw if str(s).strip()]
    if isinstance(raw, str) and raw.strip():
        steps: list[str] = []
        for line in re.split(r"[\r\n]+", raw):
            line = re.sub(r"^\s*\d+[\).\]]\s*", "", line.strip())
            line = re.sub(r"^[-*•]\s+", "", line)
            if line:
                steps.append(line)
        return steps
    return []


def parse_database_details(meta: dict[str, Any]) -> list[dict[str, str]]:
    """Normalize agent database_details — any storage technology."""
    details = meta.get("database_details")
    out: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(name: str, storage: str = "", description: str = "") -> None:
        name = name.strip()
        if not name or name in seen:
            return
        seen.add(name)
        out.append({
            "name": name,
            "storage": storage.strip(),
            "description": description.strip(),
        })

    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict):
                name = str(item.get("name") or item.get("entity") or "").strip()
                if not name:
                    continue
                storage = str(
                    item.get("storage")
                    or item.get("type")
                    or item.get("technology")
                    or ""
                )
                description = str(
                    item.get("description")
                    or item.get("role")
                    or item.get("purpose")
                    or ""
                )
                add(name, storage, description)
            elif isinstance(item, str):
                add(item)
    return out


def _classify_frontend_path(path: str) -> tuple[str, str] | None:
    norm = path.replace("\\", "/")
    low = norm.lower()
    suffix = PurePosixPath(low).suffix
    is_ui = suffix in _UI_EXTS
    is_ext_script = suffix in _UI_SCRIPT_EXTS and any(
        seg in low for seg in _EXTENSION_SEGMENTS | _COMPONENT_SEGMENTS
    )
    if not is_ui and not is_ext_script:
        return None

    parts = low.split("/")
    stem = PurePosixPath(norm).stem
    name = stem
    if stem in ("index", "main", "App"):
        name = parts[-2] if len(parts) > 1 else stem
        if name in ("index", "main"):
            name = stem

    if any(seg in parts for seg in _PAGE_SEGMENTS):
        return name, "page"
    if any(seg in parts for seg in _HOOK_SEGMENTS):
        return name, "hook"
    if any(seg in parts for seg in _EXTENSION_SEGMENTS):
        return name, "extension"
    if "layout" in parts or "layouts" in parts:
        return name, "layout"
    if any(seg in parts for seg in _COMPONENT_SEGMENTS):
        return name, "component"
    if suffix in _UI_EXTS:
        return name, "component"
    return name, "script"


def synthesize_frontend_from_paths(paths: list[str]) -> list[dict[str, str]]:
    """Build frontend_items from UI-related file paths when the agent omits them."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in paths:
        path = str(raw).strip().replace("\\", "/")
        if not path:
            continue
        classified = _classify_frontend_path(path)
        if not classified:
            continue
        name, kind = classified
        key = (name, path)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "name": name,
            "kind": kind,
            "path": path,
            "description": "",
        })
    return out


def _collect_frontend_list(raw: Any, out: list[dict[str, str]], seen: set[str]) -> None:
    def add(name: str, kind: str = "", path: str = "", description: str = "") -> None:
        name = name.strip()
        if not name or name in seen:
            return
        seen.add(name)
        out.append({
            "name": name,
            "kind": kind.strip(),
            "path": path.strip(),
            "description": description.strip(),
        })

    if not isinstance(raw, list):
        return
    for item in raw:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("title") or "").strip()
            if not name:
                continue
            kind = str(item.get("kind") or item.get("type") or item.get("role") or "")
            path = str(item.get("path") or item.get("file_path") or item.get("file") or "")
            description = str(item.get("description") or item.get("purpose") or "")
            add(name, kind, path, description)
        elif isinstance(item, str):
            add(item)


def parse_frontend_items(
    meta: dict[str, Any],
    extra_paths: list[str] | None = None,
) -> list[dict[str, str]]:
    """Normalize agent frontend_items — pages, components, routes, modals, etc."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()

    _collect_frontend_list(meta.get("frontend_items"), out, seen)
    if out:
        return out

    for key in ("ui_items", "frontend", "ui", "pages", "components", "views"):
        _collect_frontend_list(meta.get(key), out, seen)
        if out:
            return out

    for ep in meta.get("entry_points") or []:
        label = str(ep).strip()
        if not label or _API_ENTRY_RE.match(label):
            continue
        seen.add(label)
        out.append({"name": label, "kind": "entry", "path": "", "description": ""})
    if out:
        return out

    paths = list(meta.get("related_paths") or [])
    if extra_paths:
        paths.extend(extra_paths)
    return synthesize_frontend_from_paths(paths)
