import ast
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call

from adapters.runtime import chat


class ComposerAlignmentTest(unittest.TestCase):
    def test_composer_buttons_are_centered(self):
        source = Path(chat.__file__).with_name('chat_window.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        window = next(node for node in tree.body
                      if isinstance(node, ast.ClassDef) and node.name == 'ChatWindow')
        init = next(node for node in window.body
                    if isinstance(node, ast.FunctionDef) and node.name == '__init__')
        start = next(i for i, node in enumerate(init.body)
                     if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == 'composer'
                             for target in node.targets))
        end = next(i for i, node in enumerate(init.body[start:], start)
                   if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                   and isinstance(node.value.func, ast.Attribute)
                   and node.value.func.attr == 'add'
                   and isinstance(node.value.func.value, ast.Name)
                   and node.value.func.value.id == 'main'
                   and len(node.value.args) == 1
                   and isinstance(node.value.args[0], ast.Name)
                   and node.value.args[0].id == 'composer')
        block = ast.Module(body=init.body[start:end + 1], type_ignores=[])
        gtk = MagicMock(spec=['Box', 'Align', 'TextView', 'WrapMode', 'InputHints', 'Overlay'])
        gtk.Align = MagicMock(spec=['CENTER', 'END', 'START'])
        gtk.WrapMode = MagicMock(spec=['WORD_CHAR'])
        gtk.InputHints = MagicMock(spec=['NO_SPELLCHECK'])
        composer = MagicMock(spec=['add', 'pack_start'])
        gtk.Box.return_value = composer
        overlay = MagicMock(spec=['add', 'add_overlay', 'set_overlay_pass_through'])
        gtk.Overlay.return_value = overlay
        editor = MagicMock(spec=['set_pixels_below_lines', 'set_input_hints', 'connect',
                                 'get_buffer', 'get_accessible'])
        editor.get_buffer.return_value = MagicMock(spec=['connect'])
        editor.get_accessible.return_value = MagicMock(spec=['set_name'])
        gtk.TextView.return_value = editor
        pane = MagicMock(spec=['set_min_content_height', 'set_max_content_height',
                               'set_propagate_natural_height'])
        names = ('actions', 'mic', 'review', 'send', 'stop')
        controls = [MagicMock(spec=['set_valign'], name=name) for name in names]
        instance = MagicMock(spec=['choose_action', 'key', 'changed', 'toggle_mic',
                                   'submit', 'cancel', 'editor', 'buffer', 'placeholder', *names])
        main = MagicMock(spec=['add'])
        namespace = {
            'self': instance,
            'Gtk': gtk,
            'main': main,
            'style': MagicMock(spec=lambda widget, name: None, return_value=composer),
            'button': MagicMock(spec=lambda symbol, title, action, name, show_text=False: None,
                                side_effect=controls),
            'label': MagicMock(spec=lambda text, name: None,
                               return_value=MagicMock(spec=['set_valign'])),
            'scroll': MagicMock(spec=lambda child: None, return_value=pane),
            'bind_composer_focus': MagicMock(spec=lambda editor, composer: None),
        }
        exec(compile(block, 'chat_window.py', 'exec'), namespace)
        gtk.Box.assert_called_once_with(spacing=8)
        for name, control in zip(names, controls):
            with self.subTest(control=name):
                self.assertIs(getattr(instance, name), control)
                control.set_valign.assert_called_once_with(gtk.Align.CENTER)
        self.assertEqual(composer.method_calls, [
            call.add(controls[0]),
            call.pack_start(overlay, True, True, 0),
            call.add(controls[1]),
            call.add(controls[2]),
            call.add(controls[3]),
            call.add(controls[4]),
        ])
        pane.set_min_content_height.assert_called_once_with(47)
        pane.set_max_content_height.assert_called_once_with(145)
        pane.set_propagate_natural_height.assert_called_once_with(True)
        main.add.assert_called_once_with(composer)


if __name__ == '__main__':
    unittest.main()
