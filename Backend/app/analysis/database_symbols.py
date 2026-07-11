from __future__ import annotations

import re
from typing import Optional

from app.analysis.base import ExtractedSymbol, KIND_MODEL

_COLLECTION_CONST_RE = re.compile(
    r"^\s*([A-Z][A-Z0-9_]*COLLECTION)\s*=\s*['\"]([^'\"]+)['\"]",
    re.MULTILINE,
)
_DB_BRACKET_RE = re.compile(r"""\bdb\[['"]([^'"]+)['"]\]""")
_MONGOOSE_MODEL_RE = re.compile(
    r"""(?:mongoose\.)?model\s*\(\s*['"]([^'"]+)['"]""",
)
_DRIZZLE_TABLE_RE = re.compile(
    r"""\b(?:pgTable|mysqlTable|sqliteTable|mongoTable)\s*\(\s*['"]([^'"]+)['"]""",
)
_PRISMA_MODEL_RE = re.compile(
    r"^\s*model\s+(\w+)\s*\{",
    re.MULTILINE,
)

_PYDANTIC_SKIP_SUFFIXES = (
    "Request",
    "Response",
    "In",
    "Out",
    "Patch",
    "Create",
    "Update",
    "Item",
    "Preview",
    "Base",
)
_PYDANTIC_ENTITY_SUFFIXES = ("Record", "Document", "Entity")


def _collection_detail(name: str, source: str = "MongoDB") -> str:
    return f"{source} collection"


def extract_mongo_collections(source: str) -> list[ExtractedSymbol]:
    """Detect MongoDB collection names from Motor/PyMongo usage patterns."""
    seen: set[str] = set()
    out: list[ExtractedSymbol] = []

    def add(name: str) -> None:
        name = name.strip()
        if not name or name in seen:
            return
        seen.add(name)
        out.append(
            ExtractedSymbol(
                kind=KIND_MODEL,
                name=name,
                detail=_collection_detail(name),
            )
        )

    for m in _COLLECTION_CONST_RE.finditer(source):
        add(m.group(2))
    for m in _DB_BRACKET_RE.finditer(source):
        add(m.group(1))
    return out


def extract_js_database_symbols(source: str) -> list[ExtractedSymbol]:
    seen: set[str] = set()
    out: list[ExtractedSymbol] = []

    def add(name: str, detail: str) -> None:
        if not name or name in seen:
            return
        seen.add(name)
        out.append(ExtractedSymbol(kind=KIND_MODEL, name=name, detail=detail))

    for m in _MONGOOSE_MODEL_RE.finditer(source):
        add(m.group(1), _collection_detail(m.group(1)))
    for m in _DRIZZLE_TABLE_RE.finditer(source):
        add(m.group(1), f"Drizzle table")
    return out


def extract_prisma_models(source: str) -> list[ExtractedSymbol]:
    out: list[ExtractedSymbol] = []
    seen: set[str] = set()
    for m in _PRISMA_MODEL_RE.finditer(source):
        name = m.group(1)
        if name in seen:
            continue
        seen.add(name)
        out.append(
            ExtractedSymbol(kind=KIND_MODEL, name=name, detail="Prisma model")
        )
    return out


def tablename_from_class(body: list) -> Optional[str]:
    import ast

    for stmt in body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == "__tablename__":
                    if isinstance(stmt.value, ast.Constant) and isinstance(
                        stmt.value.value, str
                    ):
                        return stmt.value.value
    return None


def pydantic_schema_detail(class_name: str, rel_path: str) -> Optional[str]:
    """Return a detail label for Pydantic classes that represent persisted data."""
    norm = rel_path.replace("\\", "/").lower()
    if "/schemas/" not in norm and "/models/" not in norm:
        return None
    if any(class_name.endswith(s) for s in _PYDANTIC_SKIP_SUFFIXES):
        if not any(class_name.endswith(s) for s in _PYDANTIC_ENTITY_SUFFIXES):
            return None
    if any(class_name.endswith(s) for s in _PYDANTIC_ENTITY_SUFFIXES):
        return "Pydantic schema"
    # Core domain nouns often map to stored documents in schema-only backends.
    if class_name in {
        "Patient",
        "Visit",
        "Clinic",
        "Doctor",
        "User",
        "HealthProfile",
        "LabReport",
        "Prescription",
        "EhrConfig",
    }:
        return "Pydantic schema"
    return None
