"""In-memory Git provider for offline mode. No real git commands."""

from __future__ import annotations

from typing import Any


class MemoryGitProvider:
    """Stub Git provider: deterministic branch names and status; no disk or git I/O."""

    def __init__(self) -> None:
        self._branch = "main"
        self._branches: list[str] = ["main"]

    def current_branch(self) -> str:
        return self._branch

    def create_branch(self, name: str) -> None:
        """Stub: record branch name. No real git."""
        self._branches.append(name)
        self._branch = name

    def commit(self, message: str, paths: list[str] | None = None) -> str:
        """Stub: return deterministic commit hash. No real git."""
        return "offline-commit-abc123"

    def push(self, remote: str, ref: str) -> None:
        """Stub: no-op. No real git."""
        pass
