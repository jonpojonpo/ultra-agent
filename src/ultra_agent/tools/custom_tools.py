"""Custom MCP tools for progress tracking and PRD status."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from claude_agent_sdk import tool, create_sdk_mcp_server


@tool("track_progress", "Append a learning or note to progress.txt for persistence across iterations", {"learning": str})
async def track_progress(args: dict[str, Any]) -> dict[str, Any]:
    """Append a learning to progress.txt."""
    learning = args.get("learning", "")
    if not learning:
        return {"content": [{"type": "text", "text": "Error: no learning provided"}]}

    progress_file = Path("progress.txt")
    existing = progress_file.read_text() if progress_file.exists() else ""
    progress_file.write_text(existing + learning + "\n")

    return {"content": [{"type": "text", "text": f"Recorded: {learning}"}]}


@tool("check_prd_status", "Check current PRD completion status", {})
async def check_prd_status(args: dict[str, Any]) -> dict[str, Any]:
    """Return current story statuses from prd.json if it exists."""
    prd_file = Path("prd.json")
    if not prd_file.exists():
        return {"content": [{"type": "text", "text": "No prd.json found in current directory."}]}

    data = json.loads(prd_file.read_text())
    stories = data.get("stories", [])
    total = len(stories)
    done = sum(1 for s in stories if s.get("passes", False))

    lines = [f"PRD Status: {done}/{total} stories complete\n"]
    for s in stories:
        status = "DONE" if s.get("passes") else "TODO"
        lines.append(f"  [{status}] {s['id']}: {s['title']}")

    return {"content": [{"type": "text", "text": "\n".join(lines)}]}


def create_agent_tools_server():
    """Create the MCP server with all custom tools."""
    return create_sdk_mcp_server(
        name="agent_tools",
        version="1.0.0",
        tools=[track_progress, check_prd_status],
    )
