#!/usr/bin/env python3
"""Bootstrap, validate, route, and audit the shared quality-code standard."""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib
from typing import Any


STANDARD_VERSION = 3
MODULE_NAMES = ("code", "visuals")
RETIRED_MODULE = "swarms"
RETIRED_MODULE_HEADING = "## Quality Swarms by AethDesign"
RETIRED_MODULE_MESSAGE = (
    "Quality Swarms is maintained separately by AethDesign. To switch an existing "
    "project to the public edition, run upgrade with an explicit --modules code,visuals selection."
)
ALL_MODULES = list(MODULE_NAMES)
RISK_ORDER = {"low": 0, "normal": 1, "high": 2, "critical": 3}
REQUIRED_PROJECT_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    "MAP.md",
    "TESTING.md",
    "quality",
    ".quality/quality.py",
    ".quality/audit-result.schema.json",
    ".quality/LICENSE",
)
MANAGED_START = "<!-- quality-code:start -->"
MANAGED_END = "<!-- quality-code:end -->"
CLAUDE_IMPORT = "@AGENTS.md"
VISUALS_HEADING = "## Quality Visuals by AethDesign"
VISUALS_FILE = ".quality/visuals.md"
POLICY_RECORD = ".quality/policy.json"


class QualityError(RuntimeError):
    pass


