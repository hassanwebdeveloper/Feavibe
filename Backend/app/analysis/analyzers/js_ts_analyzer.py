from __future__ import annotations

import re

from app.analysis.base import (
    LanguageAnalyzer,
    FileAnalysis,
    ExtractedSymbol,
    KIND_API,
    KIND_SERVICE,
    KIND_MODEL,
    KIND_CONTROLLER,
    KIND_REPOSITORY,
    KIND_PAGE,
    KIND_CLASS,
    KIND_FUNCTION,
)
from app.analysis.database_symbols import extract_js_database_symbols
from app.analysis.scanner import ScannedFile

_IMPORT_RE = re.compile(r"""import\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]""")
_REQUIRE_RE = re.compile(r"""require\(\s*['"]([^'"]+)['"]\s*\)""")

# Express/Fastify/Koa style routing: router.get("/path", ...)
_EXPRESS_RE = re.compile(
    r"""\b(?:app|router|api|route|server)\.(get|post|put|delete|patch|all)\s*\(\s*['"]([^'"]+)['"]""",
    re.IGNORECASE,
)
# NestJS style: @Get("/path")  /  @Post()
_NEST_ROUTE_RE = re.compile(
    r"""@(Get|Post|Put|Delete|Patch)\s*\(\s*(?:['"]([^'"]*)['"])?""",
)
_NEST_CONTROLLER_RE = re.compile(r"""@Controller\s*\(\s*(?:['"]([^'"]*)['"])?""")

_CLASS_RE = re.compile(r"""\bclass\s+([A-Za-z_$][\w$]*)\s*(?:extends\s+([\w$.]+))?""")
_EXPORT_COMPONENT_RE = re.compile(
    r"""export\s+(?:default\s+)?(?:const|function)\s+([A-Z][\w$]*)"""
)
_FUNCTION_RE = re.compile(r"""(?:export\s+)?(?:async\s+)?function\s+([a-zA-Z_$][\w$]*)""")

_PAGE_DIRS = {"pages", "views", "screens", "routes", "app"}


def _import_root(spec: str) -> str:
    if spec.startswith("."):
        return spec  # keep relative paths intact for dependency resolution
    parts = spec.split("/")
    if spec.startswith("@") and len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def _classify_class(name: str) -> str | None:
    low = name.lower()
    if low.endswith("service"):
        return KIND_SERVICE
    if low.endswith("repository") or low.endswith("repo"):
        return KIND_REPOSITORY
    if low.endswith("controller"):
        return KIND_CONTROLLER
    return None


class JsTsAnalyzer(LanguageAnalyzer):
    name = "javascript/typescript"

    def matches(self, file: ScannedFile) -> bool:
        return file.ext in (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")

    def analyze(self, file: ScannedFile, source: str) -> FileAnalysis:
        language = "TypeScript" if file.ext in (".ts", ".tsx") else "JavaScript"
        result = FileAnalysis(rel_path=file.rel_path, language=language)

        for m in _IMPORT_RE.finditer(source):
            result.imports.append(_import_root(m.group(1)))
        for m in _REQUIRE_RE.finditer(source):
            result.imports.append(_import_root(m.group(1)))

        # File-level flags that influence how classes are classified.
        has_entity = "@Entity" in source
        controller_prefix = ""
        cm = _NEST_CONTROLLER_RE.search(source)
        is_nest_controller = cm is not None
        if cm and cm.group(1):
            controller_prefix = "/" + cm.group(1).strip("/")

        orm_model = bool(
            has_entity
            or re.search(r"extends\s+Model\b", source)
            or re.search(r"new\s+(?:mongoose\.)?Schema\s*\(", source)
            or re.search(r"\.define\s*\(\s*['\"]", source)
        )

        seen: set[tuple[str, str]] = set()

        def add(kind: str, name: str, detail: str | None = None) -> None:
            key = (kind, name)
            if key in seen:
                return
            seen.add(key)
            result.symbols.append(ExtractedSymbol(kind=kind, name=name, detail=detail))

        # Routes: Express style.
        for m in _EXPRESS_RE.finditer(source):
            method, path = m.group(1).upper(), m.group(2)
            if method == "ALL":
                method = "ANY"
            add(KIND_API, f"{method} {path}", f"{method} {path}")

        # Routes: NestJS decorators.
        for m in _NEST_ROUTE_RE.finditer(source):
            method = m.group(1).upper()
            sub = m.group(2) or ""
            path = (controller_prefix + ("/" + sub.strip("/") if sub else "")) or "/"
            add(KIND_API, f"{method} {path}", f"{method} {path}")

        # Classes.
        for m in _CLASS_RE.finditer(source):
            name, base = m.group(1), (m.group(2) or "")
            kind = _classify_class(name)
            if kind is None:
                if orm_model or base.split(".")[-1] in ("Model", "BaseEntity"):
                    kind = KIND_MODEL
                elif is_nest_controller:
                    kind = KIND_CONTROLLER
                else:
                    kind = KIND_CLASS
            add(kind, name)

        # React components / pages (heuristic).
        path_dirs = {p.lower() for p in file.rel_path.replace("\\", "/").split("/")[:-1]}
        is_page_location = bool(path_dirs & _PAGE_DIRS) and file.ext in (".tsx", ".jsx")
        for m in _EXPORT_COMPONENT_RE.finditer(source):
            comp = m.group(1)
            if is_page_location:
                add(KIND_PAGE, comp)
            elif file.ext in (".tsx", ".jsx"):
                add(KIND_CLASS, comp)  # treated as component/class-like unit

        # Plain functions.
        for m in _FUNCTION_RE.finditer(source):
            add(KIND_FUNCTION, m.group(1))

        for sym in extract_js_database_symbols(source):
            add(sym.kind, sym.name, sym.detail)

        return result
