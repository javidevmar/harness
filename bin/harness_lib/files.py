"""Filesystem helpers shared by the harness installer commands."""

from __future__ import annotations

import json
import os
import shutil
from datetime import date
from pathlib import Path

from .constants import HARNESS_VERSION, ROOT
from .merge_driver import GITATTRIBUTES_RULE


def render(
    text: str,
    name: str,
    description: str,
    json_mode: bool,
    runners: list[str] | None = None,
) -> str:
    if json_mode:
        name_value = json.dumps(name)[1:-1]
        description_value = json.dumps(description)[1:-1]
    else:
        name_value = name
        description_value = description
    return (
        text.replace("{{PROJECT_NAME}}", name_value)
        .replace("{{PROJECT_DESCRIPTION}}", description_value)
        .replace("{{HARNESS_VERSION}}", HARNESS_VERSION)
        .replace("{{DATE}}", date.today().isoformat())
        .replace("{{RUNNERS_JSON}}", json.dumps(runners or []))
    )


def rel(target: Path) -> str:
    try:
        return str(target.relative_to(Path.cwd()))
    except ValueError:
        return str(target)


def write_project_template(
    src: Path,
    dst: Path,
    name: str,
    description: str,
    force: bool,
    runners: list[str] | None = None,
) -> None:
    if dst.exists() or dst.is_symlink():
        if not force:
            print(f"[skip]   {rel(dst)} (exists; use --force to overwrite)")
            return
        if dst.is_dir() and not dst.is_symlink():
            raise SystemExit(f"refusing to replace directory with file: {dst}")
        dst.unlink()
    if not src.is_file():
        raise SystemExit(f"missing template: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    text = render(
        src.read_text(encoding="utf-8"),
        name,
        description,
        dst.suffix == ".json",
        runners,
    )
    if dst.suffix == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"rendered invalid JSON for {dst}: {exc}") from exc
    dst.write_text(text, encoding="utf-8")
    print(f"[create] {rel(dst)}")


def write_project_sibling(
    src: Path,
    dst: Path,
    name: str,
    description: str,
    runners: list[str] | None = None,
) -> None:
    """Create a project-owned `-project` sibling only when it is missing."""
    if dst.exists() or dst.is_symlink():
        return
    write_project_template(
        src, dst, name, description, force=False, runners=runners
    )


def copy_file(src: Path, dst: Path, force: bool) -> None:
    if not src.is_file():
        raise SystemExit(f"missing shared file: {src}")
    if dst.is_symlink():
        # Shared symlinks are always refreshed into real copies. Only real
        # project files need --force.
        dst.unlink()
    elif dst.exists():
        if not force:
            print(f"[skip]   {rel(dst)} (exists; use sync to refresh)")
            return
        if dst.is_dir():
            raise SystemExit(f"refusing to replace directory with file: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    print(f"[copy]   {rel(dst)}")


def copy_tree(src: Path, dst: Path, force: bool) -> None:
    if not src.is_dir():
        raise SystemExit(f"missing template directory: {src}")
    for path in sorted(src.rglob("*")):
        if path.is_file():
            copy_file(path, dst / path.relative_to(src), force)


def make_symlink(src: Path, dst: Path, force: bool) -> None:
    src = src.resolve()
    want = os.path.relpath(src, start=dst.parent)
    if dst.is_symlink():
        current = os.readlink(dst)
        if current == want:
            return
        # Shared symlinks are always refreshed: a cloned target may point at an
        # old harness location. Only real files need --force.
        dst.unlink()
    elif dst.exists():
        if not force:
            print(f"[skip]   {rel(dst)} (exists; use --force / sync)")
            return
        if dst.is_dir():
            raise SystemExit(f"refusing to replace directory: {dst}")
        dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.symlink_to(want)
    print(f"[link]   {rel(dst)} -> {want}")


def ensure_harness_symlink(target: Path) -> None:
    link = target / ".harness"
    want = os.path.relpath(ROOT, start=target)
    if link.is_symlink():
        current = os.readlink(link)
        if current == want:
            return
        link.unlink()
    elif link.exists():
        raise SystemExit(
            f"{link} already exists as a real directory. "
            "Use --mode vendor or remove it manually."
        )
    link.symlink_to(want)
    print(f"[link]   .harness -> {want}")


def ensure_gitignore(target: Path, mode: str) -> None:
    path = target / ".gitignore"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    normalized = {line.strip() for line in lines}
    if mode == "link":
        if ".harness/" not in normalized:
            with path.open("a", encoding="utf-8") as handle:
                if lines and lines[-1].strip():
                    handle.write("\n")
                handle.write("# Shared SDD harness (recreate with `harness init .`)\n")
                handle.write(".harness/\n")
            print("[write]  .gitignore (.harness/)")
    elif mode == "vendor" and ".harness/" in normalized:
        print(
            "[warn]   .gitignore still ignores .harness/; "
            "remove it to commit the vendored harness"
        )


def ensure_gitattributes(target: Path) -> None:
    path = target / ".gitattributes"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    if any(line.strip() == GITATTRIBUTES_RULE for line in lines):
        return
    with path.open("a", encoding="utf-8") as handle:
        if lines and lines[-1].strip():
            handle.write("\n")
        handle.write(GITATTRIBUTES_RULE + "\n")
    print(f"[write]  .gitattributes ({GITATTRIBUTES_RULE})")
