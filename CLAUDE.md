# Ultra Agent

A Python-based Claude agent built on the Claude Agent SDK with Strava fitness coaching and Zwift integration.

## Project Structure

- `src/ultra_agent/` - Main package
  - `main.py` - Entry point, CLI arg parsing
  - `agent.py` - Core agent wrapping ClaudeSDKClient
  - `ralph.py` - Ralph Wiggum autonomous loop engine
  - `prd.py` - PRD parser/tracker
  - `commands.py` - Slash command registry
  - `display.py` - Rich display system
  - `config.py` - YAML config loader
  - `tools/custom_tools.py` - Custom MCP tools
- `config/` - YAML config and credentials
- `templates/` - PRD templates

## Setup

1. Clone the repo and install dependencies:
   ```bash
   uv sync
   ```

2. Copy `config/example.env` to `config/.env` and add your Strava credentials:
   ```bash
   cp config/example.env config/.env
   ```

3. Run:
   ```bash
   uv run ultra-agent
   ```

## Requirements

- Python 3.10+
- `uv` for package management
- Node.js / `npx` (for the filesystem MCP server)
- `~/fitness-coach/` repo cloned alongside this project (for Strava MCP)

## MCP Servers

Three MCP servers are wired in:

1. **agent_tools** - In-process SDK tools (progress tracking, PRD status)
2. **fitness_coach** - Strava-connected fitness coaching (from `~/fitness-coach/`)
3. **zwift_fs** - Filesystem access to `~/Documents/Zwift/Workouts/` and `~/Documents/Zwift/Activities/`

## Zwift Integration (macOS)

The agent can read/write to your Zwift directories:
- `~/Documents/Zwift/Workouts/` - Custom .zwo workout files
- `~/Documents/Zwift/Activities/` - Recorded .fit activity files

Use `/training` to generate progressive overload plans and have the agent write .zwo files directly to your Zwift Workouts folder.

## Key Commands

- `/training [weeks] [--type TYPE]` - Generate Zwift training plan (types: general, base, build, peak, recovery, ftp-builder)
- `/fitness` - Show current fitness status from Strava
- `/help` - Show all commands

## Key Patterns

- Interactive mode uses `ClaudeSDKClient` for session continuity
- Ralph mode uses `query()` for fresh context per iteration
- All display output goes through `display.py` Rich panels
- Config loaded from `config/` YAML files, credentials from `config/.env`
