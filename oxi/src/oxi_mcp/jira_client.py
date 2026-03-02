"""Jira REST client: create/comment hang-rate issues; parent for epic; dedupe via ticket_map + JQL fallback."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from oxi_mcp.config import (
    JIRA_BASE_URL,
    JIRA_EMAIL,
    JIRA_API_TOKEN,
    JIRA_PROJECT_KEY,
    JIRA_PERFORMANCE_EPIC_KEY,
    JIRA_ISSUE_TYPE,
    DEDUP_MODE,
    JIRA_PRIORITY_MAP,
)
from oxi_mcp.templates import summary, description_adf

# Severity rubric: hang_rate -> P1/P2/P3/P4
def _priority_for_hang_rate(hang_rate: float) -> str:
    if hang_rate >= 2.0:
        return "P1"
    if hang_rate >= 1.0:
        return "P2"
    if hang_rate >= 0.5:
        return "P3"
    return "P4"


def _priority_name(level: str) -> str:
    """Map P1/P2/P3/P4 to instance-specific name. Default Medium if mapping fails."""
    if JIRA_PRIORITY_MAP:
        try:
            m = json.loads(JIRA_PRIORITY_MAP)
            return m.get(level) or "Medium"
        except (json.JSONDecodeError, TypeError):
            pass
    return {"P1": "Highest", "P2": "High", "P3": "Medium", "P4": "Low"}.get(level, "Medium")


def _auth_headers() -> dict[str, str]:
    import base64
    raw = f"{JIRA_EMAIL}:{JIRA_API_TOKEN}"
    b64 = base64.b64encode(raw.encode()).decode()
    return {"Authorization": f"Basic {b64}", "Content-Type": "application/json", "Accept": "application/json"}


def get_create_meta(project_key: str, issue_type: str) -> dict[str, Any]:
    """GET create metadata for project + issue type. Returns fields (including parent if supported)."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/createmeta"
    params = {"projectKeys": project_key, "expand": "projects.issuetypes.fields"}
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url, params=params, headers=_auth_headers())
        r.raise_for_status()
        data = r.json()
    projects = data.get("projects") or []
    for p in projects:
        if p.get("key") != project_key:
            continue
        for it in p.get("issuetypes") or []:
            if it.get("name") == issue_type:
                return {"fields": it.get("fields") or {}}
    return {"fields": {}}


def parent_supported(project_key: str, issue_type: str) -> bool:
    """True if create meta includes settable parent field."""
    meta = get_create_meta(project_key, issue_type)
    fields = meta.get("fields") or {}
    return "parent" in fields


def find_issue_by_dedupe_key(epic_key: str, dedupe_key: str) -> str | None:
    """JQL: parent = epic AND text ~ dedupe_key. Return issue key or None."""
    jql = f'parent = "{epic_key}" AND text ~ "{dedupe_key.replace(chr(34), chr(92)+chr(34))}"'
    url = f"{JIRA_BASE_URL}/rest/api/3/search"
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url, params={"jql": jql, "maxResults": 1, "fields": ["key"]}, headers=_auth_headers())
        r.raise_for_status()
        data = r.json()
    issues = data.get("issues") or []
    if issues:
        return issues[0].get("key")
    return None


def create_issue(fields: dict[str, Any]) -> dict[str, Any]:
    """POST /rest/api/3/issue. Returns created issue key in body."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue"
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, json={"fields": fields}, headers=_auth_headers())
        r.raise_for_status()
        return r.json()


def add_comment(issue_key: str, body: str) -> None:
    """POST /rest/api/3/issue/{key}/comment. Body can be ADF or plain (Jira Cloud often accepts ADF)."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/{issue_key}/comment"
    payload = {"body": {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": body}]}]}}
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, json=payload, headers=_auth_headers())
        r.raise_for_status()


def get_issue(issue_key: str) -> dict[str, Any]:
    """GET /rest/api/3/issue/{key}. Returns raw issue with fields."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/{issue_key}"
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url, params={"fields": "summary,description,status,issuetype"}, headers=_auth_headers())
        r.raise_for_status()
        return r.json()


def _adf_to_plain(node: Any) -> str:
    """Recursively extract plain text from ADF node."""
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        return "".join(_adf_to_plain(c) for c in node.get("content", []))
    if isinstance(node, list):
        return "".join(_adf_to_plain(c) for c in node)
    return ""


def normalize_issue_for_workflow(raw: dict[str, Any], ticket_key: str) -> dict[str, Any]:
    """Return normalized model: id, title, description, acceptanceCriteria, status, suggested_branch_name."""
    fields = raw.get("fields") or {}
    summary_text = fields.get("summary") or ticket_key
    desc = fields.get("description")
    description_plain = _adf_to_plain(desc) if desc else ""
    status = (fields.get("status") or {}).get("name") or "Unknown"
    # suggested_branch_name: feature/{key}-{slug-from-summary}
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", summary_text).strip("-").lower()[:50]
    suggested_branch_name = f"feature/{ticket_key}-{slug}" if slug else f"feature/{ticket_key}"
    return {
        "id": raw.get("key") or ticket_key,
        "title": summary_text,
        "description": description_plain,
        "acceptanceCriteria": description_plain,  # Jira often has separate field; reuse description if not
        "status": status,
        "suggested_branch_name": suggested_branch_name,
    }


def get_transitions(issue_key: str) -> list[dict[str, Any]]:
    """GET /rest/api/3/issue/{key}/transitions."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/{issue_key}/transitions"
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url, headers=_auth_headers())
        r.raise_for_status()
        data = r.json()
    return data.get("transitions") or []


def transition_issue(issue_key: str, transition_id: str) -> None:
    """POST /rest/api/3/issue/{key}/transitions."""
    url = f"{JIRA_BASE_URL}/rest/api/3/issue/{issue_key}/transitions"
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, json={"transition": {"id": transition_id}}, headers=_auth_headers())
        r.raise_for_status()


def build_hang_rate_fields(
    summary_text: str,
    dedupe_key: str,
    hang_rate: float,
    sample_count: int | None,
    period: str,
) -> dict[str, Any]:
    """Build fields for create issue: project, issuetype, summary, description (ADF), parent, labels, priority."""
    fields: dict[str, Any] = {
        "project": {"key": JIRA_PROJECT_KEY},
        "issuetype": {"name": JIRA_ISSUE_TYPE},
        "summary": summary_text,
        "description": description_adf(dedupe_key),
        "parent": {"key": JIRA_PERFORMANCE_EPIC_KEY},
        "labels": ["hang-rate", "appstoreconnect", "performance", "telemetry"],
        "priority": {"name": _priority_name(_priority_for_hang_rate(hang_rate))},
    }
    return fields
