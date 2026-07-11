from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Optional

from app.analysis.scanner import ScanResult

# npm package -> (category, display name). None display means "derive".
NPM_MAP: dict[str, tuple[str, str]] = {
    "react": ("frontend_framework", "React"),
    "next": ("frontend_framework", "Next.js"),
    "vue": ("frontend_framework", "Vue"),
    "@angular/core": ("frontend_framework", "Angular"),
    "svelte": ("frontend_framework", "Svelte"),
    "solid-js": ("frontend_framework", "SolidJS"),
    "express": ("backend_framework", "Express"),
    "@nestjs/core": ("backend_framework", "NestJS"),
    "koa": ("backend_framework", "Koa"),
    "fastify": ("backend_framework", "Fastify"),
    "@hapi/hapi": ("backend_framework", "Hapi"),
    "prisma": ("orm", "Prisma"),
    "@prisma/client": ("orm", "Prisma"),
    "typeorm": ("orm", "TypeORM"),
    "sequelize": ("orm", "Sequelize"),
    "mongoose": ("orm", "Mongoose"),
    "drizzle-orm": ("orm", "Drizzle"),
    "pg": ("database", "PostgreSQL"),
    "mysql": ("database", "MySQL"),
    "mysql2": ("database", "MySQL"),
    "sqlite3": ("database", "SQLite"),
    "better-sqlite3": ("database", "SQLite"),
    "mongodb": ("database", "MongoDB"),
    "redis": ("database", "Redis"),
    "ioredis": ("database", "Redis"),
    "jest": ("testing", "Jest"),
    "vitest": ("testing", "Vitest"),
    "mocha": ("testing", "Mocha"),
    "jasmine": ("testing", "Jasmine"),
    "cypress": ("testing", "Cypress"),
    "@playwright/test": ("testing", "Playwright"),
    "playwright": ("testing", "Playwright"),
    "jsonwebtoken": ("auth", "JWT"),
    "passport": ("auth", "Passport"),
    "next-auth": ("auth", "NextAuth"),
    "@auth/core": ("auth", "Auth.js"),
    "bcrypt": ("auth", "bcrypt"),
    "bcryptjs": ("auth", "bcrypt"),
    "tailwindcss": ("library", "Tailwind CSS"),
    "vite": ("build_tool", "Vite"),
    "webpack": ("build_tool", "Webpack"),
    "typescript": ("language", "TypeScript"),
    "graphql": ("library", "GraphQL"),
    "@apollo/server": ("backend_framework", "Apollo Server"),
    "socket.io": ("library", "Socket.IO"),
}

PY_MAP: dict[str, tuple[str, str]] = {
    "fastapi": ("backend_framework", "FastAPI"),
    "flask": ("backend_framework", "Flask"),
    "django": ("backend_framework", "Django"),
    "djangorestframework": ("library", "Django REST Framework"),
    "starlette": ("backend_framework", "Starlette"),
    "sanic": ("backend_framework", "Sanic"),
    "tornado": ("backend_framework", "Tornado"),
    "sqlalchemy": ("orm", "SQLAlchemy"),
    "sqlmodel": ("orm", "SQLModel"),
    "tortoise-orm": ("orm", "Tortoise ORM"),
    "peewee": ("orm", "Peewee"),
    "alembic": ("library", "Alembic"),
    "psycopg2": ("database", "PostgreSQL"),
    "psycopg2-binary": ("database", "PostgreSQL"),
    "psycopg": ("database", "PostgreSQL"),
    "asyncpg": ("database", "PostgreSQL"),
    "pymysql": ("database", "MySQL"),
    "mysqlclient": ("database", "MySQL"),
    "pymongo": ("database", "MongoDB"),
    "motor": ("database", "MongoDB"),
    "redis": ("database", "Redis"),
    "pytest": ("testing", "pytest"),
    "python-jose": ("auth", "JWT"),
    "pyjwt": ("auth", "JWT"),
    "passlib": ("auth", "passlib"),
    "authlib": ("auth", "Authlib"),
    "celery": ("library", "Celery"),
    "pydantic": ("library", "Pydantic"),
    "uvicorn": ("library", "Uvicorn"),
    "gunicorn": ("library", "Gunicorn"),
}