def run(command: list[str], cwd: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    except FileNotFoundError as exc:
        raise QualityError(f"command not found: {command[0]}") from exc
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise QualityError(f"{' '.join(command)} failed: {detail}")
    return result


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    # Never let files committed inside a project folder pose as its Git repository.
    return run(["git", "-c", "safe.bareRepository=explicit", *args], root, check=check)


def find_project_root(start: Path) -> Path:
    current = start.resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if (candidate / ".quality" / "quality.toml").is_file():
            return candidate
    raise QualityError(f"no .quality/quality.toml found from {start}")


def find_master_root() -> Path:
    root = Path(__file__).resolve().parent.parent
    if (root / "assets" / "project").is_dir() and (root / "SKILL.md").is_file():
        return root
    raise QualityError(
        "master assets are unavailable from this project-local copy; "
        "run init, adopt, or upgrade with the global quality-code command"
    )


def load_config(root: Path) -> dict[str, Any]:
    path = root / ".quality" / "quality.toml"
    try:
        with path.open("rb") as handle:
            config = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise QualityError(f"cannot read {path}: {exc}") from exc
    if config.get("version") != 1:
        raise QualityError("quality.toml version must be 1")
    if "quality_modules" in config:
        configured_modules(config)
    return config


def file_at(root: Path, commit: str | None, name: str) -> str | None:
    """Read a project file from an exact commit, or from the working tree when commit is None."""
    try:
        if commit is None:
            path = root / name
            return path.read_text(encoding="utf-8") if path.is_file() else None
        result = git(root, "cat-file", "blob", f"{commit}:./{name}", check=False)
    except UnicodeDecodeError as exc:
        raise QualityError(f"{name} is not UTF-8 text") from exc
    return result.stdout if result.returncode == 0 else None


def config_at(root: Path, commit: str) -> dict[str, Any] | None:
    text = file_at(root, commit, ".quality/quality.toml")
    if text is None:
        return None
    try:
        config = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise QualityError(f"cannot read .quality/quality.toml at {commit[:12]}: {exc}") from exc
    if config.get("version") != 1:
        raise QualityError(f"quality.toml version must be 1 at {commit[:12]}")
    return config


def parse_modules(value: str) -> list[str]:
    """Parse a CLI module list and return it in the standard canonical order."""
    if value == "all":
        return list(ALL_MODULES)
    values = value.split(",")
    if not value or any(not item for item in values) or "all" in values:
        raise QualityError("--modules must be 'all' or a comma-separated list of code, visuals")
    if RETIRED_MODULE in values:
        raise QualityError(RETIRED_MODULE_MESSAGE)
    unknown = [item for item in values if item not in MODULE_NAMES]
    if unknown:
        raise QualityError(f"unknown quality module(s): {', '.join(unknown)}")
    selected = set(values)
    return [name for name in MODULE_NAMES if name in selected]


def configured_modules(config: dict[str, Any]) -> list[str]:
    raw = config.get("quality_modules")
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise QualityError("quality_modules must be an array of module name strings")
    if not raw:
        raise QualityError("quality_modules must select at least one module")
    if len(raw) != len(set(raw)):
        raise QualityError("quality_modules must not contain duplicate selections")
    if RETIRED_MODULE in raw:
        raise QualityError(RETIRED_MODULE_MESSAGE)
    unknown = [item for item in raw if item not in MODULE_NAMES]
    if unknown:
        raise QualityError(f"quality_modules contains unknown module(s): {', '.join(unknown)}")
    return [name for name in MODULE_NAMES if name in raw]


def project_modules(config: dict[str, Any]) -> list[str]:
    """Configurations without a selection use both public modules."""
    return configured_modules(config) if "quality_modules" in config else list(ALL_MODULES)


def compose_instructions(master: Path, modules: list[str], *, inline_visuals: bool = False) -> str:
    """Compose the shared foundation and selected module fragments as one managed block.

    Projects get a short Visuals section that points to VISUALS_FILE, so work with no
    visible result does not load the full baseline. Instruction-only packs have no
    second file and ask for the full text inline.
    """
    if not isinstance(modules, list) or not all(isinstance(name, str) for name in modules):
        raise QualityError("instruction modules must be a list of module names")
    if not modules:
        raise QualityError("instruction modules must select at least one module")
    selected = parse_modules(",".join(modules))
    folder = master / "assets" / "modules"
    expected_headings = {
        "foundation": "## Shared quality foundation",
        "code": "## Quality Code by AethDesign",
        "visuals": VISUALS_HEADING,
    }
    names = ["foundation", *(name for name in MODULE_NAMES if name in selected)]
    fragments: list[str] = []
    for name in names:
        source = "visuals-summary" if name == "visuals" and not inline_visuals else name
        try:
            fragment = (folder / f"{source}.md").read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise QualityError(f"cannot read quality instruction module {name!r}: {exc}") from exc
        heading = expected_headings[name]
        if fragment != heading and not fragment.startswith(heading + "\n"):
            raise QualityError(f"quality instruction module {name!r} is malformed")
        if MANAGED_START in fragment or MANAGED_END in fragment:
            raise QualityError(f"quality instruction module {name!r} is malformed")
        fragments.append(fragment)
    content = "\n\n".join(fragment for fragment in fragments if fragment)
    return f"{MANAGED_START}\n{content}\n{MANAGED_END}\n"


def visuals_baseline(master: Path) -> str:
    path = master / "assets" / "modules" / "visuals.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise QualityError(f"cannot read the visual baseline: {exc}") from exc
    if not text.startswith(VISUALS_HEADING + "\n"):
        raise QualityError("the visual baseline is malformed")
    return normalized(text)


def normalized(text: str) -> str:
    return text.rstrip() + "\n"


def digest(text: str) -> str:
    return hashlib.sha256(normalized(text).encode("utf-8")).hexdigest()


def managed_block(text: str) -> str | None:
    start = text.find(MANAGED_START)
    end = text.find(MANAGED_END, start)
    return None if start < 0 or end < 0 else text[start:end + len(MANAGED_END)]


def policy_record(block: str, visuals: str | None) -> str:
    """Record what the toolkit wrote, so validate can notice later edits."""
    return json.dumps({
        "schema_version": 1,
        "agents_block_sha256": digest(block.strip()),
        "visuals_sha256": digest(visuals) if visuals is not None else None,
    }, indent=2) + "\n"


POLICY_RECORD_KEYS = {"schema_version", "agents_block_sha256", "visuals_sha256"}


def check_managed_path(path: Path) -> None:
    """Refuse to replace anything but an ordinary file at a path the toolkit owns."""
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise QualityError(f"{path} is not an ordinary file; resolve this collision before upgrade")


def check_policy_record(root: Path) -> None:
    path = root / POLICY_RECORD
    check_managed_path(path)
    record = read_policy_record(root)
    if record is not None and set(record) != POLICY_RECORD_KEYS:
        raise QualityError(f"{path} is not managed by quality-code; resolve this collision before upgrade")


def read_policy_record(root: Path) -> dict[str, Any] | None:
    path = root / POLICY_RECORD
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return record if isinstance(record, dict) else {}


def policy_warnings(root: Path, config: dict[str, Any]) -> list[str]:
    """Report managed policy that was edited, or that is behind the installed standard."""
    agents_path = root / "AGENTS.md"
    block = managed_block(agents_path.read_text(encoding="utf-8")) if agents_path.is_file() else None
    if block is None:
        return []  # validate already reports a missing block as an error
    modules = project_modules(config)
    visuals_path = root / VISUALS_FILE
    visuals = visuals_path.read_text(encoding="utf-8", errors="replace") if visuals_path.is_file() else None
    record = read_policy_record(root)
    warnings: list[str] = []
    if record is not None and set(record) != POLICY_RECORD_KEYS:
        return [f"{POLICY_RECORD} is damaged or not from quality-code; move it aside, then run quality-code upgrade"]
    if record is not None:
        if record.get("agents_block_sha256") != digest(block):
            warnings.append("the managed block in AGENTS.md was edited; keep project rules outside the block, "
                            "then run quality-code upgrade to restore it")
        if "visuals" in modules and visuals is None:
            warnings.append(f"{VISUALS_FILE} is missing; run quality-code upgrade to restore it")
        elif "visuals" in modules and record.get("visuals_sha256") != digest(visuals or ""):
            warnings.append(f"{VISUALS_FILE} was edited; run quality-code upgrade to restore it")
    if warnings:
        return warnings
    try:
        master = find_master_root()
    except QualityError:
        master = None  # The project-local copy has no master text to compare with.
    if master is not None:
        current = (block == compose_instructions(master, modules).strip()
                   and ("visuals" not in modules or (visuals is not None and normalized(visuals) == visuals_baseline(master))))
        if not current:
            return ["the managed policy differs from the installed standard; run quality-code upgrade --dry-run"]
    if record is None:
        return [f"{POLICY_RECORD} is missing, so edits to the managed policy cannot be detected; run quality-code upgrade"]
    return []


def checks_nothing(command: list[str]) -> bool:
    """True for commands that cannot fail because of a behavior defect."""
    name = Path(command[0]).name
    return name in {"true", ":", "echo", "printf"} or (name == "git" and "diff" in command and "--check" in command)


def empty_profile_warnings(config: dict[str, Any], profiles: dict[str, list[list[str]]],
                           areas: list[dict[str, Any]]) -> list[str]:
    """Find profiles that behavior changes rely on but that run no real check."""
    by_risk = config.get("audit", {}).get("required_profiles_by_risk", {})
    required = [name for risk in RISK_ORDER if risk != "low" for name in by_risk.get(risk, [])]
    required += [name for area in areas for name in area.get("required_profiles", [])]
    empty = [name for name in unique_strings(required)
             if name in profiles and all(checks_nothing(command) for command in profiles[name])]
    if not empty:
        return []
    return [f"verify profile(s) {', '.join(empty)} test nothing beyond whitespace; "
            "add the project's real checks to .quality/quality.toml"]


def headings(markdown: str) -> set[str]:
    result: set[str] = set()
    for line in markdown.splitlines():
        stripped = line.lstrip()
        if not stripped.startswith("#"):
            continue
        title = stripped.lstrip("#").strip().rstrip("#").strip()
        if title:
            result.add(title)
    return result


def command_profiles(config: dict[str, Any]) -> dict[str, list[list[str]]]:
    raw_profiles = config.get("verify")
    if not isinstance(raw_profiles, dict) or not raw_profiles:
        raise QualityError("quality.toml must define [verify] profiles")
    profiles: dict[str, list[list[str]]] = {}
    for name, commands in raw_profiles.items():
        if not isinstance(commands, list) or not commands:
            raise QualityError(f"verify profile {name!r} must contain command arrays")
        normalized: list[list[str]] = []
        for command in commands:
            if not isinstance(command, list) or not command or not all(
                isinstance(part, str) and part for part in command
            ):
                raise QualityError(f"verify profile {name!r} has an invalid command")
            if any("REPLACE_ME" in part for part in command):
                raise QualityError(f"verify profile {name!r} still contains a placeholder")
            normalized.append(command)
        profiles[name] = normalized
    return profiles


def configured_areas(config: dict[str, Any]) -> list[dict[str, Any]]:
    areas = config.get("areas")
    if not isinstance(areas, list) or not areas:
        raise QualityError("quality.toml must define at least one [[areas]] route")
    for area in areas:
        if not isinstance(area, dict):
            raise QualityError("every [[areas]] entry must be a table")
        if area.get("risk") not in RISK_ORDER:
            raise QualityError(f"area {area.get('name')!r} has an invalid risk")
        paths = area.get("paths")
        if not isinstance(paths, list) or not paths or not all(isinstance(item, str) for item in paths):
            raise QualityError(f"area {area.get('name')!r} must define paths")
    if not any(area.get("fallback") is True for area in areas):
        raise QualityError("quality.toml must define a fallback area")
    return areas


def validate(root: Path, config: dict[str, Any]) -> None:
    errors: list[str] = []
    for relative in REQUIRED_PROJECT_FILES:
        if not (root / relative).is_file():
            errors.append(f"missing {relative}")
    if config.get("standard_version") != STANDARD_VERSION:
        errors.append(
            f"standard_version must be {STANDARD_VERSION}; run quality-code upgrade --dry-run {root}"
        )

    try:
        profiles = command_profiles(config)
        areas = configured_areas(config)
    except QualityError as exc:
        errors.append(str(exc))
        profiles = {}
        areas = []

    map_path = root / "MAP.md"
    map_headings: set[str] = set()
    if map_path.is_file():
        map_text = map_path.read_text(encoding="utf-8")
        map_headings = headings(map_text)
        limit = config.get("policy", {}).get("map_word_limit", 900)
        if not isinstance(limit, int) or limit < 100:
            errors.append("policy.map_word_limit must be an integer of at least 100")
        elif len(map_text.split()) > limit:
            errors.append(f"MAP.md exceeds the {limit}-word context budget")

    agents_path = root / "AGENTS.md"
    if agents_path.is_file():
        agents_text = agents_path.read_text(encoding="utf-8")
        if managed_block(agents_text) is None:
            errors.append("AGENTS.md is missing the managed quality-code block, or its markers are out of order")
    claude_path = root / "CLAUDE.md"
    if claude_path.is_file() and CLAUDE_IMPORT not in claude_path.read_text(encoding="utf-8"):
        errors.append("CLAUDE.md must import @AGENTS.md")

    for area in areas:
        for section in area.get("map_sections", []):
            if section not in map_headings:
                errors.append(f"area {area.get('name')!r} references missing MAP.md section {section!r}")
        for profile in area.get("required_profiles", []):
            if profile not in profiles:
                errors.append(f"area {area.get('name')!r} references missing profile {profile!r}")

    risk_profiles = config.get("audit", {}).get("required_profiles_by_risk", {})
    if not isinstance(risk_profiles, dict):
        errors.append("audit.required_profiles_by_risk must be a table")
    else:
        for risk in RISK_ORDER:
            names = risk_profiles.get(risk)
            if not isinstance(names, list) or not names:
                errors.append(f"audit.required_profiles_by_risk.{risk} must be a non-empty array")
                continue
            for name in names:
                if name not in profiles:
                    errors.append(f"risk {risk!r} references missing profile {name!r}")

    audit_threshold = config.get("audit", {}).get("independent_audit_min_risk")
    if audit_threshold not in RISK_ORDER:
        errors.append("audit.independent_audit_min_risk must be low, normal, high, or critical")

    if errors:
        raise QualityError("validation failed:\n- " + "\n- ".join(errors))
    for warning in [*policy_warnings(root, config), *empty_profile_warnings(config, profiles, areas)]:
        print(f"WARN: {warning}")
    print(f"PASS: {root} quality standard is valid")


def matching_areas(paths: list[str], areas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Resolve fallback per file; one specific match must not hide another file's risk.
    selected: set[int] = set()
    for path in paths:
        specific = [index for index, area in enumerate(areas)
                    if area.get("fallback") is not True
                    and any(fnmatch.fnmatch(path, pattern) for pattern in area["paths"])]
        effective = specific or [index for index, area in enumerate(areas)
                                 if area.get("fallback") is True]
        selected.update(effective)
    return [area for index, area in enumerate(areas) if index in selected]


def highest_risk(areas: list[dict[str, Any]]) -> str:
    if not areas:
        return "critical"
    return max((area["risk"] for area in areas), key=RISK_ORDER.__getitem__)


def unique_commands(values: list[list[str]]) -> list[list[str]]:
    seen: set[tuple[str, ...]] = set()
    result: list[list[str]] = []
    for value in values:
        key = tuple(value)
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def unique_strings(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def commit_id(root: Path, ref: str) -> str | None:
    result = git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}", check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def listed(output: str) -> list[str]:
    return sorted(set(filter(None, output.split("\0"))))


def name_diff(root: Path, *revisions: str) -> list[str]:
    # Without rename detection both sides of a move are listed, so moving a file
    # out of a high-risk area cannot hide that area.
    return listed(git(root, "diff", "--relative", "--no-ext-diff", "--no-renames", "--name-only", "-z",
                      *revisions, "--", ".").stdout)


def uncommitted_files(root: Path) -> list[str]:
    tracked = name_diff(root, "HEAD") if commit_id(root, "HEAD") else listed(
        git(root, "ls-files", "--cached", "-z", "--", ".").stdout)
    return sorted({*tracked, *untracked_files(root)})


def untracked_files(root: Path) -> list[str]:
    return listed(git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".").stdout)


def audit_scope(root: Path, base: str, candidate: str | None, working_tree: bool) -> dict[str, Any]:
    """Resolve what is under review: one exact commit, or an explicitly provisional working tree."""
    base_commit = commit_id(root, base)
    first_version = base == "none" or (working_tree and base == "HEAD")  # HEAD is unborn before the first commit.
    if base_commit is None and not first_version:
        raise QualityError(f"base {base!r} is not a commit; pass the full ID of the commit the task started from, "
                           "or --base none to review a first version as a whole")
    diff = ["git", "diff", "--relative", "--find-renames"]
    if working_tree:
        untracked = untracked_files(root)
        tracked = name_diff(root, base_commit) if base_commit else listed(
            git(root, "ls-files", "--cached", "-z", "--", ".").stdout)
        commands = [[*diff, *([base_commit] if base_commit else []), "--", "."]]
        if not base_commit:
            commands.insert(0, ["git", "diff", "--cached", "--relative", "--find-renames", "--", "."])
        return {"scope": "working_tree", "base_commit": base_commit, "candidate_commit": None,
                "checkout_matches_candidate": False, "files": sorted({*tracked, *untracked}),
                "untracked": untracked, "excluded": [], "diff_commands": commands}

    hint = "commit the change and pass --base with the commit the task started from, or use --working-tree for a provisional packet"
    candidate_commit = commit_id(root, candidate or "HEAD")
    if candidate_commit is None:
        raise QualityError(f"candidate {candidate or 'HEAD'!r} is not a commit; {hint}")
    if base_commit == candidate_commit:
        raise QualityError(f"base and candidate are the same commit ({candidate_commit[:12]}), so there is nothing to review; {hint}")
    # Without a base there is no earlier version: review the whole candidate.
    start = base_commit or git(root, "hash-object", "-t", "tree", "/dev/null").stdout.strip()
    excluded = uncommitted_files(root)
    return {"scope": "commit", "base_commit": base_commit, "candidate_commit": candidate_commit,
            "checkout_matches_candidate": commit_id(root, "HEAD") == candidate_commit and not excluded,
            "files": name_diff(root, start, candidate_commit), "untracked": [], "excluded": excluded,
            "diff_commands": [[*diff, start, candidate_commit, "--", "."]]}


def select_profiles(config: dict[str, Any], risk: str, areas: list[dict[str, Any]]) -> list[str]:
    configured = config["audit"]["required_profiles_by_risk"][risk]
    additional = [name for area in areas for name in area.get("required_profiles", [])]
    return unique_strings([*configured, *additional])


def audit_threshold(config: dict[str, Any]) -> str:
    threshold = config.get("audit", {}).get("independent_audit_min_risk")
    if threshold not in RISK_ORDER:
        raise QualityError("audit.independent_audit_min_risk must be low, normal, high, or critical")
    return threshold


def independent_audit_required(config: dict[str, Any], risk: str) -> bool:
    return RISK_ORDER[risk] >= RISK_ORDER[audit_threshold(config)]


def packet(
    root: Path,
    config: dict[str, Any],
    base: str,
    criteria: str,
    *,
    force: bool = False,
    visual: bool = False,
    candidate: str | None = None,
    working_tree: bool = False,
) -> dict[str, Any]:
    scope = audit_scope(root, base, candidate, working_tree)
    files = scope["files"]
    if not files:
        raise QualityError("no changed files found for the requested audit scope")
    commit = scope["candidate_commit"]
    if commit is not None:
        # The reviewed commit decides its own gate, never later or uncommitted edits.
        config = config_at(root, commit)
        if config is None:
            raise QualityError(f"candidate {commit[:12]} has no .quality/quality.toml; commit the project's Quality Code setup, "
                               "or use --working-tree for a provisional packet")
    areas = matching_areas(files, configured_areas(config))
    risk = highest_risk(areas)
    risk_requires_audit = independent_audit_required(config, risk)
    # A change cannot lower its own gate: the rules it started from also apply.
    earlier_profiles: list[str] = []
    unusable_base = False
    if commit and scope["base_commit"]:
        try:
            earlier = config_at(root, scope["base_commit"])
            if earlier is not None:
                earlier_areas = matching_areas(files, configured_areas(earlier))
                earlier_risk = highest_risk(earlier_areas)
                risk_requires_audit = risk_requires_audit or independent_audit_required(earlier, earlier_risk)
                risk = max(risk, earlier_risk, key=RISK_ORDER.__getitem__)
                earlier_profiles = select_profiles(earlier, risk, earlier_areas)
        except (QualityError, KeyError, TypeError, AttributeError):
            # Broken rules must not block their own repair, and must not lower its gate either.
            risk, risk_requires_audit, unusable_base = "critical", True, True
    commands = command_profiles(config)
    profiles = unique_strings([*select_profiles(config, risk, areas),
                               *(name for name in earlier_profiles if name in commands)])
    map_sections = unique_strings([section for area in areas for section in area.get("map_sections", [])])
    tests = unique_strings([test for area in areas for test in area.get("tests", [])])
    selected_modules = project_modules(config)
    if visual and "visuals" not in selected_modules:
        raise QualityError("--visual requires the visuals instruction module; upgrade with --modules to enable it")
    required = risk_requires_audit or visual
    if not required and not force:
        threshold = audit_threshold(config)
        raise QualityError(
            f"independent audit is not required for {risk} risk (threshold: {threshold}); "
            "do not generate an audit packet unless the user explicitly requested an audit; "
            "use --force only for that explicit request"
        )
    visual_policy: dict[str, Any] | None = None
    if "visuals" in selected_modules:
        source, policy_text = project_visual_policy(root, commit)
        visual_policy = {
            "source": source,
            "available": bool(policy_text),
            "applicability": "The selected visual baseline remains in force. Use --visual to declare new or substantial user-visible UI scope and require independent visual review; a CSS filename alone does not establish that scope.",
            # Only a declared visual review needs the full text in the handoff.
            **({"requirements": policy_text} if visual else {}),
        }
    constraints = [
        "Use a fresh agent and explicitly invoke audit-code-change.",
        "Treat builder conclusions and prior test output as untrusted.",
        "Do not modify the project worktree.",
    ]
    if unusable_base:
        constraints.append("The base commit's .quality/quality.toml is unusable, so this change is reviewed at critical risk. "
                           "Which checks it required is unknown; judge whether required_profiles is enough.")
    if working_tree:
        constraints.append("Provisional scope: these changes are not committed. A required independent review must be "
                           "repeated on the exact candidate commit.")
    elif not scope["checkout_matches_candidate"]:
        constraints.append("This checkout differs from the candidate commit. Run checks in a clean checkout of candidate_commit.")
    return {
        "schema_version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "project": config.get("project", root.name),
        "root": str(root),
        "base": base,
        "base_exists": scope["base_commit"] is not None,
        "scope": scope["scope"],
        "base_commit": scope["base_commit"],
        "candidate_commit": scope["candidate_commit"],
        "checkout_matches_candidate": scope["checkout_matches_candidate"],
        "uncommitted_files_excluded": scope["excluded"],
        "acceptance_criteria": criteria,
        "quality_modules": {
            "selected": selected_modules,
            **({"visual_policy": visual_policy} if visual_policy is not None else {}),
        },
        "changed_files": files,
        "risk": risk,
        "independent_audit_required": required,
        "visual_review_required": visual,
        "audit_forced": force and not required,
        "matched_areas": [area.get("name", "unnamed") for area in areas],
        "required_profiles": profiles,
        "commands": {name: commands[name] for name in profiles},
        "map": {"path": "MAP.md", "sections": map_sections},
        "project_testing": "TESTING.md",
        "related_tests": tests,
        "diff_commands": scope["diff_commands"],
        "untracked_files_to_read": scope["untracked"],
        "audit_constraints": constraints,
    }


def project_visual_policy(root: Path, commit: str | None) -> tuple[str, str]:
    text = file_at(root, commit, VISUALS_FILE)
    if text is not None:
        return VISUALS_FILE, text
    # Projects adopted before the baseline moved out of AGENTS.md still carry it inline.
    block = managed_block(file_at(root, commit, "AGENTS.md") or "")
    if block is None or VISUALS_HEADING not in block:
        return VISUALS_FILE, ""
    text = block[block.index(VISUALS_HEADING):].removesuffix(MANAGED_END)
    end = text.find("\n## ", len(VISUALS_HEADING))
    return "AGENTS.md", text if end == -1 else text[:end]


SCHEMA_TYPES = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "boolean": lambda value: isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "null": lambda value: value is None,
}
SCHEMA_KEYWORDS = {
    "$schema", "$id", "title", "type", "const", "enum", "required", "properties", "additionalProperties",
    "items", "minItems", "uniqueItems", "minLength", "pattern", "minimum", "allOf", "if", "then",
}


