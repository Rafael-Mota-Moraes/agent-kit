import unittest
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock(spec=chat.sqlite3.Connection)
        self.item = MagicMock(spec=['number', 'state', 'goal', 'report', 'parent'])
        self.item.number = 8
        self.item.state = chat.improvements.APPLIED
        self.item.goal = '/melhorar Verificar capacidades e registrar falhas.'
        self.item.report = 'Implementada a identificação das capacidades.'
        self.item.parent = None
        self.get = MagicMock(spec=chat.improvements.get, return_value=self.item)
        replacement = patch.object(chat.improvements, 'get', self.get)
        replacement.start()
        self.addCleanup(replacement.stop)

    def test_prepara_etapa_seguinte_sem_reescrever_objetivo(self):
        draft = chat.continuation_draft(self.db, 8, False)
        self.assertTrue(draft.startswith('/melhorar '))
        self.assertIn('Verificar capacidades e registrar falhas.', draft)
        self.assertIn('Implementada a identificação das capacidades.', draft)
        self.assertIn('#8', draft)
        self.assertIn('requisitos pendentes', draft)
        self.assertEqual(chat.action(draft), 'melhorar')
        self.get.assert_called_once_with(self.db, 8)

    def test_nao_consulta_propostas_em_modo_privado(self):
        self.assertIsNone(chat.continuation_draft(self.db, 8, True))
        self.get.assert_not_called()

    def test_exige_numero_valido(self):
        for number in (None, 0, -1, True, '8'):
            with self.subTest(number=number):
                self.assertIsNone(chat.continuation_draft(self.db, number, False))
        self.get.assert_not_called()

    def test_nao_continua_proposta_pendente_ou_revertida(self):
        for state in (chat.improvements.PENDING, 'revertida'):
            with self.subTest(state=state):
                self.item.state = state
                self.assertIsNone(chat.continuation_draft(self.db, 8, False))

    def test_recupera_objetivo_da_proposta_original_apos_revisao(self):
        original = MagicMock(spec=['number', 'goal', 'parent'])
        original.number = 6
        original.goal = '/melhorar Inventariar recursos locais.'
        original.parent = None
        self.item.parent = 6
        self.item.goal = 'Corrija a proposta 6'
        self.get.side_effect = [self.item, original]
        draft = chat.continuation_draft(self.db, 8, False)
        self.assertIn('Inventariar recursos locais.', draft)
        self.assertNotIn('Corrija a proposta 6', draft)
        self.assertEqual(self.get.call_count, 2)

    def test_interrompe_ciclo_de_revisoes(self):
        self.item.parent = 8
        self.assertIsNone(chat.continuation_draft(self.db, 8, False))
        self.get.assert_called_once_with(self.db, 8)

    def test_limita_consultas_de_ancestrais(self):
        def ancestor(db, number):
            item = MagicMock(spec=['number', 'state', 'goal', 'report', 'parent'])
            item.number = number
            item.state = chat.improvements.APPLIED
            item.goal = '/melhorar Objetivo'
            item.report = 'Etapa parcial'
            item.parent = number + 1
            return item

        self.get.side_effect = ancestor
        self.assertIsNone(chat.continuation_draft(self.db, 8, False))
        self.assertLessEqual(self.get.call_count, 16)

    def test_falha_de_consulta_nao_dispara_nova_tentativa(self):
        self.get.side_effect = chat.sqlite3.OperationalError('indisponível')
        self.assertIsNone(chat.continuation_draft(self.db, 8, False))
        self.get.assert_called_once_with(self.db, 8)

    def test_nao_trunca_objetivo_nem_ultrapassa_limite(self):
        self.item.goal = 'x' * chat.LIMIT
        self.assertIsNone(chat.continuation_draft(self.db, 8, False))

    def test_nao_gera_proposta_sem_objetivo(self):
        self.item.goal = '/melhorar '
        self.assertIsNone(chat.continuation_draft(self.db, 8, False))

    def test_nao_acumula_instrucoes_de_continuidade(self):
        first = chat.continuation_draft(self.db, 8, False)
        self.item.goal = first
        self.item.number = 9
        second = chat.continuation_draft(self.db, 9, False)
        self.assertIn('Verificar capacidades e registrar falhas.', second)
        self.assertEqual(second.count('requisitos pendentes'), 1)
        self.assertIn('#9', second)
        self.assertNotIn('#8', second)


if __name__ == '__main__':
    unittest.main()
