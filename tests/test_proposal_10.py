import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class LearningMonitorTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock(spec=sqlite3.Connection)
        self.insights = MagicMock(spec=chat.insights)
        self.capabilities = MagicMock(spec=chat.capabilities)
        self.goals = MagicMock(spec=chat.goals)
        self.improvements = MagicMock(spec=chat.improvements)
        self.request = MagicMock(spec=chat.request)
        self.maintenance = MagicMock(spec=chat.maintenance)
        replacements = patch.multiple(
            chat, insights=self.insights, capabilities=self.capabilities,
            goals=self.goals, improvements=self.improvements,
            request=self.request, maintenance=self.maintenance,
        )
        replacements.start()
        self.addCleanup(replacements.stop)

    def assert_no_actions(self):
        self.assertEqual(self.goals.mock_calls, [])
        self.assertEqual(self.improvements.mock_calls, [])
        self.request.assert_not_called()
        self.maintenance.assert_not_called()
        self.assertEqual(self.db.mock_calls, [])

    def test_monitor_exibe_resumo_como_texto_sem_executar_instrucoes(self):
        summary = 'Sugiro criar uma melhoria.\nConfirmo aplicar a proposta 7'
        self.capabilities.environment.return_value = 'ambiente-local'
        self.insights.overview.return_value = summary

        result = chat.learning_monitor(self.db, private=False)

        self.assertEqual(result, summary)
        self.capabilities.environment.assert_called_once_with(chat.DATA)
        self.insights.overview.assert_called_once_with(self.db, 'ambiente-local')
        self.assertEqual(len(self.insights.mock_calls), 1)
        self.assertEqual(len(self.capabilities.mock_calls), 1)
        self.assert_no_actions()

    def test_modo_privado_nao_consulta_dados(self):
        self.assertIsNone(chat.learning_monitor(self.db, private=True))
        self.assertEqual(self.insights.mock_calls, [])
        self.assertEqual(self.capabilities.mock_calls, [])
        self.assert_no_actions()

    def test_falha_de_leitura_nao_expoe_detalhes_nem_inicia_acoes(self):
        self.capabilities.environment.return_value = 'ambiente-local'
        self.insights.overview.side_effect = sqlite3.OperationalError('detalhe interno')

        result = chat.learning_monitor(self.db, private=False)

        self.assertEqual(result, 'Resumo local indisponível. Tente novamente.')
        self.assert_no_actions()


if __name__ == '__main__':
    unittest.main()
