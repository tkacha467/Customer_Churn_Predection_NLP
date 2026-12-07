"""Centralized SQLite database configuration, path resolution, and safety guards."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Set


def get_repo_root() -> Path:
    """Resolve the repository root directory reliably."""
    return next(
        (
            p
            for p in Path(__file__).resolve().parents
            if (p / "pyproject.toml").exists()
            or (p / "backend").exists()
            or (p / "Backend").exists()
        ),
        Path(__file__).resolve().parents[5],
    )


def get_environment() -> str:
    """Return normalized ENVIRONMENT setting (e.g., 'test', 'dev', 'production')."""
    return os.getenv("ENVIRONMENT", "").strip().lower()


def is_test_environment() -> bool:
    """Return True when executing inside pytest or ENVIRONMENT=test."""
    return get_environment() == "test" or "PYTEST_CURRENT_TEST" in os.environ


def get_protected_db_paths(repo_root: Optional[Path] = None) -> Set[Path]:
    """Return resolved paths of protected production/development databases."""
    root = repo_root or get_repo_root()
    candidates = [
        root / "Project_Files" / "Data" / "nasta-ghar" / "reviews.sqlite3",
        root / "data" / "nasta-ghar" / "reviews.sqlite3",
        root / "Project_Files" / "Data" / "security_shield.sqlite3",
    ]
    return {p.resolve() for p in candidates}


def assert_not_production_db(db_path: Path | str) -> None:
    """Safety guard for audit/test scripts: fails immediately if pointed at the real customer SQLite file."""
    resolved = Path(db_path).expanduser().resolve()
    prod_db = (get_repo_root() / "Project_Files" / "Data" / "nasta-ghar" / "reviews.sqlite3").resolve()
    if resolved == prod_db:
        raise RuntimeError(
            f"Refusing to run test/audit write operation against production-development database: {resolved}. "
            "Use an isolated temporary database via REVIEW_DB_PATH."
        )


def set_secure_file_permissions(file_path: Path | str) -> None:
    """
    Apply restrictive permissions (0600: read/write by owner only) on POSIX systems (SEC-03).
    Silently handles platforms where POSIX permissions are unavailable or unsupported.
    Never alters directory permissions or ownership.
    """
    try:
        p = Path(file_path)
        if p.exists() and os.name == "posix":
            os.chmod(p, 0o600)
    except (OSError, NotImplementedError, PermissionError):
        pass


@dataclass(frozen=True)
class DatabaseConfig:
    """Resolved database configuration for ReviewStore and repository layers."""

    db_path: Path
    environment: str
    is_test_mode: bool
    timeout: float = 10.0
    foreign_keys: bool = True

    @classmethod
    def resolve(
        cls,
        database_path: Optional[str | Path] = None,
        *,
        timeout: float = 10.0,
    ) -> "DatabaseConfig":
        repo_root = get_repo_root()
        candidate_dbs = [
            repo_root / "Project_Files" / "Data" / "nasta-ghar" / "reviews.sqlite3",
            repo_root / "data" / "nasta-ghar" / "reviews.sqlite3",
        ]
        default_path = next((p for p in candidate_dbs if p.exists()), candidate_dbs[0])
        protected_dbs = get_protected_db_paths(repo_root)

        env = get_environment()
        is_test_mode = is_test_environment()
        env_db_path = os.getenv("REVIEW_DB_PATH", "").strip()
        explicit_path = str(database_path).strip() if database_path else ""

        if is_test_mode:
            if not explicit_path and not env_db_path:
                raise RuntimeError(
                    "TEST-ENVIRONMENT DATABASE SAFETY GUARD TRIGGERED: "
                    "ReviewStore() attempted to resolve to default/production database without explicit REVIEW_DB_PATH or database_path."
                )
            resolved_candidate = Path(explicit_path or env_db_path).expanduser().resolve()
            if resolved_candidate in protected_dbs:
                raise RuntimeError(
                    f"TEST-ENVIRONMENT DATABASE SAFETY GUARD TRIGGERED: "
                    f"ReviewStore attempted to connect to protected production database '{resolved_candidate}' during test execution."
                )

        resolved_path = Path(explicit_path or (env_db_path if env_db_path else str(default_path))).expanduser()
        return cls(
            db_path=resolved_path,
            environment=env,
            is_test_mode=is_test_mode,
            timeout=timeout,
            foreign_keys=True,
        )
