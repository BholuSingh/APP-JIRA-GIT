# Oxi MCP — Project Analysis

**Date:** 2026-03-01  
**Scope:** Phase 0 complete; Phases 1–2 planned; Phase 3 (Agent 3) deferred.

---

## 1. File-by-File Analysis

| File | Purpose | Status | Notes |
|------|---------|--------|--------|
| **config.py** | Env loading, mode resolution, feature flags | OK | VALID_MODES, get_mode(), get_db_path(), has_jira/asc/github_config(). |
| **side_effect_guard.py** | Central gate for all writes | OK | may_write(mode, target, context), record_action(), resolve_execute_mode(). Matches plan (offline/validate/dry-run/execute, SQLITE metrics vs ticket_map). |
| **storage.py** | SQLite schema and connection | OK | metrics_raw, metrics_norm, ticket_map; init_schema(), ensure_schema(), get_connection(). `json` imported but unused (reserve for Phase 1). |
| **server.py** | FastMCP app, health_check tool | OK | Single tool; mode + actions[]; offline uses MemoryJiraProvider; error path returns ok=False with actions. |
| **main.py** | CLI entrypoint `oxi-mcp` | OK | run() → mcp.run(); no args (stdio default). |
| **providers/memory_jira.py** | Offline Jira stub | OK | get_edit_meta_or_create_meta, create_issue, add_comment, transition; no HTTP. |
| **providers/memory_git.py** | Offline Git stub | OK | current_branch, create_branch, commit, push; no I/O. |
| **tests/test_health_check.py** | health_check contract tests | OK | 5 tests; mode, actions[], jira stub, default dry-run. |
| **tests/test_main_entrypoint.py** | main.run() callable | OK | 1 test. |

**Lint:** No linter errors in `src/oxi_mcp`.  
**Minor:** `storage.py` has unused `import json` (keep for Phase 1 when persisting JSON payloads).

---

## 2. Current State

### Implemented (Phase 0 — Bootstrap)

| Component | Status | Notes |
|-----------|--------|--------|
| **Project scaffold** | Done | `pyproject.toml`, `src/oxi_mcp/`, `tests/` |
| **CLI entrypoint** | Done | `oxi-mcp = "oxi_mcp.main:run"`; `main.py` → `mcp.run()` |
| **config.py** | Done | Env loading: DEFAULT_MODE, EXECUTION_APPROVED, JIRA_*, ASC_*, REPO_*, get_mode(), has_*_config() |
| **side_effect_guard.py** | Done | may_write(mode, target, context), record_action(), resolve_execute_mode(); rules for offline/validate/dry-run/execute |
| **storage.py** | Done | SQLite: metrics_raw, metrics_norm, ticket_map; get_connection(), init_schema() |
| **Offline providers** | Done | MemoryJiraProvider, MemoryGitProvider (stubs; no network/git) |
| **server.py** | Done | FastMCP; single tool: health_check(mode?) → mode + actions[] |
| **health_check** | Done | Offline uses fixtures/stub; returns ok, mode, actions[], env, storage, version; optional jira preflight stub |
| **Dev tooling** | Done | pytest, mypy, pre-commit; .pre-commit-config.yaml; tests for health_check and main entrypoint |

### Not Yet Implemented

| Phase | Missing | Plan reference |
|-------|---------|----------------|
| **Phase 1** | asc_auth.py, asc_metrics_client.py, normalizer.py, fetch_asc_hang_rates tool | ASC ingestion |
| **Phase 2** | top5_selector.py, jira_client.py, templates.py, top5_hang_rates_and_create_tickets, run_hangrate_pipeline, preflight (real Jira GET) | Top 5 + Jira |
| **Phase 3** | apply_fix/apply_patch, commit_changes, push_and_create_pull_request, transition_jira_ticket, run_ticket_workflow, get_jira_ticket, analyze_repository, create_branch, run_build_and_tests | Agent 3 — deferred |

---

## 3. Plan Alignment

- **Execution modes:** offline | validate | dry-run | execute — implemented in config + guard; health_check accepts and returns mode.
- **SideEffectGuard:** All writes must go through guard; metrics_raw/metrics_norm allowed in validate/dry-run; ticket_map and external writes only in execute with EXECUTION_APPROVED. Implemented; no write paths yet except future Phase 1/2/3.
- **actions[] contract:** type (READ | WRITE_SIMULATED | WRITE), target (ASC | JIRA | GIT | GITHUB | SQLITE), description, detail. health_check returns actions[] in this shape.
- **Offline:** No network, no real git; in-memory providers + fixtures. health_check in offline uses MemoryJiraProvider; fixtures/ is present (placeholder).
- **Dedupe key format:** Not used yet (Phase 2): `hangrate:{jiraProject}:{epicKey}:{appId}:{period}:...`

---

## 4. Test & Tooling

- **pytest:** 6 tests (health_check offline/dry-run/validate, response contract, main run callable). All pass.
- **Entrypoint:** `uv run oxi-mcp` starts FastMCP stdio server.
- **mypy:** Configured; ignore_missing_imports. Run: `uv run mypy src/oxi_mcp`.
- **pre-commit:** ruff, black, mypy. Run: `pre-commit install` then `pre-commit run --all-files`.

---

## 5. Recommended Next Steps

1. **Phase 1 — App Store Connect ingestion**  
   Implement asc_auth.py (JWT ES256), asc_metrics_client.py (GET perfPowerMetrics, pagination), normalizer.py, and fetch_asc_hang_rates tool. Use SideEffectGuard for metrics_raw/metrics_norm writes; offline mode uses fixtures (add fixtures/asc_hangrate_response.json).

2. **Phase 2 — Top 5 + Jira**  
   Implement top5_selector.py, jira_client.py (parent for epic, preflight), templates.py, top5_hang_rates_and_create_tickets, run_hangrate_pipeline. In validate/dry-run: no Jira writes (WRITE_SIMULATED); ticket_map only in execute with EXECUTION_APPROVED.

3. **Phase 3**  
   Deferred until Phases 1–2 are stable and dry-run output is validated.

---

## 6. File Tree (Current)

```
oxi/
  .env.example
  .gitignore
  .pre-commit-config.yaml
  README.md
  pyproject.toml
  docs/
    ANALYSIS.md          # this file
  fixtures/
    placeholder.txt
  src/oxi_mcp/
    __init__.py
    config.py
    main.py
    server.py
    side_effect_guard.py
    storage.py
    providers/
      __init__.py
      memory_jira.py
      memory_git.py
  tests/
    __init__.py
    test_health_check.py
    test_main_entrypoint.py
```

---

## 7. Summary

Phase 0 is **complete**: bootstrap, CLI entrypoint, config, SideEffectGuard, storage schema, offline providers, health_check with mode + actions[], and dev tooling (pytest, mypy, pre-commit). No Jira writes, git writes, or PR creation. Ready to proceed to **Phase 1** (ASC ingestion) when you are.
