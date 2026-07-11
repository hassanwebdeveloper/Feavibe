from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Optional

from app.analysis.base import FileAnalysis, ExtractedSymbol
from app.analysis.file_paths import filter_file_paths
from app.analysis.scanner import ScannedFile, ScanResult

# Directories that describe *structure*, not *business meaning*.
STRUCTURAL_DIRS = {
    "src", "app", "lib", "libs", "backend", "frontend", "server", "client",
    "api", "apis", "web", "packages", "modules", "components", "component",
    "pages", "page", "views", "view", "screens", "screen", "services", "service",
    "models", "model", "controllers", "controller", "routes", "route", "router",
    "repositories", "repository", "repos", "utils", "util", "helpers", "helper",
    "common", "core", "config", "configs", "middleware", "middlewares", "hooks",
    "store", "stores", "types", "type", "schemas", "schema", "tests", "test",
    "public", "static", "assets", "handlers", "handler", "domain", "domains",
    "features", "feature", "modules", "internal", "pkg", "cmd", "main",
    "endpoints", "endpoint", "apps", "dto", "dtos", "entities", "entity",
    "interfaces", "interface", "constants", "providers", "guards", "decorators",
}

# Filename suffix tokens that describe a component's role, not the feature.
ROLE_TOKENS = {
    "service", "services", "controller", "controllers", "model", "models",
    "repository", "repositories", "repo", "routes", "route", "router", "api",
    "handler", "handlers", "view", "views", "page", "pages", "schema", "schemas",
    "dto", "dtos", "entity", "entities", "middleware", "util", "utils", "helper",
    "helpers", "hook", "hooks", "component", "components", "index", "test",
    "spec", "config", "types", "type", "module", "context", "provider", "store",
    "init", "main", "app", "setup", "base", "constants", "conf", "server",
}

# Directory segments that are version markers (v1, v2, api_v3...) -> structural.
_VERSION_RE = re.compile(r"^v\d+$")

# slug -> (canonical slug, display name). Maps many synonyms to one feature.
KEYWORD_CANONICAL: dict[str, tuple[str, str]] = {}


def _register(slug: str, display: str, *aliases: str) -> None:
    KEYWORD_CANONICAL[slug] = (slug, display)
    for a in aliases:
        KEYWORD_CANONICAL[a] = (slug, display)


_register("authentication", "Authentication", "auth", "authentication", "login",
          "signin", "signup", "session", "sessions", "jwt", "oauth", "authz",
          "authorization", "identity", "passport")
_register("users", "Users", "user", "users", "account", "accounts", "profile",
          "profiles", "member", "members", "people")
_register("billing", "Billing", "billing", "payment", "payments", "invoice",
          "invoices", "subscription", "subscriptions", "checkout", "stripe",
          "wallet", "pricing", "plans")
_register("orders", "Orders", "order", "orders", "cart", "carts", "purchase",
          "purchases")
_register("products", "Products", "product", "products", "catalog", "catalogs",
          "item", "items", "listing", "listings")
_register("inventory", "Inventory", "inventory", "stock", "stocks", "warehouse",
          "warehouses", "supply")
_register("reports", "Reports", "report", "reports", "analytics", "insights",
          "metrics", "statistics", "reporting")
_register("notifications", "Notifications", "notification", "notifications",
          "email", "emails", "mail", "sms", "alert", "alerts", "messaging")
_register("messaging", "Messaging", "message", "messages", "chat", "chats",
          "conversation", "conversations", "thread", "threads")
_register("admin", "Admin", "admin", "administration", "backoffice")
_register("search", "Search", "search")
_register("files", "Files", "file", "files", "upload", "uploads", "storage",
          "media", "attachment", "attachments", "documents")
_register("settings", "Settings", "setting", "settings", "preferences",
          "preference")
_register("dashboard", "Dashboard", "dashboard", "dashboards", "home", "overview")
_register("appointments", "Appointments", "appointment", "appointments",
          "booking", "bookings", "schedule", "scheduling", "calendar")
_register("projects", "Projects", "project", "projects", "workspace",
          "workspaces")
_register("tasks", "Tasks", "task", "tasks", "todo", "todos", "ticket", "tickets",
          "issue", "issues")


@dataclass
class ComponentRecord:
    kind: str
    name: str
    file_path: str
    language: Optional[str] = None
    detail: Optional[str] = None


@dataclass
class DetectedFeature:
    slug: str
    name: str
    file_paths: list[str] = field(default_factory=list)
    loc: int = 0
    complexity: str = "low"
    dependencies: list[str] = field(default_factory=list)
    components: list[ComponentRecord] = field(default_factory=list)
    parent_slug: Optional[str] = None

    @property
    def file_count(self) -> int:
        return len(self.file_paths)


