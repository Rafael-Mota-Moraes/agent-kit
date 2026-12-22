import json
import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class TestPainelDeAutonomia(unittest.TestCase):
    def setUp(self):
        self.conexao = MagicMock(spec=sqlite3.Connection)
        self.abrir_banco = MagicMock(spec=chat.inventory_db, return_value=self.conexao)
        self.ler_painel = MagicMock(spec=chat.autonomy_panel)
        self.ler_painel.return_value = (
            'Objetivo 7 bloqueado. Etapa de revisão incompleta. '
            'Tentativa anterior interrompida por falta de espaço.'
        )
        self.conversa = MagicMock(spec=chat.conversation)
        self.conversa.memories.return_value = []
        self.conversa.snapshot.return_value = {'indicadores': {'bloqueados': 1}}
        self.conversa.topics.return_value = {'objetivos'}
        self.caminho = MagicMock(spec=chat.Path)
        self.caminho.return_value.with_name.return_value.read_text.return_value = (
            'Apresentação\n\nAssistente de conversa.'
        )
        for nome, interface in (
            ('inventory_db', self.abrir_banco),
            ('autonomy_panel', self.ler_painel),
            ('conversation', self.conversa),
            ('Path', self.caminho),
        ):
            substituicao = patch.object(chat, nome, interface)
            substituicao.start()
            self.addCleanup(substituicao.stop)

    def preparar(self, pergunta, privado=False, historico=None):
        mensagem = chat.prompt({}, historico or [], pergunta, privado,
                               selected={'objetivos'})
        instrucoes, dados = mensagem.rsplit('\n', 1)
        return instrucoes, json.loads(dados)

    def test_inclui_causa_e_tentativa_na_conversa_normal(self):
        instrucoes, dados = self.preparar('Por que o objetivo está bloqueado?')
        self.assertEqual(dados['Painel de Autonomia'], self.ler_painel.return_value)
        self.assertEqual(dados['indicadores'], {'bloqueados': 1})
        self.assertIn('tentativas anteriores', instrucoes)
        self.assertIn('não invente', instrucoes)
        self.abrir_banco.assert_called_once_with()
        self.ler_painel.assert_called_once_with(self.conexao, private=False)
        self.conexao.close.assert_called_once_with()

    def test_consulta_explicita_do_painel(self):
        _, dados = self.preparar('Analise o Painel de Autonomia.')
        self.assertIn('falta de espaço', dados['Painel de Autonomia'])

    def test_privado_nao_consulta_painel(self):
        _, dados = self.preparar('Analise o Painel de Autonomia.', privado=True)
        self.assertNotIn('Painel de Autonomia', dados)
        self.abrir_banco.assert_not_called()
        self.ler_painel.assert_not_called()

    def test_historico_e_assunto_geral_nao_disparam_consulta(self):
        historico = [('Analise os objetivos bloqueados.', 'Há uma etapa pendente.')]
        for pergunta in ('E agora?', 'Como organizar meus objetivos?',
                         'Como resolver um bloqueio criativo?'):
            with self.subTest(pergunta=pergunta):
                _, dados = self.preparar(pergunta, historico=historico)
                self.assertNotIn('Painel de Autonomia', dados)
        self.abrir_banco.assert_not_called()
        self.ler_painel.assert_not_called()

    def test_indisponibilidade_preserva_indicadores(self):
        self.abrir_banco.side_effect = sqlite3.OperationalError('Consulta interrompida')
        _, dados = self.preparar('Analise os objetivos bloqueados.')
        self.assertIn('indisponível', dados['Painel de Autonomia'])
        self.assertNotIn('Consulta interrompida', dados['Painel de Autonomia'])
        self.assertEqual(dados['indicadores']['bloqueados'], 1)

    def test_limita_detalhes_e_sinaliza_recorte(self):
        self.ler_painel.return_value = 'Etapa de revisão. ' * 800
        _, dados = self.preparar('Analise o painel de autonomia.')
        painel = dados['Painel de Autonomia']
        self.assertLessEqual(len(painel), 8000)
        self.assertTrue(painel.endswith('[Resumo parcial]'))

    def test_omite_conteudo_sinalizado_com_dados_neutros(self):
        filtro = MagicMock(spec=chat.goals.SECRET)
        filtro.search.return_value = True
        self.ler_painel.return_value = 'Anotação de revisão.'
        with patch.object(chat.goals, 'SECRET', filtro):
            _, dados = self.preparar('Analise o painel de autonomia.')
        self.assertEqual(dados['Painel de Autonomia'], 'Conteúdo omitido por segurança.')
        filtro.search.assert_called_once_with('Anotação de revisão.')


if __name__ == '__main__':
    unittest.main()
