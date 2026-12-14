"""Target installation, sync and inspection logic for the harness CLI."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

from .constants import (
    HARNESS_VERSION,
    OPTIONAL,
    PROJECT_DOC_TEMPLATES,
    PROJECT_TEMPLATES,
    ROOT,
    TEMPLATES,
    VALID_RUNNERS,
    runner_templates_for_runners,
    shared_pairs_for_runners,
)
from .files import (
    copy_file,
    copy_tree,
    ensure_gitignore,
    ensure_harness_symlink,
    make_symlink,
    write_project_sibling,
    write_project_template,
)

# Inherited docs a project extends through a project-owned sibling file.
PROJECT_SIBLINGS = {
    ".agents/specs.md": ".agents/specs-project.md",
    ".agents/skills/review-checklist/SKILL.md": ".agents/checkpoints-project.md",
}


def parse_runners(values: list[str]) -> list[str]:
    """Split, deduplicate and validate `--runners` values."""
    runners: list[str] = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if part and part not in runners:
                runners.append(part)
    if not runners:
        raise SystemExit(
            "at least one runner is required "
            f"(choose from: {', '.join(VALID_RUNNERS)})"
        )
    invalid = [runner for runner in runners if runner not in VALID_RUNNERS]
    if invalid:
        raise SystemExit(
            f"unknown runner(s): {', '.join(invalid)} "
            f"(choose from: {', '.join(VALID_RUNNERS)})"
        )
    return runners


def _harness_payload() -> list[str]:
    """Source-relative files the vendored `.harness/` always carries."""
    relatives = [
        "bin/harness",
        "bin/validate.py",
    ]
    relatives += [
        str(path.relative_to(ROOT))
        for path in sorted((ROOT / "bin" / "harness_lib").glob("*.py"))
    ]
    relatives += [
        str(path.relative_to(ROOT)) for path in sorted((ROOT / "schema").glob("*.json"))
    ]
    return relatives


def shared_hashes(target: Path, runners: list[str]) -> dict[str, str]:
    """Record the inherited files so the validator can reject local edits."""
    relatives = [dst for _, dst in shared_pairs_for_runners(runners)]
    relatives += [
        ".harness/bin/harness",
        ".harness/bin/validate.py",
    ]
    relatives += [
        str(path.relative_to(target))
        for path in sorted((target / ".harness" / "bin" / "harness_lib").glob("*.py"))
    ]
    relatives += [
        str(path.relative_to(target))
        for path in sorted((target / ".harness" / "schema").glob("*.json"))
    ]
    hashes: dict[str, str] = {}
    seen: set[str] = set()
    for relative in relatives:
        if relative in seen:
            continue
        seen.add(relative)
        path = target / relative
        if path.is_file():
            hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def write_vendor_marker(target: Path, runners: list[str]) -> None:
    directory = target / ".harness"
    directory.mkdir(parents=True, exist_ok=True)
    marker = {
        "mode": "vendor",
        "harness_version": HARNESS_VERSION,
        "updated": date.today().isoformat(),
        "runners": runners,
        "shared": shared_hashes(target, runners),
    }
    (directory / "VENDOR").write_text(
        json.dumps(marker, indent=2) + "\n", encoding="utf-8"
    )


def prepare_vendor_harness_dir(target: Path, force: bool) -> None:
    directory = target / ".harness"
    if directory.is_symlink():
        if not force:
            raise SystemExit(
                f"{directory} is a link to the harness source. "
                "Use --force to convert to vendor mode, or keep --mode link."
            )
        directory.unlink()
    elif directory.exists() and not directory.is_dir():
        raise SystemExit(f"{directory} exists and is not a directory")


def warn_divergent_shared(target: Path, runners: list[str]) -> None:
    """Warn before sync overwrites inherited docs a project edited locally."""
    divergent: list[str] = []
    for src_relative, dst_relative in shared_pairs_for_runners(runners):
        current = target / dst_relative
        source = ROOT / src_relative
        if (
            current.is_file()
            and not current.is_symlink()
            and source.is_file()
            and current.read_bytes() != source.read_bytes()
        ):
            divergent.append(dst_relative)
    if not divergent:
        return
    print("[warn]   sync will overwrite inherited files with local changes:")
    for relative in divergent:
        sibling = PROJECT_SIBLINGS.get(relative)
        if sibling:
            print(f"         {relative} -> {sibling}")
        else:
            print(f"         {relative} (inherited; will be restored)")
    if any(relative in PROJECT_SIBLINGS for relative in divergent):
        print("         Move the project content to the sibling first (see README).")


def install_shared(
    target: Path, mode: str, runners: list[str], force_shared: bool
) -> None:
    pairs = shared_pairs_for_runners(runners)
    if mode == "link":
        ensure_harness_symlink(target)
        for src_relative, dst_relative in pairs:
            src = ROOT / src_relative
            if not src.exists():
                raise SystemExit(f"missing shared file: {src}")
            make_symlink(src, target / dst_relative, force_shared)
        return

    prepare_vendor_harness_dir(target, force_shared)
    for src_relative, dst_relative in pairs:
        copy_file(ROOT / src_relative, target / dst_relative, force_shared)

    for src_relative in _harness_payload():
        dst_relative = f".harness/{src_relative}"
        copy_file(ROOT / src_relative, target / dst_relative, force_shared)
    harness_bin = target / ".harness" / "bin" / "harness"
    if harness_bin.is_file():
        harness_bin.chmod(harness_bin.stat().st_mode | 0o111)
    write_vendor_marker(target, runners)


def install(
    target: Path,
    mode: str,
    runners: list[str],
    name: str,
    description: str,
    force_project: bool,
    force_shared: bool,
    with_optional: list[str],
) -> None:
    target.mkdir(parents=True, exist_ok=True)
    print(
        f"Installing harness in {target} ({mode} mode; "
        f"runners: {', '.join(runners)})"
    )

    for src_relative, dst_relative in PROJECT_TEMPLATES:
        write_project_template(
            TEMPLATES / src_relative,
            target / dst_relative,
            name,
            description,
            force_project,
            runners,
        )

    for src_relative, dst_relative in runner_templates_for_runners(runners):
        write_project_template(
            ROOT / src_relative,
            target / dst_relative,
            name,
            description,
            force_project,
            runners,
        )

    for src_relative, dst_relative in PROJECT_DOC_TEMPLATES:
        write_project_sibling(
            TEMPLATES / src_relative,
            target / dst_relative,
            name,
            description,
            runners,
        )

    copy_tree(ROOT / "specs" / "_template", target / "specs" / "_template", force_project)

    for item in with_optional:
        filename = OPTIONAL.get(item)
        if filename is None:
            raise SystemExit(
                f"unknown optional doc '{item}' (choose from: {', '.join(OPTIONAL)})"
            )
        write_project_template(
            TEMPLATES / "optional" / filename,
            target / ".agents" / filename,
            name,
            description,
            force_project,
            runners,
        )

    install_shared(target, mode, runners, force_shared)
    ensure_gitignore(target, mode)

    init_path = target / "init.sh"
    if init_path.exists():
        init_path.chmod(init_path.stat().st_mode | 0o111)


def parse_with(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        for part in value.split(","):
            part = part.strip()
            if part:
                result.append(part)
    return result


def detect_mode(target: Path) -> str | None:
    if target == ROOT:
        return "self"
    harness_dir = target / ".harness"
    if harness_dir.is_symlink():
        return "link"
    if (harness_dir / "VENDOR").is_file():
        return "vendor"
    if (harness_dir / "bin" / "validate.py").is_file():
        # Legacy copy install from before the VENDOR marker; sync upgrades it.
        return "vendor"
    return None


def read_config(target: Path) -> dict:
    path = target / "harness.config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}
