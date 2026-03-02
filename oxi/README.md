# Oxi MCP Server

MCP server: App Store Connect hang-rate metrics → Top 5 worst slices → Jira tickets (Performance EPIC). Agent 3 (code fix + PR) is deferred.

## Execution modes

All tools accept optional `mode` and return `mode` + ordered `actions[]`. No write occurs without **SideEffectGuard** approval.

- **offline** — Fixtures + in-memory providers; no network or git I/O; deterministic.
- **validate** — Fast preflight; only reads + metrics_raw/metrics_norm DB inserts.
- **dry-run** — Full simulation; no Jira/git/PR writes; blocked writes recorded as WRITE_SIMULATED.
- **execute** — Real writes only when `EXECUTION_APPROVED=true`.

## Setup

```bash
cd oxi
uv venv
uv pip install -e .
# or: pip install -e .
cp .env.example .env
# Edit .env with your values (optional for Phase 0 offline mode).
```

## Run (stdio)

Stable CLI entrypoint (recommended for local and CI):

```bash
oxi-mcp
# or: uv run oxi-mcp
# or: python -m oxi_mcp.server
```

Cursor MCP config: add a server with `command: oxi-mcp` (or `uv run oxi-mcp`) and `env` from `.env`.

---

## Walkthrough: Running the server and tools

### 1. One-time setup

From the repo root (parent of `oxi/`):

```bash
cd oxi
uv venv
uv pip install -e ".[dev]"
cp .env.example .env
```

Edit `.env` only if you will use **validate** / **dry-run** / **execute** with real ASC or Jira (for **offline** you can leave it as-is).

### 2. Run the MCP server (for Cursor)

The server talks over **stdio**. Start it and leave it running; Cursor (or another MCP client) will send JSON-RPC over stdin/stdout.

**Option A — installed script (recommended):**

```bash
cd oxi
uv run oxi-mcp
```

**Option B — module:**

```bash
cd oxi
uv run python -m oxi_mcp.server
```

The process will block waiting for input. Stop with `Ctrl+C`.

**Use in Cursor:** In Cursor MCP settings, add a server with:

- **Command:** `uv run oxi-mcp` (or `oxi-mcp` if the venv is on your PATH)
- **Cwd:** path to `oxi/` (e.g. `.../Sunday's MCP/oxi`)
- **Env:** load from `oxi/.env` if you use one

Cursor will start this command and talk to the server via stdio.

### 3. Run a single tool from the command line

You can invoke tools in Python without a live MCP client. Use **offline** so no credentials or network are needed.

**Health check (offline):**

```bash
cd oxi
uv run python -c "
from oxi_mcp.server import health_check
out = health_check(mode='offline')
print('ok:', out['ok'], 'mode:', out['mode'])
print('jira.parent_supported:', out.get('jira', {}).get('parent_supported'))
print('actions:', len(out['actions']))
"
```

**Fetch ASC hang rates (offline, uses fixtures):**

```bash
uv run python -c "
from oxi_mcp.server import fetch_asc_hang_rates
out = fetch_asc_hang_rates(app_id='123456789', mode='offline')
print('mode:', out['mode'], 'raw_count:', out['raw_count'], 'norm_count:', out['norm_count'])
"
```

**Top 5 + create tickets (offline, simulated):**

```bash
uv run python -c "
from oxi_mcp.server import top5_hang_rates_and_create_tickets
out = top5_hang_rates_and_create_tickets(app_id='123456789', mode='offline')
print('mode:', out['mode'], 'top5:', len(out['top5']))
print('summary:', out['summary'])
"
```

**Full pipeline (offline):**

```bash
uv run python -c "
from oxi_mcp.server import run_hangrate_pipeline
out = run_hangrate_pipeline(app_id='123456789', mode='offline')
print('mode:', out['mode'], 'fetch.ok:', out['fetch']['ok'])
print('tickets:', out['tickets'])
"
```

**Agent 3 — get ticket + analyze (offline):**

```bash
uv run python -c "
from oxi_mcp.server import get_jira_ticket, analyze_repository
t = get_jira_ticket('FPS-799', mode='offline')
print('ticket:', t['ticket']['title'], 'branch:', t['ticket']['suggested_branch_name'])
a = analyze_repository('FPS-799', mode='offline')
print('repo_root:', a['repo_root'], 'fix_plan:', a['fix_plan']['suggestion'][:50])
"
```

### 4. Modes in short

| Mode      | Use case              | Network / git / Jira writes      |
|----------|------------------------|-----------------------------------|
| `offline`| No credentials, tests  | None; fixtures + in-memory only   |
| `validate` | Quick preflight     | Reads only + metrics DB inserts   |
| `dry-run`  | Full simulation     | Reads + metrics; Jira/git/PR simulated |
| `execute`  | Real changes        | All writes only if `EXECUTION_APPROVED=true` |

Default is **dry-run** unless you pass `mode` or set `DEFAULT_MODE` in `.env`. For local try-out, use `mode='offline'` in the snippets above.

## Phase 0 (current)

- Project scaffold, `config`, `side_effect_guard`, `storage` (SQLite schema).
- **health_check** tool: accepts `mode`, returns `mode` + `actions[]`; offline uses in-memory Jira stub.
- No Jira writes, git writes, or PR creation.

## Phases 1–2 (next)

- Phase 1: App Store Connect ingestion (`fetch_asc_hang_rates`).
- Phase 2: Top 5 + Jira ticket creation (`top5_hang_rates_and_create_tickets`, `run_hangrate_pipeline`).
- Phase 3 (Agent 3): apply_fix, commit_changes, push_and_create_pull_request, transition_jira_ticket — **deferred**.

## Dev tooling

```bash
uv pip install -e ".[dev]"
pytest
mypy src/oxi_mcp
pre-commit run --all-files   # after: pre-commit install
```

## Guarantees

- No write without SideEffectGuard approval.
- Offline mode never performs network or real git I/O.
- All tool responses follow strict JSON contracts (`mode`, `actions[]`).
