"""Verifica a bandeja sem exigir uma sessão gráfica ou consultar dados pessoais."""

import json
import subprocess
import unittest
from unittest.mock import patch

from adapters.runtime import indicator


class IndicatorTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(records=4800, active=2, pending=1, notices=0, invalid=0,
                         busy=False, last_backup=0, warning="")

    def test_states_and_privacy(self):
        self.assertEqual(indicator.summary(None)[0], "offline")
        state, _, rows = indicator.summary(self.data)
        self.assertEqual(state, "ready")
        self.assertIn(("Registros no palácio", "4.800"), rows)
        self.data["busy"] = True
        self.assertEqual(indicator.summary(self.data)[0], "busy")
        for alert in ({"notices": 1}, {"invalid": 1}, {"warning": "privado"}):
            state, title, rows = indicator.summary(self.data | alert)
            self.assertEqual(state, "attention")
            self.assertNotIn("privado", str((title, rows)))
            self.assertIn(("Serviço local", "Processando"), rows)

    @patch.object(subprocess, "check_output")
    def test_local_query_recovers(self, query):
        query.side_effect = [FileNotFoundError(), subprocess.TimeoutExpired("status", 4),
                             b"?", b"{}", json.dumps(self.data)]
        for _ in range(4):
            self.assertIsNone(indicator.snapshot())
        self.assertEqual(indicator.snapshot(), self.data)
        for call in query.call_args_list:
            self.assertEqual(call.args[0], [indicator.BINARY, "status"])
            self.assertLess(call.kwargs["timeout"], indicator.INTERVAL)
