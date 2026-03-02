"""App Store Connect API: fetch perfPowerMetrics (hangRate) with pagination and retries."""

from __future__ import annotations

import time
from typing import Any

import httpx

from oxi_mcp.asc_auth import get_jwt

ASC_BASE = "https://api.appstoreconnect.apple.com"
DEFAULT_TIMEOUT = 60.0


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {get_jwt()}",
        "Content-Type": "application/json",
    }


def _retry_sleep(response: httpx.Response) -> float:
    """Return seconds to sleep from Retry-After or exponential backoff."""
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return float(retry_after)
        except ValueError:
            pass
    return 5.0


def list_perf_power_metrics(
    app_id: str,
    metric_type: str = "hangRate",
    platform: str | None = "IOS",
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """
    GET v1/apps/{id}/perfPowerMetrics?filter[metricType]=hangRate.
    Follow links.next until exhausted. Retry on 429/5xx with backoff; respect Retry-After.
    """
    url = f"{ASC_BASE}/v1/apps/{app_id}/perfPowerMetrics"
    params: dict[str, str] = {"filter[metricType]": metric_type}
    if platform:
        params["filter[platform]"] = platform
    all_data: list[dict[str, Any]] = []
    next_url: str | None = url
    params_for_first = params
    use_client = client is not None
    if not use_client:
        client = httpx.Client(timeout=DEFAULT_TIMEOUT)
    try:
        while next_url:
            # First request uses params; subsequent use full next URL
            if "?" in next_url or next_url == url:
                resp = client.get(
                    next_url,
                    params=params_for_first if next_url == url else None,
                    headers=_headers(),
                )
                params_for_first = {}
            else:
                resp = client.get(next_url, headers=_headers())
            if resp.status_code == 429 or resp.status_code >= 500:
                time.sleep(_retry_sleep(resp))
                continue
            resp.raise_for_status()
            data = resp.json()
            # Response shape: { "data": [ ... ], "links": { "next": "..." } }
            data_list = data.get("data") or []
            if isinstance(data_list, list):
                all_data.extend(data_list)
            next_url = None
            links = data.get("links") or {}
            next_link = links.get("next")
            if next_link:
                next_url = next_link
    finally:
        if not use_client:
            client.close()
    return all_data
