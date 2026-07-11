from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from cursor_sdk import (
    AgentOptions,
    CursorClient,
    CustomTool,
    CustomToolContext,
    CursorAgentError,
    LocalAgentOptions,
    SandboxOptions,
    SendOptions,
)

from app.analysis.cursor_bridge import cursor_bridge_client
from app.analysis.cursor_readonly import (
    ReadOnlyViolationError,
    WorkspaceGuard,
    wrap_readonly_prompt,
)

from app.analysis.base import (
    FileAnalysis,
    KIND_API,
    KIND_MODEL,
    KIND_PAGE,
    KIND_SERVICE,
)
from app.analysis.feature_detector import (
    ComponentRecord,
    DetectedFeature,
    _complexity,
    detect_features,
)
from app.analysis.feature_format import (
    parse_business_flow_steps,
    parse_database_details,
    parse_frontend_items,
    synthesize_frontend_from_paths,
)
from app.analysis.file_paths import filter_file_paths
from app.core.config import settings

logger = logging.getLogger(__name__)

INFRA_SLUG = "platform-infrastructure"
INFRA_NAME = "Platform & Infrastructure"

DRILL_MODE_HIGH_LEVEL = "high_level"
DRILL_MODE_WITH_DRILL = "with_drill"

DRILL_PENDING = "pending"
DRILL_DRILLED = "drilled"
DRILL_NO_SUB_FEATURES = "no_sub_features"

DISCOVERY_PROMPT = """You are analyzing a software codebase to identify its BUSINESS FEATURES — complete user-facing flows, not folder names or technical modules.

Examples of business features (Gmail):
- Sign In / Sign Up
- List of emails (inbox)
- Compose new email

Explore the repository using tools and the get_codebase_inventory custom tool. Read README and key entry points.

Rules:
- Name features the way a product manager would (user journeys, not directories like "auth" or "api")
- Each feature must be an end-to-end flow a user can accomplish
- Return 5–20 features for typical apps (fewer for tiny repos)
- For each feature, identify database_details: every persisted data store this feature reads or writes (any technology — relational DB, document store, key-value cache, file storage, vector DB, external datastore, etc.). Describe what you find; do not assume a specific database product.
- For each feature, identify frontend_items (REQUIRED array): every UI surface involved in this flow. A feature does NOT need its own route/page — include pages, components, modals, drawers, layouts, hooks, extension UIs, or any UI building block. Use [] only for purely backend features.
- business_flow must be a JSON array of short step strings (user journey steps), not a single paragraph
- Ignore test-only, config-only, and build tooling unless they are the product
- Respond with ONLY valid JSON, no markdown fences or prose

Return JSON exactly like:
{
  "description": "2-3 sentence plain-English project summary for a new developer",
  "features": [
    {
      "slug": "sign-in-sign-up",
      "name": "Sign In / Sign Up",
      "purpose": "One sentence: what problem this solves",
      "business_flow": ["User opens login screen", "Submits credentials", "Session is created and user lands on dashboard"],
      "entry_points": ["POST /auth/login", "LoginPage"],
      "related_paths": ["frontend/src/pages/Login.tsx", "backend/app/api/auth.py"],
      "database_details": [
        {
          "name": "users",
          "storage": "relational table",
          "description": "Stores account credentials and profile fields"
        }
      ],
      "frontend_items": [
        {
          "name": "LoginPage",
          "kind": "page",
          "path": "frontend/src/pages/Login.tsx",
          "description": "Email/password form and forgot-password link"
        },
        {
          "name": "AuthForm",
          "kind": "component",
          "path": "frontend/src/components/AuthForm.tsx",
          "description": "Shared form used on login and signup"
        }
      ],
      "dependencies": ["other-feature-slug"]
    }
  ]
}
"""

MAPPING_PROMPT_TEMPLATE = """Given the business features you identified and this static analysis inventory, assign EVERY inventory item to the best-matching feature slug.

Map APIs and services to the feature that exposes or uses them. Skip kind "model" and kind "page" — database and frontend details are already captured per feature.

If an item supports multiple features, pick the primary one. Items with no clear feature go to slug "{infra_slug}".

Inventory (JSON):
{inventory}

Respond with ONLY valid JSON:
{{
  "assignments": [
    {{"symbol_id": "<id from inventory>", "feature_slug": "<slug>"}}
  ]
}}
"""

FRONTEND_ENRICHMENT_PROMPT = """You already identified the business features of this project. For EACH feature, explore the codebase and list every frontend_items entry: any UI surface the user interacts with for that flow.

Include pages, components, modals, drawers, routes, layouts, hooks, extension popups/background/content scripts, or any other UI building block. A feature does NOT need its own dedicated route or page.

Use get_codebase_inventory and read relevant frontend/extension files.

Features (slug + name + related_paths):
{features_json}

Respond ONLY with valid JSON:
{{
  "features": [
    {{
      "slug": "<feature-slug>",
      "frontend_items": [
        {{
          "name": "LoginForm",
          "kind": "component",
          "path": "src/components/LoginForm.tsx",
          "description": "Brief role in this feature"
        }}
      ]
    }}
  ]
}}
"""

