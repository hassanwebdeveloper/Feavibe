from __future__ import annotations

from typing import Optional

from app.analysis.base import LanguageAnalyzer
from app.analysis.scanner import ScannedFile

_REGISTRY: list[LanguageAnalyzer] = []


def register(analyzer: LanguageAnalyzer) -> LanguageAnalyzer:
    _REGISTRY.append(analyzer)
    return analyzer


def get_analyzer_for(file: ScannedFile) -> Optional[LanguageAnalyzer]:
    for analyzer in _REGISTRY:
        if analyzer.matches(file):
            return analyzer
    return None


def all_analyzers() -> list[LanguageAnalyzer]:
    return list(_REGISTRY)


def _bootstrap() -> None:
    """Import and register the built-in analyzers exactly once."""
    if _REGISTRY:
        return
    from app.analysis.analyzers.python_analyzer import PythonAnalyzer
    from app.analysis.analyzers.js_ts_analyzer import JsTsAnalyzer
    from app.analysis.analyzers.prisma_analyzer import PrismaAnalyzer

    register(PythonAnalyzer())
    register(JsTsAnalyzer())
    register(PrismaAnalyzer())


_bootstrap()
