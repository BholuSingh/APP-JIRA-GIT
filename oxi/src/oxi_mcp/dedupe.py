"""Canonical dedupe key: hangrate:{jiraProject}:{epicKey}:{appId}:{period}:{appVersion}:{osVersion}:{deviceModel}:{territoryOrNA}."""

from __future__ import annotations


def build_dedupe_key(
    jira_project: str,
    epic_key: str,
    app_id: str,
    period: str,
    app_version: str,
    os_version: str,
    device_model: str,
    territory: str | None,
) -> str:
    """Build canonical dedupe key. Missing values → __NA__; territory → uppercase (US, IN, GB)."""
    app_version = (app_version or "").strip() or "__NA__"
    os_version = (os_version or "").strip() or "__NA__"
    device_model = (device_model or "").strip() or "__NA__"
    territory = (territory or "").strip().upper() or "__NA__"
    if territory != "__NA__":
        territory = territory.upper()
    return (
        f"hangrate:{jira_project}:{epic_key}:{app_id}:{period}:"
        f"{app_version}:{os_version}:{device_model}:{territory}"
    )


def period_canonical(start: str, end: str) -> str:
    """Canonical period string: YYYY-MM-DD..YYYY-MM-DD."""
    return f"{start}..{end}"
