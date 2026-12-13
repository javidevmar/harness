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
    SHARED,
    TEMPLATES,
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


def shared_hashes(target: Path) -> dict[str, str]:
    """Record the inherited files so the validator can reject local edits."""
    relatives = list(SHARED) + [".harness/bin/validate.py"]
    relatives += [
        str(path.relative_to(target))
        for path in sorted((target / ".harness" / "schema").glob("*.json"))
    ]
    hashes: dict[str, str] = {}
    for relative in relatives:
        path = target / relative
        if path.is_file():
            hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def write_vendor_marker(target: Path) -> None:
    directory = target / ".harness"
    directory.mkdir(parents=True, exist_ok=True)
    marker = {
        "mode": "vendor",
        "harness_version": HARNESS_VERSION,
        "updated": date.today().isoformat(),
        "shared": shared_hashes(target),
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


def warn_divergent_shared(target: Path) -> None:
    """Warn before sync overwrites inherited docs a project edited locally."""
    divergent: list[str] = []
    for relative in SHARED:
        current = target / relative
        source = ROOT / relative
        if (
            current.is_file()
            and source.is_file()
            and current.read_bytes() != source.read_bytes()
        ):
            divergent.append(relative)
    if not divergent:
        return
    print("[warn]   sync will overwrite inherited files with local changes:")
    for relative in divergent:
        path = Path(relative)
        sibling = path.with_name(f"{path.stem}-project.md")
        print(f"         {relative} -> {sibling}")
    print("         Move the project content to the sibling first (see README).")


def install_shared(target: Path, mode: str, force_shared: bool) -> None:
    if mode == "link":
        ensure_harness_symlink(target)
        for relative in SHARED:
            src = ROOT / relative
            if not src.exists():
                raise SystemExit(f"missing shared file: {src}")
            make_symlink(src, target / relative, force_shared)
        return

    prepare_vendor_harness_dir(target, force_shared)
    for relative in SHARED:
        copy_file(ROOT / relative, target / relative, force_shared)
    copy_file(ROOT / "bin" / "validate.py", target / ".harness" / "bin" / "validate.py", force_shared)
    copy_tree(ROOT / "schema", target / ".harness" / "schema", force_shared)
    write_vendor_marker(target)


def install(
    target: Path,
    mode: str,
    name: str,
    description: str,
    force_project: bool,
    force_shared: bool,
    with_optional: list[str],
) -> None:
    target.mkdir(parents=True, exist_ok=True)
    print(f"Installing harness in {target} ({mode} mode)")

    for src_relative, dst_relative in PROJECT_TEMPLATES:
        write_project_template(
            TEMPLATES / src_relative,
            target / dst_relative,
            name,
            description,
            force_project,
        )

    for src_relative, dst_relative in PROJECT_DOC_TEMPLATES:
        write_project_sibling(
            TEMPLATES / src_relative,
            target / dst_relative,
            name,
            description,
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
        )

    install_shared(target, mode, force_shared)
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
