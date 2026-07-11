from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

from app.analysis.scanner import ScannedFile

# Canonical component kinds used across the whole app.
KIND_API = "api"
KIND_SERVICE = "service"
KIND_MODEL = "model"
KIND_CONTROLLER = "controller"
KIND_REPOSITORY = "repository"
KIND_PAGE = "page"
KIND_CLASS = "class"
KIND_FUNCTION = "function"


@dataclass
class ExtractedSymbol:
    kind: str
    name: str
    detail: Optional[str] = None
    meta: dict = field(default_factory=dict)


@dataclass
class FileAnalysis:
    rel_path: str
    language: str
    symbols: list[ExtractedSymbol] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)


class LanguageAnalyzer(ABC):
    """A pluggable per-language extractor.

    To add support for a new language, implement this interface and register it
    in ``registry.py``. Nothing else in the pipeline needs to change.
    """

    name: str = "base"

    @abstractmethod
    def matches(self, file: ScannedFile) -> bool:
        """Return True if this analyzer can handle the given file."""

    @abstractmethod
    def analyze(self, file: ScannedFile, source: str) -> FileAnalysis:
        """Extract symbols and imports from the file's source text."""