def same_json(left: Any, right: Any) -> bool:
    return type(left) is type(right) and left == right


def schema_errors(value: Any, schema: dict[str, Any], where: str = "result") -> list[str]:
    """Check a value against the JSON Schema keywords used by audit-result.schema.json."""
    unknown = set(schema) - SCHEMA_KEYWORDS
    if unknown:
        raise QualityError(f"audit result schema uses unsupported keyword(s): {', '.join(sorted(unknown))}")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(SCHEMA_TYPES[name](value) for name in types):
            return [f"{where} must be {' or '.join(types)}"]
    errors: list[str] = []
    if "const" in schema and not same_json(value, schema["const"]):
        errors.append(f"{where} must be {json.dumps(schema['const'])}")
    if "enum" in schema and not any(same_json(value, item) for item in schema["enum"]):
        errors.append(f"{where} must be one of {', '.join(map(json.dumps, schema['enum']))}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{where} must not be empty")
        # JSON Schema's $ means the very end; Python's also accepts a trailing newline.
        if "pattern" in schema and not re.search(re.sub(r"\$$", r"\\Z", schema["pattern"]), value):
            errors.append(f"{where} does not match {schema['pattern']}")
    if SCHEMA_TYPES["integer"](value) and "minimum" in schema and value < schema["minimum"]:
        errors.append(f"{where} must be at least {schema['minimum']}")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        errors.extend(f"{where}.{name} is missing" for name in schema.get("required", []) if name not in value)
        if schema.get("additionalProperties") is False:
            errors.extend(f"{where}.{name} is not an allowed field" for name in value if name not in properties)
        for name, child in properties.items():
            if name in value:
                errors.extend(schema_errors(value[name], child, f"{where}.{name}"))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where} needs at least {schema['minItems']} item(s)")
        if schema.get("uniqueItems") and len({json.dumps(item, sort_keys=True) for item in value}) != len(value):
            errors.append(f"{where} must not repeat items")
        for index, item in enumerate(value):
            errors.extend(schema_errors(item, schema.get("items", {}), f"{where}[{index}]"))
    for child in schema.get("allOf", []):
        errors.extend(schema_errors(value, child, where))
    if "if" in schema and not schema_errors(value, schema["if"], where):
        errors.extend(schema_errors(value, schema.get("then", {}), where))
    return errors


