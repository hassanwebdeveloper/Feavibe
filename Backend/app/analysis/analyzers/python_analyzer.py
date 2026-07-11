from __future__ import annotations

import ast
from typing import Optional

from app.analysis.base import (
    LanguageAnalyzer,
    FileAnalysis,
    ExtractedSymbol,
    KIND_API,
    KIND_SERVICE,
    KIND_MODEL,
    KIND_CONTROLLER,
    KIND_REPOSITORY,
    KIND_CLASS,
    KIND_FUNCTION,
)
from app.analysis.database_symbols import (
    extract_mongo_collections,
    pydantic_schema_detail,
    tablename_from_class,
)
from app.analysis.scanner import ScannedFile

_HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}
_MODEL_BASE_HINTS = {"Model", "Base", "SQLModel", "DeclarativeBase", "Document"}
_PYDANTIC_BASE_HINTS = {"BaseModel"}


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_dotted_name(node.value)}.{node.attr}"
    return ""


def _first_string_arg(call: ast.Call) -> Optional[str]:
    for arg in call.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return arg.value
    return None


def _route_from_decorator(dec: ast.expr) -> Optional[str]:
    """Return an 'METHOD /path' string if the decorator looks like a route."""
    if not isinstance(dec, ast.Call):
        return None
    func = dec.func
    if not isinstance(func, ast.Attribute):
        return None
    attr = func.attr.lower()
    path = _first_string_arg(dec)

    # FastAPI / Starlette style: @router.get("/path")
    if attr in _HTTP_METHODS:
        return f"{attr.upper()} {path or ''}".strip()

    # Flask / Django style: @app.route("/path", methods=["POST"])
    if attr == "route":
        methods = None
        for kw in dec.keywords:
            if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                vals = [
                    e.value for e in kw.value.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, str)
                ]
                if vals:
                    methods = "/".join(v.upper() for v in vals)
        return f"{methods or 'GET'} {path or ''}".strip()
    return None


def _class_base_tails(node: ast.ClassDef) -> set[str]:
    tails: set[str] = set()
    for base in node.bases:
        name = _dotted_name(base)
        tails.add(name.split(".")[-1])
    return tails


def _class_is_orm_model(node: ast.ClassDef) -> bool:
    if node.name in ("Base", "Model", "DeclarativeBase", "SQLModel"):
        if tablename_from_class(node.body) is None:
            return False
    tails = _class_base_tails(node)
    if "BaseModel" in tails:
        return False
    if tails & _MODEL_BASE_HINTS:
        return True
    if tablename_from_class(node.body) is not None:
        return True
    return any(t.endswith("Model") and t not in ("BaseModel",) for t in tails)


def _class_is_pydantic_schema(node: ast.ClassDef, rel_path: str) -> bool:
    if not (_class_base_tails(node) & _PYDANTIC_BASE_HINTS):
        return False
    return pydantic_schema_detail(node.name, rel_path) is not None


def _classify_by_name(name: str) -> Optional[str]:
    low = name.lower()
    if low.endswith("service"):
        return KIND_SERVICE
    if low.endswith("repository") or low.endswith("repo"):
        return KIND_REPOSITORY
    if low.endswith("controller"):
        return KIND_CONTROLLER
    return None


class PythonAnalyzer(LanguageAnalyzer):
    name = "python"

    def matches(self, file: ScannedFile) -> bool:
        return file.ext in (".py", ".pyi")

    def analyze(self, file: ScannedFile, source: str) -> FileAnalysis:
        result = FileAnalysis(rel_path=file.rel_path, language="Python")
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError):
            return result

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result.imports.append(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                result.imports.append(node.module.split(".")[0])

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                route = None
                for dec in node.decorator_list:
                    route = _route_from_decorator(dec)
                    if route:
                        break
                if route:
                    result.symbols.append(
                        ExtractedSymbol(kind=KIND_API, name=node.name, detail=route)
                    )
                else:
                    result.symbols.append(
                        ExtractedSymbol(kind=KIND_FUNCTION, name=node.name)
                    )
            elif isinstance(node, ast.ClassDef):
                # Class-level route decorators (e.g. Django/NestJS-like patterns).
                if _class_is_orm_model(node):
                    table = tablename_from_class(node.body)
                    detail = f"table: {table}" if table else None
                    result.symbols.append(
                        ExtractedSymbol(kind=KIND_MODEL, name=node.name, detail=detail)
                    )
                elif _class_is_pydantic_schema(node, file.rel_path):
                    result.symbols.append(
                        ExtractedSymbol(
                            kind=KIND_MODEL,
                            name=node.name,
                            detail=pydantic_schema_detail(node.name, file.rel_path),
                        )
                    )
                else:
                    kind = _classify_by_name(node.name) or KIND_CLASS
                    result.symbols.append(ExtractedSymbol(kind=kind, name=node.name))

                # Method-level routes inside the class.
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        for dec in sub.decorator_list:
                            route = _route_from_decorator(dec)
                            if route:
                                result.symbols.append(
                                    ExtractedSymbol(
                                        kind=KIND_API,
                                        name=f"{node.name}.{sub.name}",
                                        detail=route,
                                    )
                                )
                                break

        for sym in extract_mongo_collections(source):
            result.symbols.append(sym)

        return result
