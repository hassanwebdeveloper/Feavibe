from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Extension -> canonical language name.
LANGUAGE_BY_EXT: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".rs": "Rust",
    ".kt": "Kotlin",
    ".swift": "Swift",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".hpp": "C++",
    ".scala": "Scala",
    ".dart": "Dart",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".json": "JSON",
    ".md": "Markdown",
}

# Directories that are almost never interesting for understanding a project.
DEFAULT_IGNORE_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "bower_components", "dist", "build",
    "out", ".next", ".nuxt", ".output", "coverage", ".coverage", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "venv", ".venv", "env",
    ".env.d", "site-packages", ".idea", ".vscode", ".cache", ".parcel-cache",
    "vendor", "target", ".gradle", ".terraform", "bin", "obj", ".DS_Store",
    "__snapshots__", ".turbo", ".vite", "logs", "tmp",
}

DEFAULT_IGNORE_FILE_GLOBS = {
    "*.min.js", "*.min.css", "*.map", "*.lock", "*.log", "*.pyc", "*.pyo",
    "*.class", "*.o", "*.so", "*.dll", "*.exe", "*.png", "*.jpg", "*.jpeg",
    "*.gif", "*.ico", "*.svg", "*.woff", "*.woff2", "*.ttf", "*.eot", "*.pdf",
    "*.zip", "*.gz", "*.tar", "*.mp4", "*.mp3", "*.wav", "*.webp", "*.bmp",
}

CONFIG_FILE_NAMES = {
    "package.json", "tsconfig.json", "vite.config.ts", "vite.config.js",
    "webpack.config.js", "next.config.js", "requirements.txt", "pyproject.toml",
    "setup.py", "setup.cfg", "pipfile", "poetry.lock", "dockerfile",
    "docker-compose.yml", "docker-compose.yaml", "makefile", ".eslintrc",
    "tailwind.config.js", "tailwind.config.ts", "pom.xml", "build.gradle",
    "go.mod", "cargo.toml", "gemfile", "composer.json", "manage.py",
    "alembic.ini", "nest-cli.json", "angular.json",
}

MAX_FILE_BYTES = 2_000_000  # skip reading files larger than ~2MB for LOC


@dataclass
class ScannedFile:
    rel_path: str
    abs_path: str
    ext: str
    language: Optional[str]
    size: int
    loc: int
    is_test: bool
    is_config: bool
    is_env: bool

    @property
    def top_dir(self) -> str:
        parts = self.rel_path.replace("\\", "/").split("/")
        return parts[0] if len(parts) > 1 else ""


@dataclass
class ScanResult:
    root: str
    files: list[ScannedFile] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)

    @property
    def total_files(self) -> int:
        return len(self.files)

    @property
    def total_folders(self) -> int:
        return len(self.folders)

    @property
    def total_loc(self) -> int:
        return sum(f.loc for f in self.files)


def _load_gitignore_patterns(root: Path) -> list[str]:
    patterns: list[str] = []
    gitignore = root / ".gitignore"
    if gitignore.exists():
        try:
            for line in gitignore.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                patterns.append(line.rstrip("/"))
        except OSError:
            pass
    return patterns


def _matches_gitignore(rel_path: str, name: str, patterns: list[str]) -> bool:
    rel = rel_path.replace("\\", "/")
    for pat in patterns:
        p = pat.lstrip("/")
        if fnmatch.fnmatch(name, p) or fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel, f"{p}/*"):
            return True
        # Match a directory segment anywhere in the path.
        if "/" not in p and p in rel.split("/"):
            return True
    return False


def _is_test_file(rel_path: str, name: str) -> bool:
    low = rel_path.lower()
    name_low = name.lower()
    if any(seg in low.split("/") for seg in ("test", "tests", "__tests__", "spec")):
        return True
    return (
        name_low.startswith("test_")
        or name_low.endswith("_test.py")
        or ".test." in name_low
        or ".spec." in name_low
    )


def _is_env_file(name: str) -> bool:
    low = name.lower()
    return low == ".env" or low.startswith(".env.") or low.endswith(".env")


def _count_loc(path: Path, size: int) -> int:
    if size > MAX_FILE_BYTES:
        return 0
    try:
        with open(path, "rb") as fh:
            chunk = fh.read()
        if b"\x00" in chunk[:1024]:  # crude binary check
            return 0
        text = chunk.decode("utf-8", errors="ignore")
        return sum(1 for ln in text.splitlines() if ln.strip())
    except OSError:
        return 0


def scan_repository(
    root_path: str,
    extra_ignore_dirs: Optional[list[str]] = None,
    extra_ignore_files: Optional[list[str]] = None,
) -> ScanResult:
    root = Path(root_path).resolve()
    result = ScanResult(root=str(root))

    ignore_dirs = set(DEFAULT_IGNORE_DIRS)
    if extra_ignore_dirs:
        ignore_dirs |= {d.strip().strip("/").lower() for d in extra_ignore_dirs if d.strip()}

    ignore_file_globs = set(DEFAULT_IGNORE_FILE_GLOBS)
    if extra_ignore_files:
        ignore_file_globs |= {f.strip() for f in extra_ignore_files if f.strip()}

    gitignore_patterns = _load_gitignore_patterns(root)

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace("\\", "/")

        # Prune ignored directories in-place so os.walk skips them.
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in ignore_dirs
            and not d.startswith(".")
            and not _matches_gitignore(f"{rel_dir}/{d}" if rel_dir else d, d, gitignore_patterns)
        ]

        if rel_dir:
            result.folders.append(rel_dir)

        for name in filenames:
            rel_path = f"{rel_dir}/{name}" if rel_dir else name
            if any(fnmatch.fnmatch(name.lower(), g.lower()) for g in ignore_file_globs):
                continue
            if _matches_gitignore(rel_path, name, gitignore_patterns):
                continue

            abs_path = os.path.join(dirpath, name)
            try:
                size = os.path.getsize(abs_path)
            except OSError:
                continue

            ext = os.path.splitext(name)[1].lower()
            language = LANGUAGE_BY_EXT.get(ext)
            is_config = name.lower() in CONFIG_FILE_NAMES
            is_env = _is_env_file(name)
            is_test = _is_test_file(rel_path, name)

            # Only count LOC for recognized source/text languages.
            loc = _count_loc(Path(abs_path), size) if language else 0

            result.files.append(
                ScannedFile(
                    rel_path=rel_path,
                    abs_path=abs_path,
                    ext=ext,
                    language=language,
                    size=size,
                    loc=loc,
                    is_test=is_test,
                    is_config=is_config,
                    is_env=is_env,
                )
            )

    return result
