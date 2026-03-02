"""Ensure CLI entrypoint exists and is callable."""

from __future__ import annotations

from oxi_mcp.main import run


def test_run_is_callable() -> None:
    """run() must exist and be callable (actual mcp.run() would block on stdio)."""
    assert callable(run)
