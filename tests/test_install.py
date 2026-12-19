"""Exercita a instalação somente em casas temporárias."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest import mock

import install_files

ROOT = Path(__file__).resolve().parents[1]


class InstallTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="teste do kit ")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"], "TERM": "dumb"}

    def cli(self, *args, answers="", success=True):
        result = subprocess.run(
            [ROOT / "install.sh", *args], cwd=self.home, env=self.env, input=answers,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr or result.stdout)
        return result.stdout + result.stderr

    def fixture(self, name, text):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_no_changes_without_confirmation(self):
        self.cli(answers="a\nq\n")
        self.cli("codex", answers="\n")
        self.cli("--dry-run", "herdr", "zsh", "codex")
        self.cli("unknown", success=False)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_menu_updates_selection_after_preview(self):
        self.cli(answers="1,2\n\nv\n2\n\ns\n")
        self.assertTrue((self.home / ".local/share/agent-kit/portable/skills/gerente/SKILL.md").is_file())
        self.assertFalse((self.home / ".codex").exists())

    def test_combined_profiles_and_repeat(self):
        names = "codex herdr zsh opencode qwen appearance memory providers local portable".split()
        self.cli(*names, answers="sim\n")
        self.assertTrue(os.access(self.home / ".local/bin/herdr-delegate", os.X_OK))
        skill = self.home / ".codex/skills/gerente"
        self.assertTrue((skill / "HERDR.md").is_file())
        self.assertTrue(os.access(skill / "scripts/gerente", os.X_OK))
        self.assertIn("HERDR.md", (skill / "SKILL.md").read_text())
        self.assertIn("Jev", (self.home / ".config/opencode/AGENTS.md").read_text())
        self.assertNotIn("Jev", (self.home / ".codex/AGENTS.md").read_text())
        subprocess.run([self.home / ".local/bin/qwen", "--help"], env=self.env,
                       check=True, capture_output=True)
        self.assertIn("Nenhum arquivo alterado", self.cli(*names))
        self.cli("codex", answers="s\n")
        self.assertIn("HERDR.md", (skill / "SKILL.md").read_text())
        self.assertFalse((self.home / ".local/state/agent-kit/backups").exists())

    def test_merge_preserves_other_settings_and_creates_private_backup(self):
        previous = 'language = "pt-BR" # manter comentário\n[other]\nx = 3\n[consolidation]'
        memory = self.fixture(".local/share/ai-memory/config.toml", previous)
        memory.chmod(0o600)
        settings = self.fixture(".config/opencode/opencode.json",
                                '{"providers":{"other":{}},"model":"custom"}')
        rules = self.fixture(".codex/AGENTS.md", "# Local\n")
        zsh = self.fixture(".zshenv", "export TEST=1\n")
        self.cli("codex", "memory", "zsh", "local", answers="s\n")
        prefs = tomllib.loads(memory.read_text())
        self.assertEqual(prefs["other"], {"x": 3})
        self.assertEqual(prefs["language"], "en")
        self.assertEqual(prefs["consolidation"]["max_input_tokens"], 100000)
        self.assertIn("# manter comentário", memory.read_text())
        self.assertEqual(memory.stat().st_mode & 0o777, 0o600)
        obj = json.loads(settings.read_text())
        self.assertEqual(obj["model"], "custom")
        self.assertEqual(set(obj["providers"]), {"local", "other"})
        self.assertTrue(rules.read_text().startswith("# Local\n"))
        self.assertTrue(zsh.read_text().startswith("export TEST=1\n"))
        self.cli("codex", "memory", "zsh", "local")
        self.assertEqual(zsh.read_text().count("function codex"), 1)
        backups = list((self.home / ".local/state/agent-kit/backups").iterdir())
        self.assertEqual(len(backups), 1)
        backup = backups[0] / memory.relative_to(self.home)
        self.assertEqual(backup.read_text(), previous)
        self.assertEqual(backup.stat().st_mode & 0o077, 0)

    def test_unavailable_tray_aborts_before_writing(self):
        self.assertIn("USAGEBAR_SRC", self.cli("codex", "tray", answers="s\n", success=False))
        self.assertFalse((self.home / ".codex").exists())

    def test_skills_respect_plugin_and_local_override(self):
        config = self.fixture(".codex/config.toml",
                              '[plugins."mattpocock-skills@mattpocock"]\nenabled = true\n')
        custom = self.fixture(".config/opencode/skills/tdd/SKILL.md", "personalizada")
        self.cli("codex", "opencode", answers="s\n")
        self.assertEqual(custom.read_text(), "personalizada")
        self.assertFalse((custom.parent / "mocking.md").exists())
        self.assertTrue((self.home / ".config/opencode/skills/grilling/SKILL.md").is_file())
        self.assertFalse((self.home / ".codex/skills/grilling").exists())
        self.assertTrue((self.home / ".codex/skills/gerente/SKILL.md").is_file())
        config.write_text(config.read_text().replace("true", "false"))
        self.cli("codex", answers="s\n")
        self.assertFalse((self.home / ".codex/skills/grilling").exists())
        config.unlink()
        self.cli("codex", answers="s\n")
        self.assertTrue((self.home / ".codex/skills/grilling/SKILL.md").is_file())
        self.assertIn("allow_implicit_invocation: false",
                      (self.home / ".codex/skills/teach/agents/openai.yaml").read_text())
        self.assertIn("Nenhum arquivo alterado", self.cli("codex", "opencode"))

    def test_unknown_shell_function_is_preserved(self):
        zsh = self.fixture(".zshenv", "function codex { echo local; }\n")
        self.cli("zsh", answers="s\n", success=False)
        self.assertEqual(zsh.read_text(), "function codex { echo local; }\n")

    def test_symlink_is_preserved(self):
        target = self.fixture("other/rules.md", "antes")
        (self.home / ".codex").symlink_to(target.parent)
        self.cli("codex", answers="s\n", success=False)
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_late_edit_aborts_install(self):
        path = self.fixture("file", "antes")
        plan = install_files.Plan(self.home)
        plan.add(path, b"depois")
        path.write_text("concorrente")
        with self.assertRaises(ValueError):
            plan.apply()
        self.assertEqual(path.read_text(), "concorrente")

    def test_partial_failure_restores_changes(self):
        plan = install_files.Plan(self.home)
        path = self.fixture("updated", "antes")
        plan.add(path, b"depois")
        plan.add(self.home / "new", b"novo")
        plan.add(self.home / "failure", b"falha")
        original = install_files.write

        def write(target, file):
            if target.name == "failure":
                raise OSError("falha simulada")
            original(target, file)

        with mock.patch.object(install_files, "write", write), self.assertRaises(OSError):
            plan.apply()
        self.assertEqual(path.read_text(), "antes")
        self.assertFalse((self.home / "new").exists())