SINGLE_FEATURE_DRILL_PROMPT = """Drill down into ONE business feature and identify its SUB-FEATURES — distinct user actions or sub-flows within it.

Explore the codebase using tools and get_codebase_inventory. Read handlers, API routes, UI components, and service methods tied to each action.

Rules:
- ONLY include sub-features backed by real code — do NOT invent actions or split by folders/APIs/UI
- If this feature is atomic (one user action, no sub-flows in code), return sub_features: []
- Each sub-feature MUST have: name, purpose (full sentence), business_flow (at least 2 steps)
- Each sub-feature MUST include related_paths (source files), entry_points (API routes + UI triggers), database_details, and frontend_items when found in code
- slug: short kebab-case unique within parent
- parent_slug MUST be exactly: {parent_slug}
- Respond with ONLY valid JSON

Feature to drill:
{feature_json}

Return JSON:
{{
  "features": [
    {{
      "parent_slug": "{parent_slug}",
      "sub_features": [
        {{
          "slug": "reply",
          "name": "Reply to Email",
          "purpose": "One sentence: what this sub-action does for the user",
          "business_flow": ["User selects an email", "Clicks reply", "Composes and sends response"],
          "entry_points": ["POST /emails/{{id}}/reply", "ReplyButton"],
          "related_paths": ["src/components/ReplyModal.tsx", "src/api/emails.py"],
          "database_details": [
            {{
              "name": "email_threads",
              "storage": "relational table",
              "description": "Stores thread metadata for replies"
            }}
          ],
          "frontend_items": [
            {{
              "name": "ReplyButton",
              "kind": "component",
              "path": "src/components/ReplyButton.tsx",
              "description": "Opens reply composer"
            }}
          ]
        }}
      ]
    }}
  ]
}}
"""

SUB_FEATURE_SINGLE_ASSETS_PROMPT = """For ONE sub-feature of parent "{parent_name}" ({parent_slug}), list ONLY code used exclusively by this specific user action.

Rules:
- Include ONLY APIs, database tables, and UI items directly invoked in this sub-action's flow
- Do NOT include shared parent utilities, unrelated endpoints, or whole-module files unless this action uses them
- When in doubt, omit the item — precision over coverage
- related_paths must be the minimal set of files implementing this action only

Parent paths (search scope — do not assign all of them):
{parent_paths}

Sub-feature:
{sub_json}

Respond ONLY with valid JSON:
{{
  "slug": "{sub_slug}",
  "related_paths": [],
  "entry_points": [],
  "database_details": [],
  "frontend_items": []
}}
"""


@dataclass
class FeatureEnrichment:
    description: str
    features: dict[str, dict[str, Any]]  # slug -> {purpose, business_flow_steps, database_details}


def _extract_json(text: str) -> Optional[dict]:
    if not text:
        return None
    candidates: list[str] = []
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        candidates.append(fenced.group(1))
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def _resolve_parent_slug(
    ref: str,
    parent_slugs: set[str],
    slug_to_name: dict[str, str],
) -> Optional[str]:
    """Map agent parent reference to a known top-level feature slug."""
    ref = (ref or "").strip()
    if not ref:
        return None
    if ref in parent_slugs:
        return ref
    slugged = _slugify(ref)
    if slugged in parent_slugs:
        return slugged
    lower = ref.lower()
    for slug, name in slug_to_name.items():
        if name.lower() == lower:
            return slug
    for slug in parent_slugs:
        if slug in slugged or slugged in slug:
            return slug
    return None


def _sub_feature_list(row: dict) -> list[dict]:
    for key in ("sub_features", "subfeatures", "children", "actions", "child_features"):
        raw = row.get(key)
        if isinstance(raw, list) and raw:
            return [item for item in raw if isinstance(item, dict)]
    return []


def _is_meaningful_sub_feature(sub: dict) -> bool:
    """Reject sub-features that lack real business substance."""
    name = str(sub.get("name") or "").strip()
    purpose = str(sub.get("purpose") or "").strip()
    if len(name) < 3 or len(purpose) < 12:
        return False
    steps = parse_business_flow_steps(sub.get("business_flow"))
    if len(steps) >= 2:
        return True
    related = sub.get("related_paths") or []
    entry_points = sub.get("entry_points") or []
    return bool(related or entry_points)


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "feature"


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def _read_readme_excerpt(root_path: str, limit: int = 2000) -> str:
    root = Path(root_path)
    for name in ("README.md", "readme.md", "README.rst", "README"):
        candidate = root / name
        if candidate.is_file():
            try:
                return candidate.read_text(encoding="utf-8", errors="ignore")[:limit]
            except OSError:
                pass
    return ""


def _build_inventory(
    scan: ScanResult,
    analyses: list[FileAnalysis],
    languages: dict[str, int],
    frameworks: list[str],
    root_path: str,
) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    apis: list[str] = []
    pages: list[str] = []
    database_entities: list[dict[str, Any]] = []

    for fa in analyses:
        for sym in fa.symbols:
            sid = f"{fa.rel_path}::{sym.kind}::{sym.name}"
            row = {
                "symbol_id": sid,
                "kind": sym.kind,
                "name": sym.name,
                "file_path": fa.rel_path,
                "detail": sym.detail,
            }
            items.append(row)
            if sym.kind == KIND_MODEL:
                database_entities.append(row)
            if sym.kind == KIND_API and sym.detail:
                apis.append(sym.detail)
            if sym.kind == KIND_PAGE:
                pages.append(sym.name)

    return {
        "file_count": len(scan.files),
        "languages": languages,
        "frameworks": frameworks,
        "readme_excerpt": _read_readme_excerpt(root_path),
        "api_endpoints": apis[:40],
        "pages": pages[:30],
        "database_entities": database_entities[:120],
        "symbols": items[:500],
    }


def _kind_names(components: list[ComponentRecord], kind: str, detail: bool = False) -> list[str]:
    out = []
    for c in components:
        if c.kind == kind:
            out.append(c.detail if (detail and c.detail) else c.name)
    return out


def _heuristic_description(
    name: str, languages: list[str], frameworks: list[str], features: list[DetectedFeature]
) -> str:
    lang_str = ", ".join(languages[:3]) if languages else "multiple languages"
    fw_str = ", ".join(frameworks[:3]) if frameworks else None
    top = [f.name for f in features[:5]]
    feat_str = ", ".join(top) if top else "several modules"
    base = f"A software project written primarily in {lang_str}"
    if fw_str:
        base += f" using {fw_str}"
    base += f". It is organized into {len(features)} feature areas including {feat_str}."
    return base


