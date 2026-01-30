"""Slash command registry for interactive mode."""

from __future__ import annotations

import asyncio
import json
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Awaitable

if TYPE_CHECKING:
    from .agent import UltraAgent
    from .display import Display
    from .ralph import RalphLoop


@dataclass
class Command:
    """A registered slash command."""

    name: str
    description: str
    usage: str
    handler: Callable[..., Awaitable[None]]


class CommandRegistry:
    """Registry and dispatcher for slash commands."""

    def __init__(self, agent: UltraAgent, display: Display):
        self.agent = agent
        self.display = display
        self._commands: dict[str, Command] = {}
        self._ralph_loop: RalphLoop | None = None
        self._ralph_task: asyncio.Task | None = None
        self._register_builtins()

    def _register_builtins(self) -> None:
        self.register("help", "Show command reference", "/help", self._cmd_help)
        self.register("ralph", "Enter Ralph loop mode", "/ralph <prd.json> [--max N]", self._cmd_ralph)
        self.register("ralph-stop", "Stop Ralph loop after current iteration", "/ralph-stop", self._cmd_ralph_stop)
        self.register("model", "Switch model", "/model [sonnet|opus|haiku]", self._cmd_model)
        self.register("theme", "Switch color theme", "/theme [cyber|ocean|ember|mono]", self._cmd_theme)
        self.register("clear", "Clear conversation, start fresh", "/clear", self._cmd_clear)
        self.register("save", "Save conversation to JSON", "/save [name]", self._cmd_save)
        self.register("load", "Load previous conversation", "/load [name]", self._cmd_load)
        self.register("prd", "Generate a PRD template", "/prd [output_file]", self._cmd_prd)
        self.register("status", "Show Ralph progress", "/status", self._cmd_status)
        self.register("training", "Generate Zwift training plan", "/training [weeks] [--type TYPE]", self._cmd_training)
        self.register("fitness", "Show current fitness status from Strava", "/fitness", self._cmd_fitness)
        self.register("bash", "Direct command execution", "/bash <command>", self._cmd_bash)
        self.register("quit", "Exit Ultra Agent", "/quit", self._cmd_quit)

    def register(self, name: str, description: str, usage: str, handler: Callable[..., Awaitable[None]]) -> None:
        self._commands[name] = Command(name=name, description=description, usage=usage, handler=handler)

    def is_command(self, text: str) -> bool:
        """Check if input starts with a slash command."""
        return text.strip().startswith("/")

    def parse(self, text: str) -> tuple[str, list[str]]:
        """Parse command name and args from input."""
        text = text.strip()
        if not text.startswith("/"):
            return "", []
        parts = text[1:].split(None, 1)
        name = parts[0] if parts else ""
        raw_args = parts[1] if len(parts) > 1 else ""
        try:
            args = shlex.split(raw_args)
        except ValueError:
            args = raw_args.split()
        return name, args

    async def execute(self, text: str) -> bool:
        """Execute a slash command. Returns True if handled, False otherwise."""
        name, args = self.parse(text)
        cmd = self._commands.get(name)
        if not cmd:
            self.display.error_panel(f"Unknown command: /{name}. Type /help for available commands.")
            return True
        await cmd.handler(args)
        return True

    # -- Built-in command handlers --

    async def _cmd_help(self, args: list[str]) -> None:
        commands = {cmd.usage: cmd.description for cmd in self._commands.values()}
        self.display.command_table(commands)

    async def _cmd_ralph(self, args: list[str]) -> None:
        if not args:
            self.display.error_panel("Usage: /ralph <prd.json> [--max N]")
            return

        prd_path = Path(args[0])
        max_iter = 10

        # Parse --max flag
        for i, arg in enumerate(args):
            if arg == "--max" and i + 1 < len(args):
                try:
                    max_iter = int(args[i + 1])
                except ValueError:
                    self.display.error_panel(f"Invalid --max value: {args[i + 1]}")
                    return

        if not prd_path.exists():
            self.display.error_panel(f"PRD file not found: {prd_path}")
            return

        from .ralph import RalphLoop

        self._ralph_loop = RalphLoop(self.agent, prd_path, max_iterations=max_iter, display=self.display)
        self.display.info(f"Starting Ralph loop with {prd_path} (max {max_iter} iterations)")

        try:
            await self._ralph_loop.run()
        except asyncio.CancelledError:
            self.display.info("Ralph loop cancelled.")
        except Exception as e:
            self.display.error_panel(f"Ralph loop error: {e}")
        finally:
            self._ralph_loop = None

    async def _cmd_ralph_stop(self, args: list[str]) -> None:
        if self._ralph_loop:
            self._ralph_loop.request_stop()
            self.display.info("Ralph loop will stop after the current iteration.")
        else:
            self.display.info("No Ralph loop is running.")

    async def _cmd_model(self, args: list[str]) -> None:
        valid_models = ["sonnet", "opus", "haiku"]
        if not args:
            self.display.info(f"Current model: {self.agent.config.model}")
            self.display.info(f"Available: {', '.join(valid_models)}")
            return
        model = args[0].lower()
        if model not in valid_models:
            self.display.error_panel(f"Unknown model '{model}'. Available: {', '.join(valid_models)}")
            return
        self.agent.set_model(model)
        self.display.success(f"Model switched to '{model}'")

    async def _cmd_theme(self, args: list[str]) -> None:
        if not args:
            from .display import THEMES
            self.display.info(f"Current theme: {self.display.theme_name}")
            self.display.info(f"Available: {', '.join(THEMES)}")
            return
        self.display.set_theme(args[0].lower())

    async def _cmd_clear(self, args: list[str]) -> None:
        await self.agent.reset_session()
        self.display.console.clear()
        self.display.success("Conversation cleared. Fresh session started.")

    async def _cmd_save(self, args: list[str]) -> None:
        name = args[0] if args else "conversation"
        save_dir = Path.home() / ".ultra-agent" / "conversations"
        save_dir.mkdir(parents=True, exist_ok=True)
        save_path = save_dir / f"{name}.json"

        # Save minimal session info (conversation history is managed by the SDK)
        data = {
            "name": name,
            "model": self.agent.config.model,
            "theme": self.display.theme_name,
        }
        save_path.write_text(json.dumps(data, indent=2))
        self.display.success(f"Session info saved to {save_path}")

    async def _cmd_load(self, args: list[str]) -> None:
        if not args:
            save_dir = Path.home() / ".ultra-agent" / "conversations"
            if save_dir.exists():
                files = list(save_dir.glob("*.json"))
                if files:
                    self.display.info("Saved conversations:")
                    for f in files:
                        self.display.info(f"  {f.stem}")
                else:
                    self.display.info("No saved conversations found.")
            else:
                self.display.info("No saved conversations found.")
            return

        name = args[0]
        save_path = Path.home() / ".ultra-agent" / "conversations" / f"{name}.json"
        if not save_path.exists():
            self.display.error_panel(f"No saved conversation named '{name}'")
            return

        data = json.loads(save_path.read_text())
        if "model" in data:
            self.agent.set_model(data["model"])
        if "theme" in data:
            self.display.set_theme(data["theme"])
        self.display.success(f"Loaded session info from '{name}'")

    async def _cmd_prd(self, args: list[str]) -> None:
        from .prd import generate_prd_template

        output = args[0] if args else "prd.json"
        template = generate_prd_template()
        Path(output).write_text(json.dumps(template, indent=2) + "\n")
        self.display.success(f"PRD template written to {output}")

    async def _cmd_status(self, args: list[str]) -> None:
        if self._ralph_loop:
            summary = self._ralph_loop.prd.summary()
            self.display.prd_status_table(self._ralph_loop.prd.story_list_for_display())
            self.display.info(
                f"Progress: {summary['completed']}/{summary['total']} stories, "
                f"iteration {self._ralph_loop.iteration}"
            )
        else:
            # Try to read prd.json from current directory
            prd_path = Path("prd.json")
            if prd_path.exists():
                from .prd import PRDTracker
                tracker = PRDTracker(prd_path)
                self.display.prd_status_table(tracker.story_list_for_display())
                summary = tracker.summary()
                self.display.info(f"Progress: {summary['completed']}/{summary['total']} stories")
            else:
                self.display.info("No Ralph loop running and no prd.json found.")

    async def _cmd_training(self, args: list[str]) -> None:
        weeks = 4
        plan_type = "general"

        for i, arg in enumerate(args):
            if arg == "--type" and i + 1 < len(args):
                plan_type = args[i + 1].lower()
            elif arg.isdigit():
                weeks = int(arg)

        valid_types = ["general", "base", "build", "peak", "recovery", "ftp-builder"]
        if plan_type not in valid_types:
            self.display.error_panel(f"Unknown plan type '{plan_type}'. Available: {', '.join(valid_types)}")
            return

        self.display.info(f"Generating {weeks}-week {plan_type} training plan for Zwift...")
        self.display.info("Fetching your fitness data from Strava...")

        prompt = f"""I need you to create a structured {weeks}-week progressive overload cycling training plan for Zwift.

**Step 1: Gather my data**
Use these tools to understand my current fitness:
- Call get_athlete_profile to get my FTP, weight, and power zones
- Call get_fitness_status to get my current CTL/ATL/TSB (fitness/fatigue/form)
- Call get_recent_activities with days=14 to see my recent training
- Call get_training_load with weeks=4 to see my training load trends

**Step 2: Build the plan**
Based on my data, create a {plan_type} training plan with these principles:

- **Progressive overload**: Increase weekly TSS by ~5-10% each week
- **3:1 or 2:1 periodization**: 2-3 hard weeks followed by a recovery week
- **Polarized distribution**: ~80% easy (Z1-Z2), ~20% hard (Z4+), minimal Z3
- **Zwift-specific**: Each workout should be described as a Zwift workout with specific intervals
- **Recovery**: Include rest days, easy spin days, and recovery weeks
- **Power targets**: Use actual watts from my FTP and zones, not just percentages

Plan type specifics:
- general: Balanced all-around fitness
- base: Aerobic base building, longer endurance rides, Z2 focus
- build: Increasing intensity, threshold and VO2max work
- peak: Race preparation, high intensity, reduced volume
- recovery: Deload/recovery block, low TSS
- ftp-builder: Focused on raising FTP with sweet spot and threshold work

**Step 3: Output format**
Present the plan as a week-by-week table with:
- Day of week
- Workout name
- Duration (minutes)
- Target TSS
- Key intervals (e.g., "4x8min @ 280W with 4min recovery @ 150W")
- Zwift workout/route suggestion if applicable

Also include:
- Weekly TSS targets showing the progression
- A summary of the training philosophy
- Suggestions for when to retest FTP

Use the suggest_workout tool for each key workout to get appropriate power targets based on my current form."""

        try:
            from .agent import UltraAgent, AssistantMessage, ResultMessage

            with self.display.progress_spinner("Building training plan...") as progress:
                progress.add_task("planning", total=None)

                async for msg in self.agent.chat(prompt):
                    if isinstance(msg, AssistantMessage):
                        progress.stop()
                        text = UltraAgent.extract_text(msg)
                        tool_uses = UltraAgent.extract_tool_uses(msg)
                        for tu in tool_uses:
                            self.display.tool_panel(tu.name, tu.input)
                        if text:
                            self.display.assistant_panel(text)
                        progress.start()
                    elif isinstance(msg, ResultMessage):
                        progress.stop()
                        if msg.total_cost_usd is not None:
                            self.display.dim(f"Cost: ${msg.total_cost_usd:.4f}")
        except Exception as e:
            self.display.error_panel(f"Training plan error: {e}")

    async def _cmd_fitness(self, args: list[str]) -> None:
        prompt = """Give me a concise fitness status report. Use these tools:
- Call get_athlete_profile to get my FTP and zones
- Call get_fitness_status to get my CTL/ATL/TSB
- Call get_training_load with weeks=2 to see recent load
- Call get_recent_activities with days=7 to see last week

Present a brief summary with:
1. Current fitness (CTL), fatigue (ATL), and form (TSB)
2. FTP and W/kg
3. Last week's training summary (total TSS, hours, number of rides)
4. How I should feel today and what type of workout is appropriate
Keep it concise - just the key numbers and a recommendation."""

        try:
            from .agent import UltraAgent, AssistantMessage, ResultMessage

            with self.display.progress_spinner("Fetching fitness data...") as progress:
                progress.add_task("fitness", total=None)

                async for msg in self.agent.chat(prompt):
                    if isinstance(msg, AssistantMessage):
                        progress.stop()
                        text = UltraAgent.extract_text(msg)
                        tool_uses = UltraAgent.extract_tool_uses(msg)
                        for tu in tool_uses:
                            self.display.tool_panel(tu.name, tu.input)
                        if text:
                            self.display.assistant_panel(text)
                        progress.start()
                    elif isinstance(msg, ResultMessage):
                        progress.stop()
                        if msg.total_cost_usd is not None:
                            self.display.dim(f"Cost: ${msg.total_cost_usd:.4f}")
        except Exception as e:
            self.display.error_panel(f"Fitness status error: {e}")

    async def _cmd_bash(self, args: list[str]) -> None:
        if not args:
            self.display.error_panel("Usage: /bash <command>")
            return
        import subprocess
        cmd = " ".join(args)
        self.display.dim(f"$ {cmd}")
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            if result.stdout:
                self.display.console.print(result.stdout, end="")
            if result.stderr:
                self.display.console.print(result.stderr, style="error", end="")
            if result.returncode != 0:
                self.display.dim(f"Exit code: {result.returncode}")
        except subprocess.TimeoutExpired:
            self.display.error_panel("Command timed out (30s)")

    async def _cmd_quit(self, args: list[str]) -> None:
        self.display.info("Goodbye!")
        raise SystemExit(0)
