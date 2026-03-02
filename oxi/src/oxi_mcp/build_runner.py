"""Run build and test commands in repo workdir."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from oxi_mcp.config import REPO_ROOT, BUILD_WORKDIR, BUILD_COMMAND, TEST_COMMAND, BUILD_COMMANDS_JSON


def get_workdir(repo_path: str | None) -> Path:
    """Resolve build workdir: BUILD_WORKDIR or repo_path or REPO_ROOT or cwd."""
    if repo_path:
        base = Path(repo_path).resolve()
    elif REPO_ROOT:
        base = Path(REPO_ROOT).resolve()
    else:
        base = Path.cwd()
    if BUILD_WORKDIR:
        return Path(BUILD_WORKDIR).resolve()
    return base


def run_build_and_tests(
    workdir: Path | None = None,
    build_command: str | None = None,
    test_command: str | None = None,
    build_commands_json: str | None = None,
) -> tuple[bool, str, str]:
    """
    Run build/test commands in workdir. If build_commands_json set, run list of commands in order.
    Returns (success, stdout_combined, stderr_combined).
    """
    workdir = workdir or get_workdir(None)
    build_command = build_command or BUILD_COMMAND
    test_command = test_command or TEST_COMMAND
    build_commands_json = build_commands_json or BUILD_COMMANDS_JSON
    commands: list[list[str]] = []
    if build_commands_json:
        try:
            raw = json.loads(build_commands_json)
            if isinstance(raw, list):
                for c in raw:
                    if isinstance(c, str):
                        commands.append(c.split())
                    else:
                        commands.append(list(c))
        except (json.JSONDecodeError, TypeError):
            pass
    if not commands and (build_command or test_command):
        if build_command:
            commands.append(build_command.split())
        if test_command:
            commands.append(test_command.split())
    if not commands:
        # Default: no-op success
        return True, "", ""
    all_stdout: list[str] = []
    all_stderr: list[str] = []
    for cmd in commands:
        result = subprocess.run(
            cmd,
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=300,
        )
        all_stdout.append(result.stdout or "")
        all_stderr.append(result.stderr or "")
        if result.returncode != 0:
            return False, "\n".join(all_stdout), "\n".join(all_stderr)
    return True, "\n".join(all_stdout), "\n".join(all_stderr)
