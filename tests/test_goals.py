"""Fluxo de preparação e implantação em repositório descartável, sem conta externa."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from adapters.runtime import capabilities, chat, goals, improvements, workshop

MODULE = "adapters/runtime/avatar.py"
ORIGINAL = "Quero que você melhore o avatar. Ajuste o tamanho.\nAdicione uma margem."
PLAN = [
    dict(title="Tamanho", acceptance="Tamanho igual a 12", refs=[1], deps=[], priority=2, risk="baixo"),
    dict(title="Margem", acceptance="Margem igual a 5", refs=[2], deps=[1], priority=5, risk="baixo"),
]


def proposal(method, before, after):
    return dict(summary=method, edits=[dict(file=MODULE, before=f"return {before}", after=f"return {after}")],
                tests=f"""import unittest
from adapters.runtime import avatar
class Test(unittest.TestCase):
    def test_{method}(self):
        self.assertEqual(avatar.{method}(), {after})
""")


FIRST, SECOND = proposal("size", 10, 12), proposal("margin", 0, 5)
CHECK = dict(step=1, met=True, reason="Tamanho confirmado", file=MODULE, excerpt="return 12", test="test_size")
FINAL = dict(step=2, met=True, reason="Margem confirmada", file=MODULE, excerpt="return 5", test="test_margin")


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / "data"
        self.root = Path(temp.name) / "repo"
        self.env = capabilities.environment(self.data)
        self.folder = self.data / "conversations"
        self.reopen()
        hashes = {}
        for name in workshop.TARGETS + workshop.SUPPORT:
            body = "# base\n" if name != MODULE else "def size():\n    return 10\ndef margin():\n    return 0\n"
            if name == "tests/test_chat.py":
                body = "import unittest\nclass Test(unittest.TestCase):\n    def test_base(self): pass\n"
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            if name in workshop.TARGETS:
                target = improvements.installed(self.data, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body)
                hashes[str(target)] = sha256(body.encode()).hexdigest()
        (self.data / "installation.json").write_text(json.dumps(hashes))

        def snapshot():
            files = improvements.sources(self.root, self.data)
            return sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(), files

        self.enterContext(patch.object(workshop, "snapshot", snapshot))
        self.enterContext(patch.object(chat, "DATA", self.data))
        self.enterContext(patch.object(chat, "codex_path", return_value=("codex", "/bin")))
        self.enterContext(patch.object(improvements, "manager"))
        self.request = self.enterContext(patch.object(chat, "request", return_value={"Mode": "normal", "id": "a"*24}))
        self.model = self.enterContext(patch.object(chat.Reply, "generate"))
        reply = chat.Reply()
        reply.supervised = True
        self.assertIn("Objetivo 1", reply.run("session", [], ORIGINAL, False)[0])
        self.model.assert_not_called()

    def reopen(self):
        if hasattr(self, "db"):
            self.db.close()
        self.db = chat.History(self.folder).db
        self.addCleanup(self.db.close)

    def cycle(self, *responses):
        self.model.reset_mock()
        self.model.side_effect = [json.dumps(item) for item in responses]
        message = chat.maintenance("session", chat.Reply(), private=False)
        self.assertEqual(self.model.call_count, len(responses), goals.detail(self.db, 1))
        return message

    def deploy(self, number, action="aplicar"):
        p = improvements.get(self.db, number)
        improvements.deploy(self.db, self.root, self.data, p, action, (action, number, p.fingerprint),
                            chat.Reply(), lambda: None)

    def state(self):
        return self.db.execute("SELECT state FROM goals WHERE id=1").fetchone()[0]

    def test_end_to_end_two_stages_restarts_and_reverse(self):
        self.assertIn(goals.WAITING, self.cycle({"steps": PLAN}, FIRST))
        self.assertEqual(self.model.call_args_list[0].kwargs["schema"], goals.PLAN)
        self.assertEqual(goals.matrix(self.db, 1)[1]["state"], goals.TODO)
        self.reopen()
        self.cycle()
        self.deploy(1)
        self.assertEqual(self.state(), goals.READY)
        self.reopen()
        self.cycle(dict(checks=[CHECK], missing=[]), SECOND)
        self.assertEqual(self.state(), goals.WAITING)
        self.assertIn("1/2 verificadas", goals.detail(self.db, 1))
        self.assertIn("Tamanho confirmado", goals.detail(self.db, 1))
        self.assertIn("Margem", self.model.call_args.args[-1])
        self.deploy(2)
        self.reopen()
        self.cycle(dict(checks=[CHECK, FINAL], missing=[]))
        self.assertEqual(self.state(), goals.DONE, goals.detail(self.db, 1))
        self.assertIn("2/2 verificadas", goals.detail(self.db, 1))
        self.cycle()
        self.deploy(2, "reverter")
        self.assertEqual(self.state(), goals.PAUSED)
        self.assertIn("return 0", (self.root / MODULE).read_text())

    def test_rejection_cancellation_and_no_replay(self):
        self.cycle({"steps": PLAN}, FIRST)
        improvements.reject(self.db, improvements.get(self.db, 1))
        self.assertEqual(self.state(), goals.PAUSED)
        self.reopen()
        self.cycle()
        with self.assertRaises(goals.Error):
            self.deploy(1)
        goals.control(self.db, 1, "retomar", self.env)
        self.cycle(FIRST)
        self.assertNotEqual(self.state(), goals.WAITING)
        self.assertIn("repetida", goals.detail(self.db, 1))
        goals.control(self.db, 1, "cancelar", self.env)
        self.assertEqual(self.state(), goals.CANCELLED)

    def test_pause_blocks_deployment_and_cancellation_rejects(self):
        self.cycle({"steps": PLAN}, FIRST)
        goals.control(self.db, 1, "pausar", self.env)
        with self.assertRaises(goals.Error):
            self.deploy(1)
        goals.control(self.db, 1, "retomar", self.env)
        self.assertEqual(self.state(), goals.WAITING)
        goals.control(self.db, 1, "cancelar", self.env)
        self.assertEqual(improvements.get(self.db, 1).state, improvements.REJECTED)

    def test_recovery_after_interruption_and_failed_generation(self):
        with self.db:
            self.db.execute("UPDATE goals SET state=?", (goals.RUNNING,))
        self.reopen()
        self.cycle({"steps": PLAN}, dict(FIRST, edits=[]))
        self.assertEqual(self.state(), goals.READY)
        self.assertTrue(goals.matrix(self.db, 1))
        self.cycle()
        with self.db:
            self.db.execute("UPDATE goals SET due=0")
        self.cycle(FIRST)
        self.assertEqual(self.state(), goals.WAITING)
        self.assertIn("Recuperando", goals.detail(self.db, 1))

    def test_audit_cannot_silently_omit_or_invent_evidence(self):
        self.cycle({"steps": PLAN}, FIRST)
        self.deploy(1)
        for check in ([], [dict(CHECK, test="test_inventado")], [dict(CHECK, excerpt="não existe")]):
            with self.db:
                self.db.execute("UPDATE goals SET due=0")
            self.cycle(dict(checks=check, missing=[]))
            self.assertNotEqual(self.state(), goals.DONE)
        self.assertEqual(self.state(), goals.BLOCKED)
        self.cycle()

    def test_partial_result_and_forgotten_requirement(self):
        self.cycle({"steps": PLAN}, FIRST)
        self.deploy(1)
        self.cycle(dict(checks=[dict(CHECK, met=False, reason="Falta conferir o tamanho")],
                        missing=[dict(PLAN[1], title="Esquecido")]), dict(FIRST, edits=[]))
        steps = goals.matrix(self.db, 1)
        self.assertEqual(len(steps), 3)
        self.assertEqual(goals.next_step(steps)["seq"], 1)
        self.assertIn("Falta conferir", goals.detail(self.db, 1))

    def test_uncovered_lines_and_dependency_cycles_rejected_atomically(self):
        for invalid in ([PLAN[0]], [PLAN[0], dict(PLAN[1], deps=[2])], [PLAN[0], PLAN[0]]):
            with self.assertRaises(goals.Error), self.db:
                goals.save_plan(self.db, 1, ORIGINAL, invalid)
            self.assertFalse(goals.matrix(self.db, 1))

    def test_no_consent_transfer_or_private_maintenance(self):
        with self.assertRaises(goals.Error):
            goals.create(self.db, ORIGINAL, self.env, consent=False)
        with self.assertRaises(goals.Error):
            goals.create(self.db, "senha=exemplo", self.env, consent=True)
        with self.assertRaises(goals.Error):
            goals.control(self.db, 1, "retomar", "outro")
        self.request.reset_mock()
        self.assertEqual(chat.maintenance("session", chat.Reply(), private=True), "")
        self.request.assert_not_called()
        self.request.return_value = {"Mode": "isolated"}
        with self.assertRaises(goals.Stop):
            chat.maintenance("session", chat.Reply(), private=False)
        self.assertIsNone(goals.tick(self.db, self.folder, "outro", chat.Reply(), Mock()))
        self.model.assert_not_called()

    def test_budget_duration_and_lock(self):
        import fcntl
        with (self.folder / "goals.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.cycle()
        self.assertEqual(self.state(), goals.READY)
        for field, value in (("expires", 0), ("calls", goals.MAX_CALLS)):
            with self.db:
                self.db.execute("UPDATE goals SET " + field + "=?,due=0", (value,))
            self.cycle()
            self.assertNotEqual(self.state(), goals.DONE)
            with self.db:
                self.db.execute("UPDATE goals SET expires=9999999999")

    def test_repair_and_fresh_audit_after_manual_revision(self):
        bad = proposal("size", 10, 13)
        bad["tests"] = FIRST["tests"]
        self.cycle({"steps": PLAN}, bad, FIRST)
        self.assertEqual(self.state(), goals.WAITING)
        self.assertIn("Tentando corrigir", goals.detail(self.db, 1))
        self.assertEqual(self.db.execute("SELECT outcome FROM evaluations WHERE metric='correção'").fetchone(), (1,))
        previous = improvements.get(self.db, 1)
        with self.db:
            number = improvements.register(self.db, None, "Ajuste a proposta", "nova", previous.patch, 1)
        self.assertEqual(goals.matrix(self.db, 1)[0]["proposal"], number)
        self.deploy(number)
        self.cycle(dict(checks=[CHECK], missing=[]), SECOND)
        self.assertIn("1/2 verificadas", goals.detail(self.db, 1))

    def test_control_during_inference_discards_late_result(self):
        def pause(*args, **kwargs):
            goals.control(self.db, 1, "pausar", self.env)
            return json.dumps({"steps": PLAN})

        self.model.side_effect = pause
        chat.maintenance("session", chat.Reply(), private=False)
        self.assertEqual(self.state(), goals.PAUSED)
        self.assertFalse(goals.matrix(self.db, 1))
        self.assertFalse(improvements.proposals(self.db))

    def test_secret_in_plan_is_not_saved(self):
        self.cycle({"steps": [dict(PLAN[0], title="senha=teste"), PLAN[1]]})
        self.assertFalse(goals.matrix(self.db, 1))
        self.assertNotIn("senha=teste", goals.detail(self.db, 1))

    def test_local_status_does_not_start_a_model(self):
        result, _ = chat.Reply().run("session", [], "Como estão os objetivos?", False)
        self.assertIn("Objetivo 1", result)
        self.model.assert_not_called()

    def test_permission_expiration_and_environment(self):
        self.cycle({"steps": PLAN}, FIRST)
        snapshot = {row["id"]: row for row in chat.inventory()}
        self.assertIn("somente preparação", snapshot["melhorar"]["autorização"])
        with self.assertRaises(goals.Error):
            goals.require_review(self.db, 1, "outro")
        with self.db:
            self.db.execute("UPDATE goals SET expires=0")
        self.deploy(1)
        self.cycle()
        self.assertEqual(self.state(), goals.BLOCKED)
        self.assertIn("Prazo", goals.detail(self.db, 1))

    def test_unavailable_step_does_not_block_an_independent_change(self):
        plan = [dict(PLAN[0], priority=5), dict(PLAN[1], deps=[], priority=1)]
        empty = dict(FIRST, edits=[])
        self.cycle({"steps": plan}, empty)
        for _ in range(2):
            with self.db:
                self.db.execute("UPDATE goals SET due=0")
            self.cycle(empty)
        self.assertEqual(goals.matrix(self.db, 1)[0]["state"], goals.BLOCKED)
        self.assertEqual(self.state(), goals.READY)
        self.cycle(SECOND)
        self.deploy(1)
        self.cycle(dict(checks=[FINAL], missing=[]))
        self.assertEqual(self.state(), goals.BLOCKED)
        self.assertEqual(goals.matrix(self.db, 1)[1]["state"], goals.VERIFIED)
        goals.control(self.db, 1, "retomar", self.env)
        self.assertEqual(goals.next_step(goals.matrix(self.db, 1))["seq"], 1)
