from __future__ import annotations
import importlib.util
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('modular_installer', ROOT / 'scripts/install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallerModuleTests(unittest.TestCase):
    def test_each_selection_routes_only_its_optional_policy_and_preserves_local_text(self):
        for selected in (['code'], ['visuals'], ['code', 'visuals']):
            with self.subTest(selected=selected):
                block = installer.delegation_block(ROOT, selected)
                self.assertIn('Secret-access boundary:', block)
                self.assertNotIn('one shared budget across the entire tree', block)
                self.assertEqual('Quality Visuals:' in block, 'visuals' in selected)
                self.assertIn('Installed defaults: ' + ', '.join(selected), block)
                with tempfile.TemporaryDirectory() as temp:
                    target = Path(temp) / 'AGENTS.md'
                    target.write_text('# Local instructions\nKeep this custom rule.\n')
                    content = installer.merged_global(target, block, selected)
                    target.write_text(content)
                    self.assertEqual(content, installer.merged_global(target, block, selected))
                    self.assertIn('Keep this custom rule.', content)
                    self.assertEqual(content.count(installer.GLOBAL_START), 1)
                    self.assertEqual(content.count(installer.DELEGATION_START), 1)
                    if selected != ['code', 'visuals']:
                        self.assertIn('init . --modules ' + ','.join(selected), content)

    def test_settings_keep_their_order_and_are_not_rewritten_needlessly(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'settings.json'
            path.write_text('{"zoom": "größer", "alpha": {"b": 1, "a": 2}}')
            installer.update_claude_settings(path)
            text = path.read_text()
            self.assertLess(text.index('zoom'), text.index('alpha'))
            self.assertIn('größer', text)
            compact = '{"zoom":1,"skillOverrides":{"audit-code-change":"name-only"}}'
            path.write_text(compact)
            installer.update_claude_settings(path)
            self.assertEqual(path.read_text(), compact)

    def test_a_failed_write_leaves_personal_instructions_whole(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve() / 'home'
            personal = home / '.claude/CLAUDE.md'
            personal.parent.mkdir(parents=True)
            text = 'My own rule.\n' * 30_000
            personal.write_text(text)
            result = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/install.py'), '--home', str(home)],
                                    capture_output=True, text=True,
                                    preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (100_000, 100_000)))
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertEqual(personal.read_text(), text)
            self.assertEqual([path.name for path in personal.parent.iterdir()], ['CLAUDE.md'])

    def test_replacing_a_file_keeps_its_link_and_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            target, link = Path(temp) / 'dotfiles.md', Path(temp) / 'CLAUDE.md'
            target.write_text('old')
            target.chmod(0o600)
            link.symlink_to(target)
            installer.replace_text(link, 'new')
            self.assertEqual((link.is_symlink(), target.read_text(), target.stat().st_mode & 0o777), (True, 'new', 0o600))

    def test_an_interrupted_skill_copy_leaves_no_partial_file(self):
        with tempfile.TemporaryDirectory() as temp:
            skill = Path(temp) / 'skills/audit-code-change'
            installer.install_skill(ROOT, skill)
            old = skill / 'SKILL.md'
            old.write_text('earlier version')
            with mock.patch.object(installer.shutil, 'copy2', side_effect=OSError('disk full')):
                with self.assertRaisesRegex(OSError, 'disk full'):
                    installer.install_skill(ROOT, skill)
            self.assertEqual(old.read_text(), 'earlier version')
            real = os.replace
            def interrupted(source, target):
                if Path(target).name == 'install.py':
                    raise OSError('interrupted')
                real(source, target)
            with mock.patch.object(installer.os, 'replace', interrupted), self.assertRaisesRegex(OSError, 'interrupted'):
                installer.install_skill(ROOT, skill)
            for path in skill.rglob('*'):
                if path.is_file():
                    self.assertEqual(path.read_bytes(), (ROOT / path.relative_to(skill)).read_bytes(), path)
            self.assertEqual([path.name for path in skill.parent.iterdir()], [skill.name])

    def test_a_linked_skill_folder_is_staged_on_its_own_volume(self):
        with tempfile.TemporaryDirectory() as temp:
            real, link = Path(temp).resolve() / 'volume/audit-code-change', Path(temp) / 'skills/audit-code-change'
            real.mkdir(parents=True)
            link.parent.mkdir()
            link.symlink_to(real)
            with mock.patch.object(installer.tempfile, 'TemporaryDirectory', wraps=tempfile.TemporaryDirectory) as staging:
                installer.install_skill(ROOT, link)
            self.assertEqual(staging.call_args.kwargs['dir'], real.parent)
            self.assertTrue(link.is_symlink() and (real / 'SKILL.md').is_file())

    def test_invalid_installer_selection_is_clean_and_does_not_write(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / 'home'
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/install.py'),
                                     '--home', str(home), '--modules', 'visuals,unknown'],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertNotIn('Traceback', result.stderr)
            self.assertFalse(home.exists())

    def test_visual_only_install_delivers_review_reference_and_selected_bootstrap(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / 'home'
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/install.py'),
                                     '--home', str(home), '--modules', 'visuals'],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for relative in ('.codex/AGENTS.md', '.claude/CLAUDE.md'):
                content = (home / relative).read_text()
                self.assertIn('init . --modules visuals', content)
                self.assertIn('Quality Visuals:', content)
                self.assertNotIn('Whole-project risk alone', content)
            self.assertTrue((home / '.codex/skills/audit-code-change/references/VISUAL_AUDIT.md').is_file())
            self.assertTrue((home / '.local/bin/quality-code').is_symlink())


if __name__ == '__main__':
    unittest.main()
