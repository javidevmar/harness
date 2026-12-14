"""Static constants and installer data lists for the harness CLI."""

from pathlib import Path

HARNESS_VERSION = "2.0.0"
ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"

VALID_RUNNERS = ("t3-code", "antigravity", "opencode", "generic")

# Source-only paths that must never be copied or linked into target repositories.
EXCLUDED_SOURCE_PATHS = (
    "docs",
    "global-skills",
    "bin/harness",
    "bin/harness_lib",
    "bin/selftest.py",
)

PROJECT_TEMPLATES = [
    ("project-AGENTS.md", "AGENTS.md"),
    ("feature_list.json", "feature_list.json"),
    ("harness.config.json", "harness.config.json"),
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
    ("agents/checkpoints-project.md", ".agents/checkpoints-project.md"),
    ("agents/specs-project.md", ".agents/specs-project.md"),
]

# Inherited read-only assets shipped to every target, whatever the runner.
SHARED_CORE = [
    ("init.sh", "init.sh"),
    (".agents/specs.md", ".agents/specs.md"),
    (".agents/skills/README.md", ".agents/skills/README.md"),
    (
        ".agents/skills/review-checklist/SKILL.md",
        ".agents/skills/review-checklist/SKILL.md",
    ),
    (".agents/skills/sdd-spec/SKILL.md", ".agents/skills/sdd-spec/SKILL.md"),
    (
        ".agents/skills/tdd-handoff/SKILL.md",
        ".agents/skills/tdd-handoff/SKILL.md",
    ),
    (
        ".agents/skills/epic-workflow/SKILL.md",
        ".agents/skills/epic-workflow/SKILL.md",
    ),
    (
        ".agents/skills/session-close/SKILL.md",
        ".agents/skills/session-close/SKILL.md",
    ),
    (
        ".agents/skills/harness-sync/SKILL.md",
        ".agents/skills/harness-sync/SKILL.md",
    ),
    (".agents/skills/gh-stack/SKILL.md", ".agents/skills/gh-stack/SKILL.md"),
    (".agents/skills/gh-stack/LICENSE", ".agents/skills/gh-stack/LICENSE"),
    (
        ".agents/skills/gh-stack/references/commands.md",
        ".agents/skills/gh-stack/references/commands.md",
    ),
    (
        ".agents/skills/gh-stack/references/stack-design.md",
        ".agents/skills/gh-stack/references/stack-design.md",
    ),
    (
        ".agents/skills/gh-stack/references/troubleshooting.md",
        ".agents/skills/gh-stack/references/troubleshooting.md",
    ),
]

# Runner-specific inherited assets (shared files and adapter agents/commands).
RUNNER_SHARED = {
    "t3-code": [
        (
            ".agents/skills/harness-orchestrator/SKILL.md",
            ".agents/skills/harness-orchestrator/SKILL.md",
        ),
    ],
    "antigravity": [
        (
            ".agents/skills/harness-orchestrator/SKILL.md",
            ".agents/skills/harness-orchestrator/SKILL.md",
        ),
    ],
    "opencode": [
        ("adapters/opencode/agents/leader.md", ".opencode/agents/leader.md"),
        (
            "adapters/opencode/agents/spec-author.md",
            ".opencode/agents/spec-author.md",
        ),
        (
            "adapters/opencode/agents/test-generator.md",
            ".opencode/agents/test-generator.md",
        ),
        (
            "adapters/opencode/agents/implementer.md",
            ".opencode/agents/implementer.md",
        ),
        (
            "adapters/opencode/agents/reviewer.md",
            ".opencode/agents/reviewer.md",
        ),
        (
            "adapters/opencode/commands/next-feature.md",
            ".opencode/commands/next-feature.md",
        ),
        (
            "adapters/opencode/commands/close-session.md",
            ".opencode/commands/close-session.md",
        ),
    ],
    "generic": [],
}

# Runner-specific project templates rendered with project values (not shared).
RUNNER_TEMPLATES = {
    "opencode": [
        ("adapters/opencode/opencode.json", "opencode.json"),
    ],
}

OPTIONAL = {
    "data-model": "data-model.md",
    "data-sources": "data-sources.md",
}


def is_excluded_source_path(relative: str) -> bool:
    """Return True when a relative path falls under a source-only excluded prefix."""
    parts = Path(relative).parts
    if not parts:
        return False
    for excluded in EXCLUDED_SOURCE_PATHS:
        prefix = Path(excluded).parts
        if parts[: len(prefix)] == prefix:
            return True
    return False


def shared_pairs_for_runners(runners: list[str]) -> list[tuple[str, str]]:
    """All shared (src, dst) pairs for the given runners, deduplicated by dst."""
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for src, dst in SHARED_CORE:
        if dst not in seen:
            pairs.append((src, dst))
            seen.add(dst)
    for runner in runners:
        for src, dst in RUNNER_SHARED.get(runner, []):
            if dst not in seen:
                pairs.append((src, dst))
                seen.add(dst)
    return pairs


def runner_templates_for_runners(runners: list[str]) -> list[tuple[str, str]]:
    """Runner-specific project templates, deduplicated by dst in stable order."""
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for runner in runners:
        for src, dst in RUNNER_TEMPLATES.get(runner, []):
            if dst not in seen:
                pairs.append((src, dst))
                seen.add(dst)
    return pairs
