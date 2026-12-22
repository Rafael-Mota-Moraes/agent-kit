import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class InventoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = patch.object(chat, 'DATA', self.root)
        self.data.start()
        self.addCleanup(self.data.stop)
        self.history = chat.History(self.root / 'conversations')
        self.addCleanup(self.history.db.close)

    def mock(self, owner, name, value=None):
        dependency = MagicMock(spec=getattr(owner, name), return_value=value)
        replacement = patch.object(owner, name, dependency)
        replacement.start()
        self.addCleanup(replacement.stop)
        return dependency

    def snapshot(self):
        return {item['id']: item for item in chat.inventory()}

    def test_persistence_and_independent_states(self):
        chat.observe('chat', 'encontrado')
        chat.observe('chat', 'falha')
        self.history.db.close()
        reopened = chat.History(self.root / 'conversations')
        self.addCleanup(reopened.db.close)
        item = self.snapshot()['chat']
        self.assertEqual(item['instalação'], 'detectada')
        self.assertEqual(item['disponibilidade'], 'desconhecida')
        self.assertEqual(item['autorização'], 'desconhecida')
        self.assertEqual(item['funcionamento'], 'falha')
        self.assertIsNotNone(item['última falha'])
        self.assertIsNone(item['último sucesso'])
        chat.observe('chat', 'sucesso')
        item = self.snapshot()['chat']
        self.assertEqual(item['funcionamento'], 'sucesso')
        self.assertIsNotNone(item['último sucesso'])
        self.assertIsNotNone(item['última falha'])
        self.assertEqual(item['autorização'], 'desconhecida')
        self.assertEqual(self.snapshot()['foto']['funcionamento'], 'desconhecido')

    def test_disappearance_does_not_prove_removal(self):
        chat.observe('foto', 'encontrado')
        chat.observe('foto', 'sucesso')
        chat.observe('foto', 'não localizado')
        item = self.snapshot()['foto']
        self.assertEqual(item['instalação'], 'desconhecida')
        self.assertEqual(item['disponibilidade'], 'não localizado no PATH')
        self.assertEqual(item['funcionamento'], 'desconhecido')
        self.assertIsNotNone(item['último sucesso'])
        self.assertEqual(item['evidência'], 'não localizado')

    def test_stale_evidence_and_deduplication(self):
        clock = self.mock(chat, 'time', 100000)
        chat.observe('chat', 'sucesso')
        chat.observe('chat', 'sucesso')
        count = self.history.db.execute('SELECT count(*) FROM capability_changes').fetchone()[0]
        self.assertEqual(count, 1)
        clock.return_value = 200000
        item = self.snapshot()['chat']
        self.assertTrue(item['desatualizado'])
        self.assertEqual(item['funcionamento'], 'desconhecido')
        self.assertEqual(item['último sucesso'], 100000)
        chat.observe('chat', 'sucesso')
        self.assertFalse(self.snapshot()['chat']['desatualizado'])

    def test_no_free_text_in_inventory(self):
        chat.observe('chat', 'conteúdo confidencial')
        chat.observe('conteúdo confidencial', 'sucesso')
        for table in ('capability_state', 'capability_changes'):
            rows = self.history.db.execute('SELECT * FROM ' + table).fetchall()
            self.assertNotIn('conteúdo confidencial', repr(rows))

    def test_agent_query_and_execution_failure(self):
        self.mock(chat, 'memory', [])
        self.mock(chat, 'request', {})
        self.mock(chat, 'codex_path', ('codex', '/simulado'))
        self.mock(chat, 'action', 'chat')
        self.mock(chat.Path, 'read_text', 'Cabeçalho\n\nIdentidade')
        reply = chat.Reply()
        generate = self.mock(reply, 'generate', 'Resposta')
        generate.side_effect = chat.ChatError('detalhe confidencial')
        with self.assertRaises(chat.ChatError):
            reply.run('s', [], 'pergunta confidencial', False)
        self.assertEqual(self.snapshot()['chat']['funcionamento'], 'falha')
        generate.side_effect = None
        reply.run('s', [], 'Quais capacidades você possui?', False)
        message = generate.call_args.args[2]
        self.assertIn('inventário local', message)
        self.assertIn('última falha', message)
        self.assertNotIn('detalhe confidencial', message)
        self.assertNotIn('pergunta confidencial', message)
        self.assertEqual(self.snapshot()['chat']['funcionamento'], 'sucesso')
        reply.run('s', [], 'Bom dia', False)
        self.assertNotIn('inventário local', generate.call_args.args[2])

    def test_private_and_rejected_modes_do_not_access_inventory(self):
        memory = self.mock(chat, 'memory', [])
        self.mock(chat, 'action', 'chat')
        self.mock(chat, 'codex_path', ('codex', '/simulado'))
        self.mock(chat.Path, 'read_text', 'Cabeçalho\n\nIdentidade')
        observe = self.mock(chat, 'observe')
        inventory = self.mock(chat, 'inventory', [])
        reply = chat.Reply()
        generate = self.mock(reply, 'generate', 'Resposta')
        reply.run('s', [], 'Quais capacidades você possui?', True)
        self.assertNotIn('inventário local', generate.call_args.args[2])
        memory.side_effect = chat.ChatError('Modo isolado')
        with self.assertRaises(chat.ChatError):
            reply.run('s', [], 'Quais capacidades você possui?', False)
        observe.assert_not_called()
        inventory.assert_not_called()

    def test_missing_database_is_not_created_by_observation(self):
        with patch.object(chat, 'DATA', self.root / 'ausente'):
            chat.observe('chat', 'sucesso')
            self.assertEqual(chat.inventory(), [])
            self.assertFalse((chat.DATA / 'conversations').exists())

    def test_existing_history_survives_initialization(self):
        self.history.append('s', 'Pergunta', 'Resposta')
        reopened = chat.History(self.root / 'conversations')
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.turns('s'), [('Pergunta', 'Resposta')])
        self.assertEqual(set(self.snapshot()), {'chat', 'foto', 'aprender'})


if __name__ == '__main__':
    unittest.main()
