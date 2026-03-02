"""
CLI entrypoint for the Oxi MCP server.
Stable entrypoint for local execution and CI: oxi-mcp
"""

from __future__ import annotations

from oxi_mcp.server import mcp


def run() -> None:
    """Run the MCP server (stdio transport by default)."""
    mcp.run()


if __name__ == "__main__":
    run()
