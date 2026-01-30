"""PRD (Product Requirements Document) parser and tracker."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path


@dataclass
class Story:
    """A single user story / task in the PRD."""

    id: str
    title: str
    description: str
    acceptance_criteria: list[str] = field(default_factory=list)
    passes: bool = False
    priority: int = 0

    def criteria_text(self) -> str:
        if not self.acceptance_criteria:
            return "None specified."
        return "\n".join(f"- {c}" for c in self.acceptance_criteria)


class PRDTracker:
    """Manages PRD state: loading, querying, and updating stories."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._data: dict = {}
        self._stories: list[Story] = []
        self.load()

    def load(self) -> None:
        """Load the PRD from disk."""
        if not self.path.exists():
            raise FileNotFoundError(f"PRD file not found: {self.path}")

        raw = json.loads(self.path.read_text())
        self._data = raw
        self._stories = []

        for item in raw.get("stories", []):
            self._stories.append(Story(
                id=item["id"],
                title=item["title"],
                description=item.get("description", ""),
                acceptance_criteria=item.get("acceptance_criteria", []),
                passes=item.get("passes", False),
                priority=item.get("priority", 0),
            ))

    def save(self) -> None:
        """Persist current state to disk."""
        self._data["stories"] = [asdict(s) for s in self._stories]
        self.path.write_text(json.dumps(self._data, indent=2) + "\n")

    @property
    def stories(self) -> list[Story]:
        return list(self._stories)

    def next_incomplete_story(self) -> Story | None:
        """Return the highest-priority incomplete story, or None if all done."""
        incomplete = [s for s in self._stories if not s.passes]
        if not incomplete:
            return None
        incomplete.sort(key=lambda s: s.priority)
        return incomplete[0]

    def mark_complete(self, story_id: str) -> None:
        """Mark a story as passing and save."""
        for story in self._stories:
            if story.id == story_id:
                story.passes = True
                self.save()
                return
        raise ValueError(f"Story not found: {story_id}")

    def all_complete(self) -> bool:
        return all(s.passes for s in self._stories)

    def summary(self) -> dict:
        """Return stats for display."""
        total = len(self._stories)
        done = sum(1 for s in self._stories if s.passes)
        return {
            "total": total,
            "completed": done,
            "remaining": total - done,
            "stories": [asdict(s) for s in self._stories],
        }

    def story_list_for_display(self) -> list[dict]:
        """Return story dicts suitable for Display.prd_status_table()."""
        return [
            {
                "id": s.id,
                "title": s.title,
                "priority": s.priority,
                "passes": s.passes,
            }
            for s in self._stories
        ]


def generate_prd_template() -> dict:
    """Generate a starter PRD template."""
    return {
        "project": "My Project",
        "description": "Project description here",
        "stories": [
            {
                "id": "STORY-001",
                "title": "Example story",
                "description": "Implement the first feature",
                "acceptance_criteria": [
                    "Feature works as expected",
                    "Tests pass",
                    "No regressions",
                ],
                "passes": False,
                "priority": 1,
            },
            {
                "id": "STORY-002",
                "title": "Second story",
                "description": "Implement the second feature",
                "acceptance_criteria": [
                    "Feature works as expected",
                    "Tests pass",
                ],
                "passes": False,
                "priority": 2,
            },
        ],
    }
