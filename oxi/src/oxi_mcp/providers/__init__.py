"""In-memory providers for offline mode (no network, no real git I/O)."""

from oxi_mcp.providers.memory_jira import MemoryJiraProvider
from oxi_mcp.providers.memory_git import MemoryGitProvider

__all__ = ["MemoryJiraProvider", "MemoryGitProvider"]
