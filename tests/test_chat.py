"""Conversas pessoais com dados fictícios, sem consultar uma conta real."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from adapters.runtime import chat


class HistoryTests(unittest.TestCase):
    def test_resume_order_remove_and_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "chat"
            history = chat.History(folder)
            history.append("a", "Minha viagem", "Para onde?")
            history.append("b", "Fotografia", "Vamos lá.")
            history.append("a", "Serra", "Ótimo!")
            history.db.close()
            history = chat.History(folder)
            self.addCleanup(history.db.close)
            self.assertEqual(folder.stat().st_mode & 0o077, 0)
            self.assertEqual((folder / "history.sqlite").stat().st_mode & 0o077, 0)
            self.assertEqual(history.recent(), [("a", "Minha viagem"), ("b", "Fotografia")])
            self.assertEqual(history.turns("a"), [("Minha viagem", "Para onde?"), ("Serra", "Ótimo!")])
            history.remove("a")
            self.assertEqual(history.turns("a"), [])
            self.assertEqual(history.recent(), [("b", "Fotografia")])

    def test_only_recent_complete_pairs_are_sent(self):
        turns = [("x" * chat.LIMIT * 2, "antiga"), ("pergunta", "resposta")]
        text = chat.prompt("uma memória", turns, "próxima", False)
        self.assertIn("uma memória", text)
        self.assertIn('["pergunta", "resposta"]', text)
        self.assertNotIn("antiga", text)
        self.assertIn("próxima", text)


class ReplyTests(unittest.TestCase):
    @patch.object(chat, "codex_path", return_value=("codex", "/bin"))
    @patch.object(chat, "request", side_effect=["", "private", "memória"])
    @patch.object(chat.Reply, "generate", return_value="resposta particular")
    def test_private_only_queries_context_after_confirmation(self, generate, kit, _):
        result = chat.Reply().run("p", [], "normal, esta frase é privada", True)
        self.assertEqual(result, ("resposta particular", ""))
        self.assertIn("memória", generate.call_args.args[-1])
        self.assertEqual([c.kwargs.get("event") for c in kit.call_args_list], ["end", None, "context"])
        self.assertNotIn("frase", str(kit.call_args_list[:2]))
        self.assertNotIn("resposta particular", str(kit.call_args_list))

    @patch.object(chat, "request", side_effect=["", "normal"])
    def test_private_fails_closed(self, kit):
        with self.assertRaises(chat.ChatError):
            chat.memory("p", "privada demais", True)
        self.assertNotIn("privada demais", str(kit.call_args_list))

    @patch.object(chat, "request", side_effect=["", {"Mode": "private"}, "normal"])
    def test_kit_private_command_cannot_be_saved_as_normal(self, _):
        with self.assertRaises(chat.PrivateRequested):
            chat.memory("n", "entrar em modo privado", False)

    @patch.object(subprocess, "Popen")
    def test_ephemeral_worker_uses_stdin_and_only_the_last_message(self, popen):
        proc = popen.return_value
        proc.returncode = 0
        events = [
            {"type": "thread.started"},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "parcial"}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "pronto"}},
            {"type": "turn.completed"},
        ]
        proc.communicate.return_value = ("\n".join(map(json.dumps, events)).encode(), b"")
        self.assertEqual(chat.Reply().generate("codex", "/bin", "privado"), "pronto")
        args = popen.call_args.args[0]
        self.assertNotIn("privado", args)
        self.assertIn("--ephemeral", args)
        self.assertIn("--ignore-user-config", args)
        self.assertIn("read-only", args)
        self.assertIn("hooks", args)
        self.assertFalse(Path(popen.call_args.kwargs["cwd"]).exists())
        self.assertEqual(proc.communicate.call_args.args[0], b"privado")

    @patch.object(subprocess, "Popen")
    def test_errors_do_not_expose_diagnostics(self, popen):
        proc = popen.return_value
        proc.returncode = 1
        proc.communicate.return_value = (b"", b"401: conteudo pessoal")
        with self.assertRaisesRegex(chat.ChatError, "login") as error:
            chat.Reply().generate("codex", "/bin", "oi")
        self.assertNotIn("pessoal", str(error.exception))

    @patch.object(os, "killpg")
    @patch.object(subprocess, "Popen")
    def test_timeout_stops_entire_process_group(self, popen, kill):
        proc = popen.return_value
        proc.poll.return_value = None
        proc.communicate.side_effect = [subprocess.TimeoutExpired("codex", 180), (b"", b"")]
        with self.assertRaisesRegex(chat.ChatError, "demorou"):
            chat.Reply().generate("codex", "/bin", "oi")
        kill.assert_called_once_with(proc.pid, chat.signal.SIGKILL)
