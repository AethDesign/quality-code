from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli_runner

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "quality_code.py"


def load_engine():
    spec = importlib.util.spec_from_file_location("quality_modules_engine", SCRIPT)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    return engine


engine = load_engine()


class ModuleCompositionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="quality-modules-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.root.mkdir()

    def cli(self, *args, expected=0):
        result = cli_runner.run(engine, args)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def config(self):
        return engine.load_config(self.root)

    def snapshot(self):
        return {path.relative_to(self.root): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file() and ".git" not in path.parts}

    def commit_all(self, message):
        """Commit everything and return the previous commit, or None for the first one."""
        run = lambda *args: subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture",
                                            "-c", "user.email=fixture@example.invalid",
                                            "-c", "maintenance.auto=false", *args],
                                           text=True, capture_output=True)
        before = run("rev-parse", "--verify", "--quiet", "HEAD").stdout.strip() or None
        run("add", "--all").check_returncode()
        run("commit", "--quiet", "-m", message).check_returncode()
        return before

    def budget_map(self, *, omit=()):
        sections = [
            "# UI Annotate architecture map",
            "## Product boundary\nExisting UI product boundary and architecture detail.",
            "## Runtime flow\nExisting runtime flow detail.",
            "## Contracts and state\nExisting state and contract detail.",
            "## Security, privacy, and safety\nExisting security detail.",
            "## Change invariants\nExisting invariants detail.",
            "## Verification\nExisting verification detail.",
            "## Quality-code standards\nRetain this local section exactly.",
            "## Generated inventory\nRetain the local generated inventory guidance.",
            "## Ownership and context routing\nRetain this combined local section.",
        ]
        sections = [section for section in sections
                    if not any(section.startswith(f"## {name}\n") for name in omit)]
        text = "\n\n".join(sections) + "\n\n"
        padding_count = 1300 - len(text.split())
        self.assertGreater(padding_count, 0)
        text += " ".join(f"existingdetail{i}" for i in range(padding_count)) + "\n"
        self.assertEqual(len(text.split()), 1300)
        return text

    def test_parse_modules_canonicalizes_and_rejects_invalid_values(self):
        self.assertEqual(engine.parse_modules("visuals,code,code"), ["code", "visuals"])
        self.assertEqual(engine.parse_modules("all"), ["code", "visuals"])
        for value in ("", ",code", "code,", "all,code", "unknown"):
            with self.subTest(value=value), self.assertRaises(engine.QualityError):
                engine.parse_modules(value)

    def test_compose_single_pair_and_all_in_canonical_order(self):
        module_dir = ROOT / "assets" / "modules"
        foundation = (module_dir / "foundation.md").read_text().strip()
        for selected, inline in ((selected, inline) for selected in (["code"], ["visuals"], ["code", "visuals"])
                                 for inline in (False, True)):
            with self.subTest(selected=selected, inline=inline):
                result = engine.compose_instructions(ROOT, selected, inline_visuals=inline)
                self.assertEqual(result.count(engine.MANAGED_START), 1)
                self.assertEqual(result.count(engine.MANAGED_END), 1)
                self.assertEqual(result.count(foundation), 1)
                last_position = -1
                for name in engine.MODULE_NAMES:
                    source = "visuals-summary" if name == "visuals" and not inline else name
                    fragment = (module_dir / f"{source}.md").read_text().strip()
                    if name in selected:
                        position = result.index(fragment)
                        self.assertGreater(position, last_position)
                        last_position = position
                    else:
                        self.assertNotIn(fragment, result)

    def test_composer_rejects_malformed_selected_fragments(self):
        with self.assertRaises(engine.QualityError):
            engine.compose_instructions(ROOT, [])
        assets = self.root / "assets/modules"
        assets.mkdir(parents=True)
        (assets / "foundation.md").write_text("## Shared quality foundation\nRules.\n")
        (assets / "code.md").write_text("## Quality Code by AethDesign\nRules.\n<!-- quality-code:start -->")
        with self.assertRaises(engine.QualityError):
            engine.compose_instructions(self.root, ["code"])

    def test_init_persists_canonical_selection_and_generated_copy(self):
        self.cli("init", str(self.root), "--modules", "code,code")
        self.assertEqual(self.config()["quality_modules"], ["code"])
        agents = (self.root / "AGENTS.md").read_text()
        module_dir = ROOT / "assets" / "modules"
        self.assertIn((module_dir / "foundation.md").read_text().strip(), agents)
        self.assertIn((module_dir / "code.md").read_text().strip(), agents)
        self.assertNotIn((module_dir / "visuals.md").read_text().strip(), agents)
        self.assertEqual((self.root / ".quality/quality.py").read_bytes(), SCRIPT.read_bytes())

    def test_public_upgrade_requires_explicit_migration_for_legacy_swarms(self):
        for configured in (True, False):
            with self.subTest(configured=configured), tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                self.cli("init", str(project))
                config = project / ".quality/quality.toml"
                original = config.read_text()
                selection = 'quality_modules = ["code", "visuals"]\n'
                config.write_text(original.replace(selection, 'quality_modules = ["code", "visuals", "swarms"]\n' if configured else ""))
                agents = project / "AGENTS.md"
                agents.write_text("Preserve local context.\n\n" + agents.read_text().replace(
                    engine.MANAGED_END, engine.RETIRED_MODULE_HEADING + "  \n\nLegacy module.\n" + engine.MANAGED_END
                ))
                before = [path.read_bytes() for path in (config, agents)]
                self.cli("upgrade", "--dry-run", str(project), expected=2)
                self.cli("upgrade", str(project), expected=2)
                self.cli("upgrade", str(project), "--modules", "all", expected=2)
                self.assertEqual([path.read_bytes() for path in (config, agents)], before)
                self.cli("upgrade", "--dry-run", str(project), "--modules", "code,visuals")
                self.assertEqual([path.read_bytes() for path in (config, agents)], before)
                self.cli("upgrade", str(project), "--modules", "code,visuals")
                self.assertEqual(engine.load_config(project)["quality_modules"], ["code", "visuals"])
                self.assertIn("Preserve local context.", agents.read_text())
                self.assertNotIn(engine.RETIRED_MODULE_HEADING, agents.read_text())
                self.assertEqual(engine.load_config(project)["verify"], engine.tomllib.loads(original)["verify"])

    def test_bootstrap_requires_explicit_selection_for_instruction_only_swarms(self):
        for command in ("init", "adopt"):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                agents = project / "AGENTS.md"
                original = ("Local guidance.\n\n" + engine.MANAGED_START + "\n"
                            + engine.RETIRED_MODULE_HEADING + "  \nLegacy module.\n" + engine.MANAGED_END + "\n")
                agents.write_text(original)
                self.cli(command, str(project), expected=2)
                self.cli(command, str(project), "--modules", "all", expected=2)
                self.assertEqual(list(project.iterdir()), [agents])
                self.assertEqual(agents.read_text(), original)
                self.cli(command, str(project), "--modules", "code,visuals")
                self.assertIn("Local guidance.", agents.read_text())
                self.assertNotIn(engine.RETIRED_MODULE_HEADING, agents.read_text())
                self.assertEqual(engine.load_config(project)["quality_modules"], ["code", "visuals"])

    def test_invalid_selection_fails_before_creating_project_files(self):
        self.root.rmdir()
        self.cli("init", str(self.root), "--modules", "code,swarms", expected=2)
        self.assertFalse(self.root.exists())

    def test_adopt_explicit_change_requires_upgrade_and_no_flag_keeps_selection(self):
        self.cli("init", str(self.root), "--modules", "code")
        before = self.snapshot()
        self.cli("adopt", str(self.root), "--modules", "visuals", expected=2)
        self.assertEqual(before, self.snapshot())
        self.cli("adopt", str(self.root))
        self.assertEqual(self.config()["quality_modules"], ["code"])

    def test_upgrade_replaces_selection_and_preserves_custom_toml(self):
        self.cli("init", str(self.root), "--modules", "code")
        config_path = self.root / ".quality/quality.toml"
        config_path.write_text(config_path.read_text() + "\n# local comment\n[custom]\nkeep = true\n")
        self.cli("upgrade", str(self.root), "--modules", "visuals")
        self.assertEqual(self.config()["quality_modules"], ["visuals"])
        config_text = config_path.read_text()
        self.assertIn("# local comment", config_text)
        self.assertIn("[custom]\nkeep = true", config_text)
        agents = (self.root / "AGENTS.md").read_text()
        self.assertNotIn((ROOT / "assets/modules/code.md").read_text().strip(), agents)
        self.assertIn((ROOT / "assets/modules/visuals-summary.md").read_text().strip(), agents)
        self.assertEqual((self.root / engine.VISUALS_FILE).read_bytes(), (ROOT / "assets/modules/visuals.md").read_bytes())

    def test_legacy_upgrade_defaults_to_all_without_config_rewrite(self):
        self.cli("init", str(self.root), "--modules", "code")
        config_path = self.root / ".quality/quality.toml"
        config_path.write_text("\n".join(line for line in config_path.read_text().splitlines()
                                             if not line.startswith("quality_modules =")) + "\n")
        before_config = config_path.read_bytes()
        self.cli("upgrade", str(self.root))
        self.assertNotIn("quality_modules", self.config())
        self.assertEqual(config_path.read_bytes(), before_config)
        self.assertIn((ROOT / "assets/modules/visuals-summary.md").read_text().strip(),
                      (self.root / "AGENTS.md").read_text())
        self.assertTrue((self.root / engine.VISUALS_FILE).is_file())

    def test_upgrade_preserves_1300_word_map_when_optional_sections_would_exceed_budget(self):
        self.cli("init", str(self.root), "--modules", "code")
        map_path = self.root / "MAP.md"
        text = self.budget_map()
        map_path.write_text(text)
        config_path = self.root / ".quality/quality.toml"
        config_path.write_text(config_path.read_text().replace("map_word_limit = 900", "map_word_limit = 1300"))
        testing_path = self.root / "TESTING.md"
        testing_before = testing_path.read_bytes()
        self.cli("upgrade", "--dry-run", str(self.root), "--modules", "visuals")
        self.assertEqual(map_path.read_text(), text)
        self.cli("upgrade", str(self.root), "--modules", "visuals")
        self.assertEqual(map_path.read_text(), text)
        self.assertEqual(len(map_path.read_text().split()), 1300)
        self.assertEqual(testing_path.read_bytes(), testing_before)
        self.assertEqual(self.config()["quality_modules"], ["visuals"])
        self.cli("--project", str(self.root), "validate")

    def test_upgrade_refuses_to_drop_route_section_when_budget_cannot_fit_it(self):
        self.cli("init", str(self.root), "--modules", "code")
        map_path = self.root / "MAP.md"
        map_path.write_text(self.budget_map(omit=("Contracts and state",)))
        config_path = self.root / ".quality/quality.toml"
        config_path.write_text(config_path.read_text().replace("map_word_limit = 900", "map_word_limit = 1300"))
        before = self.snapshot()
        self.cli("upgrade", str(self.root), "--modules", "visuals", expected=2)
        self.assertEqual(self.snapshot(), before)

    def test_blank_or_missing_map_budget_fails_in_dry_run_and_before_writes(self):
        for state in ("blank", "missing"):
            with self.subTest(state=state):
                project = Path(self.temp.name) / state
                project.mkdir()
                self.cli("init", str(project), "--modules", "code")
                map_path = project / "MAP.md"
                if state == "blank":
                    map_path.write_text("")
                else:
                    map_path.unlink()
                config_path = project / ".quality/quality.toml"
                config_path.write_text(config_path.read_text().replace(
                    "map_word_limit = 900", "map_word_limit = 100"))

                def snapshot():
                    return {path.relative_to(project): path.read_bytes()
                            for path in project.rglob("*")
                            if path.is_file() and ".git" not in path.parts}

                before = snapshot()
                dry_run = self.cli("upgrade", "--dry-run", str(project), "--modules", "visuals", expected=2)
                self.assertIn("cannot safely add required MAP.md", dry_run.stderr)
                self.assertEqual(snapshot(), before)
                actual = self.cli("upgrade", str(project), "--modules", "visuals", expected=2)
                self.assertIn("cannot safely add required MAP.md", actual.stderr)
                self.assertEqual(snapshot(), before)

    def test_dry_run_is_unchanged_and_invalid_config_fails_before_writes(self):
        self.cli("init", str(self.root), "--modules", "code")
        before = self.snapshot()
        self.cli("upgrade", "--dry-run", str(self.root), "--modules", "all")
        self.assertEqual(before, self.snapshot())
        config = self.root / ".quality/quality.toml"
        original = config.read_text()
        for bad_value in ('[]', '["not-a-module"]', '["code", "code"]', '"code"', '["code", 1]'):
            with self.subTest(bad_value=bad_value):
                config.write_text(original.replace('quality_modules = ["code"]',
                                                   f'quality_modules = {bad_value}'))
                before = self.snapshot()
                with self.assertRaises(engine.QualityError):
                    engine.load_config(self.root)
                self.cli("upgrade", str(self.root), expected=2)
                self.assertEqual(before, self.snapshot())
        config.write_text(original)

    def test_audit_packet_reports_selection_and_visual_policy(self):
        self.cli("init", str(self.root), "--modules", "visuals")
        (self.root / "src").mkdir()
        (self.root / "src/view.css").write_text("/* scoped change */\n")
        result = json.loads(subprocess.run(
            [sys.executable, "-B", str(self.root / ".quality/quality.py"), "--project", str(self.root),
             "audit-packet", "--working-tree", "--force", "--criteria", "Report selected policy"],
            text=True, capture_output=True, check=True).stdout)
        self.assertEqual(result["quality_modules"]["selected"], ["visuals"])
        policy = result["quality_modules"]["visual_policy"]
        self.assertTrue(policy["available"])
        self.assertEqual(policy["source"], engine.VISUALS_FILE)
        self.assertNotIn("requirements", policy)
        self.assertIn("CSS filename alone does not establish that scope", policy["applicability"])

    def test_visual_scope_requests_independent_gate_without_changing_risk(self):
        self.cli("init", str(self.root), "--modules", "visuals")
        (self.root / "src").mkdir()
        (self.root / "src/view.css").write_text("/* substantial new UI */\n")
        self.commit_all("bootstrap")
        (self.root / "src/view.css").write_text("/* revised substantial UI */\n")
        base = self.commit_all("change the interface")
        result = json.loads(self.cli("--project", str(self.root), "audit-packet", "--visual", "--base", base,
                                     "--criteria", "Review the new user interface").stdout)
        self.assertIn("Content and composition", result["quality_modules"]["visual_policy"]["requirements"])
        self.assertEqual(result["risk"], "normal")
        self.assertTrue(result["independent_audit_required"])
        self.assertTrue(result["visual_review_required"])

    def test_visual_gate_rejects_projects_without_visual_module(self):
        self.cli("init", str(self.root), "--modules", "code")
        (self.root / "src").mkdir()
        (self.root / "src/view.css").write_text("/* change */\n")
        refused = self.cli("--project", str(self.root), "audit-packet", "--working-tree", "--visual",
                           "--criteria", "Review the new user interface", expected=2)
        self.assertIn("visuals", refused.stderr.lower())


if __name__ == "__main__":
    unittest.main()
