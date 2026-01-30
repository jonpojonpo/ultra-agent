"""Entry point for Ultra Agent: CLI arg parsing, interactive chat loop, signal handling."""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage, UserMessage

from .agent import UltraAgent
from .commands import CommandRegistry
from .config import AgentConfig
from .display import Display


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ultra-agent",
        description="Claude agent with interactive chat and Ralph Wiggum loop",
    )
    parser.add_argument("--model", choices=["sonnet", "opus", "haiku"], default=None, help="Model to use")
    parser.add_argument("--theme", choices=["cyber", "ocean", "ember", "mono"], default=None, help="Color theme")
    parser.add_argument("--ralph", metavar="PRD_FILE", default=None, help="Go straight into Ralph loop mode with a PRD file")
    parser.add_argument("--max-iterations", type=int, default=10, help="Max Ralph loop iterations (default: 10)")
    parser.add_argument("--permission-mode", choices=["default", "acceptEdits", "plan", "bypassPermissions"], default=None)
    return parser.parse_args()


async def interactive_loop(agent: UltraAgent, display: Display, commands: CommandRegistry) -> None:
    """Main interactive chat loop using prompt_toolkit for input."""
    from prompt_toolkit import PromptSession
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.styles import Style as PTStyle

    history_dir = Path.home() / ".ultra-agent"
    history_dir.mkdir(parents=True, exist_ok=True)

    session: PromptSession = PromptSession(
        history=FileHistory(str(history_dir / "history")),
        style=PTStyle.from_dict({"prompt": "#00FFFF bold"}),
    )

    while True:
        try:
            user_input = await asyncio.get_event_loop().run_in_executor(
                None, lambda: session.prompt("\n> ")
            )
        except (EOFError, KeyboardInterrupt):
            display.info("\nGoodbye!")
            break

        user_input = user_input.strip()
        if not user_input:
            continue

        # Check for slash commands
        if commands.is_command(user_input):
            try:
                await commands.execute(user_input)
            except SystemExit:
                break
            continue

        # Regular chat message
        display.user_panel(user_input)

        with display.progress_spinner("Thinking...") as progress:
            progress.add_task("thinking", total=None)

            try:
                async for msg in agent.chat(user_input):
                    if isinstance(msg, AssistantMessage):
                        # Stop spinner for output
                        progress.stop()

                        text = UltraAgent.extract_text(msg)
                        thinking = UltraAgent.extract_thinking(msg)

                        if thinking:
                            display.thinking_panel(thinking)

                        tool_uses = UltraAgent.extract_tool_uses(msg)
                        for tu in tool_uses:
                            display.tool_panel(tu.name, tu.input)

                        tool_results = UltraAgent.extract_tool_results(msg)
                        for tr in tool_results:
                            content = tr.content if isinstance(tr.content, str) else str(tr.content)
                            display.tool_panel(
                                f"Result ({tr.tool_use_id[:8]}...)",
                                result=content,
                                is_error=tr.is_error or False,
                            )

                        if text:
                            display.assistant_panel(text)

                        # Restart spinner for next message
                        progress.start()

                    elif isinstance(msg, UserMessage):
                        # Tool results from the agent's perspective
                        progress.stop()
                        results = UltraAgent.extract_tool_results(msg)
                        for tr in results:
                            content = tr.content if isinstance(tr.content, str) else str(tr.content)
                            display.tool_panel(
                                f"Result ({tr.tool_use_id[:8]}...)",
                                result=content,
                                is_error=tr.is_error or False,
                            )
                        progress.start()

                    elif isinstance(msg, ResultMessage):
                        progress.stop()
                        if msg.total_cost_usd is not None:
                            display.dim(f"Cost: ${msg.total_cost_usd:.4f} | Turns: {msg.num_turns}")

            except Exception as e:
                progress.stop()
                display.error_panel(str(e))


async def ralph_mode(agent: UltraAgent, display: Display, prd_path: str, max_iterations: int) -> None:
    """Run Ralph loop directly from CLI."""
    from .ralph import RalphLoop

    path = Path(prd_path)
    if not path.exists():
        display.error_panel(f"PRD file not found: {path}")
        return

    loop = RalphLoop(agent, path, max_iterations=max_iterations, display=display)
    await loop.run()


async def async_main() -> None:
    args = parse_args()

    config = AgentConfig.load(overrides={
        "model": args.model,
        "theme": args.theme,
        "permission_mode": args.permission_mode,
    })

    display = Display(theme_name=config.theme)
    agent = UltraAgent(config)

    # Setup signal handlers
    loop = asyncio.get_event_loop()

    def handle_sigint():
        display.info("\nInterrupt received. Shutting down...")
        for task in asyncio.all_tasks(loop):
            task.cancel()

    loop.add_signal_handler(signal.SIGINT, handle_sigint)

    try:
        if args.ralph:
            display.welcome_banner(config.model)
            display.info("Ralph Wiggum mode activated!")
            await ralph_mode(agent, display, args.ralph, args.max_iterations)
        else:
            display.welcome_banner(config.model)
            commands = CommandRegistry(agent, display)
            await interactive_loop(agent, display, commands)
    finally:
        await agent.disconnect()


def main() -> None:
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        pass
    except SystemExit:
        pass


if __name__ == "__main__":
    main()
