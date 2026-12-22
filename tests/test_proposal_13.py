import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from adapters.runtime import chat


class ChatDesignTest(unittest.TestCase):
    def setUp(self):
        self.css = Path(chat.__file__).with_name('indicator.css').read_text(encoding='utf-8')

    def test_chat_has_scoped_dark_palette_and_transitions(self):
        self.assertIn('@define-color kit_chat_canvas', self.css)
        self.assertIn('@define-color kit_chat_accent', self.css)
        self.assertIn('background-color: @kit_chat_canvas', self.css)
        self.assertRegex(self.css, r'\.kit-chat button\s*\{[^}]*transition:\s*background-color 150ms')
        self.assertRegex(self.css, r'\.kit-chat button:focus\s*\{[^}]*outline-color: @kit_chat_accent')
        self.assertRegex(self.css, r'\.kit-chat button\.current\s*\{[^}]*border-left-color: @kit_chat_accent')
        self.assertRegex(self.css, r'\.kit-chat \.composer\.focused\s*\{[^}]*border-color: @kit_chat_accent')
        self.assertNotIn('.composer:focus-within', self.css)

    def test_editor_focus_updates_composer_without_a_display(self):
        gtk = SimpleNamespace(ApplicationWindow=object, Expander=object)
        repository = SimpleNamespace(Gtk=gtk)
        for name in ('Gdk', 'GdkPixbuf', 'Gio', 'GLib', 'GObject', 'Pango'):
            setattr(repository, name, MagicMock(spec=[]))
        modules = {
            'gi': MagicMock(spec=['require_version']),
            'gi.repository': repository,
            'avatar': SimpleNamespace(Meter=MagicMock(spec=[])),
            'microphone': SimpleNamespace(MicrophoneError=Exception, Recording=MagicMock(spec=[])),
            'vtuber': SimpleNamespace(VTuber=MagicMock(spec=[])),
            'chat': chat,
        }
        for name in ('improvements', 'background', 'workshop', 'desktop', 'openai_voice'):
            modules[name] = MagicMock(spec=[])
        from adapters import runtime
        previous = getattr(runtime, 'chat_window', None)
        with patch.dict(sys.modules, modules):
            try:
                from adapters.runtime import chat_window
                editor = MagicMock(spec=['has_focus', 'connect'])
                composer = MagicMock(spec=['get_style_context'])
                context = MagicMock(spec=['add_class', 'remove_class'])
                composer.get_style_context.return_value = context
                editor.has_focus.return_value = False
                chat_window.bind_composer_focus(editor, composer)
                editor.connect.assert_called_once()
                signal, callback = editor.connect.call_args.args
                self.assertEqual(signal, 'notify::has-focus')
                context.remove_class.assert_called_once_with('focused')
                editor.has_focus.return_value = True
                callback(editor, None)
                context.add_class.assert_called_once_with('focused')
                context.remove_class.reset_mock()
                editor.has_focus.return_value = False
                callback(editor, None)
                context.remove_class.assert_called_once_with('focused')
            finally:
                if previous is None and hasattr(runtime, 'chat_window'):
                    delattr(runtime, 'chat_window')

    def test_message_and_disabled_states_remain_distinct(self):
        self.assertRegex(self.css, r'\.kit-chat \.question\s*\{[^}]*background: @kit_chat_question')
        self.assertRegex(self.css, r'\.kit-chat \.answer\s*\{[^}]*color: @kit_chat_text')
        self.assertRegex(self.css, r'\.kit-chat button\.send:disabled\s*\{[^}]*background: @kit_chat_panel')
        self.assertIn('.kit-chat button.record', self.css)
        self.assertIn('.kit-chat .mic-level progress', self.css)


if __name__ == '__main__':
    unittest.main()
