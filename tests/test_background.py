"""Fila sem janela, com identidades sintéticas e sem modelos externos."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import unittest

from adapters.runtime import background, capabilities, chat, goals, improvements, workshop


class Background(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(chat, "DATA", self.root))
        self.db = chat.History(self.root / "conversations").db
        self.addCleanup(self.db.close)
        self.env = capabilities.environment(self.root)
        self.session = "chat-" + "a"*32
        self.request = self.enterContext(patch.object(chat, "request", return_value={"Mode": "normal", "id": "a"*24}))
        self.enterContext(patch.object(chat, "codex_path", return_value=("codex", "/bin")))
        self.enterContext(patch.object(improvements, "manager"))
        self.enterContext(patch.object(workshop, "snapshot", return_value=("abc", dict.fromkeys(workshop.TARGETS, "# base"))))
        self.generate = self.enterContext(patch.object(chat.Reply, "generate"))
        self.plan = json.dumps({"steps": [dict(title="Teste", acceptance="Aceite", refs=[1], deps=[],
                                               priority=2, risk="mínimo")]})

    def create(self):
        return goals.create(self.db, "Mudar margem", self.env, consent=True, background_session=self.session)

    def test_no_inherited_consent_closed_window_or_mixed_sessions(self):
        gid = goals.create(self.db, "Somente janela", self.env, consent=True)
        background.once()
        self.request.assert_not_called()
        other = self.create()
        with background.window_lock(self.root / "conversations"):
            background.once()
            self.request.assert_not_called()
        self.request.return_value = {"Mode": "private"}
        background.once()
        self.request.return_value = {"Mode": "isolated"}
        background.once()
        self.generate.assert_not_called()
        self.request.return_value = {"Mode": "normal", "id": "a"*24}
        self.generate.side_effect = [self.plan, json.dumps(dict(edits=[], tests="", summary=""))]
        background.once()
        self.assertFalse(goals.matrix(self.db, gid))
        self.assertTrue(goals.matrix(self.db, other))
        self.assertEqual(self.generate.call_count, 2)
        self.assertTrue(all(c.args[0] == self.session for c in self.request.call_args_list))

    def test_pause_interrupts_active_inference_and_renewal_is_opt_in(self):
        gid = self.create()

        def pause(job, *args, **kwargs):
            goals.control(self.db, gid, "pausar", self.env)
            self.assertTrue(job.cancelled.wait(3))
            return self.plan

        with patch.object(chat.Reply, "generate", new=pause):
            background.once()
        self.assertFalse(goals.matrix(self.db, gid))
        goals.control(self.db, gid, "retomar", self.env)
        self.assertIsNone(background.pending(self.db, self.env))
        self.assertIn("somente com a janela", goals.detail(self.db, gid))

    def test_invalid_session_rolls_back(self):
        with self.assertRaises(goals.Error):
            goals.create(self.db, "Tamanho", self.env, consent=True, background_session="qualquer")
        self.assertEqual(self.db.execute("SELECT count(*) FROM goals").fetchone()[0], 0)
