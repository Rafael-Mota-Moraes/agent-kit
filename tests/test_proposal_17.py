import sys
import unittest
from types import ModuleType
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


def load_window():
    modules = {}
    for name in ('improvements', 'background', 'workshop', 'desktop', 'openai_voice'):
        modules[name] = MagicMock(spec=ModuleType)
    modules['chat'] = chat
    modules['gi'] = MagicMock(spec=['require_version'])
    repository = MagicMock(spec=['Gdk', 'GdkPixbuf', 'Gio', 'GLib', 'GObject', 'Gtk', 'Pango'])
    repository.Gtk.ApplicationWindow = object
    repository.Gtk.Expander = object
    modules['gi.repository'] = repository
    modules['avatar'] = MagicMock(spec=['Meter'])
    modules['microphone'] = MagicMock(spec=['MicrophoneError', 'Recording'])
    modules['vtuber'] = MagicMock(spec=['VTuber'])
    with patch.dict(sys.modules, modules):
        from adapters.runtime import chat_window
        return chat_window


class InboxRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_window()

    def setUp(self):
        cls = self.module.ChatWindow
        self.window = MagicMock(spec=cls)
        self.window.private = False
        self.window.inbox = chat.Inbox()
        self.window.inbox_dialog = MagicMock(spec=['set_title'])
        self.window.inbox_button = MagicMock(spec=['get_child', 'get_accessible', 'set_sensitive', 'set_tooltip_text'])
        self.caption = MagicMock(spec=['set_text'])
        self.window.inbox_button.get_child.return_value.get_children.return_value = [None, self.caption]
        self.window.get_application = MagicMock(spec=lambda: None, return_value=None)
        self.window.refresh_inbox.side_effect = lambda **kwargs: cls.refresh_inbox(self.window, **kwargs)
        self.snapshots = []
        self.window.fill_inbox.side_effect = lambda: self.snapshots.append([
            (item.message, item.read) for item in self.window.inbox.items(private=self.window.private)
        ])

    def assert_count(self, count):
        title = f'Caixa de entrada ({count})'
        self.caption.set_text.assert_called_with(title)
        self.window.inbox_button.get_accessible.return_value.set_name.assert_called_with(title)
        self.window.inbox_dialog.set_title.assert_called_with(title)

    def test_open_inbox_tracks_arrivals_and_read_status(self):
        cls = self.module.ChatWindow
        cls.add_notice(self.window, 'Primeiro aviso', None)
        self.assert_count(1)
        cls.add_notice(self.window, 'Segundo aviso', 7)
        self.assert_count(2)
        self.assertEqual(self.snapshots[-1], [('Segundo aviso', False), ('Primeiro aviso', False)])
        cls.mark_notice_read(self.window, 2)
        self.assert_count(1)
        self.assertEqual(self.snapshots[-1], [('Segundo aviso', True), ('Primeiro aviso', False)])
        cls.mark_notice_read(self.window, 1)
        self.assert_count(0)
        self.assertEqual(self.snapshots[-1], [('Segundo aviso', True), ('Primeiro aviso', True)])
        self.assertEqual(len(self.snapshots), 4)

    def test_refresh_precedes_desktop_notification(self):
        def application():
            self.assertEqual(self.snapshots, [[('Aviso local', False)]])
            self.assert_count(1)
            return None

        self.window.get_application.side_effect = application
        self.module.ChatWindow.add_notice(self.window, 'Aviso local', None)
        self.window.get_application.assert_called_once_with()

    def test_read_refresh_precedes_notification_withdrawal(self):
        self.window.inbox.add('Aviso local', None, private=False)
        app = MagicMock(spec=['get_is_registered', 'withdraw_notification'])
        app.get_is_registered.return_value = True
        self.window.get_application.return_value = app
        self.window.notice_id.return_value = 'inbox-local-1'

        def withdraw(identifier):
            self.assertEqual(identifier, 'inbox-local-1')
            self.assertEqual(self.snapshots, [[('Aviso local', True)]])
            self.assert_count(0)

        app.withdraw_notification.side_effect = withdraw
        self.module.ChatWindow.mark_notice_read(self.window, 1)
        app.withdraw_notification.assert_called_once_with('inbox-local-1')

    def test_refresh_after_local_change_with_same_unread_count(self):
        self.window.inbox.add('Anterior', None, private=False)
        self.window.refresh_inbox()
        self.window.inbox.mark_read(1, private=False)
        self.window.inbox.add('Novo', None, private=False)
        self.window.refresh_inbox()
        self.assert_count(1)
        self.assertEqual(self.snapshots, [[('Anterior', False)], [('Novo', False), ('Anterior', True)]])

    def test_closed_dialog_only_updates_button(self):
        self.window.inbox_dialog = None
        self.module.ChatWindow.add_notice(self.window, 'Aviso', None)
        self.caption.set_text.assert_called_once_with('Caixa de entrada (1)')
        self.window.fill_inbox.assert_not_called()

    def test_private_mode_hides_count_and_does_not_render(self):
        self.window.inbox.add('Aviso normal', None, private=False)
        self.window.private = True
        self.window.refresh_inbox()
        self.module.ChatWindow.add_notice(self.window, 'Outro aviso', None)
        self.module.ChatWindow.mark_notice_read(self.window, 1)
        self.caption.set_text.assert_called_once_with('Caixa de entrada')
        self.window.inbox_button.set_sensitive.assert_called_once_with(False)
        self.window.inbox_dialog.set_title.assert_not_called()
        self.window.fill_inbox.assert_not_called()
        self.window.get_application.assert_not_called()
        self.assertEqual(self.window.inbox.unread(private=False), 1)

    def test_duplicate_does_not_refresh_twice(self):
        for _ in range(2):
            self.module.ChatWindow.add_notice(self.window, 'Mesmo aviso', None)
        self.assert_count(1)
        self.window.fill_inbox.assert_called_once_with()

    def test_arrival_replaces_oldest_even_when_count_stays_at_limit(self):
        for number in range(50):
            self.window.inbox.add(f'Aviso {number}', None, private=False)
        self.module.ChatWindow.add_notice(self.window, 'Novo aviso', None)
        self.assert_count(50)
        self.assertEqual(len(self.snapshots), 1)
        self.assertEqual(len(self.snapshots[0]), 50)
        self.assertEqual(self.snapshots[0][0], ('Novo aviso', False))
        self.assertNotIn(('Aviso 0', False), self.snapshots[0])


if __name__ == '__main__':
    unittest.main()
