"""Repo resolution: REPO_ROOT or REPO_URL (clone) or cwd."""

from __future__ import annotations

from pathlib import Path

from oxi_mcp.config import REPO_ROOT, REPO_URL


def resolve_repo_path(repo_path: str | None = None) -> Path:
    """Return repo root: repo_path, or REPO_ROOT, or cwd. REPO_URL clone not implemented (use REPO_ROOT)."""
    if repo_path:
        return Path(repo_path).resolve()
    if REPO_ROOT:
        return Path(REPO_ROOT).resolve()
    return Path.cwd()
