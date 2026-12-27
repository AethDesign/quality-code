"""Exact audit scope, verdict checks, policy warnings and the upgrade preview."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli_runner

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("quality_gate_engine", ROOT / "scripts/quality_code.py")
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


class GateCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="quality-gate-")
        self.addCleanup(temp.cleanup)
        self.outside = Path(temp.name).resolve()
        self.root = self.outside / "project"
        self.root.mkdir()

    def init(self, *args):
        self.run_cli("init", str(self.root), *args)

    def run_cli(self, *args, expected=0):
        result = cli_runner.run(engine, args)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout if expected != 2 else result.stderr

    def local(self, *args, expected=0):
        return self.run_cli("--project", str(self.root), *args, expected=expected)

    def git(self, *args):
        # Git's background cleanup after a commit would move files while a test copies or deletes them.
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture",
                               "-c", "user.email=fixture@example.invalid", "-c", "maintenance.auto=false", *args],
                              text=True, capture_output=True, check=True).stdout.strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def commit(self, message="change"):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", message)
        return self.git("rev-parse", "HEAD")

    def packet(self, *args):
        return json.loads(self.local("audit-packet", "--criteria", "Reject expired sessions", *args))


class ScopeTests(GateCase):
    def setUp(self):
        super().setUp()
        self.init()
        self.write("src/auth/session.py", "before\n")
        self.base = self.commit("base")

    def test_packet_names_the_exact_commit_and_leaves_out_uncommitted_work(self):
        self.write("src/auth/session.py", "after\n")
        candidate = self.commit()
        clean = self.packet("--base", self.base)
        self.assertEqual((clean["scope"], clean["base_commit"], clean["candidate_commit"]), ("commit", self.base, candidate))
        self.assertTrue(clean["checkout_matches_candidate"])
        self.write("src/auth/session.py", "unreviewed\n")
        self.write("notes.txt", "scratch\n")
        dirty = self.packet("--base", self.base)
        self.assertEqual(dirty["changed_files"], ["src/auth/session.py"])
        self.assertEqual(dirty["candidate_commit"], candidate)
        self.assertEqual(dirty["uncommitted_files_excluded"], ["notes.txt", "src/auth/session.py"])
        self.assertFalse(dirty["checkout_matches_candidate"])
        self.assertTrue(any("clean checkout" in rule for rule in dirty["audit_constraints"]))
        diff = subprocess.run(dirty["diff_commands"][0], cwd=self.root, text=True, capture_output=True, check=True).stdout
        self.assertIn("+after", diff)
        self.assertNotIn("unreviewed", diff)

    def test_later_commits_do_not_change_a_named_candidate(self):
        self.write("src/auth/session.py", "after\n")
        candidate = self.commit()
        self.write("src/auth/later.py", "later\n")
        self.commit("later")
        packet = self.packet("--base", self.base, "--candidate", candidate)
        self.assertEqual(packet["changed_files"], ["src/auth/session.py"])
        self.assertFalse(packet["checkout_matches_candidate"])

    def test_uncommitted_or_empty_scope_needs_an_explicit_choice(self):
        self.write("src/auth/session.py", "after\n")
        self.assertIn("--working-tree", self.local("audit-packet", "--criteria", "x", expected=2))
        provisional = self.packet("--working-tree")
        self.assertEqual((provisional["scope"], provisional["candidate_commit"]), ("working_tree", None))
        self.assertTrue(any("Provisional" in rule for rule in provisional["audit_constraints"]))
        self.assertIn("not a commit", self.local("audit-packet", "--criteria", "x", "--candidate", "missing", expected=2))

    def test_first_version_is_reviewed_as_a_whole_but_a_mistyped_base_is_not(self):
        for scope in ((), ("--working-tree",)):
            self.assertIn("is not a commit", self.local("audit-packet", "--criteria", "x", "--base", "f" * 40, *scope, expected=2))
        packet = self.packet("--base", "none")
        self.assertFalse(packet["base_exists"])
        self.assertIn("src/auth/session.py", packet["changed_files"])
        self.assertIn("AGENTS.md", packet["changed_files"])
        subprocess.run(packet["diff_commands"][0], cwd=self.root, capture_output=True, check=True)

    def test_the_reviewed_commit_and_its_base_decide_the_gate(self):
        config = self.root / ".quality/quality.toml"
        strict = config.read_text()
        relaxed = strict.replace('risk = "critical"', 'risk = "low"')
        self.assertNotEqual(relaxed, strict)
        self.write("src/auth/session.py", "after\n")
        candidate = self.commit()
        config.write_text(relaxed)
        self.assertEqual(self.packet("--base", self.base, "--candidate", candidate)["risk"], "critical")
        self.commit("relax later")
        self.assertEqual(self.packet("--base", self.base, "--candidate", candidate)["risk"], "critical")
        # Relaxing the route in the same change does not lower that change's own gate.
        packet = self.packet("--base", self.base)
        self.assertEqual((packet["risk"], packet["independent_audit_required"]), ("critical", True))

    def test_a_change_cannot_drop_its_own_required_profiles(self):
        config = self.root / ".quality/quality.toml"
        self.write("src/auth/session.py", "after\n")
        before = self.packet("--base", self.base, "--candidate", self.commit())["required_profiles"]
        text = re.sub(r'critical = \[[^\]]*\]', 'critical = ["fast"]', config.read_text())
        config.write_text(re.sub(r"(?m)^required_profiles = .*$", "required_profiles = []", text))
        self.assertIn('critical = ["fast"]', config.read_text())
        packet = self.packet("--base", self.base, "--candidate", self.commit())
        self.assertEqual(set(packet["required_profiles"]), {"fast", *before})
        self.assertEqual(set(packet["commands"]), set(packet["required_profiles"]))

    def test_repairing_unusable_rules_is_reviewed_at_critical_risk(self):
        config = self.root / ".quality/quality.toml"
        good = config.read_text()
        for broken in ("not toml [", good.replace("independent_audit_min_risk", "audit_threshold"),
                       good.replace("required_profiles_by_risk", "profiles"), good.replace(", normal = [", ", other = ["),
                       good.replace('risk = "critical"', 'risk = "extreme"')):
            self.assertNotEqual(broken, good)
            with self.subTest(broken=broken[:10]):
                config.write_text(broken)
                base = self.commit("break")
                config.write_text(good)
                self.commit("repair")
                packet = self.packet("--base", base)
                self.assertEqual((packet["risk"], packet["independent_audit_required"]), ("critical", True))
                self.assertTrue(any("unusable" in line for line in packet["audit_constraints"]))

    def test_visual_requirements_come_from_the_reviewed_commit(self):
        visuals = self.root / engine.VISUALS_FILE
        committed = visuals.read_text()
        self.write("src/auth/session.py", "after\n")
        candidate = self.commit()
        visuals.write_text(engine.VISUALS_HEADING + "\n\nAnything goes.\n")
        packet = self.packet("--base", self.base, "--candidate", candidate, "--visual")
        self.assertEqual(packet["quality_modules"]["visual_policy"]["requirements"], committed)
        visuals.write_bytes(b"\xff")
        self.commit("not text")
        self.assertIn("not UTF-8", self.local("audit-packet", "--criteria", "x", "--base", self.base, "--visual", expected=2))

    def test_candidate_without_committed_rules_needs_a_provisional_packet(self):
        self.git("rm", "--quiet", "--cached", ".quality/quality.toml")
        self.write(".gitignore", ".quality/quality.toml\n")
        self.write("src/auth/session.py", "after\n")
        self.commit()
        self.assertIn("--working-tree", self.local("audit-packet", "--criteria", "x", "--base", self.base, expected=2))
        self.assertEqual(self.packet("--base", self.base, "--working-tree")["risk"], "critical")

    def test_a_project_folder_cannot_pose_as_its_own_repository(self):
        # Git also treats a folder holding HEAD, config, objects and refs as a repository, and those can be committed.
        self.write("src/auth/session.py", "after\n")
        candidate = self.commit()
        nested = self.root / "nested"
        shutil.copytree(self.root / ".quality", nested / ".quality")
        for name in ("HEAD", "objects", "refs"):
            source = self.root / ".git" / name
            (shutil.copytree if source.is_dir() else shutil.copy2)(source, nested / name)
        (nested / "config").write_text("[core]\n\trepositoryformatversion = 0\n\tbare = false\n\tworktree = .\n")
        self.run_cli("--project", str(nested), "audit-packet", "--criteria", "x", "--base", self.base,
                     "--candidate", candidate, expected=2)

    def test_moving_a_file_out_of_a_risky_area_keeps_its_risk(self):
        self.git("mv", "src/auth/session.py", "src/view.py")
        self.commit("move")
        packet = self.packet("--base", self.base)
        self.assertEqual(packet["changed_files"], ["src/auth/session.py", "src/view.py"])
        self.assertEqual(packet["risk"], "critical")


class VerdictTests(GateCase):
    # Checking a result never changes the project, so every test shares one.
    shared = None

    def setUp(self):
        if VerdictTests.shared is None:
            temp = tempfile.TemporaryDirectory(prefix="quality-verdict-")
            unittest.addModuleCleanup(temp.cleanup)
            self.outside = Path(temp.name).resolve()
            self.root = self.outside / "project"
            self.root.mkdir()
            self.init()
            self.write("src/auth/session.py", "before\n")
            base = self.commit("base")
            self.write("src/auth/session.py", "after\n")
            self.commit()
            VerdictTests.shared = (self.outside, self.root, self.packet("--base", base))
        self.outside, self.root, self.handoff = VerdictTests.shared

    def result(self, **changes):
        value = {
            "schema_version": 1, "verdict": "PASS", "risk": self.handoff["risk"],
            "scope": {"base": self.handoff["base_commit"], "candidate": self.handoff["candidate_commit"],
                      "changed_files": self.handoff["changed_files"],
                      "acceptance_criteria": self.handoff["acceptance_criteria"]},
            "checks": [{"command": ["./quality", "verify", name], "status": "pass", "exit_code": 0,
                        "evidence": "ran"} for name in self.handoff["required_profiles"]],
            "findings": [], "untested": [], "residual_risk": "none known", "worktree_unchanged": True,
        }
        value.update(changes)
        return value

    def check(self, value, expected, *, handoff=None, packet=True):
        result, packet_file = self.outside / "result.json", self.outside / "packet.json"
        result.write_text(value if isinstance(value, str) else json.dumps(value))
        packet_file.write_text(json.dumps(handoff or self.handoff))
        return self.local("check-audit", str(result), *(["--packet", str(packet_file)] if packet else []), expected=expected)

    def finding(self, severity):
        return {"id": "AUD-001", "severity": severity, "title": "Expired session accepted", "file": "src/auth/session.py",
                "line": 1, "evidence": "reproduced", "required_action": "reject it"}

    def test_only_a_valid_pass_exits_zero(self):
        self.assertIn("PASS: audit result is valid", self.check(self.result(), 0))
        self.check(self.result(verdict="FAIL", findings=[self.finding("high")]), 1)
        self.check(self.result(verdict="BLOCKED", untested=["no device"]), 1)
        self.assertIn("format checked only", self.check(self.result(), 0, packet=False))

    def test_malformed_results_are_rejected(self):
        missing = self.result()
        del missing["residual_risk"]
        for value in ("not json", "[]", missing, self.result(verdict="APPROVED"), self.result(schema_version=True),
                      self.result(extra="field"), self.result(findings=[self.finding("critical")]),
                      self.result(verdict="FAIL"), self.result(worktree_unchanged=False),
                      self.result(findings=[{**self.finding("low"), "id": "AUD-001\n"}]),
                      self.result(scope={**self.result()["scope"], "candidate": "HEAD"})):
            with self.subTest(value=str(value)[:60]):
                self.check(value, 2)

    def test_result_must_answer_its_packet(self):
        scope = self.result()["scope"]
        for changes, message in (
            ({"scope": {**scope, "candidate": "0" * 40}}, "candidate"),
            ({"scope": {key: value for key, value in scope.items() if key != "candidate"}}, "candidate"),
            ({"scope": {**scope, "base": "0" * 40}}, "scope.base"),
            ({"scope": {**scope, "changed_files": ["README.md"]}}, "changed_files"),
            ({"scope": {**scope, "acceptance_criteria": "Something easier"}}, "acceptance_criteria"),
            ({"risk": "low"}, "lower"),
            ({"checks": self.result()["checks"][:1]}, "without a passing"),
        ):
            with self.subTest(message=message):
                self.assertIn(message, self.check(self.result(**changes), 2))

    def test_a_failed_or_skipped_profile_cannot_support_a_pass(self):
        for status, code in (("fail", 1), ("pass", 1), ("not_run", None)):
            checks = [{**check, "status": status, "exit_code": code} for check in self.result()["checks"]]
            with self.subTest(status=status):
                self.check(self.result(checks=checks), 2)

    def test_naming_a_profile_is_not_running_it(self):
        for program in (["echo"], ["cat", "quality"]):
            checks = [{**check, "command": [*program, *check["command"][-2:]]} for check in self.result()["checks"]]
            self.assertIn("without a passing", self.check(self.result(checks=checks), 2))

    def test_the_reviewed_commit_decides_what_a_valid_result_is(self):
        schema = self.root / ".quality/audit-result.schema.json"
        original = schema.read_text()
        self.addCleanup(schema.write_text, original)
        schema.write_text("{}")
        self.check(self.result(findings=[self.finding("critical")]), 2)
        self.assertIn("not in this repository", self.check(self.result(), 2, handoff={**self.handoff, "candidate_commit": "0" * 40}))
        schema.write_text("[]")
        self.assertIn("JSON object", self.check(self.result(), 2, packet=False))

    def test_uncommitted_scope_and_old_packets_cannot_clear_a_required_gate(self):
        provisional = {**self.handoff, "scope": "working_tree", "candidate_commit": None}
        value = self.result(scope={**self.result()["scope"], "candidate": None})
        self.assertIn("uncommitted", self.check(value, 2, handoff=provisional))
        old = {key: value for key, value in self.handoff.items() if key != "candidate_commit"}
        self.assertIn("predates", self.check(self.result(), 2, handoff=old))

    def test_schema_keywords_outside_the_supported_set_stop_the_check(self):
        with self.assertRaisesRegex(engine.QualityError, "unsupported keyword"):
            engine.schema_errors({}, {"type": "object", "maxProperties": 1})


class WarningTests(GateCase):
    def validate(self):
        return [line for line in self.local("validate").splitlines() if line.startswith("WARN")]

    def real_checks(self):
        config = self.root / ".quality/quality.toml"
        text = config.read_text()
        start, end = text.index("[verify]"), text.index("[[areas]]")
        profiles = "".join(f'{name} = [["python3", "-m", "unittest"]]\n' for name in ("fast", "changed", "full", "release"))
        config.write_text(text[:start] + "[verify]\n" + profiles + "\n" + text[end:])

    def test_profiles_that_test_nothing_are_reported_until_replaced(self):
        self.init()
        warnings = self.validate()
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("changed, full, release", warnings[0])
        self.real_checks()
        self.assertEqual(self.validate(), [])

    def test_only_a_real_profile_run_counts(self):
        for command in (["./quality", "verify", "full"], ["python3", "-B", ".quality/quality.py", "verify", "full"],
                        ["/usr/local/bin/quality-code", "--project", ".", "verify", "full"]):
            self.assertTrue(engine.runs_profile(command, "full"), command)
        for command in (["echo", "verify", "full"], ["cat", "quality", "verify", "full"], ["python3", "verify", "full"], ["echo", "./quality", "verify", "full"], ["verify", "full"],
                        ["./quality", "verify", "fast"]):
            self.assertFalse(engine.runs_profile(command, "full"), command)

    def test_reversed_block_markers_are_an_error(self):
        self.init()
        agents = self.root / "AGENTS.md"
        text = agents.read_text()
        agents.write_text(text.replace(engine.MANAGED_START, "@@").replace(engine.MANAGED_END, engine.MANAGED_START)
                          .replace("@@", engine.MANAGED_END))
        self.assertIn("out of order", self.local("validate", expected=2))

    def test_trivial_commands_are_recognised(self):
        for command in (["true"], ["/usr/bin/true"], ["echo", "ok"], ["git", "diff", "--check"], ["git", "-C", ".", "diff", "--check"]):
            self.assertTrue(engine.checks_nothing(command), command)
        for command in (["git", "fsck"], ["pytest"], ["npm", "test"]):
            self.assertFalse(engine.checks_nothing(command), command)

    def test_edited_policy_is_reported_and_restored_by_upgrade(self):
        self.init()
        self.real_checks()
        agents, visuals = self.root / "AGENTS.md", self.root / engine.VISUALS_FILE
        agents.write_text("Local rule outside the block.\n\n" + agents.read_text())
        self.assertEqual(self.validate(), [])
        agents.write_text(agents.read_text().replace("Never invent test results", "Sometimes invent test results"))
        visuals.write_text(visuals.read_text() + "\nSkip the review.\n")
        warnings = self.validate()
        self.assertEqual(len(warnings), 2, warnings)
        self.run_cli("upgrade", str(self.root))
        self.assertEqual(self.validate(), [])
        self.assertIn("Local rule outside the block.", agents.read_text())
        visuals.write_bytes(b"\xff not text")
        self.assertIn("was edited", self.validate()[0])
        visuals.unlink()
        self.assertIn("missing", self.validate()[0])

    def test_policy_behind_the_installed_standard_is_reported(self):
        self.init()
        self.real_checks()
        agents = self.root / "AGENTS.md"
        agents.write_text(agents.read_text().replace("Never invent test results", "Never make up test results"))
        block = engine.managed_block(agents.read_text())
        (self.root / engine.POLICY_RECORD).write_text(
            engine.policy_record(block, (self.root / engine.VISUALS_FILE).read_text()))
        self.assertIn("differs from the installed standard", self.validate()[0])
        (self.root / engine.POLICY_RECORD).write_text("<<<<<<< conflict")
        self.assertIn("move it aside", self.validate()[0])
        (self.root / engine.POLICY_RECORD).unlink()
        self.assertEqual(len(self.validate()), 1)
        local_copy = subprocess.run([sys.executable, "-B", str(self.root / ".quality/quality.py"), "--project", str(self.root), "validate"],
                                    text=True, capture_output=True, check=True).stdout
        self.assertIn("policy.json is missing", local_copy)


class UpgradePreviewTests(GateCase):
    def files(self):
        return {str(path.relative_to(self.root)): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file() and ".git" not in path.parts}

    def preview(self, *args):
        return json.loads(self.run_cli("upgrade", "--dry-run", *args, str(self.root)))

    def test_preview_matches_what_upgrade_writes(self):
        self.init("--modules", "code")
        self.assertTrue(self.preview()["up_to_date"])
        agents = self.root / "AGENTS.md"
        agents.write_text(agents.read_text().replace("Never invent test results", "Stale"))
        before = self.files()
        preview = self.preview("--modules", "code,visuals", "--diff")
        self.assertEqual(self.files(), before)
        changes = {change["path"]: change for change in preview["changes"]}
        self.assertRegex(changes["AGENTS.md"]["diff"], r"(?m)^-.*Stale")
        self.assertEqual(changes[engine.VISUALS_FILE]["action"], "create")
        self.assertGreater(changes["AGENTS.md"]["lines_added"], 0)
        self.run_cli("upgrade", "--modules", "code,visuals", str(self.root))
        after = self.files()
        self.assertEqual({name for name in after if after[name] != before.get(name)}, set(changes))
        self.assertTrue(self.preview()["up_to_date"])

    def test_preview_reports_collisions_that_would_stop_the_upgrade(self):
        self.init()
        for name, text in (("quality", "my executable\n"), (".quality/LICENSE", "another notice\n"),
                           (engine.VISUALS_FILE, "my design notes\n"), (engine.VISUALS_FILE, "\udcff"),
                           (engine.POLICY_RECORD, '{"rules": "ours"}\n'), (engine.POLICY_RECORD, "not json")):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_text(text, errors="surrogateescape")
                before = self.files()
                for args in (("upgrade", "--dry-run", str(self.root)), ("upgrade", str(self.root))):
                    self.run_cli(*args, expected=2)
                    self.assertEqual(self.files(), before)
                path.write_bytes(original)

    def test_upgrade_never_follows_links_or_replaces_folders(self):
        self.init()
        target = self.outside / "elsewhere.json"
        for name in (engine.VISUALS_FILE, engine.POLICY_RECORD):
            path = self.root / name
            original = path.read_bytes()
            for kind in ("link", "dangling link", "folder"):
                with self.subTest(name=name, kind=kind):
                    path.unlink()
                    if kind == "link":
                        target.write_bytes(original)
                    if kind == "folder":
                        path.mkdir()
                    else:
                        path.symlink_to(target)
                    (self.root / "AGENTS.md").write_text((self.root / "AGENTS.md").read_text().replace("Never invent", "Stale"))
                    before = self.files()
                    for args in (("--dry-run",), ()):
                        self.assertIn("not an ordinary file", self.run_cli("upgrade", *args, str(self.root), expected=2))
                    self.assertEqual(self.files(), before)
                    self.assertEqual(target.exists(), kind == "link")
                    path.rmdir() if kind == "folder" else path.unlink()
                    target.unlink(missing_ok=True)
                    path.write_bytes(original)

    def test_adoption_refuses_files_at_the_new_managed_paths(self):
        for name in (engine.VISUALS_FILE, engine.POLICY_RECORD):
            with self.subTest(name=name):
                path = self.write(name, "ours\n")
                self.assertIn("already exists", self.run_cli("adopt", str(self.root), expected=2))
                self.assertEqual((path.read_text(), (self.root / "AGENTS.md").exists()), ("ours\n", False))
                path.unlink()

    def test_a_code_only_project_may_keep_its_own_visual_notes(self):
        self.init("--modules", "code")
        notes = self.write(engine.VISUALS_FILE, "our notes\n")
        self.assertTrue(self.preview()["up_to_date"])
        self.run_cli("upgrade", str(self.root))
        self.assertEqual(notes.read_text(), "our notes\n")

    def test_line_endings_survive_and_the_record_follows_the_block(self):
        self.init()
        crlf = lambda name: (self.root / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        for name in ("MAP.md", "AGENTS.md"):
            (self.root / name).write_bytes(crlf(name))
        self.assertTrue(self.preview()["up_to_date"])
        guide = self.root / "MAP.md"
        guide.write_bytes(guide.read_bytes().replace(b"\r\n", b"\n", 1))
        self.assertEqual([(change["path"], change["line_endings_only"]) for change in self.preview()["changes"]], [("MAP.md", True)])
        guide.write_bytes(crlf("MAP.md"))
        agents = self.root / "AGENTS.md"
        agents.write_bytes(agents.read_bytes().replace(b"Never invent test results", b"Stale"))
        record = self.root / engine.POLICY_RECORD
        original = record.read_text()
        record.write_text(engine.policy_record("older block", None))
        self.assertEqual({change["path"] for change in self.preview()["changes"]}, {"AGENTS.md", engine.POLICY_RECORD})
        self.run_cli("upgrade", str(self.root))
        self.assertEqual(agents.read_bytes(), crlf("AGENTS.md"))
        self.assertEqual(record.read_text(), original)

    def test_removing_visuals_deletes_only_an_unedited_managed_file(self):
        self.init()
        visuals = self.root / engine.VISUALS_FILE
        edited = self.outside / "edited"
        shutil.copytree(self.root, edited)
        self.assertEqual({change["path"]: change["action"] for change in self.preview("--modules", "code")["changes"]}
                         [engine.VISUALS_FILE], "remove")
        self.run_cli("upgrade", "--modules", "code", str(self.root))
        self.assertFalse(visuals.exists())
        self.local("validate")
        note = edited / engine.VISUALS_FILE
        note.write_text(note.read_text() + "\nOur own notes.\n")
        self.run_cli("upgrade", "--modules", "code", str(edited))
        self.assertIn("Our own notes.", note.read_text())

    def test_merging_the_policy_block_is_stable_and_keeps_surrounding_text(self):
        block = engine.compose_instructions(ROOT, ["code"])
        for existing in (block, "Before.\n\n" + block, block + "\nAfter.\n", "Before.\n\n" + block + "\n\nAfter.\n"):
            with self.subTest(existing=existing[:10]):
                merged = engine.managed_merge(existing, block)
                self.assertEqual(engine.managed_merge(merged, block), merged)
                self.assertEqual(("Before." in merged, "After." in merged), ("Before." in existing, "After." in existing))
        for broken in (engine.MANAGED_START, engine.MANAGED_END + engine.MANAGED_START):
            with self.assertRaises(engine.QualityError):
                engine.managed_merge(broken, block)

    def test_diff_needs_dry_run(self):
        self.init()
        self.assertIn("--dry-run", self.run_cli("upgrade", "--diff", str(self.root), expected=2))


if __name__ == "__main__":
    unittest.main()