def _heuristic_feature_text(feat: DetectedFeature) -> dict[str, Any]:
    apis = _kind_names(feat.components, KIND_API, detail=True)
    models = _kind_names(feat.components, KIND_MODEL)
    services = _kind_names(feat.components, KIND_SERVICE)
    pages = _kind_names(feat.components, KIND_PAGE)
    parts = []
    if apis:
        parts.append(f"exposes {len(apis)} API endpoint(s)")
    if services:
        parts.append(f"contains {len(services)} service(s)")
    if models:
        parts.append(f"defines {len(models)} data model(s)")
    detail = ", ".join(parts) if parts else f"groups {feat.file_count} related file(s)"
    purpose = f"The {feat.name} feature {detail}."
    flow_bits = []
    if apis:
        flow_bits.append(f"Requests hit endpoints such as {', '.join(apis[:3])}")
    if services:
        flow_bits.append("business logic is handled in its services")
    if models:
        flow_bits.append(f"data is persisted via models like {', '.join(models[:3])}")
    business_flow = (
        ". ".join(b[0].upper() + b[1:] for b in flow_bits) + "."
        if flow_bits
        else f"Users interact with {feat.name} functionality across its files."
    )
    steps = [f"User accesses {feat.name}"]
    if apis:
        steps.append(f"Requests hit endpoints such as {apis[0]}")
    if models:
        steps.append(f"Data is read or written via {models[0]}")
    steps.append(f"User completes the {feat.name} flow")
    ui_paths = [c.file_path for c in feat.components if c.file_path]
    frontend = parse_frontend_items(
        {"frontend_items": [{"name": p, "kind": "page", "path": "", "description": ""} for p in pages[:8]]},
        extra_paths=ui_paths,
    )
    if not frontend:
        frontend = synthesize_frontend_from_paths(ui_paths)
    return {
        "purpose": purpose,
        "business_flow_steps": steps,
        "database_details": [
            {"name": m, "storage": "", "description": ""} for m in models[:5]
        ],
        "frontend_items": frontend,
    }


def build_heuristic_enrichment(
    project_name: str,
    languages: list[str],
    frameworks: list[str],
    features: list[DetectedFeature],
) -> FeatureEnrichment:
    return FeatureEnrichment(
        description=_heuristic_description(project_name, languages, frameworks, features),
        features={f.slug: _heuristic_feature_text(f) for f in features},
    )


def _path_matches_related(file_path: str, related_paths: list[str]) -> bool:
    norm = _normalize_path(file_path)
    for rp in related_paths:
        r = _normalize_path(rp)
        if not r:
            continue
        if norm == r or norm.startswith(r + "/") or r in norm:
            return True
    return False


def _path_in_file_set(norm_path: str, path_set: set[str]) -> bool:
    if norm_path in path_set:
        return True
    return any(
        norm_path == p or norm_path.startswith(p + "/") or p in norm_path
        for p in path_set
    )


def _components_for_paths(
    file_paths: list[str],
    analyses: list[FileAnalysis],
) -> list[ComponentRecord]:
    """Collect API/service/controller symbols from static analysis for given paths."""
    path_set = {_normalize_path(p) for p in file_paths}
    components: list[ComponentRecord] = []
    seen: set[tuple[str, str, str]] = set()
    for fa in analyses:
        if not _path_in_file_set(_normalize_path(fa.rel_path), path_set):
            continue
        for sym in fa.symbols:
            if sym.kind in (KIND_MODEL, KIND_PAGE):
                continue
            key = (sym.kind, sym.name, fa.rel_path)
            if key in seen:
                continue
            seen.add(key)
            components.append(
                ComponentRecord(
                    kind=sym.kind,
                    name=sym.name,
                    file_path=fa.rel_path,
                    language=fa.language,
                    detail=sym.detail,
                )
            )
    return components


def _database_details_from_paths(
    file_paths: list[str],
    analyses: list[FileAnalysis],
) -> list[dict[str, str]]:
    """Infer database_details from model symbols in matched files."""
    path_set = {_normalize_path(p) for p in file_paths}
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for fa in analyses:
        if not _path_in_file_set(_normalize_path(fa.rel_path), path_set):
            continue
        for sym in fa.symbols:
            if sym.kind != KIND_MODEL:
                continue
            name = sym.name.strip()
            if not name or name in seen:
                continue
            seen.add(name)
            out.append({
                "name": name,
                "storage": "model",
                "description": (sym.detail or "").strip(),
            })
    return out


_API_ROUTE_RE = re.compile(r"^(GET|POST|PUT|DELETE|PATCH|OPTIONS|HEAD)\b", re.I)


