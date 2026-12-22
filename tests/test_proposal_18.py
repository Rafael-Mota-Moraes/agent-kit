import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock(spec=sqlite3.Connection)
        self.cursor = MagicMock(spec=sqlite3.Cursor)
        self.db.execute.return_value = self.cursor
        self.job = MagicMock(spec=chat.Reply)
        self.job.cancelled = MagicMock(spec=chat.threading.Event)
        self.job.cancelled.is_set.return_value = False
        self.job.notice_goal = None
        self.request = self.mock(chat, 'request')
        self.request.return_value = {'Mode': 'normal'}
        self.mock(chat, 'inventory_db').return_value = self.db
        self.mock(chat.capabilities, 'environment').return_value = 'local'
        self.mock(chat, 'discover')
        self.mock(chat, 'observe')
        self.mock(chat.insights, 'publish')
        self.mock(chat.insights, 'suggestion').return_value = ''
        self.tick = self.mock(chat.goals, 'tick')
        self.tick.return_value = 7
        self.binary = self.mock(chat, 'codex_path')
        self.binary.return_value = ('codex', 'local')
        self.mock(chat, 'worker_env').return_value = {}
        manager = self.mock(chat.improvements, 'manager')
        manager.return_value = MagicMock(spec=['__enter__', '__exit__'])
        manager.return_value.__exit__.return_value = False

    def mock(self, module, name):
        replacement = MagicMock(spec=getattr(module, name))
        active = patch.object(module, name, replacement)
        active.start()
        self.addCleanup(active.stop)
        return replacement

    def maintain(self):
        return chat.maintenance('chat', self.job, private=False)

    def test_rechecks_locked_state_without_repeating_work(self):
        self.cursor.fetchone.side_effect = [sqlite3.OperationalError('database is locked'),
                                            (chat.goals.WAITING,)]
        notice = self.maintain()
        self.assertEqual(self.cursor.fetchone.call_count, 2)
        self.tick.assert_called_once()
        self.job.generate.assert_not_called()
        self.assertEqual(self.job.notice_goal, 7)
        self.assertIn('nova consulta', notice)
        self.assertIn('aprovar', notice)

    def test_persistent_lock_does_not_repeat_goal(self):
        self.cursor.fetchone.side_effect = sqlite3.OperationalError('database is locked')
        notice = self.maintain()
        self.assertEqual(self.cursor.fetchone.call_count, 2)
        self.tick.assert_called_once()
        self.assertIn('duas consultas', notice)
        self.assertIn('Objetivo 7', notice)
        self.assertEqual(self.job.notice_goal, 7)
        self.assertNotIn('database', notice)

    def test_unrelated_database_error_is_not_retried(self):
        self.cursor.fetchone.side_effect = sqlite3.OperationalError('no such table')
        with self.assertRaises(sqlite3.OperationalError):
            self.maintain()
        self.assertEqual(self.cursor.fetchone.call_count, 1)

    def test_cancellation_stops_retry(self):
        def cancel():
            self.job.cancelled.is_set.return_value = True
            raise sqlite3.OperationalError('database is locked')

        self.cursor.fetchone.side_effect = cancel
        self.assertEqual(self.maintain(), '')
        self.assertEqual(self.cursor.fetchone.call_count, 1)
        self.tick.assert_called_once()

    def test_blocked_goal_reports_observed_failure_only(self):
        def tick(db, directory, env, job, ask, **kwargs):
            with self.assertRaises(chat.goals.Stop):
                ask('pedido', {})
            return 7

        self.tick.side_effect = tick
        self.job.generate.side_effect = chat.ChatError('Limite do Codex atingido. Detalhe interno.')
        self.cursor.fetchone.return_value = (chat.goals.BLOCKED,)
        notice = self.maintain()
        self.assertIn('cota', notice)
        self.assertIn('Retomar', notice)
        self.assertNotIn('Detalhe interno', notice)
        self.job.generate.assert_called_once()
        self.tick.assert_called_once()
        self.assertEqual(self.job.notice_goal, 7)

    def test_unknown_block_does_not_invent_cause(self):
        self.cursor.fetchone.return_value = (chat.goals.BLOCKED,)
        notice = self.maintain()
        self.assertIn('causa não confirmada', notice)
        self.assertIn('Retomar', notice)
        self.job.generate.assert_not_called()

    def test_private_mode_does_not_start_maintenance(self):
        self.assertEqual(chat.maintenance('chat', self.job, private=True), '')
        self.tick.assert_not_called()
        self.request.assert_not_called()
        self.db.execute.assert_not_called()


class InboxTest(unittest.TestCase):
    def test_repeated_goal_notice_after_another_goal_is_suppressed(self):
        inbox = chat.Inbox()
        first = inbox.add('Bloqueado', 7, private=False)
        inbox.mark_read(first.number, private=False)
        inbox.add('Aguardando', 8, private=False)
        self.assertIsNone(inbox.add('Bloqueado', 7, private=False))
        self.assertEqual(inbox.unread(private=False), 1)
        self.assertIsNotNone(inbox.add('Aguardando', 7, private=False))
        self.assertIsNotNone(inbox.add('Bloqueado', 7, private=False))
        self.assertEqual(inbox.unread(private=False), 3)
        self.assertEqual(inbox.items(private=True), ())


if __name__ == '__main__':
    unittest.main()
