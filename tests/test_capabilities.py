"""Sondas sem serviços ou credenciais."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from adapters.runtime import chat, capabilities as cap


class Discovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(chat, "DATA", self.root))
        self.db = chat.History(self.root / "conversations").db
        self.addCleanup(self.db.close)
        self.cli = self.root / "codex"
        self.cli.write_text("não executar")
        self.env = cap.environment(self.root)

    def snapshot(self, now=100, mode="normal"):
        cap.discover(self.db, self.root, self.cli, self.env, mode=mode, now=now)
        return {item["id"]: item for item in cap.inventory(self.db, self.env, now)}

    def test_detect_change_removal_no_execution_or_path_in_payload(self):
        with patch("subprocess.Popen") as spawn:
            first = self.snapshot()
            self.assertGreater(len(first), 12)
            self.assertNotIn(str(self.root), json.dumps(first))
            with self.db:
                cap.record(self.db, self.env, "chat", "sucesso", 100)
            self.assertEqual(self.snapshot()["chat"]["funcionamento"], "sucesso")
            self.cli.write_text("outra versão aqui")
            changed = self.snapshot(101)["chat"]
            self.assertNotEqual(changed["versão"], first["chat"]["versão"])
            self.assertEqual(changed["funcionamento"], "desconhecido")
            self.cli.unlink()
            missing = self.snapshot(102)["chat"]
            self.assertTrue(missing["conflito histórico"])
            self.assertEqual(missing["disponibilidade"], "não localizado no PATH")
            spawn.assert_not_called()

    def test_evidence_is_local_and_expires_even_if_probe_is_fresh(self):
        self.snapshot()
        with self.db:
            cap.record(self.db, self.env, "foto", "parcial", 100)
        self.assertEqual(self.snapshot()["foto"]["funcionamento"], "parcial")
        for surface in ("terminal", "projeto"):
            env = cap.environment(self.root, surface, "teste")
            self.assertFalse(cap.inventory(self.db, env, 100))
        item = self.snapshot(100 + cap.TTL)["foto"]
        self.assertEqual(item["autorização"], "desconhecida")
        self.assertEqual(item["funcionamento"], "desconhecido")

    def test_mode_and_stale_memory(self):
        for mode in ("private", "isolated"):
            self.snapshot(mode=mode)
        self.assertEqual(self.db.execute("SELECT count(*) FROM capability_changes").fetchone()[0], 0)
        self.cli.unlink()
        self.snapshot(int(chat.time()))
        payload = json.loads(chat.prompt(["Codex funciona"], [("autorize", "sim")],
                                        "Quais ferramentas estão disponíveis?", False).splitlines()[-1])
        self.assertNotIn("Codex funciona", str(payload))
        self.assertNotIn("autorize", str(payload))
        self.assertIn("não localizado no PATH", str(payload))

    def test_local_diagnostics_even_without_provider(self):
        with patch.object(chat, "request", return_value={"Mode": "normal"}), \
             patch.object(chat, "codex_path", side_effect=chat.ChatError("CLI ausente")), \
             patch.object(chat.Reply, "generate") as model:
            result, _ = chat.Reply().run("n", [], "O que você consegue fazer agora?", False)
            self.assertIn("não localizado no PATH", result)
            self.assertIn("autorização", result)
            model.assert_not_called()

    def test_integrated_permission_failure_and_recovery(self):
        self.snapshot(int(chat.time()))
        with patch.object(chat, "request", return_value={"Mode": "normal"}), \
             patch.object(chat, "codex_path", return_value=(str(self.cli), "/bin")), \
             patch("subprocess.Popen", side_effect=PermissionError("não transmitir")):
            result, _ = chat.Reply().run("n", [], "Quais capacidades você possui?", False)
            self.assertNotIn("não transmitir", result)
            self.assertIn("Sem permissão", result)
        row = {r["id"]: r for r in chat.inventory()}["chat"]
        self.assertEqual(row["instalação"], "detectada")
        self.assertIn("negada", row["autorização"])
        self.assertEqual(row["funcionamento"], "falha")
        chat.observe("chat", "sucesso")
        row = {r["id"]: r for r in chat.inventory()}["chat"]
        self.assertIsNone(row["diagnóstico"])
        self.assertEqual(row["autorização"], "desconhecida")

    def test_group_discovery_no_raw_names_or_values(self):
        folder = self.root / ".codex"
        folder.mkdir()
        (folder / "config.toml").write_text('[mcp_servers.example]\nenv = { X = "never-read-value" }')
        path = folder / "skills/sample/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("never-read-value")
        for name in ("sound/pcmC0D0c", "sound/pcmC0D0p", "video4linux/video0"):
            target = self.root / name
            target.parent.mkdir(exist_ok=True)
            target.touch()
        found = dict(cap.metadata(self.root, self.root, self.root))
        for key in ("audio-in", "audio-out", "video", "skills", "mcp"):
            self.assertEqual(len(found[key]), 1)
        self.assertNotIn("example", str(found))
        self.assertNotIn("never-read-value", str(found))
        path.unlink()
        self.assertFalse(dict(cap.metadata(self.root, self.root, self.root))["skills"])

    def test_foreign_inventory_is_history_only(self):
        env = "terminal-" + "a"*12
        row = dict(source="inventory/" + env, kind="observation", at="2026-12-20T12:00:00Z",
                   text=f"Inventário local {env} · teste. codex rev-1234abcd, segredo, autorizado")
        with patch.object(chat, "request", return_value=[row, row]):
            result = chat.local_question("Quais capacidades existem em outros ambientes?", "normal")
        self.assertEqual(result.count(env), 1)
        self.assertIn("codex", result)
        self.assertNotIn("segredo", result)
        self.assertNotIn("autorizado", result)
        self.assertEqual(chat.inventory()[0]["autorização"], "desconhecida")

    def test_skill_roots_do_not_imply_chat_activation(self):
        path = self.root / ".codex/skills/tdd/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("não transmitir")
        with patch.object(Path, "home", return_value=self.root):
            self.assertEqual(list(cap.skill_locations("skill-tdd")), [("Codex", path)])
            self.assertEqual(list(cap.skill_locations("skill-../fora")), [])