def _build_features_from_sdk(
    parsed: dict,
    scan: ScanResult,
    analyses: list[FileAnalysis],
    assignments: dict[str, str],
) -> tuple[list[DetectedFeature], FeatureEnrichment]:
    loc_by_path = {f.rel_path: f.loc for f in scan.files}

    raw_features = parsed.get("features", [])
    if not isinstance(raw_features, list):
        raise ValueError("SDK response missing features array")

    sdk_meta: dict[str, dict] = {}
    for rf in raw_features:
        if not isinstance(rf, dict):
            continue
        slug = rf.get("slug") or _slugify(rf.get("name", "feature"))
        sdk_meta[slug] = rf

    if INFRA_SLUG not in sdk_meta:
        sdk_meta[INFRA_SLUG] = {
            "slug": INFRA_SLUG,
            "name": INFRA_NAME,
            "purpose": "Shared infrastructure, utilities, and code not tied to a single user flow.",
            "business_flow": "Supports multiple features through shared services, configuration, and helpers.",
            "related_paths": [],
            "dependencies": [],
        }

    # Bucket: slug -> file paths, components
    buckets: dict[str, dict] = {
        slug: {"file_paths": set(), "components": [], "related": meta.get("related_paths") or []}
        for slug, meta in sdk_meta.items()
    }

    for fa in analyses:
        for sym in fa.symbols:
            if sym.kind in (KIND_MODEL, KIND_PAGE):
                continue
            sid = f"{fa.rel_path}::{sym.kind}::{sym.name}"
            slug = assignments.get(sid)
            if not slug:
                for s, meta in sdk_meta.items():
                    if _path_matches_related(fa.rel_path, meta.get("related_paths") or []):
                        slug = s
                        break
            if not slug:
                slug = INFRA_SLUG
            if slug not in buckets:
                slug = INFRA_SLUG
            buckets[slug]["file_paths"].add(fa.rel_path)
            buckets[slug]["components"].append(
                ComponentRecord(
                    kind=sym.kind,
                    name=sym.name,
                    file_path=fa.rel_path,
                    language=fa.language,
                    detail=sym.detail,
                )
            )

    # Add related_paths files even without symbols
    for slug, meta in sdk_meta.items():
        if slug not in buckets:
            continue
        for rp in meta.get("related_paths") or []:
            norm_rp = _normalize_path(rp)
            for f in scan.files:
                fn = _normalize_path(f.rel_path)
                if fn == norm_rp or fn.startswith(norm_rp + "/") or norm_rp in fn:
                    buckets[slug]["file_paths"].add(f.rel_path)

    enrichment_features: dict[str, dict[str, Any]] = {}
    result: list[DetectedFeature] = []

    for slug, meta in sdk_meta.items():
        bucket = buckets.get(slug, {"file_paths": set(), "components": []})
        file_paths = sorted(bucket["file_paths"])
        file_paths = filter_file_paths(file_paths)
        loc = sum(loc_by_path.get(p, 0) for p in file_paths)
        deps = meta.get("dependencies") or []
        if isinstance(deps, list):
            deps = [str(d) for d in deps]
        else:
            deps = []

        fan_out = len(deps)
        feat = DetectedFeature(
            slug=slug,
            name=meta.get("name") or slug.replace("-", " ").title(),
            file_paths=file_paths,
            loc=loc,
            complexity=_complexity(len(file_paths), loc, fan_out),
            dependencies=sorted(set(deps)),
            components=bucket["components"],
        )
        result.append(feat)
        enrichment_features[slug] = {
            "purpose": str(meta.get("purpose") or ""),
            "business_flow_steps": parse_business_flow_steps(meta.get("business_flow")),
            "database_details": parse_database_details(meta),
            "frontend_items": parse_frontend_items(meta, extra_paths=file_paths),
        }

    result.sort(key=lambda f: (f.file_count, f.loc), reverse=True)
    # Drop empty infra bucket if nothing landed there
    result = [f for f in result if f.slug != INFRA_SLUG or f.file_count > 0]

    description = str(parsed.get("description") or "")
    return result, FeatureEnrichment(description=description, features=enrichment_features)


def _guess_sub_paths(
    sub: dict,
    parent_slug: str,
    full_slug: str,
    parent_paths: list[str],
    scan: ScanResult,
) -> list[str]:
    """Narrow parent file paths using sub-feature slug/name tokens when agent omits related_paths."""
    name = str(sub.get("name") or "").lower()
    slug_part = full_slug
    if slug_part.startswith(f"{parent_slug}-"):
        slug_part = slug_part[len(parent_slug) + 1 :]
    tokens = {
        t
        for t in re.split(r"[^a-z0-9]+", f"{slug_part} {name}")
        if len(t) > 2 and t not in {"the", "and", "for", "from"}
    }
    if not tokens:
        return []

    matched: set[str] = set()
    for path in parent_paths:
        low = path.lower()
        if any(t in low for t in tokens):
            matched.add(path)

    for ep in sub.get("entry_points") or []:
        ep_str = str(ep).strip().lower()
        if not ep_str or _API_ROUTE_RE.match(ep_str):
            continue
        for path in parent_paths:
            if ep_str in path.lower():
                matched.add(path)

    if matched:
        return sorted(matched)

    for f in scan.files:
        low = f.rel_path.lower()
        if any(t in low for t in tokens):
            matched.add(f.rel_path)
    return sorted(matched)[:12]


_TOKEN_STOP_WORDS = frozenset({
    "the", "and", "for", "from", "with", "into", "user", "this", "that", "feature",
    "allows", "physician", "shows", "lets", "only", "live",
})

_TOKEN_ALIASES: dict[str, tuple[str, ...]] = {
    "audio": ("record", "recorder", "mic", "microphone", "offscreen"),
    "record": ("recorder", "audio", "mic", "recording"),
    "fill": ("extract", "content", "host", "field", "ehr", "selectors"),
    "connect": ("auth", "login", "sign", "account", "widget", "api"),
    "restart": ("complete", "reset", "another"),
    "patient": ("patients",),
    "visit": ("visits", "documentation"),
    "approve": ("approved", "review", "edit"),
    "generate": ("together", "content", "field"),
}


def _sub_feature_tokens(sub: dict, parent_slug: str, full_slug: str) -> set[str]:
    chunks: list[str] = []
    if full_slug.startswith(f"{parent_slug}-"):
        chunks.append(full_slug[len(parent_slug) + 1 :])
    chunks.append(str(sub.get("name") or ""))
    chunks.append(str(sub.get("purpose") or ""))
    for step in parse_business_flow_steps(sub.get("business_flow")):
        chunks.append(step)
    for ep in sub.get("entry_points") or []:
        chunks.append(str(ep))

    tokens: set[str] = set()
    for text in chunks:
        for token in re.split(r"[^a-z0-9]+", text.lower()):
            if len(token) > 2 and token not in _TOKEN_STOP_WORDS:
                tokens.add(token)

    expanded = set(tokens)
    for token in tokens:
        for alias in _TOKEN_ALIASES.get(token, ()):
            expanded.add(alias)
    return expanded


