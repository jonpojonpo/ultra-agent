"""YAML configuration loader for system prompts and themes."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


DEFAULT_CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "config"


@dataclass
class AgentConfig:
    """Configuration for the Ultra Agent."""

    model: str = "sonnet"
    theme: str = "cyber"
    system_prompt: str = ""
    custom_prompt: str = ""
    permission_mode: str = "acceptEdits"
    max_thinking_tokens: int = 8192
    ralph_max_iterations: int = 10
    fitness_coach_path: str = str(Path.home() / "fitness-coach")
    zwift_workouts_dir: str = str(Path.home() / "Documents" / "Zwift" / "Workouts")
    zwift_activities_dir: str = str(Path.home() / "Documents" / "Zwift" / "Activities")
    strava_client_id: str = ""
    strava_client_secret: str = ""
    dangerous_commands: list[str] = field(default_factory=lambda: [
        "rm -rf /",
        "rm -rf ~",
        "mkfs",
        "dd if=",
        ":(){:|:&};:",
        "chmod -R 777 /",
        "mv /* /dev/null",
        "> /dev/sda",
        "shutdown",
        "reboot",
        "halt",
        "poweroff",
        "init 0",
        "init 6",
    ])

    @classmethod
    def load(cls, config_dir: Path | None = None, overrides: dict | None = None) -> AgentConfig:
        config_dir = config_dir or DEFAULT_CONFIG_DIR
        config = cls()

        # Load system prompt
        prompt_file = config_dir / "system_prompt.yaml"
        if prompt_file.exists():
            data = yaml.safe_load(prompt_file.read_text()) or {}
            config.system_prompt = data.get("system_prompt", "")
            config.custom_prompt = data.get("custom_prompt", "")

        # Load theme defaults
        theme_file = config_dir / "themes.yaml"
        if theme_file.exists():
            data = yaml.safe_load(theme_file.read_text()) or {}
            config.theme = data.get("default_theme", config.theme)

        # Load Strava credentials: local .env first, then fitness-coach fallback
        env_candidates = [
            config_dir / ".env",
            Path(config.fitness_coach_path) / "config" / ".env",
        ]
        for env_path in env_candidates:
            if env_path.exists():
                for line in env_path.read_text().splitlines():
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, _, value = line.partition("=")
                        key, value = key.strip(), value.strip()
                        if key == "STRAVA_CLIENT_ID" and not config.strava_client_id:
                            config.strava_client_id = value
                        elif key == "STRAVA_CLIENT_SECRET" and not config.strava_client_secret:
                            config.strava_client_secret = value

        # Apply CLI overrides
        if overrides:
            for key, value in overrides.items():
                if value is not None and hasattr(config, key):
                    setattr(config, key, value)

        return config

    def save(self, config_dir: Path | None = None) -> None:
        config_dir = config_dir or DEFAULT_CONFIG_DIR
        config_dir.mkdir(parents=True, exist_ok=True)

        prompt_data = {
            "system_prompt": self.system_prompt,
            "custom_prompt": self.custom_prompt,
        }
        (config_dir / "system_prompt.yaml").write_text(yaml.dump(prompt_data, default_flow_style=False))
