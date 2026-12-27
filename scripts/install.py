#!/usr/bin/env python3
"""Install the quality-code master for Codex and Claude Code."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


GLOBAL_START = "<!-- quality-code-global:start -->"
GLOBAL_END = "<!-- quality-code-global:end -->"
GLOBAL_BLOCK = f"""{GLOBAL_START}
## Quality-code project bootstrap

- When creating a software project, run `~/.local/bin/quality-code init .` before implementation.
- In an existing software project without `.quality/quality.toml`, run `~/.local/bin/quality-code adopt .` before implementation.
- Preserve existing project content and resolve any reported collision instead of overwriting it.
{GLOBAL_END}
"""


class InstallError(RuntimeError):
    pass


DELEGATION_START = "<!-- quality-code-delegation:start -->"
DELEGATION_END = "<!-- quality-code-delegation:end -->"


def merge_managed(existing: str, block: str, start_marker: str, end_marker: str) -> str:
    starts, ends = existing.count(start_marker), existing.count(end_marker)
    if starts or ends:
        if starts != 1 or ends != 1 or existing.index(end_marker) < existing.index(start_marker):
            raise InstallError("global instruction file has malformed or duplicate quality-code markers")
        start = existing.index(start_marker)
        end = existing.index(end_marker, start) + len(end_marker)
        parts = [part.strip() for part in (existing[:start], block, existing[end:]) if part.strip()]
        return "\n\n".join(parts) + "\n"
    return existing.rstrip() + "\n\n" + block if existing.strip() else block


def merge_block(existing: str, modules: list[str] | None = None) -> str:
    block = GLOBAL_BLOCK
    if modules is not None and modules != ["code", "visuals"]:
        suffix = " --modules " + ",".join(modules)
        block = block.replace(" init .`", " init ." + suffix + "`").replace(" adopt .`", " adopt ." + suffix + "`")
    return merge_managed(existing, block, GLOBAL_START, GLOBAL_END)


def module_api(master: Path):
    spec = importlib.util.spec_from_file_location("quality_install_engine", master / "scripts" / "quality_code.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    return engine


def delegation_block(master: Path, modules: list[str] | None = None) -> str:
    template = master / "assets/project/AGENTS.md"
    content = template.read_text(encoding="utf-8")
    engine = module_api(master)
    selected = engine.configured_modules({"quality_modules": modules}) if modules is not None else list(engine.MODULE_NAMES)
    if content.strip() != engine.compose_instructions(master, list(engine.MODULE_NAMES)).strip():
        raise InstallError("canonical full template differs from module sources; regenerate it first")
    # Route to the composed project policy without duplicating it in each session.
    prefix = (DELEGATION_START + "\n## Quality Code project defaults\n\n"
              "Before implementation, check that the managed AGENTS.md block matches the selected public modules. "
              "For a stale block, run `~/.local/bin/quality-code upgrade --dry-run .`, then "
              "`~/.local/bin/quality-code upgrade .` if the dry run succeeds. "
              "Preserve project-specific content and resolve any reported collisions or legacy module choices.\n\n"
              "The project's managed AGENTS.md owns the complete selected AethDesign standards policy, "
              "with the visual baseline in `.quality/visuals.md`. "
              "Use it when already supplied by the runtime. Read missing details from " + str(template) + ".\n\n"
              "Installed defaults: " + ", ".join(selected) + ". Upgrades preserve supported project selections.\n\n")
    fallback = ("Fallback while project policy is unavailable: preserve risk lanes, safety, permissions and "
                "required independent verification. Do not claim unavailable evidence passed.\n\n")
    fallback += ("Secret-access boundary: never read or interact with .env variants (including examples), secret/credential/private-key files or stores, "
                 "or secret/credentials/sensitive/private/scr-labelled project folders without explicit user authorization for the relevant path/category and operation. "
                 "Exclude indirect searches, scripts, symlinks and helper access too; only minimal avoidance metadata is allowed. "
                 "Generic build/debug/audit/deploy instructions are not permission. "
                 "A development, test or build command the project already defines may load its own .env files while it runs, as long as no value is shown, logged or sent anywhere; read its definition first and ask if you cannot tell; "
                 "opening or editing those files and deploy, release or production commands still need permission. "
                 "Keep authorized secret values out of output and artifacts; block only dependent work. "
                 "See the shared foundation for the full boundary.\n\n")
    if "visuals" in selected:
        fallback += ("Quality Visuals: only for work people can see. Before that work, read the project's `.quality/visuals.md`, or "
                     + str(master / "assets/modules/visuals.md") + " when the project has none. "
                     "New or substantially redesigned frontends require desktop/mobile evidence and fresh independent visual review; fix blocking baseline findings before completion.\n\n")
    return prefix + fallback + DELEGATION_END + "\n"


def merged_global(path: Path, delegation: str, modules: list[str] | None = None) -> str:
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    # Validate delegation markers in the ORIGINAL text before bootstrap replacement
    # can erase malformed nested markers. Neither validation call writes a file.
    merge_managed(existing, delegation, DELEGATION_START, DELEGATION_END)
    # Reject overlapping blocks before merging either, preserving surrounding instructions.
    if GLOBAL_START in existing and DELEGATION_START in existing:
        g0, g1 = existing.index(GLOBAL_START), existing.find(GLOBAL_END)
        d0, d1 = existing.index(DELEGATION_START), existing.find(DELEGATION_END)
        if g1 >= 0 and d1 >= 0 and not (g1 < d0 or d1 < g0):
            raise InstallError("global quality-code marker blocks overlap")
    return merge_managed(merge_block(existing, modules), delegation, DELEGATION_START, DELEGATION_END).rstrip() + "\n"


def install_skill(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    destination = destination.resolve()  # A linked folder may be on another volume; stage next to the real one.
    # Copy everything first, then swap files in one by one. An interruption leaves
    # each installed file either old or new, never half written.
    with tempfile.TemporaryDirectory(prefix=".quality-code-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "skill"
        staged.mkdir()
        # Only ship the audited runtime distribution, never checkout history or local state.
        for name in ("LICENSE", "SKILL.md", "agents", "assets", "references", "scripts"):
            item = source / name
            if item.is_dir():
                shutil.copytree(item, staged / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
            else:
                shutil.copy2(item, staged / name)
        for item in sorted(path for path in staged.rglob("*") if path.is_file()):
            target = destination / item.relative_to(staged)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(item, target)


def replace_text(path: Path, content: str) -> None:
    """Finish a complete copy before replacing the file, so a full disk cannot cut it short."""
    target = path.resolve()  # A linked dotfile stays a link.
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".quality-code-", dir=target.parent) as temporary:
        staged = Path(temporary) / target.name
        if target.is_file():
            shutil.copy2(target, staged)  # Keep the file's permissions.
        staged.write_text(content, encoding="utf-8")
        os.replace(staged, target)


def update_claude_settings(path: Path) -> None:
    if path.is_file():
        try:
            settings = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise InstallError(f"cannot parse {path}: {exc}") from exc
    else:
        settings = {}
    if not isinstance(settings, dict):
        raise InstallError(f"{path} must contain a JSON object")
    overrides = settings.setdefault("skillOverrides", {})
    if not isinstance(overrides, dict):
        raise InstallError(f"skillOverrides in {path} must be a JSON object")
    if overrides.get("audit-code-change") == "name-only":
        return  # Nothing to change, so leave the user's file and its formatting alone.
    overrides["audit-code-change"] = "name-only"
    replace_text(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def install_launcher(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        if destination.resolve() == source.resolve():
            return
        raise InstallError(f"{destination} is already a symlink to another target")
    if destination.exists():
        raise InstallError(f"{destination} already exists; refusing to replace it")
    destination.symlink_to(source.resolve())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--modules", default="all", help="all or comma-separated code, visuals defaults for new projects")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    master = Path(__file__).resolve().parent.parent
    bin_dir = args.bin_dir or args.home / ".local" / "bin"
    try:
        selected = module_api(master).parse_modules(args.modules)
        delegation = delegation_block(master, selected)
        globals_to_write = [(path, merged_global(path, delegation, selected)) for path in
                            (args.home / ".codex/AGENTS.md", args.home / ".claude/CLAUDE.md")]
        # Preflight both global files before either is written.
        for path, content in globals_to_write:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                replace_text(path, content)
        install_skill(master, args.home / ".codex" / "skills" / "audit-code-change")
        install_skill(master, args.home / ".claude" / "skills" / "audit-code-change")
        update_claude_settings(args.home / ".claude" / "settings.json")
        launcher = master / "scripts" / "quality_code.py"
        launcher.chmod(0o755)
        install_launcher(launcher, bin_dir / "quality-code")
        print(f"PASS: installed quality-code from {master}")
        print(f"PASS: Codex global instructions: {args.home / '.codex' / 'AGENTS.md'}")
        print(f"PASS: Claude global instructions: {args.home / '.claude' / 'CLAUDE.md'}")
        print(f"PASS: launcher: {bin_dir / 'quality-code'}")
        return 0
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