def _score_text_for_tokens(text: str, tokens: set[str]) -> int:
    low = text.lower()
    return sum(1 for token in tokens if token in low)


def _filter_components_by_entry_points(
    components: list[ComponentRecord],
    entry_points: list[Any],
) -> list[ComponentRecord]:
    """Keep only components that match agent-provided entry points."""
    labels = [str(ep).strip() for ep in entry_points if str(ep).strip()]
    if not labels:
        return components

    filtered: list[ComponentRecord] = []
    seen: set[tuple[str, str, str]] = set()
    for comp in components:
        key = (comp.kind, comp.name, comp.file_path)
        if key in seen:
            continue
        matched = False
        for label in labels:
            if _API_ROUTE_RE.match(label):
                if comp.kind == KIND_API and label in (comp.detail or ""):
                    matched = True
                    break
            elif label.lower() == comp.name.lower():
                matched = True
                break
            elif comp.detail and label in comp.detail:
                matched = True
                break
        if matched:
            seen.add(key)
            filtered.append(comp)
    return filtered


def _attach_sub_feature_assets(
    sub: dict,
    *,
    file_paths: list[str],
    components: list[ComponentRecord],
    analyses: list[FileAnalysis],
) -> tuple[list[str], list[ComponentRecord], list[dict[str, str]], list[dict[str, str]]]:
    """Resolve assets from agent-provided paths only (no parent inheritance)."""
    paths = filter_file_paths(file_paths)
    entry_points = sub.get("entry_points") or []

    comps = list(components)
    if not comps and paths:
        comps = _components_for_paths(paths, analyses)
    if entry_points:
        comps = _filter_components_by_entry_points(comps, entry_points)

    database_details = parse_database_details(sub)
    if not database_details and paths:
        database_details = _database_details_from_paths(paths, analyses)

    frontend_items = parse_frontend_items(sub, extra_paths=paths if sub.get("frontend_items") else [])
    return paths, comps, database_details, frontend_items


def _sub_features_for_assets_prompt(sub_parsed: dict, parent_slug: str) -> list[dict]:
    rows: list[dict] = []
    for row in sub_parsed.get("features") or []:
        if not isinstance(row, dict):
            continue
        for sub in _sub_feature_list(row):
            if not isinstance(sub, dict):
                continue
            slug = str(sub.get("slug") or _slugify(sub.get("name", "action")))
            if slug.startswith(f"{parent_slug}-"):
                slug = slug[len(parent_slug) + 1 :]
            rows.append({
                "slug": slug,
                "name": sub.get("name"),
                "purpose": sub.get("purpose"),
            })
    return rows


def _merge_sub_asset_into_sub(sub: dict, asset: dict) -> None:
    if not asset:
        return
    for key in ("related_paths", "entry_points", "database_details", "frontend_items"):
        value = asset.get(key)
        if value and not sub.get(key):
            sub[key] = value


def _merge_sub_assets_into_parsed(
    drill_parsed: dict,
    assets_by_short_slug: dict[str, dict],
    parent_slug: str,
) -> None:
    for row in drill_parsed.get("features") or []:
        if not isinstance(row, dict):
            continue
        for sub in _sub_feature_list(row):
            if not isinstance(sub, dict):
                continue
            raw = str(sub.get("slug") or _slugify(sub.get("name", "action"))).strip()
            short = raw[len(parent_slug) + 1 :] if raw.startswith(f"{parent_slug}-") else raw
            asset = assets_by_short_slug.get(short) or assets_by_short_slug.get(raw)
            _merge_sub_asset_into_sub(sub, asset or {})


def _enrich_sub_features_assets_turn(
    agent,
    *,
    parent_slug: str,
    parent_name: str,
    parent_paths: list[str],
    sub_parsed: dict,
    root_path: str,
    on_status: Optional[Callable[[str], None]] = None,
) -> None:
    subs = _sub_features_for_assets_prompt(sub_parsed, parent_slug)
    if not subs:
        return

    assets_by_short_slug: dict[str, dict] = {}
    total = len(subs)
    for index, sub_summary in enumerate(subs, start=1):
        sub_slug = str(sub_summary.get("slug") or "")
        if on_status:
            on_status(
                f"Mapping components for {sub_summary.get('name')} ({index}/{total})"
            )
        text = _run_agent_turn(
            agent,
            SUB_FEATURE_SINGLE_ASSETS_PROMPT.format(
                parent_slug=parent_slug,
                parent_name=parent_name,
                parent_paths=json.dumps(parent_paths[:20]),
                sub_json=json.dumps(sub_summary, indent=2),
                sub_slug=sub_slug,
            ),
            root_path,
            on_status,
        )
        asset = _extract_json(text) or {}
        if asset:
            assets_by_short_slug[sub_slug] = asset

    _merge_sub_assets_into_parsed(sub_parsed, assets_by_short_slug, parent_slug)


def _drill_parent_sub_features(
    agent,
    *,
    parent_slug: str,
    parent_name: str,
    parent_purpose: str,
    parent_paths: list[str],
    root_path: str,
    on_status: Optional[Callable[[str], None]] = None,
) -> Optional[dict]:
    sub_parsed = _drill_one_feature_agent_turn(
        agent,
        parent_slug=parent_slug,
        parent_name=parent_name,
        parent_purpose=parent_purpose,
        parent_paths=parent_paths,
        root_path=root_path,
        on_status=on_status,
    )
    if not sub_parsed:
        return None
    _enrich_sub_features_assets_turn(
        agent,
        parent_slug=parent_slug,
        parent_name=parent_name,
        parent_paths=parent_paths,
        sub_parsed=sub_parsed,
        root_path=root_path,
        on_status=on_status,
    )
    return sub_parsed


