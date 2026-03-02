"""Jira ticket templates for hang-rate issues: summary, description (ADF), acceptance criteria."""

from __future__ import annotations


def summary(hang_rate: float, period: str, app_version: str, os_version: str, device_model: str) -> str:
    """Ticket summary: [iOS][Hang Rate] {hangRate}% in {period} — {appVersion} / {osVersion} / {deviceModel}."""
    return f"[iOS][Hang Rate] {hang_rate}% in {period} — {app_version} / {os_version} / {device_model}"


def description_adf(dedupe_key: str, source_text: str = "Source: App Store Connect perfPowerMetrics (hangRate)") -> dict:
    """ADF document: paragraph + code block with dedupe_key."""
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": source_text}],
            },
            {
                "type": "codeBlock",
                "attrs": {"language": "text"},
                "content": [{"type": "text", "text": f"dedupe_key: {dedupe_key}"}],
            },
        ],
    }


def acceptance_criteria() -> str:
    """Standard acceptance criteria for hang-rate tickets."""
    return (
        "- Identify suspected hang causes for this slice\n"
        "- Add/verify instrumentation (MetricKit + internal telemetry)\n"
        "- Fix + validate by reduced hang rate in subsequent ASC periods and/or improved internal hang signals"
    )
