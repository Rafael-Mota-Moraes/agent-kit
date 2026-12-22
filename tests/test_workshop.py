"""Propostas sintéticas, incluindo execução em uma cópia isolada quando disponível."""

from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from adapters.runtime import chat, workshop

MODULE = "adapters/runtime/avatar.py"
FILES = {MODULE: "def size():\n    return 10\n"}
TESTS = """import unittest
from adapters.runtime import avatar
class TestSize(unittest.TestCase):
    def test_size(self):
        self.assertEqual(avatar.size(), 12)
"""
PROPOSAL = {"summary": "Ajusta o tamanho.", "edits": [
    {"file": MODULE, "before": "return 10", "after": "return 12"}], "tests": TESTS}


class WorkshopTests(unittest.TestCase):
    def test_design_summary_passes_both_decoded_and_json_checks(self):
        for summary in ("Redesenha a interface do Agent Kit.", "Desenha uma barra lateral.",
                        "Muda o token de cor do botão.", "Atualiza o token de design."):
            with self.subTest(summary=summary):
                proposal = dict(PROPOSAL, summary=summary)
                workshop.check_proposal(proposal, json.dumps(proposal))

    def test_design_summary_with_credentials_is_still_blocked(self):
        for label in ("senha ", "SENHA: ", "minhaSenha ", "db_senha ", "minhasenha=",
                      "access_token ", "token=", '"token": ', "client_secret="):
            with self.subTest(label=label), self.assertRaisesRegex(workshop.SensitiveProposal, "no resumo"):
                proposal = dict(PROPOSAL, summary="Ajusta o avatar. " + label + "valor-ficticio")
                workshop.check_proposal(proposal, json.dumps(proposal))

    @patch.object(workshop, "snapshot", return_value=("base", FILES))
    @patch.object(workshop, "instructions", return_value="pedido original")
    @patch.object(workshop.shutil, "which", return_value="/usr/bin/bwrap")
    @patch.object(workshop, "validate", return_value=2)
    def test_blocked_suggestion_is_regenerated_without_replaying_content(self, validate, *_):
        job = chat.Reply()
        job.from_suggestion = True
        messages = []
        job.progress = messages.append
        blocked = json.dumps(dict(PROPOSAL, summary="Troca o token de cor. senha=valor-ficticio"))
        with patch.object(job, "propose", side_effect=[blocked, json.dumps(PROPOSAL)]) as ask:
            report, patch_data = workshop.improve(job, None, None, "Atualize a interface")
        self.assertEqual(ask.call_count, 2)
        validate.assert_called_once()
        self.assertIn("pedido original", ask.call_args.args[-1])
        self.assertIn("no resumo", str(messages))
        self.assertNotIn("valor-ficticio", str((messages, ask.call_args, report, patch_data)))

    @patch.object(workshop, "snapshot", return_value=("base", FILES))
    @patch.object(workshop, "instructions", return_value="pedido original")
    @patch.object(workshop.shutil, "which", return_value="/usr/bin/bwrap")
    @patch.object(workshop, "validate")
    def test_repeated_sensitive_result_never_reaches_validation(self, validate, *_):
        job = chat.Reply()
        job.from_suggestion = True
        messages = []
        job.progress = messages.append
        blocked = json.dumps(dict(PROPOSAL, tests=TESTS + "# senha=ficticia")).replace("senha", r"sen\u0068a")
        with patch.object(job, "propose", return_value=blocked) as ask, self.assertRaisesRegex(
                workshop.WorkshopError, "no teste") as error:
            workshop.improve(job, None, None, "Atualize a interface")
        self.assertEqual(ask.call_count, 2)
        self.assertNotIn("ficticia", str((error.exception, messages, ask.call_args)))
        self.assertIsNone(job.attachment)
        validate.assert_not_called()

    def test_diff_preserves_original_and_adds_test(self):
        changed = workshop.changes(FILES, PROPOSAL)
        diff = workshop.patch_text(FILES, changed)
        self.assertIn("return 10", FILES[MODULE])
        self.assertIn("+    return 12", diff)
        self.assertIn("+++ b/tests/test_proposal.py", diff)

    def test_reject_unscoped_or_ambiguous_edits(self):
        for name, before in (("../../.profile", "return 10"), ("tests/test_chat.py", "return 10"),
                             (MODULE, " "), (MODULE, "not there"), (MODULE, "e")):
            with self.assertRaises(workshop.WorkshopError):
                workshop.changes(FILES, dict(PROPOSAL, edits=[{
                    "file": name, "before": before, "after": "return 12"}]))

    @patch.object(workshop.shutil, "which", return_value=None)
    def test_no_fallback_without_sandbox(self, _):
        with self.assertRaisesRegex(workshop.WorkshopError, "Bubblewrap"):
            workshop.improve(chat.Reply(), "codex", "/bin", "teste")

    @patch.object(workshop, "snapshot", return_value=("a" * 40, FILES))
    @patch.object(workshop, "instructions", return_value="exemplo")
    @patch.object(workshop.shutil, "which", return_value="/usr/bin/bwrap")
    @patch.object(chat.improvements, "manager")
    @patch.object(chat.Reply, "generate", side_effect=chat.ChatError("Limite do Codex"))
    def test_no_retry_after_provider_error(self, generate, *_):
        with self.assertRaisesRegex(chat.ChatError, "Limite"):
            workshop.improve(chat.Reply(), "codex", "/bin", "teste")
        generate.assert_called_once()

    def test_diagnostic_never_repeats_test_output(self):
        output = ('  File "/kit/adapters/runtime/avatar.py", line 43, in method\n'
                  '  File "/tmp/pessoal", line 999\nValueError: dados privados\n')
        self.assertEqual(workshop.diagnostic(output, FILES), "ValueError em avatar.py, linha 43")

    @unittest.skipUnless(Path("/usr/bin/bwrap").exists(), "Bubblewrap indisponível")
    @patch.object(workshop, "snapshot", return_value=("a" * 40, FILES))
    @patch.object(chat, "codex_path", return_value=("codex", "/bin"))
    @patch.object(chat.improvements, "manager")
    @patch.object(chat.Reply, "generate")
    def test_repair_bad_mock_before_review(self, generate, manager, *_):
        broken = TESTS.replace("        self.assertEqual", """        import os
        from unittest.mock import MagicMock
        system = MagicMock(wraps=os)
        system.scandir.return_value.__enter__.return_value = []
        self.assertEqual""")
        generate.side_effect = [json.dumps(dict(PROPOSAL, tests=broken)), json.dumps(PROPOSAL)]
        job = chat.Reply()
        with patch.object(workshop, "instructions", return_value="exemplo"):
            answer = job.improve("teste")
        self.assertIn("Suíte passou", answer)
        self.assertEqual(manager.call_count, 2)
        self.assertIn("AttributeError", generate.call_args.args[-1])
        self.assertIn("test_proposal.py", generate.call_args.args[-1])
        self.assertNotIn(b"MagicMock", job.attachment[1])

    @unittest.skipUnless(Path("/usr/bin/bwrap").exists(), "Bubblewrap indisponível")
    @patch.object(workshop, "snapshot", return_value=("a" * 40, FILES))
    @patch.object(workshop, "instructions", return_value="exemplo")
    @patch.object(chat, "codex_path", return_value=("codex", "/bin"))
    @patch.object(chat.improvements, "manager")
    @patch.object(chat.Reply, "generate")
    def test_bad_candidates_never_reach_review(self, generate, *_):
        for tests in (TESTS.replace("12", "10"), TESTS.replace("12", "13"),
                      TESTS.replace("        self.assertEqual", "        self.skipTest('pular')\n        self.assertEqual"),
                      TESTS.replace("12", "12:")):
            generate.reset_mock()
            generate.return_value = json.dumps(dict(PROPOSAL, tests=tests))
            job = chat.Reply()
            with self.assertRaises(chat.ChatError):
                job.improve("teste")
            self.assertIsNone(job.attachment)
            self.assertLessEqual(generate.call_count, 2)

    @unittest.skipUnless(Path("/usr/bin/bwrap").exists(), "Bubblewrap indisponível")
    def test_real_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "outside"
            marker.write_text("teste")
            extra = f"""
    def test_isolation(self):
        import os, pathlib
        self.assertFalse(pathlib.Path({str(marker)!r}).exists())
        self.assertNotIn('OPENAI_API_KEY', os.environ)
        with self.assertRaises(OSError):
            pathlib.Path('/kit/write').touch()
"""
            job = chat.Reply()
            old = {**FILES, workshop.NEW_TEST: TESTS + extra}
            try:
                result = workshop.check(job, old, "test_*.py")
                self.assertFalse(result.passed)
                self.assertEqual(result.count, 2)
            except workshop.WorkshopError:
                self.skipTest("Namespaces do Bubblewrap indisponíveis no host")
            candidate = dict(old)
            candidate[MODULE] = workshop.changes(FILES, PROPOSAL)[MODULE]
            self.assertEqual(workshop.check(job, candidate, "test_*.py"), workshop.TestRun(True, 2))