def _bucket_sub_feature(
    meta: dict,
    scan: ScanResult,
    analyses: list[FileAnalysis],
) -> dict:
    """Collect file paths and components for a sub-feature via related_paths and entry_points."""
    file_paths: set[str] = set()
    components: list[ComponentRecord] = []
    related = meta.get("related_paths") or []
    entry_points = meta.get("entry_points") or []
    seen_components: set[tuple[str, str, str]] = set()

    def _add_component(sym, fa: FileAnalysis) -> None:
        if sym.kind in (KIND_MODEL, KIND_PAGE):
            return
        key = (sym.kind, sym.name, fa.rel_path)
        if key in seen_components:
            return
        seen_components.add(key)
        components.append(
            ComponentRecord(
                kind=sym.kind,
                name=sym.name,
                file_path=fa.rel_path,
                language=fa.language,
                detail=sym.detail,
            )
        )

    for fa in analyses:
        matched = _path_matches_related(fa.rel_path, related)
        if not matched:
            for ep in entry_points:
                ep_str = str(ep).strip()
                if not ep_str:
                    continue
                if _API_ROUTE_RE.match(ep_str):
                    for sym in fa.symbols:
                        if sym.kind == KIND_API and ep_str in (sym.detail or ""):
                            matched = True
                            break
                else:
                    for sym in fa.symbols:
                        if sym.name and ep_str.lower() == sym.name.lower():
                            matched = True
                            break
                        if sym.detail and ep_str in sym.detail:
                            matched = True
                            break
                if matched:
                    break
        if not matched:
            continue
        file_paths.add(fa.rel_path)
        for sym in fa.symbols:
            _add_component(sym, fa)

    for rp in related:
        norm_rp = _normalize_path(str(rp))
        for f in scan.files:
            fn = _normalize_path(f.rel_path)
            if fn == norm_rp or fn.startswith(norm_rp + "/") or norm_rp in fn:
                file_paths.add(f.rel_path)

    sorted_paths = sorted(file_paths)
    if not components and sorted_paths:
        components = _components_for_paths(sorted_paths, analyses)

    return {"file_paths": file_paths, "components": components}


def _build_sub_features_from_sdk(
    sub_parsed: dict,
    parent_slugs: set[str],
    scan: ScanResult,
    analyses: list[FileAnalysis],
    slug_to_name: Optional[dict[str, str]] = None,
) -> tuple[list[DetectedFeature], dict[str, dict[str, Any]]]:
    """Turn sub-feature agent JSON into DetectedFeature rows and enrichment."""
    loc_by_path = {f.rel_path: f.loc for f in scan.files}
    result: list[DetectedFeature] = []
    enrichment: dict[str, dict[str, Any]] = {}
    names = slug_to_name or {}

    raw_features = sub_parsed.get("features", [])
    if not isinstance(raw_features, list):
        return result, enrichment

    for row in raw_features:
        if not isinstance(row, dict):
            continue
        parent_ref = str(
            row.get("parent_slug") or row.get("slug") or row.get("feature_slug") or ""
        ).strip()
        parent_slug = _resolve_parent_slug(parent_ref, parent_slugs, names)
        if not parent_slug:
            continue
        sub_list = _sub_feature_list(row)
        if not sub_list:
            continue

        for sub in sub_list:
            if not isinstance(sub, dict):
                continue
            if not _is_meaningful_sub_feature(sub):
                continue
            child_slug = str(sub.get("slug") or _slugify(sub.get("name", "action"))).strip()
            if child_slug.startswith(f"{parent_slug}-"):
                full_slug = child_slug
            else:
                full_slug = f"{parent_slug}-{child_slug}"
            if full_slug in enrichment:
                continue

            bucket = _bucket_sub_feature(sub, scan, analyses)
            file_paths, components, database_details, frontend_items = _attach_sub_feature_assets(
                sub,
                file_paths=sorted(bucket["file_paths"]),
                components=bucket["components"],
                analyses=analyses,
            )
            loc = sum(loc_by_path.get(p, 0) for p in file_paths)

            feat = DetectedFeature(
                slug=full_slug,
                name=str(sub.get("name") or child_slug.replace("-", " ").title()),
                file_paths=file_paths,
                loc=loc,
                complexity=_complexity(len(file_paths), loc, 0),
                dependencies=[parent_slug],
                components=components,
                parent_slug=parent_slug,
            )
            result.append(feat)
            enrichment[full_slug] = {
                "purpose": str(sub.get("purpose") or ""),
                "business_flow_steps": parse_business_flow_steps(sub.get("business_flow")),
                "database_details": database_details,
                "frontend_items": frontend_items,
            }

    result.sort(key=lambda f: f.name.lower())
    return result, enrichment


def _merge_sub_features(
    parsed_sources: list[dict],
    parent_slugs: set[str],
    slug_to_name: dict[str, str],
    scan: ScanResult,
    analyses: list[FileAnalysis],
) -> tuple[list[DetectedFeature], dict[str, dict[str, Any]]]:
    """Collect sub-features from one or more agent JSON payloads, deduped by slug."""
    merged_features: list[DetectedFeature] = []
    merged_enrichment: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()

    for source in parsed_sources:
        if not source:
            continue
        batch, batch_enrichment = _build_sub_features_from_sdk(
            source,
            parent_slugs,
            scan,
            analyses,
            slug_to_name,
        )
        for feat in batch:
            if feat.slug in seen:
                continue
            seen.add(feat.slug)
            merged_features.append(feat)
            merged_enrichment[feat.slug] = batch_enrichment[feat.slug]

    return merged_features, merged_enrichment


def _merge_frontend_into_parsed(parsed: dict, frontend_parsed: Optional[dict]) -> None:
    if not frontend_parsed or not isinstance(frontend_parsed.get("features"), list):
        return
    by_slug: dict[str, dict] = {}
    for rf in parsed.get("features") or []:
        if isinstance(rf, dict) and rf.get("slug"):
            by_slug[str(rf["slug"])] = rf
    for row in frontend_parsed["features"]:
        if not isinstance(row, dict):
            continue
        slug = str(row.get("slug") or "")
        items = row.get("frontend_items")
        if slug and slug in by_slug and isinstance(items, list) and items:
            by_slug[slug]["frontend_items"] = items


