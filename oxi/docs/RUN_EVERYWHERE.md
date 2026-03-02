# Step-by-step: Run oxi MCP everywhere

Follow these steps in order. Use your actual project path instead of `YOUR_OXI_PATH` where noted.

---

## Step 1: Prerequisites

- **Python 3.10+** — `python3 --version`
- **uv** (recommended) — install: `curl -LsSf https://astral.sh/uv/install.sh | sh`  
  Or use **pip** instead of `uv` in the commands below.

---

## Step 2: Go to the project

```bash
cd YOUR_OXI_PATH
```

Example (macOS/Linux):

```bash
cd "/Users/rajansingh/Desktop/Github/Claude/Sunday's MCP/oxi"
```

On Windows (PowerShell):

```powershell
cd "C:\path\to\Sunday's MCP\oxi"
```

---

## Step 3: Create virtual environment and install

**With uv:**

```bash
uv venv
uv pip install -e .
```

**With pip:**

```bash
python3 -m venv .venv
# macOS/Linux:
. .venv/bin/activate
# Windows:
# .venv\Scripts\activate
pip install -e .
```

You only need to do this once per machine (or after pulling dependency changes).

---

## Step 4: Copy environment file (optional for offline)

```bash
cp .env.example .env
```

You can leave `.env` as-is for **offline** mode. Edit it later if you use real ASC/Jira (validate/dry-run/execute).

---

## Step 5: Run health check (offline) — terminal

From the **oxi** directory:

**With uv:**

```bash
uv run python -c "
from oxi_mcp.server import health_check
r = health_check(mode='offline')
print('ok:', r['ok'], '| mode:', r['mode'], '| actions:', len(r['actions']))
"
```

**With pip (venv activated):**

```bash
python -c "
from oxi_mcp.server import health_check
r = health_check(mode='offline')
print('ok:', r['ok'], '| mode:', r['mode'], '| actions:', len(r['actions']))
"
```

Expected: `ok: True | mode: offline | actions: 2` (or similar). If you see that, the app runs in your environment.

---

## Step 6: Run more tools offline (optional) — terminal

Still in the **oxi** directory:

```bash
uv run python -c "
from oxi_mcp.server import fetch_asc_hang_rates, run_hangrate_pipeline, get_jira_ticket
print('--- fetch_asc_hang_rates ---')
r = fetch_asc_hang_rates('123456789', mode='offline')
print('mode:', r['mode'], 'raw_count:', r['raw_count'], 'norm_count:', r['norm_count'])
print('--- run_hangrate_pipeline ---')
p = run_hangrate_pipeline('123456789', mode='offline')
print('mode:', p['mode'], 'fetch.ok:', p['fetch']['ok'], 'tickets:', p['tickets'])
print('--- get_jira_ticket ---')
t = get_jira_ticket('FPS-799', mode='offline')
print('mode:', t['mode'], 'branch:', t['ticket']['suggested_branch_name'])
"
```

---

## Step 7: Run the MCP server (for Cursor)

The server uses stdio. Start it and leave it running; Cursor will start it automatically when configured, or you can run it manually.

**With uv:**

```bash
cd YOUR_OXI_PATH
uv run oxi-mcp
```

**With pip:**

```bash
cd YOUR_OXI_PATH
. .venv/bin/activate   # or .venv\Scripts\activate on Windows
python -m oxi_mcp.server
```

The process will wait for input. Stop with `Ctrl+C`. You don’t need to run this yourself if Cursor is configured to start the server (Step 8).

---

## Step 8: Use from Cursor chat (MCP config)

1. Open **Cursor**.
2. Open **Settings** (e.g. `Cmd + ,` / `Ctrl + ,`).
3. Go to **MCP** (or search “MCP”).
4. **Add new MCP server** and set:
   - **Name:** `oxi`
   - **Command:** `uv run oxi-mcp` (or `python -m oxi_mcp.server` if you use pip)
   - **Cwd:** `YOUR_OXI_PATH` (e.g. `/Users/rajansingh/Desktop/Github/Claude/Sunday's MCP/oxi`)
   - **Env:** leave empty for offline, or point to `YOUR_OXI_PATH/.env` for real APIs
5. Save. Ensure the **oxi** server shows as connected.
6. In **chat**, ask for example:
   - “Run oxi health_check in offline mode.”
   - “Fetch ASC hang rates for app_id 123456789 in offline mode.”
   - “Run the hang rate pipeline offline for app 123456789.”

The assistant will call the oxi tools and show results in chat.

---

## Step 9: Run tests (optional)

From the **oxi** directory:

```bash
uv pip install -e ".[dev]"
uv run pytest tests/ -v
```

Or with pip: `pip install -e ".[dev]"` then `pytest tests/ -v`.

---

## Quick reference: commands by environment

| Step              | Command (from oxi dir) |
|-------------------|------------------------|
| Install           | `uv venv && uv pip install -e .` |
| Health (offline)  | `uv run python -c "from oxi_mcp.server import health_check; print(health_check(mode='offline'))"` |
| Start server      | `uv run oxi-mcp` |
| Tests             | `uv run pytest tests/ -v` |

---

## Paths to replace

- **macOS/Linux:** `YOUR_OXI_PATH` → e.g. `/Users/rajansingh/Desktop/Github/Claude/Sunday's MCP/oxi`
- **Windows:** `YOUR_OXI_PATH` → e.g. `C:\Users\You\Desktop\Github\Claude\Sunday's MCP\oxi`

Use the same path in terminal `cd` and in Cursor MCP **Cwd**.
