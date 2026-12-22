import unittest
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class CodexAvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.process = MagicMock(spec=chat.subprocess.Popen)
        self.popen = MagicMock(spec=chat.subprocess.Popen)
        self.directory = MagicMock(spec=chat.tempfile.TemporaryDirectory)
        self.directory.return_value.__enter__.return_value = '/ambiente-simulado'
        self.env = MagicMock(spec=chat.worker_env, return_value={})
        for target, name, replacement in (
            (chat.subprocess, 'Popen', self.popen),
            (chat.tempfile, 'TemporaryDirectory', self.directory),
            (chat, 'worker_env', self.env),
        ):
            change = patch.object(target, name, replacement)
            change.start()
            self.addCleanup(change.stop)

    def generate(self):
        return chat.Reply().generate('/simulado/codex', '/simulado', 'mensagem de teste')

    def test_executavel_removido_apos_localizacao(self):
        self.popen.side_effect = FileNotFoundError('caminho confidencial')
        with self.assertRaises(chat.ChatError) as caught:
            self.generate()
        self.assertEqual(str(caught.exception),
                         'Codex não encontrado ao iniciar. Confira a instalação do Codex CLI.')
        self.popen.assert_called_once()

    def test_permissao_negada_na_execucao(self):
        self.popen.side_effect = PermissionError('caminho confidencial')
        with self.assertRaises(chat.ChatError) as caught:
            self.generate()
        self.assertEqual(str(caught.exception),
                         'Sem permissão para iniciar o Codex CLI neste ambiente.')
        self.popen.assert_called_once()

    def test_falha_de_inicializacao_sem_causa_confirmada(self):
        self.popen.side_effect = OSError('detalhe interno')
        with self.assertRaises(chat.ChatError) as caught:
            self.generate()
        self.assertEqual(str(caught.exception),
                         'Não foi possível iniciar o Codex CLI neste ambiente.')
        self.popen.assert_called_once()

    def test_nova_tentativa_reavalia_disponibilidade(self):
        self.process.returncode = 0
        self.process.communicate.return_value = (
            b'{"type":"item.completed","item":{"type":"agent_message","text":"Pronto"}}', b'')
        self.popen.side_effect = [PermissionError(), self.process]
        with self.assertRaises(chat.ChatError) as caught:
            self.generate()
        self.assertEqual(str(caught.exception),
                         'Sem permissão para iniciar o Codex CLI neste ambiente.')
        self.process.communicate.assert_not_called()
        self.assertEqual(self.generate(), 'Pronto')
        self.assertEqual(self.popen.call_count, 2)
        self.process.communicate.assert_called_once_with(b'mensagem de teste', timeout=180)

    def test_cancelamento_impede_tentativa_de_execucao(self):
        reply = chat.Reply()
        reply.cancel()
        with self.assertRaisesRegex(chat.ChatError, 'Envio interrompido'):
            reply.generate('/simulado/codex', '/simulado', 'mensagem de teste')
        self.popen.assert_not_called()


if __name__ == '__main__':
    unittest.main()
