"""Static constants and installer data lists for the harness CLI."""

from pathlib import Path

HARNESS_VERSION = "1.2.0"
ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"

PROJECT_TEMPLATES = [
    ("project-AGENTS.md", "AGENTS.md"),
    ("feature_list.json", "feature_list.json"),
    ("harness.config.json", "harness.config.json"),
    ("opencode.json", "opencode.json"),
    ("agents/architecture.md", ".agents/architecture.md"),
    ("agents/conventions.md", ".agents/conventions.md"),
    ("agents/style.md", ".agents/style.md"),
    ("agents/environment.md", ".agents/environment.md"),
    ("agents/status.md", ".agents/status.md"),
    ("progress/current.md", "progress/current.md"),
    ("progress/history.md", "progress/history.md"),
]

# Project-owned siblings for inherited docs. Created once, never overwritten.
PROJECT_DOC_TEMPLATES = [
    ("CHECKPOINTS-project.md", "CHECKPOINTS-project.md"),
    ("agents/specs-project.md", ".agents/specs-project.md"),
]

SHARED = [
    "CHECKPOINTS.md",
    "init.sh",
    ".agents/specs.md",
    ".agents/skills/README.md",
    ".opencode/agents/leader.md",
    ".opencode/agents/spec-author.md",
    ".opencode/agents/test-generator.md",
    ".opencode/agents/implementer.md",
    ".opencode/agents/reviewer.md",
    ".opencode/agents/github-handler.md",
    ".opencode/commands/next-feature.md",
    ".opencode/commands/close-session.md",
    ".agents/skills/gh-stack/SKILL.md",
    ".agents/skills/gh-stack/LICENSE",
    ".agents/skills/gh-stack/references/commands.md",
    ".agents/skills/gh-stack/references/stack-design.md",
    ".agents/skills/gh-stack/references/troubleshooting.md",
]

OPTIONAL = {
    "data-model": "data-model.md",
    "data-sources": "data-sources.md",
}
