"""
SideEffectGuard: central gate for all write operations.
No write may occur without guard approval.
"""

from __future__ import annotations

from typing import Any, Literal

from oxi_mcp.config import (
    EXECUTION_APPROVED,
    EXECUTE_DOWNGRADE_TO_DRY_RUN,
    get_mode,
)

# Action types for actions[]
ActionType = Literal["READ", "WRITE_SIMULATED", "WRITE"]
# Targets for actions[] and may_write
Target = Literal["ASC", "JIRA", "GIT", "GITHUB", "SQLITE"]
# SQLite sub-targets (for may_write context)
SQLiteTarget = Literal["metrics_raw", "metrics_norm", "ticket_map"]

VALID_MODES = ("offline", "validate", "dry-run", "execute")


def may_write(mode: str, target: Target, context: str | None = None) -> bool:
    """
    Return True iff a write to `target` is allowed in `mode`.
    - offline: no writes (all WRITE_SIMULATED).
    - validate: only metrics_raw, metrics_norm (SQLITE with context).
    - dry-run: only metrics_raw, metrics_norm.
    - execute: all writes only if EXECUTION_APPROVED=true; else False (caller should downgrade or error).
    """
    mode = get_mode(mode)
    if mode == "offline":
        return False
    if target == "SQLITE" and context in ("metrics_raw", "metrics_norm"):
        if mode in ("validate", "dry-run"):
            return True
        if mode == "execute" and EXECUTION_APPROVED:
            return True
        return False
    if target == "SQLITE" and context == "ticket_map":
        return mode == "execute" and EXECUTION_APPROVED
    # External: JIRA, GIT, GITHUB
    if target in ("JIRA", "GIT", "GITHUB"):
        return mode == "execute" and EXECUTION_APPROVED
    return False


def resolve_execute_mode(mode: str) -> tuple[str, bool]:
    """
    If mode is execute but EXECUTION_APPROVED is false:
    - If EXECUTE_DOWNGRADE_TO_DRY_RUN: return ('dry-run', True)
    - Else raise ValueError (caller may catch and return error response).
    Returns (effective_mode, downgraded).
    """
    mode = get_mode(mode)
    if mode != "execute":
        return mode, False
    if EXECUTION_APPROVED:
        return "execute", False
    if EXECUTE_DOWNGRADE_TO_DRY_RUN:
        return "dry-run", True
    raise ValueError(
        "mode=execute requires EXECUTION_APPROVED=true; set EXECUTION_APPROVED=true or EXECUTE_DOWNGRADE_TO_DRY_RUN=true"
    )


def record_action(
    actions: list[dict[str, Any]],
    action_type: ActionType,
    target: Target,
    description: str,
    detail: dict[str, Any] | None = None,
) -> None:
    """Append an action entry to the ordered actions[] list. Mutates actions in place."""
    entry: dict[str, Any] = {
        "type": action_type,
        "target": target,
        "description": description,
    }
    if detail is not None:
        entry["detail"] = detail
    actions.append(entry)
