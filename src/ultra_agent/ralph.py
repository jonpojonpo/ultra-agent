"""Ralph Wiggum loop engine for PRD-driven iterative development."""

from __future__ import annotations

from pathlib import Path

from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

from .agent import UltraAgent, RalphResult
from .display import Display
from .prd import PRDTracker, Story


class RalphLoop:
    """Drives the autonomous Ralph loop: iterate through PRD stories with fresh context each time."""

    def __init__(
        self,
        agent: UltraAgent,
        prd_path: Path,
        max_iterations: int = 10,
        display: Display | None = None,
    ):
        self.agent = agent
        self.prd = PRDTracker(prd_path)
        self.progress_file = Path("progress.txt")
        self.max_iterations = max_iterations
        self.iteration = 0
        self.display = display or Display()
        self._stop_requested = False

    def request_stop(self) -> None:
        """Request the loop to stop after the current iteration."""
        self._stop_requested = True

    async def run(self) -> None:
        """Run the Ralph loop until all stories are done or max iterations reached."""
        self.display.info(f"Ralph loop starting. {self.prd.summary()['remaining']} stories remaining.")
        self.display.divider()

        while self.iteration < self.max_iterations:
            if self._stop_requested:
                self.display.info("Ralph loop stopped by user.")
                break

            story = self.prd.next_incomplete_story()
            if not story:
                break

            self.iteration += 1
            self.display.ralph_iteration_header(self.iteration, story.title, self.max_iterations)

            result = await self._run_iteration(story)

            if result.success:
                self.prd.mark_complete(story.id)
                if result.learnings:
                    self._append_learnings(result.learnings)

            self.display.ralph_iteration_summary(self.iteration, result.success, result.summary)

            if result.cost_usd is not None:
                self.display.dim(f"Cost: ${result.cost_usd:.4f} | Turns: {result.num_turns}")

        # Final summary
        summary = self.prd.summary()
        self.display.ralph_complete(self.iteration, summary["completed"], summary["total"])

    async def _run_iteration(self, story: Story) -> RalphResult:
        """Execute a single iteration for one story."""
        prompt = self._build_prompt(story)

        collected_text = []
        result_info = {}

        try:
            async for msg in self.agent.ralph_iteration(prompt):
                if isinstance(msg, AssistantMessage):
                    text = UltraAgent.extract_text(msg)
                    if text:
                        collected_text.append(text)
                        self.display.assistant_panel(text)

                    # Show tool uses
                    tool_uses = UltraAgent.extract_tool_uses(msg)
                    for tu in tool_uses:
                        self.display.tool_panel(tu.name, tu.input)

                elif isinstance(msg, ResultMessage):
                    result_info = {
                        "cost_usd": msg.total_cost_usd,
                        "num_turns": msg.num_turns,
                        "is_error": msg.is_error,
                    }
        except Exception as e:
            self.display.error_panel(f"Iteration error: {e}")
            return RalphResult(success=False, summary=str(e))

        full_text = "\n".join(collected_text)
        success = not result_info.get("is_error", False)

        # Extract learnings from the response
        learnings = self._extract_learnings(full_text)

        return RalphResult(
            success=success,
            summary=full_text[-500:] if len(full_text) > 500 else full_text,
            learnings=learnings,
            cost_usd=result_info.get("cost_usd"),
            num_turns=result_info.get("num_turns", 0),
        )

    def _build_prompt(self, story: Story) -> str:
        """Compose the prompt for a single iteration."""
        progress = ""
        if self.progress_file.exists():
            progress = self.progress_file.read_text().strip()

        prd_context = f"Project: {self.prd._data.get('project', 'Unknown')}"
        if self.prd._data.get("description"):
            prd_context += f"\nDescription: {self.prd._data['description']}"

        return f"""## Context
{prd_context}

## Current Task
**{story.title}** (ID: {story.id}, Priority: {story.priority})

{story.description}

## Acceptance Criteria
{story.criteria_text()}

## Previous Learnings
{progress if progress else "None yet."}

## Instructions
1. Implement the task described above
2. Run tests to verify your changes
3. If tests pass, commit your changes with a descriptive message
4. Use the track_progress tool to document any learnings or gotchas
5. Be thorough but focused - complete this specific story only
"""

    def _extract_learnings(self, text: str) -> str:
        """Extract learnings/gotchas from the agent's response text."""
        # Look for common learning patterns in the response
        markers = ["learning:", "gotcha:", "note:", "important:"]
        lines = text.split("\n")
        learnings = []
        for line in lines:
            lower = line.strip().lower()
            if any(lower.startswith(m) for m in markers):
                learnings.append(line.strip())
        return "\n".join(learnings) if learnings else ""

    def _append_learnings(self, learnings: str) -> None:
        """Append learnings to the progress file."""
        existing = self.progress_file.read_text() if self.progress_file.exists() else ""
        header = f"\n--- Iteration {self.iteration} ---\n"
        self.progress_file.write_text(existing + header + learnings + "\n")
