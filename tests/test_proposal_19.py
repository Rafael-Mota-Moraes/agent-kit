import sqlite3
import unittest
from unittest.mock import MagicMock, call, patch

from adapters.runtime import chat


class AutonomyPanelTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock(spec=sqlite3.Connection)
        self.environment = MagicMock(spec=chat.capabilities.environment, return_value='local')
        self.detail = MagicMock(spec=chat.goals.detail)
        self.overview = MagicMock(spec=chat.insights.overview)
        self.overview.return_value = 'Recuperação · 3 resultados positivos em 7 tentativas avaliadas.'
        for module, name, replacement in (
            (chat.capabilities, 'environment', self.environment),
            (chat.goals, 'detail', self.detail),
            (chat.insights, 'overview', self.overview),
        ):
            replacement_patch = patch.object(module, name, replacement)
            replacement_patch.start()
            self.addCleanup(replacement_patch.stop)

    def test_prioriza_bloqueios_e_mostra_resultados_locais(self):
        self.db.execute.return_value = [
            (8, chat.goals.BLOCKED, 'Corrigir leitura'),
            (4, chat.goals.WAITING, 'Revisar painel'),
            (3, chat.goals.RUNNING, 'Organizar etapas'),
            (2, chat.goals.DONE, 'Ajustar resumo'),
        ]
        self.detail.side_effect = [
            'Bloqueio por cota. Tentativa de recuperação sem sucesso.',
            'Proposta aguardando decisão.',
            'Preparando a próxima etapa.',
            'Etapa concluída.',
        ]
        result = chat.autonomy_panel(self.db, private=False)
        self.assertIn('Bloqueados · 1', result)
        self.assertIn('Aguardando aprovação · 1', result)
        self.assertIn('Em execução · 1', result)
        self.assertIn('Corrigir leitura', result)
        self.assertIn('Bloqueio por cota', result)
        self.assertIn('Tentativa de recuperação sem sucesso', result)
        self.assertIn('3 resultados positivos em 7 tentativas', result)
        self.assertIn('Etapa concluída.', result)
        self.environment.assert_called_once_with(chat.DATA)
        self.overview.assert_called_once_with(self.db, 'local')
        self.assertEqual(self.detail.call_args_list,
                         [call(self.db, gid) for gid in (8, 4, 3, 2)])
        self.db.execute.assert_called_once()
        sql, params = self.db.execute.call_args.args
        self.assertTrue(sql.strip().upper().startswith('SELECT'))
        self.assertIn('WHERE environment=?', sql)
        self.assertIn('ORDER BY', sql)
        self.assertEqual(params, ('local', chat.goals.BLOCKED, chat.goals.WAITING,
                                  chat.goals.DONE, chat.goals.CANCELLED))
        self.db.commit.assert_not_called()

    def test_privado_ou_modo_indefinido_nao_consulta_dados(self):
        for private in (True, None, 0):
            with self.subTest(private=private):
                self.assertIsNone(chat.autonomy_panel(self.db, private=private))
        self.environment.assert_not_called()
        self.db.execute.assert_not_called()
        self.detail.assert_not_called()
        self.overview.assert_not_called()

    def test_sem_objetivos_preserva_indicadores_disponiveis(self):
        self.db.execute.return_value = []
        self.overview.return_value = 'Sem avaliações de recuperação.'
        result = chat.autonomy_panel(self.db, private=False)
        self.assertIn('Nenhum objetivo neste ambiente.', result)
        self.assertIn('Sem avaliações de recuperação.', result)
        self.detail.assert_not_called()

    def test_limita_detalhes_sem_perder_contagens(self):
        self.db.execute.return_value = [
            (gid, chat.goals.BLOCKED, f'Objetivo de teste {gid}') for gid in range(1, 8)
        ]
        self.detail.return_value = 'Motivo não confirmado.'
        result = chat.autonomy_panel(self.db, private=False)
        self.assertIn('Bloqueados · 7', result)
        self.assertIn('5 de 7', result)
        self.assertEqual(self.detail.call_count, 5)
        self.assertNotIn('Objetivo de teste 6', result)

    def test_indisponibilidade_nao_expoe_erro_interno(self):
        self.db.execute.side_effect = sqlite3.OperationalError('detalhe interno')
        result = chat.autonomy_panel(self.db, private=False)
        self.assertIn('indisponível', result)
        self.assertNotIn('detalhe interno', result)
        self.detail.assert_not_called()
        self.overview.assert_not_called()

    def test_falha_nos_indicadores_preserva_objetivos(self):
        self.db.execute.return_value = [(9, chat.goals.BLOCKED, 'Revisar áudio')]
        self.detail.return_value = 'Etapa bloqueada por tempo excedido.'
        self.overview.side_effect = sqlite3.OperationalError('detalhe interno')
        result = chat.autonomy_panel(self.db, private=False)
        self.assertIn('Revisar áudio', result)
        self.assertIn('tempo excedido', result)
        self.assertIn('Indicadores indisponíveis', result)
        self.assertNotIn('detalhe interno', result)

    def test_omite_conteudo_sinalizado_como_sensivel(self):
        self.db.execute.return_value = [(1, chat.goals.BLOCKED, 'Texto reservado')]
        self.detail.return_value = 'Detalhe reservado'
        self.overview.return_value = 'Resumo reservado'
        detector = MagicMock(spec=chat.goals.SECRET)
        detector.search.side_effect = lambda text: 'reservado' in text
        with patch.object(chat.goals, 'SECRET', detector):
            result = chat.autonomy_panel(self.db, private=False)
        self.assertNotIn('reservado', result)
        self.assertIn('omitido', result)
        self.assertIn('Bloqueados · 1', result)


if __name__ == '__main__':
    unittest.main()
