"""
Oxi MCP server entrypoint.
Phase 0: health_check. Phase 1: fetch_asc_hang_rates. All tools accept mode, return mode + actions[].
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from oxi_mcp import __version__
from oxi_mcp.config import (
    get_mode,
    has_asc_config,
    has_github_config,
    has_jira_config,
    JIRA_PERFORMANCE_EPIC_KEY,
)
from oxi_mcp.side_effect_guard import may_write, record_action, resolve_execute_mode
from oxi_mcp.storage import (
    get_connection,
    ensure_schema,
    save_metrics_norm,
    save_metrics_raw,
    get_latest_metrics_norm,
    get_ticket_map_jira_key,
    upsert_ticket_map,
)
from oxi_mcp.providers.memory_jira import MemoryJiraProvider
from oxi_mcp.normalizer import MetricRow, normalize_perf_power_metrics
from oxi_mcp.top5_selector import select_top5
from oxi_mcp.dedupe import build_dedupe_key, period_canonical
from oxi_mcp.templates import summary as summary_template
from oxi_mcp.config import JIRA_PROJECT_KEY, JIRA_PERFORMANCE_EPIC_KEY
from oxi_mcp.repo import resolve_repo_path
from oxi_mcp.jira_client import (
    get_issue as jira_get_issue,
    normalize_issue_for_workflow,
    get_transitions as jira_get_transitions,
    transition_issue as jira_transition_issue,
)
from oxi_mcp.git_ops import current_branch, create_branch as git_create_branch, stage_and_commit, push as git_push, is_clean
from oxi_mcp.build_runner import get_workdir as build_get_workdir, run_build_and_tests as run_build_and_tests_impl
from oxi_mcp.github_client import create_pull_request as github_create_pr

mcp = FastMCP("Oxi MCP", version=__version__)


def _fixtures_path() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "fixtures"


def _health_check_impl(mode: str) -> dict[str, Any]:
    """Compute health_check result. mode is already resolved (offline/validate/dry-run/execute)."""
    actions: list[dict[str, Any]] = []

    # READ: config / connectivity
    record_action(
        actions,
        "READ",
        "SQLITE",
        "Check storage availability",
        {"storage": "sqlite"},
    )
    try:
        conn = get_connection()
        ensure_schema(conn)
        conn.close()
    except Exception as e:
        record_action(
            actions,
            "READ",
            "SQLITE",
            "Storage check failed",
            {"error": str(e)},
        )
        return {
            "ok": False,
            "mode": mode,
            "actions": actions,
            "error": str(e),
            "env": {"jira": has_jira_config(), "asc": has_asc_config(), "github": has_github_config()},
            "storage": "sqlite",
            "version": __version__,
        }

    out: dict[str, Any] = {
        "ok": True,
        "mode": mode,
        "actions": actions,
        "env": {
            "jira": has_jira_config(),
            "asc": has_asc_config(),
            "github": has_github_config(),
        },
        "storage": "sqlite",
        "version": __version__,
    }

    # Jira preflight: in offline use memory provider; in validate/dry-run/execute we don't call Jira API in Phase 0
    if mode == "offline":
        provider = MemoryJiraProvider()
        meta = provider.get_edit_meta_or_create_meta("FPS", "Story")
        parent_supported = "parent" in meta.get("fields", [])
        out["jira"] = {
            "parent_supported": parent_supported,
            "epic_link_field_present": False,
            "epic_key": JIRA_PERFORMANCE_EPIC_KEY,
        }
        record_action(
            actions,
            "READ",
            "JIRA",
            "Offline: stub Jira meta (no network)",
            {"parent_supported": parent_supported},
        )
    elif has_jira_config():
        try:
            from oxi_mcp.jira_client import parent_supported as jira_parent_supported
            from oxi_mcp.config import JIRA_PROJECT_KEY, JIRA_ISSUE_TYPE
            out["jira"] = {
                "parent_supported": jira_parent_supported(JIRA_PROJECT_KEY, JIRA_ISSUE_TYPE),
                "epic_link_field_present": False,
                "epic_key": JIRA_PERFORMANCE_EPIC_KEY,
            }
            record_action(actions, "READ", "JIRA", "Preflight: parent support for Story", {"parent_supported": out["jira"]["parent_supported"]})
        except Exception as e:
            out["jira"] = {"parent_supported": None, "epic_link_field_present": None, "epic_key": JIRA_PERFORMANCE_EPIC_KEY}
            record_action(actions, "READ", "JIRA", "Preflight failed", {"error": str(e)})

    return out


@mcp.tool()
def health_check(mode: str | None = None) -> dict[str, Any]:
    """
    Smoke test and setup validation. Returns mode and ordered actions[].
    In offline mode uses fixtures and in-memory providers (no network).
    """
    resolved = get_mode(mode)
    return _health_check_impl(resolved)


def _fetch_asc_impl(app_id: str, metric_type: str, mode: str) -> dict[str, Any]:
    """Implement fetch_asc_hang_rates: offline=fixture, else ASC API; persist via guard."""
    actions: list[dict[str, Any]] = []
    fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    raw_count = 0
    norm_count = 0
    raw_saved = False
    norm_saved = False

    if mode == "offline":
        record_action(actions, "READ", "ASC", "Offline: load fixture (no network)", {"source": "fixture"})
        fp = _fixtures_path() / "asc_hangrate_response.json"
        if fp.exists():
            raw_list = json.loads(fp.read_text())
        else:
            raw_list = []
        raw_count = len(raw_list)
        norm = normalize_perf_power_metrics(raw_list, app_id, fetched_at)
        norm_count = len(norm)
        record_action(actions, "WRITE_SIMULATED", "SQLITE", "Offline: would save metrics_raw", {"count": raw_count})
        record_action(actions, "WRITE_SIMULATED", "SQLITE", "Offline: would save metrics_norm", {"count": norm_count})
    else:
        record_action(actions, "READ", "ASC", f"GET perfPowerMetrics {metric_type} for app {app_id}", {})
        try:
            from oxi_mcp.asc_metrics_client import list_perf_power_metrics
            raw_list = list_perf_power_metrics(app_id, metric_type=metric_type)
        except Exception as e:
            record_action(actions, "READ", "ASC", "ASC fetch failed", {"error": str(e)})
            return {
                "mode": mode,
                "actions": actions,
                "app_id": app_id,
                "metric_type": metric_type,
                "fetched_at": fetched_at,
                "raw_count": 0,
                "norm_count": 0,
                "storage": {"raw_saved": False, "norm_saved": False},
                "error": str(e),
            }
        raw_count = len(raw_list)
        norm = normalize_perf_power_metrics(raw_list, app_id, fetched_at)
        norm_count = len(norm)
        payload_json = json.dumps(raw_list)
        if may_write(mode, "SQLITE", "metrics_raw") and may_write(mode, "SQLITE", "metrics_norm"):
            conn = get_connection()
            try:
                ensure_schema(conn)
                save_metrics_raw(conn, app_id, fetched_at, payload_json)
                raw_saved = True
                record_action(actions, "WRITE", "SQLITE", "Saved metrics_raw", {"rows": 1})
                norm_dicts = [
                    {
                        "app_id": r.app_id,
                        "period_start": r.period_start,
                        "period_end": r.period_end,
                        "hang_rate": r.hang_rate,
                        "unit": r.unit,
                        "dimensions_json": r.dimensions_json,
                        "sample_count": r.sample_count,
                        "fetched_at": r.fetched_at,
                    }
                    for r in norm
                ]
                save_metrics_norm(conn, norm_dicts)
                norm_saved = True
                record_action(actions, "WRITE", "SQLITE", "Saved metrics_norm", {"rows": norm_count})
            finally:
                conn.close()
        else:
            record_action(actions, "WRITE_SIMULATED", "SQLITE", "Would save metrics_raw", {"count": 1})
            record_action(actions, "WRITE_SIMULATED", "SQLITE", "Would save metrics_norm", {"count": norm_count})

    return {
        "mode": mode,
        "actions": actions,
        "app_id": app_id,
        "metric_type": metric_type,
        "fetched_at": fetched_at,
        "raw_count": raw_count,
        "norm_count": norm_count,
        "storage": {"raw_saved": raw_saved, "norm_saved": norm_saved},
    }


@mcp.tool()
def fetch_asc_hang_rates(
    app_id: str,
    metric_type: str = "hangRate",
    mode: str | None = None,
) -> dict[str, Any]:
    """
    Fetch hang-rate metrics from App Store Connect (or fixture in offline).
    Returns mode, actions[], app_id, metric_type, fetched_at, raw_count, norm_count, storage.
    """
    resolved = get_mode(mode)
    return _fetch_asc_impl(app_id, metric_type, resolved)


def _top5_and_create_tickets_impl(
    app_id: str,
    sample_count_threshold: int,
    dedup_mode: str,
    mode: str,
) -> dict[str, Any]:
    """Top 5 worst hang-rate slices; create or comment Jira tickets; dedupe via ticket_map."""
    actions: list[dict[str, Any]] = []
    period_start = ""
    period_end = ""
    top5_result: list[dict[str, Any]] = []
    would_create = 0
    would_comment = 0
    would_update = 0
    created: list[str] = []
    commented: list[str] = []
    updated: list[str] = []
    conn = get_connection()
    ensure_schema(conn)

    # Load metrics_norm
    if mode == "offline":
        record_action(actions, "READ", "SQLITE", "Offline: load fixture for metrics_norm", {})
        fp = _fixtures_path() / "asc_hangrate_response.json"
        raw_list = json.loads(fp.read_text()) if fp.exists() else []
        from datetime import datetime, timezone
        fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        norm_rows = normalize_perf_power_metrics(raw_list, app_id, fetched_at)
        norm_dicts = [
            {
                "app_id": r.app_id,
                "period_start": r.period_start,
                "period_end": r.period_end,
                "hang_rate": r.hang_rate,
                "unit": r.unit,
                "dimensions_json": r.dimensions_json,
                "sample_count": r.sample_count,
                "fetched_at": r.fetched_at,
            }
            for r in norm_rows
        ]
    else:
        record_action(actions, "READ", "SQLITE", "Read metrics_norm for app", {"app_id": app_id})
        norm_dicts = get_latest_metrics_norm(conn, app_id)

    if not norm_dicts:
        return {
            "mode": mode,
            "actions": actions,
            "app_id": app_id,
            "period": {"start": period_start, "end": period_end},
            "top5": [],
            "summary": {"would_create": 0, "would_comment": 0, "would_update": 0, "created": [], "commented": [], "updated": []},
        }
    top5 = select_top5(norm_dicts, sample_count_threshold=sample_count_threshold)
    if top5:
        period_start = top5[0].get("period_start", "")
        period_end = top5[0].get("period_end", "")
    jira_can_write = may_write(mode, "JIRA") and (mode != "offline")
    ticket_map_can_write = may_write(mode, "SQLITE", "ticket_map")

    for rank, row in enumerate(top5, 1):
        period_can = period_canonical(row["period_start"], row["period_end"])
        dims = row.get("dimensions") or {}
        dedupe_key = build_dedupe_key(
            JIRA_PROJECT_KEY,
            JIRA_PERFORMANCE_EPIC_KEY,
            app_id,
            period_can,
            dims.get("appVersion"),
            dims.get("osVersion"),
            dims.get("deviceModel"),
            dims.get("territory"),
        )
        hang_rate = row["hang_rate"]
        summary_text = summary_template(
            hang_rate,
            period_can,
            dims.get("appVersion", "N/A"),
            dims.get("osVersion", "N/A"),
            dims.get("deviceModel", "N/A"),
        )
        existing_key = get_ticket_map_jira_key(conn, dedupe_key) if not mode == "offline" else None
        if mode == "offline":
            mem_jira = MemoryJiraProvider()
            stub_key = mem_jira.create_issue({"fields": {"summary": summary_text}})["key"]
            record_action(actions, "WRITE_SIMULATED", "JIRA", "Offline: would create ticket", {"key": stub_key, "dedupe_key": dedupe_key})
            would_create += 1
            top5_result.append({
                "rank": rank,
                "dedupe_key": dedupe_key,
                "hang_rate": hang_rate,
                "unit": row.get("unit", "PERCENT"),
                "sample_count": row.get("sample_count"),
                "dimensions": dims,
                "jira": {"action": "created", "key": stub_key},
            })
            continue
        if existing_key:
            if jira_can_write and dedup_mode == "comment":
                try:
                    from oxi_mcp.jira_client import add_comment
                    add_comment(existing_key, f"Latest: {hang_rate}% in {period_can}; sample_count={row.get('sample_count')}")
                    commented.append(existing_key)
                    record_action(actions, "WRITE", "JIRA", "Commented on existing ticket", {"key": existing_key})
                except Exception as e:
                    record_action(actions, "WRITE_SIMULATED", "JIRA", "Would comment (create failed)", {"error": str(e)})
                    would_comment += 1
            else:
                record_action(actions, "WRITE_SIMULATED", "JIRA", "Would comment on existing", {"key": existing_key})
                would_comment += 1
            if ticket_map_can_write:
                from datetime import datetime, timezone
                upsert_ticket_map(conn, dedupe_key, existing_key, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), hang_rate, period_can)
            top5_result.append({
                "rank": rank,
                "dedupe_key": dedupe_key,
                "hang_rate": hang_rate,
                "unit": row.get("unit", "PERCENT"),
                "sample_count": row.get("sample_count"),
                "dimensions": dims,
                "jira": {"action": "commented", "key": existing_key},
            })
        else:
            if jira_can_write:
                try:
                    from oxi_mcp.jira_client import build_hang_rate_fields, create_issue
                    fields = build_hang_rate_fields(summary_text, dedupe_key, hang_rate, row.get("sample_count"), period_can)
                    created_resp = create_issue(fields)
                    new_key = created_resp.get("key", "")
                    created.append(new_key)
                    record_action(actions, "WRITE", "JIRA", "Created ticket", {"key": new_key})
                    if ticket_map_can_write:
                        from datetime import datetime, timezone
                        upsert_ticket_map(conn, dedupe_key, new_key, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), hang_rate, period_can)
                    top5_result.append({
                        "rank": rank,
                        "dedupe_key": dedupe_key,
                        "hang_rate": hang_rate,
                        "unit": row.get("unit", "PERCENT"),
                        "sample_count": row.get("sample_count"),
                        "dimensions": dims,
                        "jira": {"action": "created", "key": new_key},
                    })
                except Exception as e:
                    record_action(actions, "WRITE_SIMULATED", "JIRA", "Would create ticket", {"dedupe_key": dedupe_key, "error": str(e)})
                    would_create += 1
                    top5_result.append({
                        "rank": rank,
                        "dedupe_key": dedupe_key,
                        "hang_rate": hang_rate,
                        "unit": row.get("unit", "PERCENT"),
                        "sample_count": row.get("sample_count"),
                        "dimensions": dims,
                        "jira": {"action": "create_failed", "key": None},
                    })
            else:
                record_action(actions, "WRITE_SIMULATED", "JIRA", "Would create ticket", {"dedupe_key": dedupe_key})
                would_create += 1
                top5_result.append({
                    "rank": rank,
                    "dedupe_key": dedupe_key,
                    "hang_rate": hang_rate,
                    "unit": row.get("unit", "PERCENT"),
                    "sample_count": row.get("sample_count"),
                    "dimensions": dims,
                    "jira": {"action": "would_create", "key": None},
                })
    conn.close()
    summary_obj: dict[str, Any] = {}
    if mode in ("offline", "validate", "dry-run"):
        summary_obj = {"would_create": would_create, "would_comment": would_comment, "would_update": would_update}
    else:
        summary_obj = {"created": created, "commented": commented, "updated": updated}
    return {
        "mode": mode,
        "actions": actions,
        "app_id": app_id,
        "period": {"start": period_start, "end": period_end},
        "top5": top5_result,
        "summary": summary_obj,
    }


@mcp.tool()
def top5_hang_rates_and_create_tickets(
    app_id: str,
    sample_count_threshold: int = 200,
    dedup_mode: str = "comment",
    mode: str | None = None,
) -> dict[str, Any]:
    """
    Compute Top 5 worst hang-rate slices; create or comment Jira tickets (or simulate).
    Returns mode, actions[], app_id, period, top5, summary (would_* or created/commented/updated).
    """
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    return _top5_and_create_tickets_impl(app_id, sample_count_threshold, dedup_mode, effective)


@mcp.tool()
def run_hangrate_pipeline(
    app_id: str,
    mode: str | None = None,
) -> dict[str, Any]:
    """
    Run fetch_asc_hang_rates then top5_hang_rates_and_create_tickets.
    Returns mode, actions[] (aggregated), app_id, fetch, tickets summary.
    """
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    fetch_result = _fetch_asc_impl(app_id, "hangRate", effective)
    tickets_result = _top5_and_create_tickets_impl(app_id, 200, "comment", effective)
    all_actions = fetch_result.get("actions", []) + tickets_result.get("actions", [])
    summary_obj = tickets_result.get("summary", {})
    return {
        "mode": effective,
        "actions": all_actions,
        "app_id": app_id,
        "fetch": {"ok": fetch_result.get("norm_count", 0) >= 0},
        "tickets": {
            "created": summary_obj.get("created", []),
            "commented": summary_obj.get("commented", []),
            "updated": summary_obj.get("updated", []),
            "would_create": summary_obj.get("would_create", 0),
            "would_comment": summary_obj.get("would_comment", 0),
            "would_update": summary_obj.get("would_update", 0),
        },
    }


# --- Phase 3: Agent 3 workflow tools ---


@mcp.tool()
def get_jira_ticket(ticket_key: str, mode: str | None = None) -> dict[str, Any]:
    """
    Fetch Jira issue and return normalized model: id, title, description, acceptanceCriteria, status, suggested_branch_name.
    In offline mode uses in-memory stub.
    """
    resolved = get_mode(mode)
    actions: list[dict[str, Any]] = []
    record_action(actions, "READ", "JIRA", f"Get issue {ticket_key}", {})
    if resolved == "offline":
        provider = MemoryJiraProvider()
        raw = provider.get_issue(ticket_key)
    else:
        raw = jira_get_issue(ticket_key)
    ticket = normalize_issue_for_workflow(raw, ticket_key)
    return {"mode": resolved, "actions": actions, "ticket": ticket}


@mcp.tool()
def analyze_repository(ticket_key: str, repo_path: str | None = None, mode: str | None = None) -> dict[str, Any]:
    """
    Resolve repo; parse ticket; search for relevant paths and tests. Output: fix plan (impacted files, related tests, suggestion).
    """
    resolved = get_mode(mode)
    actions: list[dict[str, Any]] = []
    root = resolve_repo_path(repo_path)
    record_action(actions, "READ", "GIT", "Resolve repo path", {"repo_root": str(root)})
    # Minimal fix plan: list top-level dirs and suggest based on ticket title
    import os
    impacted: list[str] = []
    related_tests: list[str] = []
    if root.exists():
        for name in os.listdir(root)[:20]:
            p = root / name
            if p.is_file() and (name.endswith(".py") or name.endswith(".swift") or name.endswith(".m")):
                impacted.append(name)
            if "test" in name.lower() or "spec" in name.lower():
                related_tests.append(name)
    return {
        "mode": resolved,
        "actions": actions,
        "ticket_key": ticket_key,
        "repo_root": str(root),
        "fix_plan": {
            "impacted_files": impacted[:10],
            "related_tests": related_tests[:10],
            "suggestion": "Review ticket description and acceptance criteria; apply fix then run build/tests.",
        },
    }


@mcp.tool()
def create_branch(
    ticket_key: str,
    branch_name: str | None = None,
    repo_path: str | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    """
    Create and checkout feature branch. Naming: feature/{ticketKey}-{slug}. Refuse if current branch is default.
    """
    resolved = get_mode(mode)
    actions: list[dict[str, Any]] = []
    root = resolve_repo_path(repo_path)
    record_action(actions, "READ", "GIT", "Resolve repo", {"repo_root": str(root)})
    if resolved == "offline":
        record_action(actions, "WRITE_SIMULATED", "GIT", "Offline: would create branch", {"branch": branch_name or f"feature/{ticket_key}"})
        return {"mode": resolved, "actions": actions, "branch": branch_name or f"feature/{ticket_key}", "created": False}
    if not may_write(resolved, "GIT"):
        record_action(actions, "WRITE_SIMULATED", "GIT", "Would create branch", {"branch": branch_name})
        return {"mode": resolved, "actions": actions, "branch": branch_name or f"feature/{ticket_key}", "created": False}
    name = branch_name or f"feature/{ticket_key}"
    try:
        current = current_branch(root)
        if current in ("main", "master") and is_clean(root):
            git_create_branch(root, name, from_branch=current)
            record_action(actions, "WRITE", "GIT", "Created branch", {"branch": name})
            return {"mode": resolved, "actions": actions, "branch": name, "created": True}
    except Exception as e:
        record_action(actions, "WRITE_SIMULATED", "GIT", "Create branch failed", {"error": str(e)})
    return {"mode": resolved, "actions": actions, "branch": name, "created": False}


def _apply_patch_to_tree(repo_path: Path, patch_content: str) -> tuple[bool, list[str], str]:
    """Apply unified diff to repo. Returns (success, changed_files, stderr)."""
    import subprocess
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", suffix=".patch", delete=False) as f:
        f.write(patch_content)
        path = f.name
    try:
        r = subprocess.run(
            ["patch", "-p0", "--forward", "-i", path],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if r.returncode != 0 and "with fuzz" not in (r.stderr or ""):
            return False, [], r.stderr or r.stdout or ""
        # List changed files from patch
        changed: list[str] = []
        for line in patch_content.splitlines():
            if line.startswith("--- ") or line.startswith("+++ "):
                fname = line[4:].strip().split("\t")[0]
                if fname and fname != "/dev/null":
                    if fname.startswith("a/") or fname.startswith("b/"):
                        fname = fname[2:]
                    if fname not in changed:
                        changed.append(fname)
        return True, changed, ""
    finally:
        Path(path).unlink(missing_ok=True)


@mcp.tool()
def apply_fix(ticket_key: str, repo_path: str | None = None, mode: str | None = None) -> dict[str, Any]:
    """
    Read Jira + repo; generate patch preview. In validate/dry-run no file changes; in execute may apply when EXECUTION_APPROVED.
    Returns mode, actions[], detail with changed_files, diff_stat, patch_preview, applied.
    """
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    actions: list[dict[str, Any]] = []
    root = resolve_repo_path(repo_path)
    record_action(actions, "READ", "JIRA", f"Read ticket {ticket_key}", {})
    record_action(actions, "READ", "GIT", "Read repo for fix context", {"repo_root": str(root)})
    patch_preview = "# Placeholder: apply_fix does not generate code; use apply_patch with agent-supplied patch.\n"
    if not may_write(effective, "GIT"):
        record_action(actions, "WRITE_SIMULATED", "GIT", "Would apply fix (no file changes)", {"changed_files": [], "patch_preview": patch_preview, "applied": False})
        return {"mode": effective, "actions": actions, "ticket_key": ticket_key, "detail": {"changed_files": [], "diff_stat": {}, "patch_preview": patch_preview, "applied": False}}
    record_action(actions, "WRITE_SIMULATED", "GIT", "Fix not auto-generated; use apply_patch", {"patch_preview": patch_preview, "applied": False})
    return {"mode": effective, "actions": actions, "ticket_key": ticket_key, "detail": {"changed_files": [], "diff_stat": {}, "patch_preview": patch_preview, "applied": False}}


@mcp.tool()
def apply_patch(repo_path: str, patch: str, mode: str | None = None) -> dict[str, Any]:
    """
    Apply unified diff to repo. validate/dry-run: validate only, no write. execute: apply when EXECUTION_APPROVED.
    """
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    actions: list[dict[str, Any]] = []
    root = resolve_repo_path(repo_path)
    record_action(actions, "READ", "GIT", "Validate patch target", {"repo_root": str(root)})
    if not may_write(effective, "GIT"):
        # Dry-run: try apply in temp or just parse patch for changed_files
        changed: list[str] = []
        for line in patch.splitlines():
            if line.startswith("--- ") or line.startswith("+++ "):
                fname = line[4:].strip().split("\t")[0]
                if fname and fname != "/dev/null":
                    if fname.startswith("a/") or fname.startswith("b/"):
                        fname = fname[2:]
                    if fname not in changed:
                        changed.append(fname)
        record_action(actions, "WRITE_SIMULATED", "GIT", "Would apply patch", {"changed_files": changed, "patch_preview": patch[:500], "applied": False})
        return {"mode": effective, "actions": actions, "detail": {"changed_files": changed, "diff_stat": {"files": len(changed)}, "patch_preview": patch[:500], "applied": False}}
    success, changed, err = _apply_patch_to_tree(root, patch)
    if success:
        record_action(actions, "WRITE", "GIT", "Applied patch", {"changed_files": changed, "applied": True})
        return {"mode": effective, "actions": actions, "detail": {"changed_files": changed, "diff_stat": {"files": len(changed)}, "patch_preview": patch[:500], "applied": True}}
    record_action(actions, "WRITE_SIMULATED", "GIT", "Patch apply failed", {"error": err, "applied": False})
    return {"mode": effective, "actions": actions, "detail": {"changed_files": [], "diff_stat": {}, "patch_preview": patch[:500], "applied": False, "error": err}}


@mcp.tool()
def run_build_and_tests(repo_path: str | None = None, mode: str | None = None) -> dict[str, Any]:
    """Run build and test commands in repo workdir. Returns success, logs."""
    resolved = get_mode(mode)
    actions: list[dict[str, Any]] = []
    workdir = build_get_workdir(repo_path)
    record_action(actions, "READ", "GIT", "Run build/tests in workdir", {"workdir": str(workdir)})
    success, stdout, stderr = run_build_and_tests_impl(workdir)
    return {"mode": resolved, "actions": actions, "success": success, "stdout": stdout, "stderr": stderr, "logs": stdout + "\n" + stderr}


@mcp.tool()
def commit_changes(
    ticket_key: str,
    message: str | None = None,
    repo_path: str | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    """Stage and commit changes. Only when EXECUTION_APPROVED in execute; else WRITE_SIMULATED."""
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    actions: list[dict[str, Any]] = []
    root = resolve_repo_path(repo_path)
    record_action(actions, "READ", "GIT", "Prepare commit", {"repo_root": str(root)})
    commit_message = message or f"[{ticket_key}] Fix"
    if not may_write(effective, "GIT"):
        record_action(actions, "WRITE_SIMULATED", "GIT", "Would commit", {"message": commit_message})
        return {"mode": effective, "actions": actions, "commit_hash": None, "committed": False}
    try:
        commit_hash = stage_and_commit(root, commit_message)
        record_action(actions, "WRITE", "GIT", "Committed", {"commit_hash": commit_hash})
        return {"mode": effective, "actions": actions, "commit_hash": commit_hash, "committed": True}
    except Exception as e:
        record_action(actions, "WRITE_SIMULATED", "GIT", "Commit failed", {"error": str(e)})
        return {"mode": effective, "actions": actions, "commit_hash": None, "committed": False}


@mcp.tool()
def push_and_create_pull_request(
    ticket_key: str,
    title: str | None = None,
    branch: str | None = None,
    repo_path: str | None = None,
    validation_summary: str | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    """
    Push branch and create GitHub PR. Committed changes must already exist. Never push to default branch.
    """
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    actions: list[dict[str, Any]] = []
    root = resolve_repo_path(repo_path)
    if effective == "offline":
        record_action(actions, "WRITE_SIMULATED", "GIT", "Offline: would push", {"branch": branch or "feature/xxx"})
        record_action(actions, "WRITE_SIMULATED", "GITHUB", "Offline: would create PR", {})
        return {"mode": effective, "actions": actions, "pr_url": None, "pr_number": None, "pushed": False}
    try:
        current_br = current_branch(root) if root.exists() else "main"
    except Exception:
        current_br = "main"
    branch_name = branch or current_br
    if branch_name in ("main", "master"):
        record_action(actions, "WRITE_SIMULATED", "GITHUB", "Refuse push to default branch", {})
        return {"mode": effective, "actions": actions, "pr_url": None, "pr_number": None, "pushed": False}
    record_action(actions, "READ", "GIT", "Push branch", {"branch": branch_name})
    if not may_write(effective, "GIT"):
        record_action(actions, "WRITE_SIMULATED", "GIT", "Would push", {"branch": branch_name})
        record_action(actions, "WRITE_SIMULATED", "GITHUB", "Would create PR", {"title": title or f"[{ticket_key}]"})
        return {"mode": effective, "actions": actions, "pr_url": None, "pr_number": None, "pushed": False}
    try:
        git_push(root, "origin", branch_name)
        record_action(actions, "WRITE", "GIT", "Pushed branch", {"branch": branch_name})
    except Exception as e:
        record_action(actions, "WRITE_SIMULATED", "GIT", "Push failed", {"error": str(e)})
        return {"mode": effective, "actions": actions, "pr_url": None, "pr_number": None, "pushed": False}
    if not may_write(effective, "GITHUB"):
        return {"mode": effective, "actions": actions, "pr_url": None, "pr_number": None, "pushed": True}
    try:
        body = validation_summary or f"Fixes {ticket_key}. Build/test results: (see run_build_and_tests output)."
        pr = github_create_pr(title=title or f"[{ticket_key}]", body=body, head=branch_name)
        record_action(actions, "WRITE", "GITHUB", "Created PR", {"url": pr.get("url"), "number": pr.get("number")})
        return {"mode": effective, "actions": actions, "pr_url": pr.get("url"), "pr_number": pr.get("number"), "pushed": True}
    except Exception as e:
        record_action(actions, "WRITE_SIMULATED", "GITHUB", "Create PR failed", {"error": str(e)})
        return {"mode": effective, "actions": actions, "pr_url": None, "pr_number": None, "pushed": True}


@mcp.tool()
def transition_jira_ticket(
    ticket_key: str,
    target_status: str = "Expected Approach",
    mode: str | None = None,
) -> dict[str, Any]:
    """Get transitions for issue; find by name (case-insensitive); POST transition."""
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    actions: list[dict[str, Any]] = []
    record_action(actions, "READ", "JIRA", f"Get transitions for {ticket_key}", {})
    if resolved == "offline":
        record_action(actions, "WRITE_SIMULATED", "JIRA", "Offline: would transition", {"target_status": target_status})
        return {"mode": effective, "actions": actions, "transitioned": False, "target_status": target_status}
    if not may_write(effective, "JIRA"):
        record_action(actions, "WRITE_SIMULATED", "JIRA", "Would transition", {"target_status": target_status})
        return {"mode": effective, "actions": actions, "transitioned": False, "target_status": target_status}
    try:
        transitions = jira_get_transitions(ticket_key)
        tid = None
        for t in transitions:
            if (t.get("name") or "").lower() == target_status.lower():
                tid = t.get("id")
                break
        if not tid:
            record_action(actions, "WRITE_SIMULATED", "JIRA", "Target transition not found", {"target_status": target_status})
            return {"mode": effective, "actions": actions, "transitioned": False, "target_status": target_status}
        jira_transition_issue(ticket_key, tid)
        record_action(actions, "WRITE", "JIRA", "Transitioned", {"target_status": target_status})
        return {"mode": effective, "actions": actions, "transitioned": True, "target_status": target_status}
    except Exception as e:
        record_action(actions, "WRITE_SIMULATED", "JIRA", "Transition failed", {"error": str(e)})
        return {"mode": effective, "actions": actions, "transitioned": False, "target_status": target_status}


@mcp.tool()
def run_ticket_workflow(ticket_key: str, mode: str | None = None) -> dict[str, Any]:
    """
    Run full Agent 3 workflow: get_jira_ticket → analyze_repository → create_branch → apply_fix → run_build_and_tests → commit_changes → push_and_create_pull_request → transition_jira_ticket.
    Stops on apply_fix/build failure; never pushes to default branch.
    """
    resolved = get_mode(mode)
    try:
        effective, _ = resolve_execute_mode(resolved)
    except ValueError:
        effective = "dry-run"
    all_actions: list[dict[str, Any]] = []
    ticket_data: dict[str, Any] = {}
    branch_name: str | None = None
    pr_url: str | None = None
    jira_status: str | None = None
    build_status: str | None = None

    r1 = get_jira_ticket(ticket_key, mode=effective)
    all_actions.extend(r1.get("actions", []))
    ticket_data = r1.get("ticket", {})

    r2 = analyze_repository(ticket_key, mode=effective)
    all_actions.extend(r2.get("actions", []))

    r3 = create_branch(ticket_key, branch_name=ticket_data.get("suggested_branch_name"), mode=effective)
    all_actions.extend(r3.get("actions", []))
    branch_name = r3.get("branch")

    r4 = apply_fix(ticket_key, mode=effective)
    all_actions.extend(r4.get("actions", []))
    if not r4.get("detail", {}).get("applied") and effective == "execute":
        return {"mode": effective, "actions": all_actions, "ticket": ticket_data, "branch": branch_name, "pr_url": pr_url, "jira_status": jira_status, "build_status": "skipped (no fix applied)", "stopped_at": "apply_fix"}

    r5 = run_build_and_tests(mode=effective)
    all_actions.extend(r5.get("actions", []))
    build_status = "ok" if r5.get("success") else "failed"
    if not r5.get("success"):
        return {"mode": effective, "actions": all_actions, "ticket": ticket_data, "branch": branch_name, "pr_url": pr_url, "jira_status": jira_status, "build_status": build_status, "stopped_at": "run_build_and_tests"}

    r6 = commit_changes(ticket_key, mode=effective)
    all_actions.extend(r6.get("actions", []))

    r7 = push_and_create_pull_request(ticket_key, title=ticket_data.get("title"), branch=branch_name, validation_summary=r5.get("logs"), mode=effective)
    all_actions.extend(r7.get("actions", []))
    pr_url = r7.get("pr_url")

    r8 = transition_jira_ticket(ticket_key, target_status="Expected Approach", mode=effective)
    all_actions.extend(r8.get("actions", []))
    jira_status = r8.get("target_status") if r8.get("transitioned") else None

    return {"mode": effective, "actions": all_actions, "ticket": ticket_data, "branch": branch_name, "pr_url": pr_url, "jira_status": jira_status, "build_status": build_status}


if __name__ == "__main__":
    mcp.run()
