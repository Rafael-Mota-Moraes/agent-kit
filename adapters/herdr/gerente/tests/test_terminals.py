"""Simula o Herdr sem abrir ou encerrar programas reais."""

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import terminals


class Terminals(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, HC_TERMINAL_ID="t1")
        env.start()
        self.addCleanup(env.stop)
        self.attempt = dict(address="t2", name="test", tag="proof", engine="codex",
                            created_ms=10, closed_pid=7, closed_turn=1)
        self.item = dict(address="t2", parent="t1", name="test", cwd="/work",
                         labels={"gerente": "proof"}, created_ms=10, pid=7, turn=1,
                         keep=False, rm=False, state="live", status=dict(app="codex", state="done"))
        self.job = dict(attempts=[self.attempt], cwd="/work", result="accepted")
        self.run = dict(parent="t1", jobs={"test": self.job})
        self.live = []
        self.actions = []
        self.after = dict(state="finished")

    def fake(self, command, *args):
        if command == "ls":
            return json.dumps({"terminals": self.live})
        self.assertEqual(args, ("t2",))
        if command == "get":
            return json.dumps(self.item)
        self.actions.append(command)
        if command == "kill":
            self.item.update(self.after)
        elif command == "rm":
            self.assertEqual(self.item["state"], "finished")
        return "{}"

    def complete(self, trees=()):
        with patch.object(terminals, "hc", self.fake):
            return terminals.finish(self.run, "delivered", False, trees)[0]["result"]

    def test_codex_and_already_finished(self):
        self.assertEqual(self.complete(), "removed")
        self.assertEqual(self.actions, ["kill", "rm"])
        self.actions.clear()
        self.assertEqual(self.complete(), "removed")
        self.assertEqual(self.actions, ["rm"])

    def test_keep_busy_foreign_reused_or_unverified(self):
        old = self.item.copy()
        for changes in [dict(status=dict(app="codex", state=s)) for s in
                        ("working", "blocked", "unknown", "error")] + [
                dict(status=None), dict(turn=2), dict(pid=5), dict(keep=True), dict(rm=True),
                dict(parent="other"), dict(cwd="/other"), dict(address="t3"), dict(name="other"),
                dict(labels={}), dict(created_ms=30), dict(status=dict(app="shell", state="idle"))]:
            with self.subTest(changes=changes):
                self.item = dict(old, **changes)
                self.assertNotEqual(self.complete(), "removed")
                self.assertEqual(self.actions, [])

    def test_dependents_and_unresolved_work(self):
        self.live = [dict(parent="t2")]
        self.assertEqual(self.complete(), "has_children")
        self.live = []
        self.assertEqual(self.complete(["/work"]), "preserved")
        self.attempt["usage"] = dict(pending=True)
        self.assertEqual(self.complete(), "preserved")
        self.attempt["usage"] = {}
        self.attempt["incidents"] = {"unexpected_cost": None}
        self.assertEqual(self.complete(), "preserved")
        self.assertEqual(self.actions, [])

    def test_do_not_remove_unconfirmed_exit_or_reused_id(self):
        for after in (dict(state="live"), dict(state="finished", created_ms=300)):
            self.actions.clear()
            self.after = after
            self.assertEqual(self.complete(), "not_finished")
            self.assertEqual(self.actions, ["kill"])

    def test_failure_does_not_stop_delivery(self):
        with patch.object(terminals, "hc", side_effect=ValueError):
            result = terminals.finish(self.run, "delivered", False, [])
        self.assertEqual(result[0]["result"], "unconfirmed")
