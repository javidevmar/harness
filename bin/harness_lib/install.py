"""Target installation, sync and inspection logic for the harness CLI."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

from .constants import (
    HARNESS_VERSION,
    OPTIONAL,
    PROJECT_DOC_TEMPLATES,
    PROJECT_TEMPLATES,
    ROOT,
    RUNNER_SHARED,
    TEMPLATES,
    VALID_RUNNERS,
    is_excluded_source_path,
    runner_templates_for_runners,
    shared_pairs_for_runners,
)
from .files import (
    copy_file,
    copy_tree,
    ensure_gitattributes,
    ensure_gitignore,
    ensure_harness_symlink,
    make_symlink,
    write_project_sibling,
    write_project_template,
)
from .merge_driver import (
    GIT_CONFIG_DRIVER_KEY,
    GIT_CONFIG_DRIVER_VALUE,
    GIT_CONFIG_NAME_KEY,
    GIT_CONFIG_NAME_VALUE,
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
    """Source-relative files the vendored `.harness/` carries (validator + schemas only).

    The `harness` CLI lives at the machine level and is never vendored into targets.
    """
    relatives = [
        "bin/validate.py",
    ]
    relatives += [
        str(path.relative_to(ROOT)) for path in sorted((ROOT / "schema").glob("*.json"))
    ]
    return relatives


def shared_hashes(target: Path, runners: list[str]) -> dict[str, str]:
    """Record the inherited files so the validator can reject local edits."""
    relatives = [dst for _, dst in shared_pairs_for_runners(runners)]
    relatives += [
        ".harness/bin/validate.py",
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


def read_vendor_marker(target: Path) -> dict:
    """Read an existing `.harness/VENDOR` manifest, or return an empty dict."""
    marker_path = target / ".harness" / "VENDOR"
    if not marker_path.is_file():
        return {}
    try:
        data = json.loads(marker_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _prune_empty_dirs(start: Path, stop_at: set[Path]) -> None:
    """Remove empty intermediate directories upward without removing stop_at roots."""
    current = start
    while current not in stop_at:
        try:
            if not current.is_dir() or current.is_symlink() or any(current.iterdir()):
                break
            current.rmdir()
        except OSError:
            break
        current = current.parent


def _resolve_within_target(target: Path, relative: str) -> Path | None:
    """Resolve a manifest-relative path inside target, rejecting escapes."""
    rel_path = Path(relative)
    if not relative or rel_path.is_absolute() or ".." in rel_path.parts:
        return None
    target_root = target.resolve()
    candidate = target / rel_path
    try:
        candidate.parent.resolve().relative_to(target_root)
    except ValueError:
        return None
    if candidate.resolve() == target_root:
        return None
    return candidate


def cleanup_obsolete_vendor_shared(
    target: Path, old_shared: dict, keep_paths: set[str]
) -> None:
    """Delete unmodified inherited files dropped from the vendor manifest."""
    if not isinstance(old_shared, dict):
        return
    stop_at = {
        target,
        target / ".agents",
        target / ".agents" / "skills",
        target / ".harness",
    }
    for rel_path in sorted(old_shared):
        if rel_path in keep_paths or not isinstance(rel_path, str):
            continue
        expected_sha = old_shared.get(rel_path)
        candidate = _resolve_within_target(target, rel_path)
        if candidate is None:
            print(f"[warn]   ignoring invalid manifest path during cleanup: {rel_path}")
            continue
        if not candidate.exists() and not candidate.is_symlink():
            continue
        if candidate.is_symlink() or not candidate.is_file():
            print(
                f"[warn]   obsolete inherited path is not a regular file, keeping: {rel_path}"
            )
            continue
        actual_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if isinstance(expected_sha, str) and actual_sha == expected_sha:
            candidate.unlink()
            _prune_empty_dirs(candidate.parent, stop_at)
            print(f"[clean]  {rel_path} (removed from harness manifest)")
        else:
            print(
                f"[warn]   obsolete inherited file has local changes, keeping: {rel_path}"
            )


def cleanup_obsolete_link_shared(target: Path, runners: list[str]) -> None:
    """Unlink stale runner symlinks pointing into the harness source repo."""
    active_dsts = {dst for _, dst in shared_pairs_for_runners(runners)}
    all_runner_dsts = {
        dst for entries in RUNNER_SHARED.values() for _, dst in entries
    }
    stop_at = {
        target,
        target / ".agents",
        target / ".agents" / "skills",
        target / ".harness",
    }
    source_root = ROOT.resolve()
    for dst in sorted(all_runner_dsts - active_dsts):
        candidate = target / dst
        if not candidate.is_symlink():
            continue
        link_target = (candidate.parent / os.readlink(candidate)).resolve()
        try:
            link_target.relative_to(source_root)
        except ValueError:
            continue
        candidate.unlink()
        _prune_empty_dirs(candidate.parent, stop_at)
        print(f"[clean]  {dst} (runner removed)")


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


def warn_vendor_sync_git_state(
    target: Path, config: dict | None = None
) -> None:
    """Warn when vendor sync runs on a protected branch or dirty tree."""
    try:
        inside = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return

    protected = {"main", "master", "development"}
    git_config = (config or {}).get("git")
    if isinstance(git_config, dict):
        configured = git_config.get("protected_branches")
        if isinstance(configured, list):
            protected.update(
                item for item in configured if isinstance(item, str) and item
            )

    branch_result = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    branch = branch_result.stdout.strip()
    if branch_result.returncode == 0 and branch in protected:
        print(
            f"[warn]   syncing vendor harness on protected branch '{branch}'; "
            "recommended flow: update default branch -> create a dedicated "
            "chore/<name> branch (e.g. 'harness git prepare sync_harness "
            "--prefix chore --approved') -> sync -> PR & merge"
        )

    status = subprocess.run(
        ["git", "-C", str(target), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    if status.returncode == 0 and status.stdout.strip():
        print(
            "[warn]   target working tree has uncommitted changes; reconcile "
            "harness sync on a clean dedicated branch before merging into the "
            "default branch"
        )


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
    for src_relative, dst_relative in pairs:
        if is_excluded_source_path(src_relative) or is_excluded_source_path(dst_relative):
            raise SystemExit(
                f"refusing to install excluded source path: {src_relative} -> {dst_relative}"
            )
    if mode == "link":
        ensure_harness_symlink(target)
        for src_relative, dst_relative in pairs:
            src = ROOT / src_relative
            if not src.exists():
                raise SystemExit(f"missing shared file: {src}")
            make_symlink(src, target / dst_relative, force_shared)
        cleanup_obsolete_link_shared(target, runners)
        return

    old_shared = read_vendor_marker(target).get("shared", {})
    prepare_vendor_harness_dir(target, force_shared)
    for src_relative, dst_relative in pairs:
        copy_file(ROOT / src_relative, target / dst_relative, force_shared)

    payload = _harness_payload()
    for src_relative in payload:
        if is_excluded_source_path(src_relative):
            raise SystemExit(
                f"refusing to vendor excluded source path: {src_relative}"
            )
        dst_relative = f".harness/{src_relative}"
        copy_file(ROOT / src_relative, target / dst_relative, force_shared)
    # Remove any legacy vendored CLI copies; the CLI lives at machine level only.
    stale_cli = target / ".harness" / "bin" / "harness"
    if stale_cli.is_file() or stale_cli.is_symlink():
        stale_cli.unlink()
        print("[clean]  .harness/bin/harness (CLI lives at machine level)")
    stale_lib = target / ".harness" / "bin" / "harness_lib"
    if stale_lib.is_dir() and not stale_lib.is_symlink():
        shutil.rmtree(stale_lib)
        print("[clean]  .harness/bin/harness_lib/ (CLI lives at machine level)")
    keep_paths = {dst for _, dst in pairs} | {f".harness/{src}" for src in payload}
    cleanup_obsolete_vendor_shared(target, old_shared, keep_paths)
    write_vendor_marker(target, runners)


def configure_feature_list_merge_driver(target: Path) -> None:
    """Configure the repository-local merge driver when target is a git repo."""
    try:
        inside = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return

    settings = (
        (GIT_CONFIG_NAME_KEY, GIT_CONFIG_NAME_VALUE),
        (GIT_CONFIG_DRIVER_KEY, GIT_CONFIG_DRIVER_VALUE),
    )
    for key, value in settings:
        current = subprocess.run(
            ["git", "-C", str(target), "config", "--local", "--get", key],
            capture_output=True,
            text=True,
            check=False,
        )
        if current.returncode == 0 and current.stdout.strip() == value:
            continue
        updated = subprocess.run(
            ["git", "-C", str(target), "config", "--local", key, value],
            capture_output=True,
            text=True,
            check=False,
        )
        if updated.returncode == 0:
            print(f"[config] {key}")
        else:
            detail = ((updated.stderr or "") + (updated.stdout or "")).strip()
            print(f"[warn]   could not set git config {key}: {detail}")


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
    ensure_gitattributes(target)
    configure_feature_list_merge_driver(target)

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
