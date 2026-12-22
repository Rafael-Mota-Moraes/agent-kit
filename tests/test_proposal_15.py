import unittest
from unittest.mock import MagicMock

from adapters.runtime import chat


class InboxTests(unittest.TestCase):
    def setUp(self):
        self.inbox = chat.Inbox()
        self.show_goal = MagicMock(spec=lambda number: None)
        self.show_notice = MagicMock(spec=lambda message: None)

    def test_unread_and_individual_read(self):
        first = self.inbox.add('Etapa concluída.', 4, private=False)
        second = self.inbox.add('Resumo disponível.', None, private=False)
        self.assertEqual(self.inbox.unread(private=False), 2)
        self.assertEqual([item.number for item in self.inbox.items(private=False)],
                         [second.number, first.number])
        self.assertTrue(self.inbox.mark_read(first.number, private=False))
        self.assertTrue(self.inbox.mark_read(first.number, private=False))
        self.assertEqual(self.inbox.unread(private=False), 1)
        self.assertFalse(second.read)

    def test_open_exact_goal_without_interpreting_text(self):
        first = self.inbox.add('Objetivo 8 atualizado.', 8, private=False)
        second = self.inbox.add('Objetivo 12 atualizado.', 12, private=False)
        self.assertTrue(self.inbox.open(first.number, self.show_goal, self.show_notice,
                                        private=False))
        self.show_goal.assert_called_once_with(8)
        self.show_notice.assert_not_called()
        self.assertTrue(first.read)
        self.assertFalse(second.read)

    def test_plain_notice_has_no_implicit_action(self):
        item = self.inbox.add('Objetivo 7 em avaliação.', None, private=False)
        self.inbox.open(item.number, self.show_goal, self.show_notice, private=False)
        self.show_notice.assert_called_once_with('Objetivo 7 em avaliação.')
        self.show_goal.assert_not_called()
        self.assertEqual(self.inbox.unread(private=False), 0)

    def test_private_mode_blocks_access_and_changes(self):
        item = self.inbox.add('Relatório disponível.', 3, private=False)
        for private in (True, None):
            with self.subTest(private=private):
                self.assertIsNone(self.inbox.add('Outro aviso.', None, private=private))
                self.assertEqual(self.inbox.items(private=private), ())
                self.assertEqual(self.inbox.unread(private=private), 0)
                self.assertFalse(self.inbox.mark_read(item.number, private=private))
                self.assertFalse(self.inbox.open(item.number, self.show_goal, self.show_notice,
                                                 private=private))
        self.show_goal.assert_not_called()
        self.show_notice.assert_not_called()
        self.assertEqual(self.inbox.unread(private=False), 1)

    def test_repeated_notice_and_expired_target(self):
        first = self.inbox.add('Resumo disponível.', None, private=False)
        self.assertIsNone(self.inbox.add('Resumo disponível.', None, private=False))
        for number in range(1, 51):
            self.inbox.add(f'Etapa {number}.', number, private=False)
        self.assertEqual(len(self.inbox.items(private=False)), 50)
        self.assertFalse(self.inbox.open(first.number, self.show_goal, self.show_notice,
                                         private=False))
        self.show_goal.assert_not_called()
        self.show_notice.assert_not_called()

    def test_invalid_targets_do_not_open_goals(self):
        for number in (True, -1, 0, '4'):
            with self.subTest(number=number):
                item = self.inbox.add(f'Aviso {number}.', number, private=False)
                self.inbox.open(item.number, self.show_goal, self.show_notice, private=False)
        self.show_goal.assert_not_called()
        self.assertEqual(self.show_notice.call_count, 4)

    def test_unknown_notice_does_not_change_read_state(self):
        self.inbox.add('Resumo semanal.', None, private=False)
        self.assertFalse(self.inbox.open(99, self.show_goal, self.show_notice, private=False))
        self.assertEqual(self.inbox.unread(private=False), 1)
        self.show_goal.assert_not_called()
        self.show_notice.assert_not_called()


if __name__ == '__main__':
    unittest.main()
