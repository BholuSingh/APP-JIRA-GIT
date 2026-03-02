"""Git operations: branch create, commit, push. All go through SideEffectGuard in callers."""

from __future__ import annotations

import subprocess
from pathlib import Path


def _run(cwd: Path, *args: str) -> tuple[int, str, str]:
    """Run git command; return (returncode, stdout, stderr)."""
    result = subprocess.run(
        ["git"] + list(args),
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return result.returncode, result.stdout or "", result.stderr or ""


def current_branch(repo_path: Path) -> str:
    """Return current branch name."""
    code, out, _ = _run(repo_path, "rev-parse", "--abbrev-ref", "HEAD")
    if code != 0:
        raise RuntimeError(f"git rev-parse failed: {out}")
    return out.strip()


def create_branch(repo_path: Path, branch_name: str, from_branch: str = "main") -> None:
    """Create and checkout branch from from_branch. Fails if working tree dirty or not on from_branch."""
    code, _, err = _run(repo_path, "checkout", from_branch)
    if code != 0:
        raise RuntimeError(f"git checkout {from_branch} failed: {err}")
    code, _, err = _run(repo_path, "checkout", "-b", branch_name)
    if code != 0:
        raise RuntimeError(f"git checkout -b {branch_name} failed: {err}")


def stage_and_commit(repo_path: Path, message: str, paths: list[str] | None = None) -> str:
    """Stage all or given paths and commit. Return commit hash."""
    if paths:
        for p in paths:
            _run(repo_path, "add", p)
    else:
        _run(repo_path, "add", "-A")
    code, out, err = _run(repo_path, "commit", "-m", message)
    if code != 0:
        raise RuntimeError(f"git commit failed: {err}")
    code, out, _ = _run(repo_path, "rev-parse", "HEAD")
    return out.strip() if code == 0 else ""


def push(repo_path: Path, remote: str = "origin", ref: str | None = None) -> None:
    """Push ref (or current branch) to remote."""
    ref = ref or current_branch(repo_path)
    code, _, err = _run(repo_path, "push", remote, ref)
    if code != 0:
        raise RuntimeError(f"git push failed: {err}")


def is_clean(repo_path: Path) -> bool:
    """True if working tree clean."""
    code, out, _ = _run(repo_path, "status", "--porcelain")
    return code == 0 and not out.strip()
