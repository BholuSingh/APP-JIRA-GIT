"""GitHub API: create pull request."""

from __future__ import annotations

import httpx

from oxi_mcp.config import GITHUB_TOKEN, GITHUB_REPO


def create_pull_request(
    title: str,
    body: str,
    head: str,
    base: str = "main",
) -> dict[str, str]:
    """POST /repos/{owner}/{repo}/pulls. Returns {url, number}."""
    if not GITHUB_REPO or "/" not in GITHUB_REPO:
        raise ValueError("GITHUB_REPO must be owner/repo")
    owner, repo = GITHUB_REPO.split("/", 1)
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    with httpx.Client(timeout=30.0) as client:
        r = client.post(
            url,
            json={"title": title, "body": body, "head": head, "base": base},
            headers=headers,
        )
        r.raise_for_status()
        data = r.json()
    return {"url": data.get("html_url", ""), "number": str(data.get("number", ""))}
