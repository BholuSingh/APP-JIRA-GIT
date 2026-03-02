"""Tests for health_check tool and bootstrap."""

from __future__ import annotations

import pytest

from oxi_mcp.server import health_check


def test_health_check_offline_returns_mode_and_actions() -> None:
    r = health_check(mode="offline")
    assert r["mode"] == "offline"
    assert "actions" in r
    assert isinstance(r["actions"], list)
    assert all("type" in a and "target" in a and "description" in a for a in r["actions"])


def test_health_check_offline_ok_and_jira_stub() -> None:
    r = health_check(mode="offline")
    assert r["ok"] is True
    assert "jira" in r
    assert r["jira"]["parent_supported"] is True
    assert r["jira"]["epic_key"] == "FPS-730"


def test_health_check_default_mode_is_dry_run() -> None:
    r = health_check()
    assert r["mode"] == "dry-run"


def test_health_check_validate_mode() -> None:
    r = health_check(mode="validate")
    assert r["mode"] == "validate"


def test_health_check_response_contract() -> None:
    r = health_check(mode="offline")
    # Strict contract: mode, actions, env, storage, version
    assert "mode" in r
    assert "actions" in r
    assert "env" in r
    assert "storage" in r
    assert "version" in r
    assert r["storage"] == "sqlite"
    assert r["env"].keys() >= {"jira", "asc", "github"}