def _make_inventory_tool(inventory: dict[str, Any]):
    def get_codebase_inventory(args: dict, context: CustomToolContext) -> str:
        return json.dumps(inventory, indent=2)

    return get_codebase_inventory


def _build_readonly_agent_options(
    root_path: str,
    custom_tools: dict[str, CustomTool],
) -> AgentOptions:
    """Cursor agent configured for read-only codebase analysis (plan / ask style)."""
    mode = settings.CURSOR_AGENT_MODE if settings.CURSOR_AGENT_MODE in ("plan", "agent") else "plan"
    local_kwargs: dict = {
        "cwd": root_path,
        "setting_sources": [],
        "auto_review": False,
        "custom_tools": custom_tools,
    }
    if settings.CURSOR_SDK_SANDBOX:
        local_kwargs["sandbox_options"] = SandboxOptions(enabled=True)
    return AgentOptions(
        api_key=settings.CURSOR_API_KEY,
        model=settings.CURSOR_SDK_MODEL,
        mode=mode,
        local=LocalAgentOptions(**local_kwargs),
    )


def _run_agent_turn(
    agent,
    message: str,
    root_path: str,
    on_status: Optional[Callable[[str], None]] = None,
) -> str:
    guard = WorkspaceGuard(root_path)
    guard.capture()

    send_mode = settings.CURSOR_AGENT_MODE if settings.CURSOR_AGENT_MODE in ("plan", "agent") else "plan"
    run = agent.send(
        wrap_readonly_prompt(message),
        SendOptions(mode=send_mode),
    )
    if on_status:
        on_status(f"Cursor agent run {run.id} started (read-only)")
    for msg in run.messages():
        if on_status and msg.type == "tool_call":
            on_status(f"Agent tool: {msg.name} ({msg.status})")
    result = run.wait()
    if result.status == "error":
        raise RuntimeError(f"Cursor agent run failed: {result.result or result.status}")
    guard.assert_unchanged()
    text = result.result or run.text()
    if on_status:
        on_status("Cursor agent run finished")
    return text


def _purpose_for_feature(
    feat: DetectedFeature,
    enrichment: FeatureEnrichment,
    parsed: dict,
) -> str:
    fe = enrichment.features.get(feat.slug, {})
    purpose = str(fe.get("purpose") or "").strip()
    if purpose:
        return purpose
    for row in parsed.get("features", []):
        if isinstance(row, dict) and row.get("slug") == feat.slug:
            return str(row.get("purpose") or "").strip()
    return ""


def _drill_one_feature_agent_turn(
    agent,
    *,
    parent_slug: str,
    parent_name: str,
    parent_purpose: str,
    parent_paths: list[str],
    root_path: str,
    on_status: Optional[Callable[[str], None]] = None,
) -> Optional[dict]:
    feature_json = json.dumps({
        "slug": parent_slug,
        "name": parent_name,
        "purpose": parent_purpose,
        "related_paths": parent_paths[:20],
    })
    drill_text = _run_agent_turn(
        agent,
        SINGLE_FEATURE_DRILL_PROMPT.format(
            parent_slug=parent_slug,
            feature_json=feature_json,
        ),
        root_path,
        on_status,
    )
    return _extract_json(drill_text)


def _auto_drill_all_features(
    agent,
    features: list[DetectedFeature],
    enrichment: FeatureEnrichment,
    parsed: dict,
    root_path: str,
    scan: ScanResult,
    analyses: list[FileAnalysis],
    on_status: Optional[Callable[[str], None]] = None,
) -> tuple[list[DetectedFeature], dict[str, dict[str, Any]]]:
    """Drill each top-level feature in its own agent turn (one feature per call)."""
    parent_slugs = {f.slug for f in features if not f.parent_slug}
    slug_to_name = {f.slug: f.name for f in features if not f.parent_slug}
    top_level = [f for f in features if not f.parent_slug and f.slug != INFRA_SLUG]
    parsed_sources: list[dict] = []
    total = len(top_level)

    for index, feat in enumerate(top_level, start=1):
        if on_status:
            on_status(f"Drilling sub-features ({index}/{total}): {feat.name}")
        try:
            sub_parsed = _drill_parent_sub_features(
                agent,
                parent_slug=feat.slug,
                parent_name=feat.name,
                parent_purpose=_purpose_for_feature(feat, enrichment, parsed),
                parent_paths=feat.file_paths,
                root_path=root_path,
                on_status=on_status,
            )
            if sub_parsed:
                parsed_sources.append(sub_parsed)
        except ReadOnlyViolationError:
            raise
        except Exception as exc:
            logger.warning("Sub-feature drill failed for %s: %s", feat.slug, exc)

    return _merge_sub_features(
        parsed_sources,
        parent_slugs,
        slug_to_name,
        scan,
        analyses,
    )


