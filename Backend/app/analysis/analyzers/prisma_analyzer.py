from __future__ import annotations

from app.analysis.base import LanguageAnalyzer, FileAnalysis
from app.analysis.database_symbols import extract_prisma_models
from app.analysis.scanner import ScannedFile


class PrismaAnalyzer(LanguageAnalyzer):
    name = "prisma"

    def matches(self, file: ScannedFile) -> bool:
        return file.ext == ".prisma"

    def analyze(self, file: ScannedFile, source: str) -> FileAnalysis:
        result = FileAnalysis(rel_path=file.rel_path, language="Prisma")
        result.symbols.extend(extract_prisma_models(source))
        return result