def _read(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None


def _clean_version(v: str) -> Optional[str]:
    v = (v or "").strip().lstrip("^~>=< ")
    m = re.search(r"\d+[\w.\-]*", v)
    return m.group(0) if m else None


class TechCollector:
    def __init__(self) -> None:
        self._items: dict[tuple[str, str], Optional[str]] = {}

    def add(self, category: str, name: str, version: Optional[str] = None) -> None:
        key = (category, name)
        if key not in self._items or (version and not self._items[key]):
            self._items[key] = version

    def as_list(self) -> list[dict]:
        return [
            {"category": cat, "name": name, "version": ver}
            for (cat, name), ver in self._items.items()
        ]


def _find_file(scan: ScanResult, *names: str) -> Optional[Path]:
    wanted = {n.lower() for n in names}
    for f in scan.files:
        base = f.rel_path.replace("\\", "/").split("/")[-1].lower()
        if base in wanted:
            return Path(f.abs_path)
    return None


def _has_path_segment(scan: ScanResult, segment: str) -> bool:
    seg = segment.lower()
    for f in scan.files:
        if seg in f.rel_path.replace("\\", "/").lower().split("/"):
            return True
    return False


def detect_tech(scan: ScanResult) -> list[dict]:
    tc = TechCollector()
    root = Path(scan.root)

    # ---- package.json ----
    pkg_path = _find_file(scan, "package.json")
    if pkg_path:
        raw = _read(pkg_path)
        if raw:
            try:
                pkg = json.loads(raw)
                deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                for dep, ver in deps.items():
                    mapping = NPM_MAP.get(dep)
                    if mapping:
                        tc.add(mapping[0], mapping[1], _clean_version(str(ver)))
            except json.JSONDecodeError:
                pass

    # ---- requirements.txt ----
    req_path = _find_file(scan, "requirements.txt")
    if req_path:
        raw = _read(req_path) or ""
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            m = re.match(r"^([A-Za-z0-9_.\-]+)\s*([=<>!~]+.*)?$", line)
            if not m:
                continue
            name = m.group(1).lower()
            mapping = PY_MAP.get(name)
            if mapping:
                tc.add(mapping[0], mapping[1], _clean_version(m.group(2) or ""))

    # ---- pyproject.toml ----
    pyproject = _find_file(scan, "pyproject.toml")
    if pyproject:
        raw = _read(pyproject)
        if raw:
            try:
                data = tomllib.loads(raw)
            except (tomllib.TOMLDecodeError, ValueError):
                data = {}
            deps: list[str] = []
            deps += data.get("project", {}).get("dependencies", []) or []
            poetry = data.get("tool", {}).get("poetry", {})
            deps += list((poetry.get("dependencies", {}) or {}).keys())
            for dep in deps:
                name = re.split(r"[\s=<>!~\[]", str(dep), 1)[0].strip().lower()
                mapping = PY_MAP.get(name)
                if mapping:
                    tc.add(mapping[0], mapping[1])
            if poetry:
                tc.add("package_manager", "Poetry")

    # ---- package managers ----
    if _find_file(scan, "pnpm-lock.yaml"):
        tc.add("package_manager", "pnpm")
    elif _find_file(scan, "yarn.lock"):
        tc.add("package_manager", "Yarn")
    elif _find_file(scan, "bun.lockb"):
        tc.add("package_manager", "Bun")
    elif _find_file(scan, "package-lock.json"):
        tc.add("package_manager", "npm")
    if _find_file(scan, "Pipfile"):
        tc.add("package_manager", "Pipenv")
    if req_path and not any(k[0] == "package_manager" for k in tc._items):
        tc.add("package_manager", "pip")

    # ---- Prisma schema ----
    prisma = _find_file(scan, "schema.prisma") or (
        Path(scan.root) / "prisma" / "schema.prisma"
    )
    if prisma and Path(prisma).exists():
        tc.add("orm", "Prisma")
        raw = _read(Path(prisma)) or ""
        pm = re.search(r'provider\s*=\s*"(\w+)"', raw)
        if pm:
            provider = pm.group(1).lower()
            db_names = {
                "postgresql": "PostgreSQL", "postgres": "PostgreSQL",
                "mysql": "MySQL", "sqlite": "SQLite",
                "mongodb": "MongoDB", "sqlserver": "SQL Server",
            }
            if provider in db_names:
                tc.add("database", db_names[provider])

    # ---- deployment ----
    if _find_file(scan, "Dockerfile"):
        tc.add("deployment", "Docker")
    if _find_file(scan, "docker-compose.yml", "docker-compose.yaml"):
        tc.add("deployment", "Docker Compose")
    if _find_file(scan, "vercel.json") or (root / ".vercel").exists():
        tc.add("deployment", "Vercel")
    if _find_file(scan, "netlify.toml"):
        tc.add("deployment", "Netlify")
    if _find_file(scan, "Procfile"):
        tc.add("deployment", "Heroku")
    if _find_file(scan, "serverless.yml", "serverless.yaml"):
        tc.add("deployment", "Serverless")
    if (root / ".github" / "workflows").is_dir():
        tc.add("deployment", "GitHub Actions")

    return tc.as_list()