def extract_features_with_cursor_sdk(
    root_path: str,
    scan: ScanResult,
    analyses: list[FileAnalysis],
    frameworks: list[str],
    languages: dict[str, int],
    project_name: str = "Project",
    on_status: Optional[Callable[[str], None]] = None,
    auto_drill: bool = False,
) -> tuple[list[DetectedFeature], FeatureEnrichment]:
    """Discover business features via local Cursor SDK agent.

    Falls back to heuristic detection on failure.
    """
    lang_list = list(languages.keys())
    inventory = _build_inventory(scan, analyses, languages, frameworks, root_path)

    inventory_tool_fn = _make_inventory_tool(inventory)

    try:
        agent_options = _build_readonly_agent_options(
            root_path,
            {
                "get_codebase_inventory": CustomTool(
                    description=(
                        "Returns pre-computed codebase inventory: APIs, pages, "
                        "services, README excerpt, and file stats. "
                        "Read-only — use for exploration, never to modify files."
                    ),
                    input_schema={"type": "object", "properties": {}},
                    execute=inventory_tool_fn,
                ),
            },
        )
        with cursor_bridge_client(root_path) as client:
            with client.agents.create(agent_options) as agent:
                if on_status:
                    on_status("Discovering business features (Cursor Agent)...")

                discovery_text = _run_agent_turn(
                    agent,
                    DISCOVERY_PROMPT
                    + f"\n\nProject name: {project_name}\n"
                    + f"Languages: {', '.join(lang_list) or 'unknown'}\n"
                    + f"Frameworks: {', '.join(frameworks) or 'unknown'}\n"
                    + "Call get_codebase_inventory first, then explore key files as needed.",
                    root_path,
                    on_status,
                )
                parsed = _extract_json(discovery_text)
                if not parsed or not parsed.get("features"):
                    raise ValueError("SDK discovery returned no parseable features JSON")

                compact_inventory = json.dumps(
                    [
                        s
                        for s in inventory.get("symbols", [])
                        if s.get("kind") not in (KIND_MODEL, KIND_PAGE)
                    ][:300]
                )
                mapping_text = _run_agent_turn(
                    agent,
                    MAPPING_PROMPT_TEMPLATE.format(
                        infra_slug=INFRA_SLUG,
                        inventory=compact_inventory,
                    ),
                    root_path,
                    on_status,
                )
                mapping_parsed = _extract_json(mapping_text)
                assignments: dict[str, str] = {}
                if mapping_parsed and isinstance(mapping_parsed.get("assignments"), list):
                    for row in mapping_parsed["assignments"]:
                        if isinstance(row, dict) and row.get("symbol_id") and row.get("feature_slug"):
                            assignments[str(row["symbol_id"])] = str(row["feature_slug"])

                if on_status:
                    on_status("Identifying frontend UI per feature (Cursor Agent)...")
                features_summary = json.dumps(
                    [
                        {
                            "slug": f.get("slug"),
                            "name": f.get("name"),
                            "related_paths": (f.get("related_paths") or [])[:12],
                        }
                        for f in parsed.get("features", [])
                        if isinstance(f, dict)
                    ][:25]
                )
                frontend_text = _run_agent_turn(
                    agent,
                    FRONTEND_ENRICHMENT_PROMPT.format(features_json=features_summary),
                    root_path,
                    on_status,
                )
                _merge_frontend_into_parsed(parsed, _extract_json(frontend_text))

                features, enrichment = _build_features_from_sdk(
                    parsed, scan, analyses, assignments
                )

                if auto_drill:
                    if on_status:
                        on_status("Discovering sub-features (one Cursor Agent call per feature)...")
                    sub_features, sub_enrichment = _auto_drill_all_features(
                        agent,
                        features,
                        enrichment,
                        parsed,
                        root_path,
                        scan,
                        analyses,
                        on_status,
                    )
                    if sub_features:
                        logger.info(
                            "Discovered %d sub-features across %d parents",
                            len(sub_features),
                            len({f.parent_slug for f in sub_features}),
                        )
                    else:
                        logger.info("Auto-drill found no meaningful sub-features")
                    features.extend(sub_features)
                    enrichment.features.update(sub_enrichment)

                if not enrichment.description:
                    enrichment = FeatureEnrichment(
                        description=_heuristic_description(
                            project_name, lang_list, frameworks, features
                        ),
                        features=enrichment.features,
                    )
                return features, enrichment

    except ReadOnlyViolationError:
        raise
    except (CursorAgentError, OSError, RuntimeError, ValueError) as exc:
        logger.warning("Cursor SDK feature extraction failed, using heuristics: %s", exc)
        features = detect_features(scan, analyses)
        enrichment = build_heuristic_enrichment(
            project_name, lang_list, frameworks, features
        )
        return features, enrichment


def drill_single_feature_with_cursor_sdk(
    root_path: str,
    parent_slug: str,
    parent_name: str,
    parent_purpose: str,
    parent_paths: list[str],
    parent_components: list[ComponentRecord],
    scan: ScanResult,
    analyses: list[FileAnalysis],
    frameworks: list[str],
    languages: dict[str, int],
    on_status: Optional[Callable[[str], None]] = None,
) -> tuple[list[DetectedFeature], dict[str, dict[str, Any]]]:
    """On-demand drill: discover sub-features for one feature via Cursor agent."""
    inventory = _make_inventory_tool(_build_inventory(scan, analyses, languages, frameworks, root_path))

    try:
        agent_options = _build_readonly_agent_options(
            root_path,
            {
                "get_codebase_inventory": CustomTool(
                    description=(
                        "Returns pre-computed codebase inventory: APIs, pages, "
                        "services, README excerpt, and file stats. "
                        "Read-only — use for exploration, never to modify files."
                    ),
                    input_schema={"type": "object", "properties": {}},
                    execute=inventory,
                ),
            },
        )
        with cursor_bridge_client(root_path) as client:
            with client.agents.create(agent_options) as agent:
                if on_status:
                    on_status(f"Drilling into {parent_name} (Cursor Agent)...")
                sub_parsed = _drill_parent_sub_features(
                    agent,
                    parent_slug=parent_slug,
                    parent_name=parent_name,
                    parent_purpose=parent_purpose,
                    parent_paths=parent_paths,
                    root_path=root_path,
                    on_status=on_status,
                ) or {}
                parent_slugs = {parent_slug}
                slug_to_name = {parent_slug: parent_name}
                return _merge_sub_features(
                    [sub_parsed],
                    parent_slugs,
                    slug_to_name,
                    scan,
                    analyses,
                )
    except ReadOnlyViolationError:
        raise
    except (CursorAgentError, OSError, RuntimeError, ValueError) as exc:
        logger.warning("Single-feature drill failed for %s: %s", parent_slug, exc)
        raise
