"""Rich display system with themes, ASCII banners, and styled panels."""

from __future__ import annotations

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.style import Style
from rich.theme import Theme
import pyfiglet


THEMES = {
    "cyber": {
        "primary": "#00FFFF",
        "secondary": "#FF00FF",
        "accent": "#00FF66",
        "dim": "#666666",
        "error": "#FF4444",
        "success": "#00FF66",
    },
    "ocean": {
        "primary": "#0077B6",
        "secondary": "#00B4D8",
        "accent": "#90E0EF",
        "dim": "#666666",
        "error": "#FF4444",
        "success": "#48BF84",
    },
    "ember": {
        "primary": "#FF6B35",
        "secondary": "#F7C59F",
        "accent": "#EFEFD0",
        "dim": "#666666",
        "error": "#FF4444",
        "success": "#88D498",
    },
    "mono": {
        "primary": "#CCCCCC",
        "secondary": "#888888",
        "accent": "#FFFFFF",
        "dim": "#555555",
        "error": "#FF4444",
        "success": "#88FF88",
    },
}


class Display:
    """Handles all terminal output with Rich styling."""

    def __init__(self, theme_name: str = "cyber"):
        self._theme_name = theme_name
        self._colors = THEMES.get(theme_name, THEMES["cyber"])
        self._console = self._build_console()

    def _build_console(self) -> Console:
        c = self._colors
        theme = Theme({
            "primary": Style(color=c["primary"]),
            "secondary": Style(color=c["secondary"]),
            "accent": Style(color=c["accent"]),
            "dim": Style(color=c["dim"]),
            "error": Style(color=c["error"], bold=True),
            "success": Style(color=c["success"]),
            "user.label": Style(color=c["accent"], bold=True),
            "assistant.label": Style(color=c["primary"], bold=True),
            "tool.label": Style(color=c["secondary"], bold=True),
        })
        return Console(theme=theme)

    @property
    def console(self) -> Console:
        return self._console

    @property
    def theme_name(self) -> str:
        return self._theme_name

    def set_theme(self, theme_name: str) -> None:
        if theme_name not in THEMES:
            self.error_panel(f"Unknown theme '{theme_name}'. Available: {', '.join(THEMES)}")
            return
        self._theme_name = theme_name
        self._colors = THEMES[theme_name]
        self._console = self._build_console()
        self._console.print(f"[success]Theme switched to '{theme_name}'[/success]")

    def welcome_banner(self, model: str = "sonnet") -> None:
        banner_text = pyfiglet.figlet_format("Ultra Agent", font="slant")
        banner = Text(banner_text, style=Style(color=self._colors["primary"]))
        self._console.print(banner)

        info = Table.grid(padding=(0, 2))
        info.add_column(style="accent", justify="right")
        info.add_column(style="primary")
        info.add_row("Model", model)
        info.add_row("Theme", self._theme_name)
        info.add_row("Help", "Type /help for commands")

        self._console.print(Panel(
            info,
            border_style=Style(color=self._colors["primary"]),
            title="[bold]Ready[/bold]",
            title_align="left",
            padding=(1, 2),
        ))
        self._console.print()

    def user_panel(self, text: str) -> None:
        self._console.print(Panel(
            Text(text),
            title="[user.label]You[/user.label]",
            title_align="left",
            border_style=Style(color=self._colors["accent"]),
            padding=(0, 1),
        ))

    def assistant_panel(self, text: str) -> None:
        self._console.print(Panel(
            Markdown(text),
            title="[assistant.label]Claude[/assistant.label]",
            title_align="left",
            border_style=Style(color=self._colors["primary"]),
            padding=(0, 1),
        ))

    def thinking_panel(self, text: str) -> None:
        truncated = text[:500] + "..." if len(text) > 500 else text
        self._console.print(Panel(
            Text(truncated, style="dim"),
            title="[dim]Thinking[/dim]",
            title_align="left",
            border_style=Style(color=self._colors["dim"]),
            padding=(0, 1),
        ))

    def tool_panel(self, name: str, input_data: dict | None = None, result: str | None = None, is_error: bool = False) -> None:
        content_parts = []
        if input_data:
            import json
            input_str = json.dumps(input_data, indent=2, default=str)
            if len(input_str) > 300:
                input_str = input_str[:300] + "\n..."
            content_parts.append(f"[dim]Input:[/dim] {input_str}")
        if result is not None:
            result_str = str(result)
            if len(result_str) > 500:
                result_str = result_str[:500] + "\n..."
            style = "error" if is_error else "secondary"
            content_parts.append(f"[{style}]{result_str}[/{style}]")

        border_color = self._colors["error"] if is_error else self._colors["secondary"]
        self._console.print(Panel(
            "\n".join(content_parts) if content_parts else "[dim]...[/dim]",
            title=f"[tool.label]Tool: {name}[/tool.label]",
            title_align="left",
            border_style=Style(color=border_color),
            padding=(0, 1),
        ))

    def ralph_iteration_header(self, iteration: int, story_title: str, max_iterations: int = 10) -> None:
        self._console.print()
        self._console.rule(
            f"[bold primary]ITERATION {iteration}/{max_iterations}: {story_title}[/bold primary]",
            style=Style(color=self._colors["primary"]),
        )
        self._console.print()

    def ralph_iteration_summary(self, iteration: int, success: bool, summary: str = "") -> None:
        status = "[success]PASSED[/success]" if success else "[error]FAILED[/error]"
        self._console.print(Panel(
            f"Status: {status}\n{summary}" if summary else f"Status: {status}",
            title=f"[bold]Iteration {iteration} Result[/bold]",
            title_align="left",
            border_style=Style(color=self._colors["success"] if success else self._colors["error"]),
            padding=(0, 1),
        ))

    def ralph_complete(self, total_iterations: int, stories_completed: int, stories_total: int) -> None:
        self._console.print()
        banner = pyfiglet.figlet_format("COMPLETE", font="small")
        self._console.print(Text(banner, style="success"))
        self._console.print(Panel(
            f"Iterations: {total_iterations}\nStories completed: {stories_completed}/{stories_total}",
            title="[bold success]Ralph Loop Finished[/bold success]",
            title_align="left",
            border_style=Style(color=self._colors["success"]),
            padding=(0, 1),
        ))

    def error_panel(self, error: str) -> None:
        self._console.print(Panel(
            Text(str(error), style="error"),
            title="[error]Error[/error]",
            title_align="left",
            border_style=Style(color=self._colors["error"]),
            padding=(0, 1),
        ))

    def success(self, msg: str) -> None:
        self._console.print(f"[success]{msg}[/success]")

    def info(self, msg: str) -> None:
        self._console.print(f"[primary]{msg}[/primary]")

    def dim(self, msg: str) -> None:
        self._console.print(f"[dim]{msg}[/dim]")

    def progress_spinner(self, msg: str = "Thinking...") -> Progress:
        return Progress(
            SpinnerColumn(style=Style(color=self._colors["primary"])),
            TextColumn(f"[primary]{msg}[/primary]"),
            console=self._console,
            transient=True,
        )

    def command_table(self, commands: dict[str, str]) -> None:
        table = Table(
            title="Commands",
            border_style=Style(color=self._colors["primary"]),
            title_style="bold primary",
        )
        table.add_column("Command", style="accent")
        table.add_column("Description", style="primary")
        for cmd, desc in commands.items():
            table.add_row(cmd, desc)
        self._console.print(table)

    def prd_status_table(self, stories: list[dict]) -> None:
        table = Table(
            title="PRD Status",
            border_style=Style(color=self._colors["primary"]),
            title_style="bold primary",
        )
        table.add_column("ID", style="accent")
        table.add_column("Title", style="primary")
        table.add_column("Priority", style="secondary")
        table.add_column("Status", justify="center")
        for s in stories:
            status = "[success]DONE[/success]" if s.get("passes") else "[error]TODO[/error]"
            table.add_row(s["id"], s["title"], str(s.get("priority", "-")), status)
        self._console.print(table)

    def divider(self) -> None:
        self._console.rule(style=Style(color=self._colors["dim"]))
