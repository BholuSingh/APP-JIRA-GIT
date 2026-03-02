"""Load configuration from environment. No secrets in code."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Execution mode
DEFAULT_MODE = os.getenv("DEFAULT_MODE", "dry-run").lower()
EXECUTION_APPROVED = os.getenv("EXECUTION_APPROVED", "false").lower() in ("true", "1", "yes")
EXECUTE_DOWNGRADE_TO_DRY_RUN = os.getenv("EXECUTE_DOWNGRADE_TO_DRY_RUN", "false").lower() in (
    "true",
    "1",
    "yes",
)

VALID_MODES = ("offline", "validate", "dry-run", "execute")


def get_mode(mode: str | None) -> str:
    """Resolve mode: use provided or DEFAULT_MODE from env, else dry-run."""
    if mode is not None and mode.lower() in VALID_MODES:
        return mode.lower()
    if DEFAULT_MODE in VALID_MODES:
        return DEFAULT_MODE
    return "dry-run"


# Jira
JIRA_BASE_URL = os.getenv("JIRA_BASE_URL", "").rstrip("/")
JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY", "FPS")
JIRA_PERFORMANCE_EPIC_KEY = os.getenv("JIRA_PERFORMANCE_EPIC_KEY", "FPS-730")
JIRA_ISSUE_TYPE = os.getenv("JIRA_ISSUE_TYPE", "Story")
DEDUP_MODE = os.getenv("DEDUP_MODE", "comment").lower()  # comment | update | create
JIRA_PRIORITY_MAP = os.getenv("JIRA_PRIORITY_MAP", "")  # JSON e.g. {"P1":"Highest","P2":"High"}

# App Store Connect
ASC_ISSUER_ID = os.getenv("ASC_ISSUER_ID", "")
ASC_KEY_ID = os.getenv("ASC_KEY_ID", "")
ASC_PRIVATE_KEY = os.getenv("ASC_PRIVATE_KEY", "")  # or path to .p8
ASC_APP_ID = os.getenv("ASC_APP_ID", "")

# GitHub (Phase 3)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_REPO = os.getenv("GITHUB_REPO", "")  # owner/repo

# Repo (Agent 3)
REPO_ROOT = os.getenv("REPO_ROOT", "")
REPO_URL = os.getenv("REPO_URL", "")
BUILD_WORKDIR = os.getenv("BUILD_WORKDIR", "")  # default same as REPO_ROOT
BUILD_COMMAND = os.getenv("BUILD_COMMAND", "")
TEST_COMMAND = os.getenv("TEST_COMMAND", "")
BUILD_COMMANDS_JSON = os.getenv("BUILD_COMMANDS_JSON", "")

# Storage
DB_PATH = os.getenv("OXI_DB_PATH", "")


def get_db_path() -> Path:
    """SQLite DB path; in-memory for offline when not set."""
    if DB_PATH:
        return Path(DB_PATH)
    return Path(":memory:")


def has_jira_config() -> bool:
    return bool(JIRA_BASE_URL and JIRA_EMAIL and JIRA_API_TOKEN)


def has_asc_config() -> bool:
    """True if ASC credentials are set (key may be inline or path to .p8)."""
    return bool(ASC_ISSUER_ID and ASC_KEY_ID and ASC_PRIVATE_KEY)


def has_github_config() -> bool:
    return bool(GITHUB_TOKEN and GITHUB_REPO)