PROFILE_RUNNERS = {"quality", "quality.py", "quality-code", "quality_code.py"}


def runs_profile(command: list[str], profile: str) -> bool:
    """Accept the quality command itself, or Python running it."""
    programs = [Path(part).name for part in command[:-2] if not part.startswith("-")]
    if programs and programs[0].startswith("python"):
        programs = programs[1:]
    return command[-2:] == ["verify", profile] and bool(programs) and programs[0] in PROFILE_RUNNERS


def ran_and_passed(checks: list[dict[str, Any]], profile: str, commands: list[list[str]]) -> bool:
    passed = [check["command"] for check in checks if check["status"] == "pass" and check["exit_code"] == 0]
    if any(runs_profile(command, profile) for command in passed):
        return True
    return all(command in passed for command in commands)


def packet_mismatches(result: dict[str, Any], handoff: dict[str, Any]) -> list[str]:
    """Check that a well-formed result answers the packet it was given."""
    scope = result["scope"]
    errors: list[str] = []
    if scope["base"] not in {handoff["base"], handoff["base_commit"]}:
        errors.append("scope.base differs from the packet")
    if scope.get("candidate") != handoff["candidate_commit"]:
        errors.append("scope.candidate is not the packet's candidate_commit")
    if sorted(scope["changed_files"]) != sorted(handoff["changed_files"]):
        errors.append("scope.changed_files differs from the packet")
    if scope["acceptance_criteria"].strip() != handoff["acceptance_criteria"].strip():
        errors.append("scope.acceptance_criteria differs from the packet")
    if RISK_ORDER[result["risk"]] < RISK_ORDER[handoff["risk"]]:
        errors.append(f"risk {result['risk']!r} is lower than the packet's {handoff['risk']!r}")
    if result["verdict"] == "PASS":
        if handoff["scope"] != "commit" and handoff["independent_audit_required"]:
            errors.append("a required review cannot pass on uncommitted changes")
        errors.extend(f"PASS without a passing {profile!r} verification run"
                      for profile, commands in handoff["commands"].items()
                      if not ran_and_passed(result["checks"], profile, commands))
    return errors


def read_json_object(path: str, label: str) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise QualityError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise QualityError(f"{label} must be a JSON object")
    return value


