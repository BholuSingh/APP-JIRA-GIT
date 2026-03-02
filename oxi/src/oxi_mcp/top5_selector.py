"""Select Top 5 worst hang-rate slices; filter by sample_count threshold, sort by hangRate desc."""

from __future__ import annotations

import json
from typing import Any, Union

from oxi_mcp.normalizer import MetricRow


def _row_sort_key(r: Union[MetricRow, dict[str, Any]]) -> tuple:
    if isinstance(r, dict):
        hr = r.get("hang_rate", 0.0)
        sc = r.get("sample_count")
        pe = r.get("period_end", "")
    else:
        hr = r.hang_rate
        sc = r.sample_count
        pe = r.period_end
    return (-hr, -(sc or 0), pe or "")


def select_top5(
    metrics_norm_rows: list[MetricRow] | list[dict[str, Any]],
    sample_count_threshold: int = 200,
) -> list[dict[str, Any]]:
    """
    Filter: drop rows where sample_count < threshold when present.
    Sort: hangRate desc, then sampleCount desc, then latest period desc.
    Return top 5 with full context (dimensions, hang_rate, period, sample_count).
    """
    filtered: list[Union[MetricRow, dict[str, Any]]] = []
    for r in metrics_norm_rows:
        sc = r.get("sample_count") if isinstance(r, dict) else r.sample_count
        if sc is not None and sc < sample_count_threshold:
            continue
        filtered.append(r)
    filtered.sort(key=_row_sort_key)
    top5 = filtered[:5]
    out: list[dict[str, Any]] = []
    for r in top5:
        if isinstance(r, dict):
            dims = json.loads(r["dimensions_json"]) if r.get("dimensions_json") else {}
            out.append({
                "period_start": r.get("period_start", ""),
                "period_end": r.get("period_end", ""),
                "hang_rate": r["hang_rate"],
                "unit": r.get("unit", "PERCENT"),
                "sample_count": r.get("sample_count"),
                "dimensions": dims,
                "dimensions_json": r.get("dimensions_json"),
            })
        else:
            dims = json.loads(r.dimensions_json) if r.dimensions_json else {}
            out.append({
                "period_start": r.period_start,
                "period_end": r.period_end,
                "hang_rate": r.hang_rate,
                "unit": r.unit,
                "sample_count": r.sample_count,
                "dimensions": dims,
                "dimensions_json": r.dimensions_json,
            })
    return out
