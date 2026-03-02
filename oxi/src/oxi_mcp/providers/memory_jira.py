"""In-memory Jira provider for offline mode. No HTTP calls."""

from __future__ import annotations

from typing import Any


class MemoryJiraProvider:
    """Stub Jira provider: returns deterministic data, records intended operations in actions."""

    def __init__(self) -> None:
        self._issues: dict[str, dict[str, Any]] = {}
        self._epic_key = "FPS-730"
        self._parent_supported = True

    def get_edit_meta_or_create_meta(self, project_key: str, issue_type: str) -> dict[str, Any]:
        """Return stub create/edit meta; parent field present when parent_supported."""
        fields: list[str] = ["project", "summary", "issuetype", "description", "labels"]
        if self._parent_supported:
            fields.append("parent")
        return {"fields": fields}

    def create_issue(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Stub: record would-create, return deterministic key. No HTTP."""
        key = f"FPS-{len(self._issues) + 1}"
        self._issues[key] = payload
        return {"key": key}

    def get_issue(self, issue_key: str) -> dict[str, Any]:
        """Stub: return stored issue or default stub. No HTTP."""
        if issue_key in self._issues:
            payload = self._issues[issue_key]
            fields = payload.get("fields", payload)
            return {
                "key": issue_key,
                "fields": {
                    "summary": fields.get("summary", f"Stub {issue_key}"),
                    "description": fields.get("description") or {"type": "doc", "content": []},
                    "status": {"name": "To Do"},
                    "issuetype": {"name": "Story"},
                },
            }
        return {
            "key": issue_key,
            "fields": {
                "summary": f"Stub ticket {issue_key}",
                "description": {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Stub description"}]}]},
                "status": {"name": "To Do"},
                "issuetype": {"name": "Story"},
            },
        }

    def add_comment(self, issue_key: str, body: str) -> None:
        """Stub: no-op. No HTTP."""
        pass

    def transition(self, issue_key: str, transition_id: str) -> None:
        """Stub: no-op. No HTTP."""
        pass