def check_audit(root: Path, result_path: str, packet_path: str | None) -> int:
    """Validate an auditor's result. Returns 0 only for a well-formed PASS."""
    result = read_json_object(result_path, "audit result")
    handoff = read_json_object(packet_path, "audit packet") if packet_path is not None else None
    if handoff is not None and "candidate_commit" not in handoff:
        raise QualityError("the audit packet predates commit binding; generate it again")
    # The reviewed commit also decides what a valid result is.
    name = ".quality/audit-result.schema.json"
    commit = handoff["candidate_commit"] if handoff is not None else None
    if commit is not None and commit_id(root, str(commit)) is None:
        raise QualityError("the packet's candidate_commit is not in this repository")
    text = file_at(root, commit, name)
    try:
        schema = json.loads(text if text is not None else (root / name).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise QualityError(f"cannot read audit result schema: {exc}") from exc
    if not isinstance(schema, dict):
        raise QualityError("audit result schema must be a JSON object")
    errors = schema_errors(result, schema)
    if not errors and handoff is not None:
        try:
            errors = packet_mismatches(result, handoff)
        except (KeyError, TypeError, AttributeError) as exc:
            raise QualityError(f"the audit packet is malformed: {exc}") from exc
    if errors:
        raise QualityError("invalid audit result:\n- " + "\n- ".join(errors))
    if packet_path is None:
        print("NOTE: format checked only; pass --packet to check that the result matches its handoff")
    print(f"{result['verdict']}: audit result is valid with {len(result['findings'])} finding(s)")
    return 0 if result["verdict"] == "PASS" else 1


def run_profile(root: Path, profile: str, profiles: dict[str, list[list[str]]]) -> None:
    if profile not in profiles:
        raise QualityError(f"unknown verify profile {profile!r}")
    for command in profiles[profile]:
        print(f"RUN: {json.dumps(command)}", flush=True)
        try:
            result = subprocess.run(command, cwd=root, check=False)
        except FileNotFoundError as exc:
            raise QualityError(f"command not found: {command[0]}") from exc
        if result.returncode != 0:
            raise QualityError(f"profile {profile!r} failed with exit code {result.returncode}")
    print(f"PASS: verify profile {profile}")


def read_criteria(args: argparse.Namespace) -> str:
    if args.criteria is not None:
        value = args.criteria.strip()
    else:
        try:
            value = Path(args.criteria_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise QualityError(f"cannot read acceptance criteria: {exc}") from exc
    if not value:
        raise QualityError("acceptance criteria must not be empty")
    return value


def npm_command(root: Path, script: str) -> list[str]:
    if (root / "pnpm-lock.yaml").is_file():
        return ["pnpm", "run", script]
    if (root / "yarn.lock").is_file():
        return ["yarn", script]
    if (root / "bun.lock").is_file() or (root / "bun.lockb").is_file():
        return ["bun", "run", script]
    return ["npm", "run", script]


def detect_profiles(root: Path) -> tuple[dict[str, list[list[str]]], list[str], list[str]]:
    tests: list[list[str]] = []
    static: list[list[str]] = []
    builds: list[list[str]] = []
    notes: list[str] = []

    package_json = root / "package.json"
    if package_json.is_file():
        try:
            scripts = json.loads(package_json.read_text(encoding="utf-8")).get("scripts", {})
        except (OSError, json.JSONDecodeError) as exc:
            raise QualityError(f"cannot inspect package.json: {exc}") from exc
        if isinstance(scripts, dict):
            for name in ("test:unit", "test"):
                if isinstance(scripts.get(name), str):
                    tests.append(npm_command(root, name))
                    break
            for name in ("lint", "typecheck", "check"):
                if isinstance(scripts.get(name), str):
                    static.append(npm_command(root, name))
            if isinstance(scripts.get("build"), str):
                builds.append(npm_command(root, "build"))
        notes.append("JavaScript/TypeScript commands were detected from package.json scripts.")

    pyproject = root / "pyproject.toml"
    python_tests = any((root / name).exists() for name in ("tests", "pytest.ini", "tox.ini"))
    if pyproject.is_file():
        try:
            pyconfig = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise QualityError(f"cannot inspect pyproject.toml: {exc}") from exc
        tools = pyconfig.get("tool", {})
        if isinstance(tools, dict) and "pytest" in tools:
            python_tests = True
        if isinstance(tools, dict) and "ruff" in tools:
            static.append(["python3", "-m", "ruff", "check", "."])
        if isinstance(tools, dict) and "mypy" in tools:
            static.append(["python3", "-m", "mypy", "."])
        notes.append("Python commands were detected from pyproject.toml and test layout.")
    if python_tests:
        tests.append(["python3", "-m", "pytest"])

    if (root / "Package.swift").is_file():
        tests.append(["swift", "test"])
        builds.append(["swift", "build", "-c", "release"])
        notes.append("Swift Package Manager verification was detected.")
    if (root / "Cargo.toml").is_file():
        tests.append(["cargo", "test"])
        static.append(["cargo", "check", "--all-targets"])
        builds.append(["cargo", "build", "--release"])
        notes.append("Cargo verification was detected.")
    if (root / "go.mod").is_file():
        tests.append(["go", "test", "./..."])
        static.append(["go", "vet", "./..."])
        notes.append("Go verification was detected.")

    makefile = root / "Makefile"
    if makefile.is_file() and not (tests or static or builds):
        make_text = makefile.read_text(encoding="utf-8", errors="replace")
        targets = set(re.findall(r"^([A-Za-z0-9_.-]+)\s*:(?![=])", make_text, re.MULTILINE))
        if "test" in targets:
            tests.append(["make", "test"])
        if "lint" in targets:
            static.append(["make", "lint"])
        if "build" in targets:
            builds.append(["make", "build"])
        notes.append("Make targets were inspected for verification commands.")

    baseline = [["git", "diff", "--check"]]
    tests = unique_commands(tests)
    static = unique_commands(static)
    builds = unique_commands(builds)
    fast = tests[:1] or static[:1] or baseline
    changed = unique_commands([*tests, *static]) or baseline
    full = unique_commands([*tests, *static, *builds]) or baseline
    release = unique_commands([*full, *builds]) or baseline
    if not tests:
        notes.append("No automated product test command was detected; add one before behavioral work can pass audit.")
    return (
        {"fast": fast, "changed": changed, "full": full, "release": release},
        [" ".join(command) for command in tests],
        notes,
    )


def detected_paths(root: Path, candidates: tuple[str, ...]) -> list[str]:
    return [name for name in candidates if (root / name).exists()]


def render_template(path: Path, replacements: dict[str, str]) -> str:
    text = path.read_text(encoding="utf-8")
    for key in sorted(replacements, key=len, reverse=True):
        text = text.replace(key, replacements[key])
    return text


def render_project(master: Path, root: Path, modules: list[str] | None = None) -> dict[str, str]:
    profiles, test_commands, notes = detect_profiles(root)
    source_paths = detected_paths(root, ("src", "app", "lib", "Sources", "packages", "webapp"))
    test_paths = detected_paths(root, ("tests", "test", "Tests", "spec", "__tests__"))
    entry_points = detected_paths(
        root,
        ("package.json", "pyproject.toml", "Package.swift", "Cargo.toml", "go.mod", "main.py", "server.js", "index.html"),
    )
    generated = detected_paths(root, ("dist", "build", "coverage", ".next", "target"))
    project_name = root.name
    canonical = ", ".join(f"`{path}/`" for path in source_paths) or "Not established; update before implementation."
    entries = ", ".join(f"`{path}`" for path in entry_points) or "Not established; update before implementation."
    test_locations = ", ".join(f"`{path}/`" for path in test_paths) or "No test directory detected."
    generated_paths = ", ".join(f"`{path}/`" for path in generated) or "None detected."
    replacements = {
        "PROJECT_NAME": project_name,
        "YYYY-MM-DD": dt.date.today().isoformat(),
        "USER_OUTCOME": "Define the primary user outcome before implementation.",
        "CANONICAL_PATHS": canonical,
        "ENTRY_POINTS": entries,
        "LEGACY_PATHS": "None identified; record legacy or archived paths when discovered.",
        "GENERATED_PATHS": generated_paths,
        "INPUT -> COMPONENT -> STATE_OR_SERVICE -> OUTPUT": "Input -> project entry point -> domain logic -> observable output",
        "AREA | `PATH` | RESPONSIBILITY": f"Application | {canonical} | Canonical product implementation",
        "API_IPC_CLI_SCHEMA_CONTRACTS": "Document public interfaces and schemas before changing them.",
        "DATABASE_FILES_SETTINGS_CACHES": "Document persisted state and migration requirements before changing them.",
        "PROVIDERS_SERVICES_PLATFORM_APIS": "Document external systems when introduced.",
        "VERSIONS_MIGRATIONS_ALIASES": "Preserve documented compatibility; record exceptions explicitly.",
        "INPUT_AUTHORIZATION_BOUNDARIES": "Treat external input and privilege transitions as untrusted boundaries.",
        "DATA_CLASSIFICATION_AND_STORAGE": "Do not store secrets or personal data without an explicit design and test basis.",
        "PRIVILEGED_OPERATIONS_OR_NONE": "None identified; update before adding privileged or destructive behavior.",
        "FAILURE_INVARIANTS": "Fail safely without corrupting state or exposing sensitive data.",
        "INVARIANT_ONE": "Acceptance criteria must describe observable behavior before implementation.",
        "INVARIANT_TWO": "Behavioral fixes require proportionate regression evidence; high-risk changes require an independent audit.",
        "CO_CHANGE_RULES": "Update MAP.md, TESTING.md, and quality routing when boundaries or risks change.",
        "MANUAL_EVIDENCE": "Record project-specific manual evidence in TESTING.md.",
        "HIGH_RISK_AREA_AND_REASON": "Security, persistence, release, and destructive paths require explicit risk routing.",
        "MIGRATION_OR_COMPATIBILITY_BOUNDARY": "Public contracts and persisted state require compatibility evidence.",
        "RELEASE_OR_SECURITY_BOUNDARY": "Release and security changes require the release verification profile.",
        "PRIMARY_USER_OUTCOME": "The primary user outcome recorded in MAP.md.",
        "MOST_IMPORTANT_FAILURE_TO_PREVENT": "Incorrect behavior, unsafe state changes, or silent data loss.",
        "PUBLIC_OR_PERSISTED_CONTRACT_TO_PRESERVE": "Documented interfaces, schemas, files, and migration promises.",
        "RISK | critical/high/normal/low | TESTS_OR_MANUAL_EVIDENCE": "Undocumented behavioral change | high | Focused regression test plus full verification",
        "`PATH` | PURE_OR_CONTAINED_LOGIC": f"{test_locations} | Pure or contained logic",
        "`PATH` | BOUNDARIES_AND_COMPATIBILITY": f"{test_locations} | Boundaries and compatibility",
        "`PATH_OR_MANUAL` | USER_OUTCOMES": f"{test_locations} or recorded manual evidence | User outcomes",
        "YES_OR_EXCEPTIONS": "Yes; document any exception before relying on a live dependency.",
        "PATHS": test_locations,
        "METHOD": "Use fixtures and dependency boundaries; document remaining nondeterminism.",
        "REQUIREMENTS": "No special requirements detected; update when platforms or credentials are needed.",
        "LIST": "Production services, real customer data, destructive environments, and unapproved credentials.",
        "COVERAGE_OR_GAP": "Not yet characterized; update when the product boundary is defined.",
        "SCENARIO | STEPS | LOCATION_OR_REPORT": "Primary user workflow | Define before release | Retain concise result with the audit evidence",
        "GAP_OWNER_EXPIRY_AND_MITIGATION": "; ".join(notes),
    }
    assets = master / "assets" / "project"
    profile_toml = "\n".join(
        f"{name} = {json.dumps(commands, ensure_ascii=False)}" for name, commands in profiles.items()
    )
    quality_toml = (assets / ".quality" / "quality.toml").read_text(encoding="utf-8")
    quality_toml = quality_toml.replace('project = "PROJECT_NAME"', f"project = {json.dumps(project_name)}")
    quality_toml = quality_toml.replace("VERIFY_PROFILES", profile_toml)
    selected = ALL_MODULES if modules is None else modules
    instructions = compose_instructions(master, selected)
    visuals = visuals_baseline(master) if "visuals" in selected else None
    return {
        "AGENTS.md": instructions,
        **({VISUALS_FILE: visuals} if visuals is not None else {}),
        POLICY_RECORD: policy_record(instructions, visuals),
        "CLAUDE.md": (assets / "CLAUDE.md").read_text(encoding="utf-8"),
        "MAP.md": render_template(assets / "MAP.md", replacements),
        "TESTING.md": render_template(assets / "TESTING.md", replacements),
        ".quality/quality.toml": quality_toml,
        "quality": (assets / "quality").read_text(encoding="utf-8"),
        ".quality/LICENSE": (master / "LICENSE").read_text(encoding="utf-8"),
    }


def write_text(path: Path, text: str, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(normalized(text), encoding="utf-8")
    if executable:
        path.chmod(path.stat().st_mode | 0o111)


def managed_merge(existing: str, managed: str) -> str:
    if MANAGED_START not in managed or MANAGED_END not in managed:
        raise QualityError("managed AGENTS template is malformed")
    if MANAGED_START in existing or MANAGED_END in existing:
        start = existing.find(MANAGED_START)
        end = existing.find(MANAGED_END, start)
        if start < 0 or end < 0:
            raise QualityError("existing AGENTS.md has an incomplete quality-code marker block")
        parts = (existing[:start], managed, existing[end + len(MANAGED_END):])
        return "\n\n".join(part.strip() for part in parts if part.strip()) + "\n"
    if existing.strip():
        return existing.rstrip() + "\n\n" + managed.strip() + "\n"
    return managed.rstrip() + "\n"


def level_two_sections(markdown: str) -> list[tuple[str, str]]:
    lines = markdown.splitlines(keepends=True)
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = re.match(r"^##\s+(.+?)\s*$", line)
        if match:
            starts.append((index, match.group(1).strip()))
    result: list[tuple[str, str]] = []
    for position, (index, name) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
        result.append((name, "".join(lines[index:end]).rstrip()))
    return result


def merge_missing_sections(existing: str, template: str) -> str:
    known = headings(existing)
    additions = [section for name, section in level_two_sections(template) if name not in known]
    if not additions:
        return existing.rstrip() + "\n"
    return existing.rstrip() + "\n\n" + "\n\n".join(additions) + "\n"


def merge_project_map(
    existing: str,
    template: str,
    required_sections: set[str],
    word_limit: int,
) -> str:
    """Add required MAP sections, then optional defaults only while they fit the budget."""
    if not existing.strip():
        lines = template.splitlines(keepends=True)
        first_section = next((index for index, line in enumerate(lines)
                              if re.match(r"^##\s+", line)), len(lines))
        preamble = "".join(lines[:first_section]).rstrip()
        existing = preamble + "\n" if preamble else ""
    sections = level_two_sections(template)
    available = {name for name, _ in sections}
    known = headings(existing)
    missing_routes = required_sections - available - known
    if missing_routes:
        raise QualityError(
            "cannot upgrade MAP.md: configured routes reference sections absent from the template: "
            + ", ".join(sorted(missing_routes))
        )

    required = [(name, content) for name, content in sections
                if name in required_sections and name not in known]
    optional = [(name, content) for name, content in sections
                if name not in required_sections and name not in known]

    def append(base: str, additions: list[tuple[str, str]]) -> str:
        if not additions:
            return base
        return base.rstrip() + "\n\n" + "\n\n".join(content for _, content in additions) + "\n"

    required_result = append(existing, required)
    if len(required_result.split()) > word_limit:
        raise QualityError(
            f"cannot safely add required MAP.md section(s) within the {word_limit}-word budget: "
            + ", ".join(name for name, _ in required)
        )
    complete_result = append(required_result, optional)
    if len(complete_result.split()) <= word_limit:
        return complete_result
    # Optional boilerplate must not make a valid established map exceed its
    # context budget. Preserve all existing content and every configured route.
    return required_result


def ensure_claude_import(existing: str) -> str:
    if CLAUDE_IMPORT in existing:
        return existing.rstrip() + "\n"
    if existing.strip():
        return f"{CLAUDE_IMPORT}\n\n{existing.lstrip()}".rstrip() + "\n"
    return f"{CLAUDE_IMPORT}\n"


def containing_git_root(root: Path) -> Path | None:
    result = git(root, "rev-parse", "--show-toplevel", check=False)
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip()).resolve()


def ensure_git(root: Path) -> tuple[Path, bool]:
    existing = containing_git_root(root)
    if existing is not None:
        return existing, False
    git(root, "init", "--quiet")
    return root, True


def preflight_wrapper(root: Path, wrapper: str) -> None:
    path = root / "quality"
    if not path.exists():
        return
    existing = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    if "quality-code managed wrapper" not in existing and existing != wrapper:
        raise QualityError(f"{path} already exists and is not managed by quality-code; rename it before adoption")


def require_explicit_swarms_migration(root: Path, modules_arg: str | None, command: str) -> None:
    if modules_arg not in (None, "all"):
        return
    instructions_path = root / "AGENTS.md"
    if not instructions_path.is_file():
        return
    instructions = instructions_path.read_text(encoding="utf-8", errors="replace")
    managed = instructions.partition(MANAGED_START)[2].partition(MANAGED_END)[0]
    if any(line.strip() == RETIRED_MODULE_HEADING for line in managed.splitlines()):
        raise QualityError(
            f"Managed Quality Swarms instructions are present. To switch to the public edition, "
            f"run {command} with an explicit --modules code,visuals selection."
        )


def bootstrap(root_arg: str, mode: str, modules_arg: str | None = None) -> None:
    selected_modules = parse_modules(modules_arg) if modules_arg is not None else list(ALL_MODULES)
    root = Path(root_arg).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    master = find_master_root()
    config_path = root / ".quality" / "quality.toml"
    if config_path.exists():
        if mode == "init":
            raise QualityError(f"{root} is already initialized; run quality-code upgrade or validate")
        config = load_config(root)
        existing_modules = project_modules(config)
        if modules_arg is not None and parse_modules(modules_arg) != existing_modules:
            raise QualityError("project is already adopted with a different quality module selection; use upgrade to change it")
        validate(root, config)
        print(f"PASS: {root} was already adopted")
        return

    require_explicit_swarms_migration(root, modules_arg, mode)
    rendered = render_project(master, root, selected_modules)
    rendered[".quality/quality.toml"] = set_quality_modules(rendered[".quality/quality.toml"], selected_modules)
    preflight_wrapper(root, rendered["quality"])
    # A project with no quality.toml has no established managed runtime boundary.
    # Refuse collisions before Git initialization or any project file writes.
    for relative in (".quality/quality.py", ".quality/audit-result.schema.json", ".quality/LICENSE",
                     VISUALS_FILE, POLICY_RECORD):
        destination = root / relative
        if destination.exists() or destination.is_symlink():
            raise QualityError(f"{destination} already exists; resolve this collision before adoption")
    git_root, created_git = ensure_git(root)

    agents_path = root / "AGENTS.md"
    existing_agents = agents_path.read_text(encoding="utf-8") if agents_path.is_file() else ""
    write_text(agents_path, managed_merge(existing_agents, rendered["AGENTS.md"]))
    claude_path = root / "CLAUDE.md"
    existing_claude = claude_path.read_text(encoding="utf-8") if claude_path.is_file() else ""
    write_text(claude_path, ensure_claude_import(existing_claude))

    for name in ("MAP.md", "TESTING.md"):
        path = root / name
        if path.is_file():
            write_text(path, merge_missing_sections(path.read_text(encoding="utf-8"), rendered[name]))
        else:
            write_text(path, rendered[name])

    write_text(config_path, rendered[".quality/quality.toml"])
    for relative in (".quality/LICENSE", VISUALS_FILE, POLICY_RECORD):
        if relative in rendered:
            write_text(root / relative, rendered[relative])
    shutil.copy2(master / "scripts" / "quality_code.py", root / ".quality" / "quality.py")
    (root / ".quality" / "quality.py").chmod(0o755)
    shutil.copy2(
        master / "assets" / "project" / ".quality" / "audit-result.schema.json",
        root / ".quality" / "audit-result.schema.json",
    )
    write_text(root / "quality", rendered["quality"], executable=True)

    validate(root, load_config(root))
    if created_git:
        print(f"PASS: initialized Git at {root}")
    elif git_root != root:
        print(f"PASS: reused parent Git repository {git_root}; no nested repository was created")
    else:
        print(f"PASS: reused existing Git repository {git_root}")
    print(f"PASS: {mode} completed for {root}")


def update_standard_version(text: str) -> str:
    # Preserve formatting, but verify the complete parsed configuration rather
    # than assuming that a textual match belongs to the root version setting.
    try:
        original = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise QualityError(f"cannot parse quality.toml before migration: {exc}") from exc
    expected = {**original, "standard_version": STANDARD_VERSION}
    if "standard_version" not in original:
        return f"standard_version = {STANDARD_VERSION}\n" + text
    if type(original["standard_version"]) is not int:
        raise QualityError("standard_version must be a TOML integer before migration")
    pattern = (
        r"^([ \t]*(?:standard_version|\"standard_version\"|'standard_version')[ \t]*=[ \t]*)"
        r"[+-]?(?:0[xX][0-9A-Fa-f_]+|0[oO][0-7_]+|0[bB][01_]+|[0-9][0-9_]*)"
        r"([ \t]*(?:#[^\r\n]*)?\r?)$"
    )
    for match in re.finditer(pattern, text, re.MULTILINE):
        candidate = (text[:match.start()] + match.group(1) + str(STANDARD_VERSION)
                     + match.group(2) + text[match.end():])
        try:
            if tomllib.loads(candidate) == expected:
                return candidate
        except tomllib.TOMLDecodeError:
            continue
    raise QualityError("cannot safely migrate standard_version formatting; normalize its root assignment before upgrade")


def set_quality_modules(text: str, modules: list[str]) -> str:
    """Set the root TOML selection while preserving unrelated formatting and comments."""
    try:
        original = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise QualityError(f"cannot parse quality.toml before module update: {exc}") from exc
    expected = {**original, "quality_modules": list(modules)}
    key_pattern = re.compile(r"^[ \t]*(?:quality_modules|\"quality_modules\"|'quality_modules')[ \t]*=")
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if not key_pattern.match(line):
            continue
        # A module list must be a single root assignment. Verify both location and
        # complete parsed equivalence before accepting the textual replacement.
        match = re.match(r"^([ \t]*(?:quality_modules|\"quality_modules\"|'quality_modules')[ \t]*=[ \t]*)(\[[^\r\n]*\])([ \t]*(?:#[^\r\n]*)?\r?\n?)$", line)
        if not match:
            raise QualityError("cannot safely update quality_modules formatting; normalize it to a one-line root array before upgrade")
        candidate_lines = list(lines)
        candidate_lines[index] = match.group(1) + json.dumps(modules) + match.group(3)
        candidate = "".join(candidate_lines)
        try:
            if tomllib.loads(candidate) == expected:
                return candidate
        except tomllib.TOMLDecodeError:
            continue
    if "quality_modules" in original:
        raise QualityError("cannot safely locate the root quality_modules assignment before upgrade")
    # Prepending avoids changing the association or contents of existing comments.
    return f"quality_modules = {json.dumps(modules)}\n" + text


def update_quality_modules(text: str, modules_arg: str | None) -> tuple[str, list[str]]:
    try:
        config = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise QualityError(f"cannot parse quality.toml before module update: {exc}") from exc
    if modules_arg is None:
        selected = project_modules(config)
    else:
        selected = parse_modules(modules_arg)
        old = config.get("quality_modules")
        if modules_arg != "all" and isinstance(old, list) and old.count(RETIRED_MODULE) == 1:
            remaining = [name for name in old if name != RETIRED_MODULE]
            if remaining:
                configured_modules({"quality_modules": remaining})
        else:
            project_modules(config)
    # Preserve an implicit public selection unless the caller makes a new choice.
    if modules_arg is None and "quality_modules" not in config:
        return text, selected
    return set_quality_modules(text, selected), selected


def ensure_audit_threshold(text: str) -> str:
    if re.search(r"^independent_audit_min_risk\s*=", text, re.MULTILINE):
        return text
    updated, count = re.subn(
        r"^(\[audit\][ \t]*)$",
        rf'\1\nindependent_audit_min_risk = "high"',
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise QualityError("quality.toml is missing the [audit] table")
    return updated


def migrate_project_policy(name: str, text: str) -> str:
    if name == "MAP.md":
        return text.replace(
            "Behavioral fixes require regression evidence and an independent audit.",
            "Behavioral fixes require proportionate regression evidence; high-risk changes require an independent audit.",
        )
    if name == "TESTING.md":
        return text.replace(
            "Builder self-validation is mandatory but never replaces the fresh-agent audit.",
            "Builder self-validation is mandatory for every change. When the independent gate applies, it cannot be replaced by builder self-review.",
        )
    return text


def visuals_change(root: Path, rendered: dict[str, str]) -> dict[str, str | None]:
    """Plan the on-demand visual baseline without overwriting an unrelated file."""
    path = root / VISUALS_FILE
    if VISUALS_FILE in rendered:
        check_managed_path(path)
    elif path.is_symlink() or not path.is_file():
        return {}
    existing = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
    if VISUALS_FILE in rendered:
        if existing is not None and not existing.startswith(VISUALS_HEADING):
            raise QualityError(f"{path} is not managed by quality-code; resolve this collision before upgrade")
        return {VISUALS_FILE: rendered[VISUALS_FILE]}
    record = read_policy_record(root) or {}
    # Remove the file with its module, but only while it is still exactly ours.
    return {VISUALS_FILE: None} if existing is not None and record.get("visuals_sha256") == digest(existing) else {}


def plan_upgrade(master: Path, root: Path, modules_arg: str | None) -> dict[str, str | None]:
    """Return the complete new text of every managed file; None removes a file. Writes nothing."""
    config_path = root / ".quality" / "quality.toml"
    config_text = config_path.read_text(encoding="utf-8")
    config_text, selected_modules = update_quality_modules(config_text, modules_arg)
    require_explicit_swarms_migration(root, modules_arg, "upgrade")
    config_text = ensure_audit_threshold(update_standard_version(config_text))
    rendered = render_project(master, root, selected_modules)
    current_config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    map_limit = current_config.get("policy", {}).get("map_word_limit", 900)
    if type(map_limit) is not int or map_limit < 100:
        raise QualityError("policy.map_word_limit must be an integer of at least 100 before upgrade")
    required_map_sections = {
        section for area in configured_areas(current_config) for section in area.get("map_sections", [])
    }

    def existing(name: str) -> str:
        path = root / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    license_path = root / ".quality/LICENSE"
    if license_path.exists() and existing(".quality/LICENSE").strip() != rendered[".quality/LICENSE"].strip():
        raise QualityError(f"{license_path} contains an unrelated notice; resolve this collision before upgrade")
    preflight_wrapper(root, rendered["quality"])
    check_policy_record(root)

    map_text = merge_project_map(migrate_project_policy("MAP.md", existing("MAP.md")), rendered["MAP.md"],
                                 required_map_sections, map_limit)
    if len(map_text.split()) > map_limit:
        raise QualityError(
            f"existing MAP.md exceeds the {map_limit}-word budget; preserve it and resolve the budget before upgrading"
        )
    testing = migrate_project_policy("TESTING.md", existing("TESTING.md"))
    planned: dict[str, str | None] = {
        "AGENTS.md": managed_merge(existing("AGENTS.md"), rendered["AGENTS.md"]),
        "CLAUDE.md": ensure_claude_import(existing("CLAUDE.md")),
        "MAP.md": map_text,
        "TESTING.md": merge_missing_sections(testing, rendered["TESTING.md"]) if testing else rendered["TESTING.md"],
        ".quality/quality.toml": config_text,
        ".quality/LICENSE": rendered[".quality/LICENSE"],
        **visuals_change(root, rendered),
        POLICY_RECORD: rendered[POLICY_RECORD],
        "quality": rendered["quality"],
    }
    planned = {name: text if text is None else normalized(text) for name, text in planned.items()}
    for name in ("AGENTS.md", "CLAUDE.md", "MAP.md", "TESTING.md", ".quality/quality.toml"):
        path = root / name
        raw = path.read_bytes() if path.is_file() else b""
        if b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n"):
            planned[name] = (planned[name] or "").replace("\n", "\r\n")  # Keep the project's line endings.
    # Generated copies must stay byte-identical to their source.
    planned[".quality/quality.py"] = (master / "scripts/quality_code.py").read_text(encoding="utf-8")
    planned[".quality/audit-result.schema.json"] = (
        master / "assets/project/.quality/audit-result.schema.json").read_text(encoding="utf-8")
    return planned


EXECUTABLE_FILES = ("quality", ".quality/quality.py")


def upgrade_changes(root: Path, planned: dict[str, str | None], *, include_diff: bool) -> list[dict[str, Any]]:
    """Describe how the planned files differ from the project as it is now."""
    changes: list[dict[str, Any]] = []
    for name, text in planned.items():
        path = root / name
        before = path.read_bytes().decode("utf-8", errors="replace") if path.is_file() else None
        make_executable = name in EXECUTABLE_FILES and before is not None and not path.stat().st_mode & 0o111
        if before == text and not make_executable:
            continue
        diff = list(difflib.unified_diff((before or "").splitlines(), (text or "").splitlines(),
                                         "a/" + name, "b/" + name, lineterm=""))
        changes.append({
            "path": name,
            "action": "create" if before is None else "remove" if text is None else "update",
            "lines_added": sum(line.startswith("+") for line in diff[2:]),
            "lines_removed": sum(line.startswith("-") for line in diff[2:]),
            **({"line_endings_only": True} if not diff and before != text else {}),
            **({"make_executable": True} if make_executable else {}),
            **({"diff": "\n".join(diff)} if include_diff else {}),
        })
    return changes


def upgrade(root_arg: str, dry_run: bool, modules_arg: str | None = None, *, include_diff: bool = False) -> None:
    master = find_master_root()
    root = find_project_root(Path(root_arg).expanduser())
    # Resolve every migration and collision before dry-run output or any write.
    planned = plan_upgrade(master, root, modules_arg)
    changes = upgrade_changes(root, planned, include_diff=include_diff)
    if dry_run:
        print(json.dumps({"project": str(root), "dry_run": True, "up_to_date": not changes,
                          "changes": changes}, indent=2, ensure_ascii=False))
        return

    for change in changes:
        path = root / change["path"]
        text = planned[change["path"]]
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
        if change["path"] in EXECUTABLE_FILES:
            path.chmod(path.stat().st_mode | 0o111)
    validate(root, load_config(root))
    print(f"PASS: {root} was already up to date" if not changes else
          f"PASS: upgraded {root} to quality-code standard {STANDARD_VERSION} ({len(changes)} file(s) changed)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".", help="project path or any path beneath it")
    subparsers = parser.add_subparsers(dest="command", required=True)
    initialize = subparsers.add_parser("init", help="initialize a new project and its Git boundary")
    initialize.add_argument("path", nargs="?", default=".")
    initialize.add_argument("--modules", help="instruction modules: all or comma-separated code,visuals")
    adopt = subparsers.add_parser("adopt", help="adopt an existing project without replacing its content")
    adopt.add_argument("path", nargs="?", default=".")
    adopt.add_argument("--modules", help="instruction modules: all or comma-separated code,visuals")
    upgrade_parser = subparsers.add_parser("upgrade", help="upgrade managed standard files")
    upgrade_parser.add_argument("path", nargs="?", default=".")
    upgrade_parser.add_argument("--dry-run", action="store_true",
                                help="list the files that would change, without writing")
    upgrade_parser.add_argument("--diff", action="store_true", help="with --dry-run, include the full text differences")
    upgrade_parser.add_argument("--modules", help="replace the instruction module selection")
    subparsers.add_parser("validate", help="validate project quality files")
    verify = subparsers.add_parser("verify", help="run a configured verification profile")
    verify.add_argument("profile")
    context = subparsers.add_parser("context", help="print risk routing for named paths")
    context.add_argument("paths", nargs="+")
    audit_packet = subparsers.add_parser("audit-packet", help="generate a compact audit handoff")
    audit_packet.add_argument("--base", help="commit the task started from, or none for a first version; defaults to quality.toml")
    audit_scope_group = audit_packet.add_mutually_exclusive_group()
    audit_scope_group.add_argument("--candidate", help="exact commit to review; defaults to HEAD")
    audit_scope_group.add_argument("--working-tree", action="store_true",
                                   help="provisional packet for uncommitted changes; cannot satisfy a required review")
    audit_packet.add_argument(
        "--force",
        action="store_true",
        help="allow a low- or normal-risk packet only when the user explicitly requested an audit",
    )
    audit_packet.add_argument(
        "--visual",
        action="store_true",
        help="declare new or substantial user-visible UI scope and require an independent visual review",
    )
    criteria_group = audit_packet.add_mutually_exclusive_group(required=True)
    criteria_group.add_argument("--criteria")
    criteria_group.add_argument("--criteria-file")
    audit_check = subparsers.add_parser("check-audit", help="check an auditor's JSON result; exits 0 only for a valid PASS")
    audit_check.add_argument("result")
    audit_check.add_argument("--packet", help="audit packet the result answers")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command in {"init", "adopt"}:
            bootstrap(args.path, args.command, args.modules)
            return 0
        if args.command == "upgrade":
            if args.diff and not args.dry_run:
                raise QualityError("--diff only applies to --dry-run")
            upgrade(args.path, args.dry_run, args.modules, include_diff=args.diff)
            return 0

        root = find_project_root(Path(args.project))
        config = load_config(root)
        if args.command == "validate":
            validate(root, config)
        elif args.command == "verify":
            run_profile(root, args.profile, command_profiles(config))
        elif args.command == "context":
            areas = matching_areas(args.paths, configured_areas(config))
            risk = highest_risk(areas)
            print(
                json.dumps(
                    {
                        "paths": args.paths,
                        "risk": risk,
                        "independent_audit_min_risk": audit_threshold(config),
                        "independent_audit_required": independent_audit_required(config, risk),
                        "areas": [area.get("name", "unnamed") for area in areas],
                        "map_sections": unique_strings(
                            [section for area in areas for section in area.get("map_sections", [])]
                        ),
                        "tests": unique_strings([test for area in areas for test in area.get("tests", [])]),
                    },
                    indent=2,
                )
            )
        elif args.command == "audit-packet":
            base = args.base or config.get("audit", {}).get("default_base", "HEAD")
            print(json.dumps(packet(root, config, base, read_criteria(args), force=args.force,
                                    visual=args.visual, candidate=args.candidate,
                                    working_tree=args.working_tree), indent=2))
        elif args.command == "check-audit":
            return check_audit(root, args.result, args.packet)
        return 0
    except QualityError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
