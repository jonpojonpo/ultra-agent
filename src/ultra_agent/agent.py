"""Core agent wrapping ClaudeSDKClient and query() for interactive and Ralph modes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookMatcher,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)

from .config import AgentConfig
from .tools.custom_tools import create_agent_tools_server


Message = UserMessage | AssistantMessage | SystemMessage | ResultMessage


@dataclass
class RalphResult:
    """Result from a single Ralph loop iteration."""

    success: bool
    summary: str = ""
    learnings: str = ""
    cost_usd: float | None = None
    num_turns: int = 0


async def bash_safety_hook(input_data: dict, tool_use_id: str | None, context) -> dict:
    """PreToolUse hook that blocks dangerous bash commands."""
    from .config import AgentConfig

    command = input_data.get("tool_input", {}).get("command", "")
    config = AgentConfig.load()
    for dangerous in config.dangerous_commands:
        if dangerous in command:
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"Blocked dangerous command pattern: {dangerous}",
                }
            }
    return {}


class UltraAgent:
    """Core agent that wraps ClaudeSDKClient for interactive use and query() for Ralph mode."""

    def __init__(self, config: AgentConfig):
        self.config = config
        self._client: ClaudeSDKClient | None = None
        self._connected = False

    def _build_options(self, for_ralph: bool = False) -> ClaudeAgentOptions:
        """Build ClaudeAgentOptions from config."""
        system_prompt = self.config.system_prompt
        if self.config.custom_prompt:
            system_prompt = f"{system_prompt}\n\n{self.config.custom_prompt}"

        mcp_server = create_agent_tools_server()

        hooks = {
            "PreToolUse": [
                HookMatcher(matcher="Bash", hooks=[bash_safety_hook], timeout=10),
            ],
        }

        # Build MCP servers dict
        mcp_servers: dict = {"agent_tools": mcp_server}

        # Add fitness-coach MCP server if available
        fc_path = Path(self.config.fitness_coach_path)
        if (fc_path / "src" / "mcp_server.py").exists():
            fc_env = {}
            if self.config.strava_client_id:
                fc_env["STRAVA_CLIENT_ID"] = self.config.strava_client_id
            if self.config.strava_client_secret:
                fc_env["STRAVA_CLIENT_SECRET"] = self.config.strava_client_secret
            mcp_servers["fitness_coach"] = {
                "command": "python",
                "args": ["-m", "src.mcp_server"],
                "cwd": str(fc_path),
                "env": fc_env,
            }

        # Add filesystem MCP server for Zwift directories
        zwift_dirs = []
        for d in [self.config.zwift_workouts_dir, self.config.zwift_activities_dir]:
            if Path(d).exists():
                zwift_dirs.append(d)
        if zwift_dirs:
            mcp_servers["zwift_fs"] = {
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-filesystem"] + zwift_dirs,
            }

        # Allowed tools list
        allowed_tools = [
            "Read", "Write", "Edit", "Bash", "Glob", "Grep",
            "WebSearch", "WebFetch", "Task",
            "mcp__agent_tools__track_progress",
            "mcp__agent_tools__check_prd_status",
        ]

        # Add fitness-coach tools if the server is configured
        if "fitness_coach" in mcp_servers:
            allowed_tools.extend([
                "mcp__fitness_coach__get_athlete_profile",
                "mcp__fitness_coach__get_fitness_status",
                "mcp__fitness_coach__get_recent_activities",
                "mcp__fitness_coach__get_activity_details",
                "mcp__fitness_coach__analyze_fit_file",
                "mcp__fitness_coach__update_ftp",
                "mcp__fitness_coach__get_power_zones",
                "mcp__fitness_coach__get_training_load",
                "mcp__fitness_coach__suggest_workout",
                "mcp__fitness_coach__create_athlete_profile",
            ])

        # Add Zwift filesystem tools if configured
        if "zwift_fs" in mcp_servers:
            allowed_tools.extend([
                "mcp__zwift_fs__read_file",
                "mcp__zwift_fs__write_file",
                "mcp__zwift_fs__list_directory",
                "mcp__zwift_fs__search_files",
                "mcp__zwift_fs__get_file_info",
                "mcp__zwift_fs__read_multiple_files",
                "mcp__zwift_fs__create_directory",
                "mcp__zwift_fs__move_file",
                "mcp__zwift_fs__directory_tree",
                "mcp__zwift_fs__list_allowed_directories",
            ])

        return ClaudeAgentOptions(
            system_prompt=system_prompt if system_prompt else None,
            allowed_tools=allowed_tools,
            permission_mode=self.config.permission_mode,
            model=self.config.model,
            mcp_servers=mcp_servers,
            hooks=hooks if not for_ralph else None,
            setting_sources=["project"],
            max_thinking_tokens=self.config.max_thinking_tokens,
        )

    async def connect(self) -> None:
        """Initialize the persistent ClaudeSDKClient for interactive mode."""
        if self._connected:
            return
        options = self._build_options()
        self._client = ClaudeSDKClient(options)
        await self._client.connect()
        self._connected = True

    async def disconnect(self) -> None:
        """Disconnect the client."""
        if self._client and self._connected:
            await self._client.disconnect()
            self._connected = False
            self._client = None

    async def chat(self, prompt: str) -> AsyncIterator[Message]:
        """Send a message in interactive mode with session continuity."""
        if not self._connected or not self._client:
            await self.connect()

        await self._client.query(prompt)
        async for msg in self._client.receive_response():
            yield msg

    async def reset_session(self) -> None:
        """Reset the conversation by disconnecting and reconnecting."""
        await self.disconnect()
        await self.connect()

    async def ralph_iteration(self, task_prompt: str) -> AsyncIterator[Message]:
        """Single Ralph loop iteration using query() for fresh context."""
        options = self._build_options(for_ralph=True)
        async for msg in query(prompt=task_prompt, options=options):
            yield msg

    def set_model(self, model: str) -> None:
        """Switch the model. Takes effect on next query."""
        self.config.model = model

    @staticmethod
    def extract_text(message: AssistantMessage) -> str:
        """Extract text content from an assistant message."""
        parts = []
        for block in message.content:
            if isinstance(block, TextBlock):
                parts.append(block.text)
        return "\n".join(parts)

    @staticmethod
    def extract_thinking(message: AssistantMessage) -> str | None:
        """Extract thinking content from an assistant message."""
        for block in message.content:
            if isinstance(block, ThinkingBlock):
                return block.thinking
        return None

    @staticmethod
    def extract_tool_uses(message: AssistantMessage) -> list[ToolUseBlock]:
        """Extract tool use blocks from an assistant message."""
        return [b for b in message.content if isinstance(b, ToolUseBlock)]

    @staticmethod
    def extract_tool_results(message: UserMessage | AssistantMessage) -> list[ToolResultBlock]:
        """Extract tool result blocks from a message."""
        content = message.content if isinstance(message.content, list) else []
        return [b for b in content if isinstance(b, ToolResultBlock)]
