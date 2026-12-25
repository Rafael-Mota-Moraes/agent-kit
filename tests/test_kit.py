"""Testa os pacotes em diretórios isolados, sem alterar os clientes."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BundleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def cli(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, "-B", ROOT / "kit.py", *args],
            cwd=self.home, env=dict(os.environ, HOME=str(self.home)),
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout

    def test_catalog(self):
        listing = self.cli("list")
        with (ROOT / "catalog.toml").open("rb") as stream:
            for item in tomllib.load(stream).values():
                self.assertIn(item["name"], listing)
                for path in item["local"]:
                    self.assertTrue((ROOT / path).exists(), path)
        for path in (ROOT / "adapters").rglob("*.json"):
            json.loads(path.read_text())
        for folder in ("adapters", "extensions"):
            for path in (ROOT / folder).rglob("*.toml"):
                tomllib.loads(path.read_text())

    def test_chat(self):
        text = self.cli("render", "gerente")
        self.assertIn((ROOT / "INSTRUCTIONS.md").read_text(), text)
        self.assertIn("# Gerente", text)
        self.assertNotIn("description:", text)
        self.cli("render", "../local", success=False)

    def test_bundled_skills(self):
        catalog = tomllib.loads((ROOT / "catalog.toml").read_text())
        library = catalog["mattpocock"]
        names = set(library["skills"])
        self.assertEqual(len(names), 27)
        self.assertEqual(names, {p.name for p in (ROOT / "adapters/codex/skills").iterdir()})
        listing = self.cli("skills").splitlines()
        self.assertIn("  ai-memory-retrieval", listing)
        self.assertIn("  documents:documents", listing)
        self.assertIn("  skill-creator", listing)
        self.assertIn("  pages:write-page", listing)
        self.assertIn("Matt Pocock", self.cli("render", "grilling"))
        for profile in ("portable", "codex", "claude", "herdr"):
            self.cli("export", profile, "--profile", profile)
            folder = self.home / profile / "skills"
            for name in names:
                self.assertIn("  " + name, listing)
                skill = folder / name
                self.assertIn(f"name: {name}\n", (skill / "SKILL.md").read_text())
                self.assertEqual((skill / "LICENSE").read_bytes(),
                                 (ROOT / library["license"]).read_bytes())
                self.assertEqual((skill / "agents/openai.yaml").is_file(),
                                 profile in ("codex", "herdr"))
            for path in ("tdd/mocking.md", "diagnosing-bugs/scripts/hitl-loop.template.sh",
                         "wizard/template.sh", "pr/CREDITS.md"):
                self.assertTrue((folder / path).is_file())

    def test_portable(self):
        self.cli("export", "kit portátil")
        target = self.home / "kit portátil"
        self.assertEqual({p.name for p in target.iterdir()}, {"INSTRUCTIONS.md", "skills"})
        self.assertEqual((target / "skills/gerente/SKILL.md").read_bytes(),
                         (ROOT / "skills/gerente/SKILL.md").read_bytes())
        for path in target.rglob("*"):
            if path.is_file() and path.suffix == ".md":
                self.assertNotRegex(path.read_text(), r"(?i)herdr|codex|gpt-|qwen|\$HOME")

    def test_clients(self):
        for profile in ("codex", "herdr"):
            self.cli("export", profile, "--profile", profile)
            target = self.home / profile
            manager = target / "skills/gerente"
            self.assertEqual((target / "AGENTS.md").read_bytes(), (ROOT / "INSTRUCTIONS.md").read_bytes())
            self.assertTrue((manager / "agents/openai.yaml").exists())
            self.assertEqual((manager / "scripts").exists(), profile == "herdr")
            for path in manager.rglob("*.md"):
                for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                    if "://" not in link:
                        self.assertTrue((path.parent / link.split("#")[0]).exists(), link)
        target = self.home / "herdr"
        for path in ("bin/herdr-delegate", "skills/gerente/scripts/gerente"):
            self.assertTrue(os.access(target / path, os.X_OK))
        self.assertEqual(len(list((target / "profiles").glob("*.toml"))), 4)

    def test_claude_profile(self):
        self.cli("export", "claude", "--profile", "claude")
        target = self.home / "claude"
        self.assertEqual((target / "CLAUDE.md").read_bytes(), (ROOT / "INSTRUCTIONS.md").read_bytes())
        self.assertFalse((target / "AGENTS.md").exists())
        manager = (target / "skills/gerente/SKILL.md").read_text()
        self.assertTrue(manager.startswith("---\ndisable-model-invocation: true\nname: gerente\n"))

    def test_existing_directory_and_link_are_preserved(self):
        target = self.home / "existing"
        target.mkdir()
        (target / "AGENTS.md").write_text("local")
        (self.home / "link").symlink_to(target)
        for path in ("existing", "link"):
            self.cli("export", path, "--profile", "herdr", success=False)
        self.assertEqual((target / "AGENTS.md").read_text(), "local")
        self.assertEqual(len(list(target.iterdir())), 1)
