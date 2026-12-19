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
    @patch.object(chat.Reply, "generate", return_value=json.dumps(PROPOSAL))
    @patch.object(workshop.shutil, "which", return_value="/usr/bin/bwrap")
    @patch.object(workshop, "check", side_effect=[(False, 1), (False, 2)])
    def test_report_does_not_claim_success_on_failure(self, *_):
        answer, data = workshop.improve(chat.Reply(), "codex", "/bin", "teste")
        self.assertIn("Suíte falhou", answer)
        self.assertIn("Nenhuma alteração aplicada", answer)
        self.assertIn(b"return 12", data)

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
                self.assertEqual(workshop.check(job, old, "test_*.py"), (False, 2))
            except workshop.WorkshopError:
                self.skipTest("Namespaces do Bubblewrap indisponíveis no host")
            candidate = dict(old)
            candidate[MODULE] = workshop.changes(FILES, PROPOSAL)[MODULE]
            self.assertEqual(workshop.check(job, candidate, "test_*.py"), (True, 2))