def _tokenize(name: str) -> list[str]:
    name = re.sub(r"\.[^.]+$", "", name)  # strip extension
    parts = re.split(r"[^A-Za-z0-9]+", name)
    out: list[str] = []
    for p in parts:
        # split camelCase
        out.extend(re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", p) or [p])
    return [t.lower() for t in out if t]


def _canonical(token: str) -> Optional[tuple[str, str]]:
    t = token.lower()
    if t in KEYWORD_CANONICAL:
        return KEYWORD_CANONICAL[t]
    # try singular
    if t.endswith("s") and t[:-1] in KEYWORD_CANONICAL:
        return KEYWORD_CANONICAL[t[:-1]]
    return None


def _feature_key_for(rel_path: str) -> tuple[str, str]:
    """Return (slug, display_name) for the feature a file belongs to."""
    norm = rel_path.replace("\\", "/")
    dirs = norm.split("/")[:-1]
    filename = norm.split("/")[-1]

    # 1) First meaningful directory segment.
    for d in dirs:
        dl = d.lower()
        if dl in STRUCTURAL_DIRS or dl.startswith(".") or _VERSION_RE.match(dl):
            continue
        canon = _canonical(dl)
        if canon:
            return canon
        # Non-structural, non-keyword directory -> use it as its own feature.
        return (_slugify(dl), _titleize(dl))

    # 2) Derive from filename tokens.
    tokens = [t for t in _tokenize(filename) if t not in ROLE_TOKENS]
    for t in tokens:
        canon = _canonical(t)
        if canon:
            return canon
    if tokens:
        return (_slugify(tokens[0]), _titleize(tokens[0]))

    # 3) Structural-only files (main, __init__, config, ...) collapse into Core.
    return ("core", "Core")


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "core"


def _titleize(text: str) -> str:
    words = re.split(r"[^A-Za-z0-9]+", text)
    return " ".join(w.capitalize() for w in words if w) or "Core"


def _complexity(file_count: int, loc: int, fan_out: int) -> str:
    if file_count >= 12 or loc > 2500 or fan_out >= 5:
        return "high"
    if file_count <= 3 and loc < 400 and fan_out <= 1:
        return "low"
    return "medium"


def _build_path_index(scan: ScanResult) -> dict[str, str]:
    """Map normalized path (without extension) -> rel_path for import resolution."""
    index: dict[str, str] = {}
    for f in scan.files:
        norm = f.rel_path.replace("\\", "/")
        no_ext = re.sub(r"\.[^./]+$", "", norm)
        index[no_ext] = f.rel_path
        # also index "<dir>/index" as "<dir>"
        if no_ext.endswith("/index"):
            index[no_ext[: -len("/index")]] = f.rel_path
    return index


def detect_features(
    scan: ScanResult, analyses: list[FileAnalysis]
) -> list[DetectedFeature]:
    loc_by_path = {f.rel_path: f.loc for f in scan.files}
    path_index = _build_path_index(scan)

    features: dict[str, DetectedFeature] = {}
    file_to_slug: dict[str, str] = {}

    # First pass: assign every analyzed file to a feature.
    for fa in analyses:
        slug, name = _feature_key_for(fa.rel_path)
        feat = features.get(slug)
        if feat is None:
            feat = DetectedFeature(slug=slug, name=name)
            features[slug] = feat
        feat.file_paths.append(fa.rel_path)
        feat.loc += loc_by_path.get(fa.rel_path, 0)
        file_to_slug[fa.rel_path] = slug
        for sym in fa.symbols:
            feat.components.append(
                ComponentRecord(
                    kind=sym.kind,
                    name=sym.name,
                    file_path=fa.rel_path,
                    language=fa.language,
                    detail=sym.detail,
                )
            )

    # Second pass: resolve cross-feature dependencies via imports.
    dep_edges: dict[str, set[str]] = {slug: set() for slug in features}
    for fa in analyses:
        src_slug = file_to_slug.get(fa.rel_path)
        if not src_slug:
            continue
        src_dir = posixpath.dirname(fa.rel_path.replace("\\", "/"))
        for imp in fa.imports:
            target_slug: Optional[str] = None
            if imp.startswith("."):
                resolved = posixpath.normpath(posixpath.join(src_dir, imp))
                target_slug = file_to_slug.get(path_index.get(resolved, ""))
            else:
                canon = _canonical(imp.split("/")[-1])
                if canon and canon[0] in features:
                    target_slug = canon[0]
            if target_slug and target_slug != src_slug:
                dep_edges[src_slug].add(target_slug)

    result: list[DetectedFeature] = []
    for slug, feat in features.items():
        fan_out = len(dep_edges.get(slug, set()))
        feat.dependencies = sorted(dep_edges.get(slug, set()))
        feat.file_paths = filter_file_paths(feat.file_paths)
        feat.complexity = _complexity(feat.file_count, feat.loc, fan_out)
        result.append(feat)

    # Order: most files first.
    result.sort(key=lambda f: (f.file_count, f.loc), reverse=True)
    return result
