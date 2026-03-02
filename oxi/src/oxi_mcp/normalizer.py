"""Normalize App Store Connect perfPowerMetrics response into canonical MetricRow list."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass
class MetricRow:
    """Canonical normalized row for one metric slice."""

    app_id: str
    period_start: str
    period_end: str
    hang_rate: float
    unit: str
    dimensions_json: str | None
    sample_count: int | None
    fetched_at: str


def _get(obj: dict, *keys: str, default: Any = None) -> Any:
    """Get nested key or attribute; try data.attributes.X or data.X."""
    for key in keys:
        if isinstance(obj, dict) and key in obj:
            return obj[key]
        if hasattr(obj, "get") and callable(obj.get):
            return obj.get(key, default)
    return default


def _dimensions_from_metric(metric: dict[str, Any]) -> dict[str, Any]:
    """Extract dimensions (appVersion, osVersion, deviceModel, territory, etc.) from metric."""
    attrs = metric.get("attributes") or metric
    dims: dict[str, Any] = {}
    for k in ("appVersion", "osVersion", "deviceModel", "territory", "platform", "deviceType"):
        v = attrs.get(k)
        if v is not None:
            dims[k] = v
    # Preserve any other keys we don't know
    for k, v in attrs.items():
        if k not in dims and k not in ("value", "unit", "period", "dateRange", "metricType"):
            dims[k] = v
    return dims


def _period_from_metric(metric: dict[str, Any]) -> tuple[str, str]:
    """Return (period_start, period_end) from metric. Default to single-day placeholders if missing."""
    attrs = metric.get("attributes") or metric
    period = attrs.get("period")
    # Single string like "2026-02-22..2026-02-28"
    if isinstance(period, str) and ".." in period:
        a, b = period.split("..", 1)
        return (a.strip(), b.strip())
    date_range = attrs.get("dateRange") or attrs.get("date range")
    if isinstance(date_range, dict):
        start = date_range.get("start") or date_range.get("startDate") or ""
        end = date_range.get("end") or date_range.get("endDate") or ""
        if start and end:
            return (str(start), str(end))
    if isinstance(period, dict):
        start = period.get("start") or period.get("startDate") or ""
        end = period.get("end") or period.get("endDate") or ""
        if start and end:
            return (str(start), str(end))
    return ("", "")


def normalize_perf_power_metrics(
    raw_json: list[dict[str, Any]],
    app_id: str,
    fetched_at: str,
) -> list[MetricRow]:
    """
    Convert raw API response list into canonical MetricRow list.
    Defensive: do not assume sampleCount exists; store unknown dimensions in dimensions_json.
    """
    rows: list[MetricRow] = []
    for item in raw_json or []:
        attrs = item.get("attributes") or item
        value = attrs.get("value")
        if value is None:
            continue
        try:
            hang_rate = float(value)
        except (TypeError, ValueError):
            continue
        unit = str(attrs.get("unit") or "PERCENT")
        period_start, period_end = _period_from_metric(item)
        dims = _dimensions_from_metric(item)
        sample_count = None
        if "sampleCount" in attrs:
            try:
                sample_count = int(attrs["sampleCount"])
            except (TypeError, ValueError):
                pass
        if "sample_count" in attrs:
            try:
                sample_count = int(attrs["sample_count"])
            except (TypeError, ValueError):
                pass
        dimensions_json = json.dumps(dims) if dims else None
        rows.append(
            MetricRow(
                app_id=app_id,
                period_start=period_start or "N/A",
                period_end=period_end or "N/A",
                hang_rate=hang_rate,
                unit=unit,
                dimensions_json=dimensions_json,
                sample_count=sample_count,
                fetched_at=fetched_at,
            )
        )
    return rows
