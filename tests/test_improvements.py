"""Ciclo completo em instalações descartáveis. Sem chamadas a provedores."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from adapters.runtime import chat, improvements as m, workshop as w


class Commands(unittest.TestCase):
    def test_current_message_only(self):
        for text, verb in [
            ("Mostre as melhorias", "listar"), ("/melhorias", "listar"),
            ("Mostre as alterações da proposta número dois.", "ver"),
            ("Aprovo a proposta 2", "aplicar"), ("Aprovar e aplicar a melhoria #2", "aplicar"),
            ("Por favor, rejeite a proposta 2.", "rejeitar"),
            ("Desfaça a melhoria duas", "reverter"),
            ("Corrija a proposta 2", "ajustar"),
        ]:
            self.assertEqual(m.parse(text), (verb, None if verb == "listar" else 2, ""))
        self.assertEqual(m.parse("Ajuste a proposta 2: Altere a cor."), ("ajustar", 2, "Altere a cor."))
        self.assertEqual(chat.action("Crie uma proposta para o microfone"), "melhorar")
        self.assertEqual(m.confirmation("Confirmo aplicar a proposta dois."), ("aplicar", 2, ""))
        self.assertEqual(m.confirmation("Confirmo reverter a proposta número 2."), ("reverter", 2, ""))
        for text in ("sim", "não aplique a proposta 2", "se der, aplique a proposta 2",
                     "aprovo a proposta 2 e 3", "explique: confirmo aplicar a proposta 2",
                     "confirmo aplicar a proposta 2?", "confirmo aplicar a proposta 2 se funcionar",
                     "aprove a proposta", "rejeite a proposta 2\nfaça outra coisa"):
            self.assertIsNone(m.confirmation(text))
            self.assertIsNone(m.parse(text))

    def test_private(self):
        for text in ("Aprovo a proposta 1", "Rejeite a proposta 2", "/melhorias", "Ajuste a proposta 3: X"):
            with self.assertRaises(chat.ChatError):
                chat.Reply().run("private", [], text, True)

    def test_no_paid_fallback(self):
        keys = ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL",
                "AZURE_OPENAI_API_KEY", "OPENAI_API_BASE")
        with patch.dict(os.environ, dict.fromkeys(keys, "dummy"), CODEX_HOME="/teste"):
            env = chat.worker_env("/bin")
            self.assertTrue(set(keys).isdisjoint(env))
            self.assertEqual(env["CODEX_HOME"], "/teste")
        with TemporaryDirectory() as temp, patch.dict(os.environ, XDG_STATE_HOME=temp):
            with patch.object(m.subprocess, "check_output", return_value="reserve"):
                with self.assertRaises(m.Error), m.manager(Path(temp), {}):
                    self.fail("delegação sem cota")
            with patch.object(m.subprocess, "check_output", return_value="codex"):
                with m.manager(Path(temp), {}), self.assertRaises(m.Error), m.manager(Path(temp), {}):
                    self.fail("delegação concorrente")


class Deployment(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / "data"
        self.root = Path(temp.name) / "repo"
        self.history = chat.History(self.data / "conversations")
        self.db = self.history.db
        self.addCleanup(self.db.close)
        self.name = "adapters/runtime/avatar.py"
        self.source = self.root / self.name
        self.target = m.installed(self.data, self.name)
        self.manifest = self.data / "installation.json"
        self.files = {name: "# original\n" for name in w.TARGETS + w.SUPPORT}
        self.files[self.name] = "def size():\n    return 10\n"
        self.files["tests/test_chat.py"] = """import unittest
class Original(unittest.TestCase):
    def test_original(self):
        self.assertTrue(True)
"""
        hashes = {}
        for name, body in self.files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            if name in w.TARGETS:
                path = m.installed(self.data, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body)
                hashes[str(path)] = sha256(path.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps(hashes, sort_keys=True))
        self.initial = self.manifest.read_bytes()
        self.changed = {self.name: self.files[self.name].replace("10", "12"),
                        w.NEW_TEST: """import unittest
from adapters.runtime import avatar
class Proposal(unittest.TestCase):
    def test_size(self):
        self.assertEqual(avatar.size(), 12)
