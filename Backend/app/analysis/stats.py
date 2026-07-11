from __future__ import annotations

from collections import defaultdict

from app.analysis.base import (
    FileAnalysis,
    KIND_API,
    KIND_MODEL,
    KIND_SERVICE,
    KIND_CLASS,
    KIND_FUNCTION,
)
from app.analysis.scanner import ScanResult


def compute_languages(scan: ScanResult) -> dict[str, dict[str, int]]:
    """Return {language: {files, loc}} for real source languages only."""
    langs: dict[str, dict[str, int]] = defaultdict(lambda: {"files": 0, "loc": 0})
    skip = {"JSON", "YAML", "Markdown"}
    for f in scan.files:
        if not f.language or f.language in skip:
            continue
        langs[f.language]["files"] += 1
        langs[f.language]["loc"] += f.loc
    # Sort by LOC desc.
    return dict(sorted(langs.items(), key=lambda kv: kv[1]["loc"], reverse=True))


def compute_stats(scan: ScanResult, analyses: list[FileAnalysis]) -> dict:
    classes = functions = apis = models = services = 0
    for fa in analyses:
        for sym in fa.symbols:
            if sym.kind == KIND_API:
                apis += 1
            elif sym.kind == KIND_MODEL:
                models += 1
            elif sym.kind == KIND_SERVICE:
                services += 1
            elif sym.kind == KIND_CLASS:
                classes += 1
            elif sym.kind == KIND_FUNCTION:
                functions += 1

    tests = sum(1 for f in scan.files if f.is_test)

    return {
        "lines_of_code": scan.total_loc,
        "files": scan.total_files,
        "folders": scan.total_folders,
        "classes": classes,
        "functions": functions,
        "apis": apis,
        "database_tables": models,
        "services": services,
        "tests": tests,
    }
