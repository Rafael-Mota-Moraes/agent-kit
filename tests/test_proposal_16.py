import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


def load_window():
    gtk = MagicMock(spec=['Expander', 'ApplicationWindow', 'Dialog', 'ResponseType'])
    gtk.Expander = object
    gtk.ApplicationWindow = object
    gi = MagicMock(spec=['require_version', 'repository'])
    repository = SimpleNamespace(
        Gtk=gtk, Gdk=MagicMock(spec=[]), GdkPixbuf=MagicMock(spec=[]),
        Gio=MagicMock(spec=['Notification']), GLib=MagicMock(spec=['Variant']),
        GObject=MagicMock(spec=[]), Pango=MagicMock(spec=[]),
    )
    gi.repository = repository
    modules = {'gi': gi, 'gi.repository': repository, 'chat': chat}
    for name in ('improvements', 'background', 'workshop', 'desktop', 'openai_voice'):
        modules[name] = MagicMock(spec=[])
    modules['avatar'] = MagicMock(spec=['Meter'])
    modules['microphone'] = MagicMock(spec=['MicrophoneError', 'Recording'])
    modules['vtuber'] = MagicMock(spec=['VTuber'])
    with patch.dict(sys.modules, modules):
        from adapters.runtime import chat_window
        return chat_window


class TestInboxNotification(unittest.TestCase):
    def setUp(self):
        self.ui = load_window()
        self.window = window = object.__new__(self.ui.ChatWindow)
        window.private = False
        window.job = window.recording = None
        window.installing = False
        window.inbox = chat.Inbox()
        window.inbox_scope = 'janela'
        window.inbox_dialog = MagicMock(spec=['response', 'present'])
        window.refresh_inbox = MagicMock(spec=[])
        window.fill_inbox = MagicMock(spec=[])
        window.is_active = MagicMock(spec=[], return_value=True)
        self.app = MagicMock(spec=['get_is_registered', 'send_notification', 'withdraw_notification'])
        self.app.get_is_registered.return_value = True
        window.get_application = MagicMock(spec=[], return_value=self.app)
        self.gio = MagicMock(spec=['Notification'])
        self.glib = MagicMock(spec=['Variant'])
        for name, value in [('Gio', self.gio), ('GLib', self.glib)]:
            replacement = patch.object(self.ui, name, value)
            replacement.start()
            self.addCleanup(replacement.stop)

    def test_button_requires_click(self):
        window = self.window
        window.inbox_dialog = None
        dialog = MagicMock(spec=['add_button', 'get_content_area', 'show_all', 'run', 'destroy'])
        dialog.run.return_value = -7
        control = MagicMock(spec=[])
        make_button = MagicMock(spec=self.ui.button, return_value=control)
        with patch.object(self.ui, 'style', MagicMock(spec=self.ui.style, return_value=dialog)), \
             patch.object(self.ui, 'button', make_button), \
             patch.object(self.ui, 'column', MagicMock(spec=self.ui.column)), \
             patch.object(self.ui, 'scroll', MagicMock(spec=self.ui.scroll)):
            window.show_inbox()
        make_button.assert_called_once_with('mail-unread', 'Enviar notificação de teste',
                                            window.send_test_notice, 'secondary', True)
        dialog.get_content_area().pack_start.assert_any_call(control, False, False, 8)
        self.assertEqual(window.inbox.unread(private=False), 0)
        self.app.send_notification.assert_not_called()

    def test_repeated_clicks_and_read(self):
        window = self.window
        window.send_test_notice()
        window.send_test_notice()
        items = window.inbox.items(private=False)
        self.assertEqual(len(items), 2)
        self.assertEqual(window.inbox.unread(private=False), 2)
        self.assertTrue(all(item.goal is None and 'teste' in item.message for item in items))
        self.assertEqual(window.refresh_inbox.call_count, 2)
        self.assertEqual(window.fill_inbox.call_count, 2)
        self.assertEqual(self.app.send_notification.call_count, 2)
        notification = self.gio.Notification.new.return_value
        notification.set_body.assert_called_with('Novo aviso na Caixa de entrada.')
        self.glib.Variant.assert_called_with('(si)', ('janela', items[0].number))
        notification.set_default_action_and_target_value.assert_called_with(
            'app.open-notice', self.glib.Variant.return_value)
        self.app.send_notification.assert_called_with(window.notice_id(items[0].number), notification)
        window.mark_notice_read(items[0].number)
        self.assertEqual(window.inbox.unread(private=False), 1)
        self.app.withdraw_notification.assert_called_once_with(window.notice_id(items[0].number))

    def test_blocked_states(self):
        window = self.window
        for field, value in [('private', True), ('private', None), ('job', object()),
                             ('recording', object()), ('installing', True), ('inbox_dialog', None)]:
            with self.subTest(field=field, value=value), patch.object(window, field, value):
                window.send_test_notice()
        self.assertEqual(window.inbox.items(private=False), ())
        window.get_application.assert_not_called()
        window.refresh_inbox.assert_not_called()
        window.fill_inbox.assert_not_called()

    def test_unregistered_application_keeps_local_notice(self):
        self.app.get_is_registered.return_value = False
        self.window.send_test_notice()
        self.assertEqual(self.window.inbox.unread(private=False), 1)
        self.window.fill_inbox.assert_called_once_with()
        self.app.send_notification.assert_not_called()

    def test_limit_withdraws_oldest_notice(self):
        window = self.window
        for number in range(50):
            window.inbox.add(f'Aviso {number}', None, private=False)
        window.send_test_notice()
        self.assertEqual(len(window.inbox.items(private=False)), 50)
        self.assertIsNone(window.inbox.find(1, private=False))
        self.app.withdraw_notification.assert_called_once_with(window.notice_id(1))

    def test_regular_notice_still_respects_focus_and_deduplication(self):
        window = self.window
        window.add_notice('Aviso regular', 7)
        window.add_notice('Aviso regular', 7)
        self.assertEqual(window.inbox.unread(private=False), 1)
        self.assertEqual(window.inbox.items(private=False)[0].goal, 7)
        self.app.send_notification.assert_not_called()
        window.is_active.return_value = False
        window.add_notice('Outro aviso', None)
        self.app.send_notification.assert_called_once()


if __name__ == '__main__':
    unittest.main()