"""}
        self.diff = w.patch_text(self.files, self.changed).encode()
        self.history.append("s", "ajuste", "relatório", ("patch", self.diff))
        self.item = m.get(self.db, 1)
        self.job = chat.Reply()
        self.messages = []
        self.job.progress = self.messages.append

    def run_job(self, verb="aplicar", restart=lambda: None):
        return m.deploy(self.db, self.root, self.data, m.get(self.db, 1), verb,
                        (verb, 1, self.item.fingerprint), self.job, restart)

    def original(self):
        self.assertEqual(self.source.read_text(), self.files[self.name])
        self.assertEqual(self.target.read_text(), self.files[self.name])
        self.assertEqual(self.manifest.read_bytes(), self.initial)
        self.assertFalse((self.root / m.test_name(1)).exists())
        self.assertEqual(m.get(self.db, 1).state, m.PENDING)

    def test_migration_is_idempotent_and_history_is_preserved(self):
        with self.db:
            self.db.execute("INSERT INTO turns VALUES(41,'s','/melhorar','original')")
            self.db.execute("INSERT INTO attachments VALUES(41,'patch',?)", (self.diff,))
        m.initialize(self.db)
        m.initialize(self.db)
        self.assertEqual(len(m.proposals(self.db)), 2)
        self.assertEqual(m.get(self.db, 2).patch, self.diff)
        self.assertEqual(self.history.turns("s")[-1][1], "original")
        self.assertIn("nova cor", m.revision(self.item, "nova cor"))
        self.history.append("s", "nova cor", "novo", ("patch", self.diff), 1)
        self.assertEqual(m.get(self.db, 1).state, m.REVISED)
        self.assertEqual(m.get(self.db, 3).parent, 1)
        self.assertEqual(m.get(self.db, 3).state, m.PENDING)
        m.reject(self.db, m.get(self.db, 3))
        self.history.remove("s")
        self.history.append("outro", "outra", "nova", ("patch", self.diff))
        self.assertEqual(m.get(self.db, 3).state, m.REJECTED)
        self.assertEqual(m.get(self.db, 4).state, m.PENDING)
        with self.assertRaises(m.Error):
            self.run_job()

    def test_explicit_approval_for_one_revision(self):
        for proof in (None, ("aplicar", 2, self.item.fingerprint), ("reverter", 1, self.item.fingerprint),
                      ("aplicar", 1, "versão antiga")):
            with self.assertRaises(m.Error):
                m.deploy(self.db, self.root, self.data, self.item, "aplicar", proof, self.job, None)
        m.reject(self.db, self.item)
        with self.assertRaises(m.Error):
            self.run_job()
        self.assertFalse(self.messages)

    def test_bad_patch_or_link(self):
        for patch_data in (self.diff.replace(self.name.encode(), b"../../escape"), self.diff[:-3],
                           self.diff + b"extra\n", self.diff.replace(b"return 10", b"return 11")):
            with self.assertRaises(m.Error):
                m.decode_patch(self.files, patch_data, 1)
        self.source.unlink()
        self.source.symlink_to(self.target)
        with self.assertRaises(m.Error):
            self.run_job()
        self.assertTrue(self.source.is_symlink())

    def test_modified_before_or_during_install(self):
        self.source.write_text("minha edição")
        with self.assertRaises(m.Error):
            self.run_job()
        self.assertEqual(self.source.read_text(), "minha edição")
        self.source.write_text(self.files[self.name])

        def change():
            self.source.write_text("outra edição")
            raise OSError()

        with patch.object(w, "check", side_effect=[w.TestRun(False, 1), w.TestRun(True, 2)]):
            with self.assertRaisesRegex(m.Error, "conflitos"):
                self.run_job(restart=change)
        self.assertEqual(self.source.read_text(), "outra edição")
        self.assertEqual(self.target.read_text(), self.files[self.name])

    def test_interruption_during_restart(self):
        with patch.object(w, "check", side_effect=[w.TestRun(False, 1), w.TestRun(True, 2)]):
            with self.assertRaises(SystemExit):
                self.run_job(restart=lambda: (_ for _ in ()).throw(SystemExit()))
        self.assertEqual(self.target.read_text(), self.changed[self.name])
        m.recover(self.db, self.root, self.data)
        self.original()
        m.recover(self.db, self.root, self.data)
        self.assertEqual(len(m.events(self.db, 1)), 2)

    def test_restore_on_failure(self):
        for outcome in ([w.TestRun(True, 1)], [w.TestRun(False, 1), w.TestRun(False, 2)],
                        [w.TestRun(False, 1), w.TestRun(True, 2)]):
            with patch.object(w, "check", side_effect=outcome), self.assertRaises(m.Error):
                self.run_job(restart=lambda: (_ for _ in ()).throw(OSError()))
            self.original()

    def test_never_write_before_suite_passes(self):
        bad = self.diff.replace(b"return 12", b"return 13")
        with self.db:
            self.db.execute("UPDATE proposals SET patch=? WHERE id=1", (bad,))
        self.item = m.get(self.db, 1)
        with patch.object(m, "replace") as write, self.assertRaisesRegex(m.Error, "AssertionError"):
            self.run_job()
        write.assert_not_called()
        self.assertFalse(self.db.execute("SELECT 1 FROM deployments").fetchone())
        self.original()

    def test_legacy_failed_proposal_can_only_be_revised_or_rejected(self):
        with self.db:
            self.db.execute("UPDATE proposals SET report='Suíte falhou em isolamento (54 testes).'")
        self.item = m.get(self.db, 1)
        with self.assertRaisesRegex(m.Error, "Corrigir"):
            self.run_job()
        self.assertFalse(self.messages)
        self.assertIn("corrigir", m.revision(self.item, "corrigir"))
        self.assertIn("Corrija", m.revision(self.item, ""))
        m.reject(self.db, self.item)

    @unittest.skipUnless(Path("/usr/bin/bwrap").exists(), "Bubblewrap indisponível")
    def test_install_restart_and_undo(self):
        other = self.root / "other"
        other.write_text("local")
        test = self.root / m.test_name(1)
        def restart():
            self.assertEqual(self.source.read_text(), self.changed[self.name])
            self.assertEqual(self.target.read_text(), self.changed[self.name])
            self.assertTrue(test.exists())
        self.assertIn("2 testes", self.run_job(restart=restart))
        self.assertEqual(m.get(self.db, 1).state, m.APPLIED)
        with self.assertRaises(m.Error):
            self.run_job()
        test.write_text("edição")
        with self.assertRaises(m.Error):
            self.run_job("reverter")
        self.assertEqual(test.read_text(), "edição")
        test.write_text(self.changed[w.NEW_TEST])
        with self.assertRaises(m.Error):
            self.run_job("reverter", restart=lambda: (_ for _ in ()).throw(OSError()))
        restart()
        self.assertIn("revertida", self.run_job("reverter"))
        self.assertEqual(m.get(self.db, 1).state, m.UNDONE)
        self.assertEqual(other.read_text(), "local")
        self.assertEqual(self.source.read_text(), self.files[self.name])
        self.assertEqual(self.target.read_text(), self.files[self.name])
        self.assertEqual(self.manifest.read_bytes(), self.initial)
        self.assertFalse(test.exists())
        self.assertTrue(m.events(self.db, 1))
