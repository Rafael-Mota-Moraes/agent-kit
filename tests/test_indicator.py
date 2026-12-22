"""Verifica a bandeja sem exigir uma sessão gráfica ou consultar dados pessoais."""

import json
from pathlib import Path
from types import SimpleNamespace
import runpy
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from adapters.runtime import indicator


class IndicatorTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(records=4800, active=2, pending=1, notices=0, invalid=0,
                         busy=False, last_backup=0, warning="")

    def test_states_and_privacy(self):
        self.assertEqual(indicator.summary(None)[0], "offline")
        state, _, rows = indicator.summary(self.data)
        self.assertEqual(state, "ready")
        self.assertIn(("Registros no palácio", "4.800"), rows)
        self.data["busy"] = True
        self.assertEqual(indicator.summary(self.data)[0], "busy")
        for alert in ({"notices": 1}, {"invalid": 1}, {"warning": "privado"}):
            state, title, rows = indicator.summary(self.data | alert)
            self.assertEqual(state, "attention")
            self.assertNotIn("privado", str((title, rows)))
            self.assertIn(("Serviço local", "Processando"), rows)

    def test_progress_only_for_usage_percentages(self):
        for value in ("10.000 tokens hoje", "110% usado", "5% restante", "Sem dados"):
            self.assertIsNone(indicator.percentage(value))
        self.assertEqual(indicator.percentage("0% usado"), 0)
        self.assertEqual(indicator.percentage("5,5% usado · anterior"), 0.055)
        self.assertEqual(indicator.percentage("100% usado"), 1)

    @patch.object(subprocess, "check_output")
    def test_local_query_recovers(self, query):
        query.side_effect = [FileNotFoundError(), subprocess.TimeoutExpired("status", 4),
                             b"?", b"{}", json.dumps(self.data)]
        for _ in range(4):
            self.assertIsNone(indicator.snapshot())
        self.assertEqual(indicator.snapshot(), self.data)
        for call in query.call_args_list:
            self.assertEqual(call.args[0], [indicator.BINARY, "status"])
            self.assertLess(call.kwargs["timeout"], indicator.INTERVAL)


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.model = Mock()
        self.model.entry_vendor.side_effect = lambda entry: entry["id"]
        self.model.plain_name.side_effect = lambda value, limit: value[:limit]
        self.model.summary_metric.side_effect = lambda entry: entry.get("metric")
        self.model.dashboard_entries.side_effect = lambda report: report["entries"]
        modules = patch.dict(sys.modules, tray_model=self.model)
        modules.start()
        self.addCleanup(modules.stop)
        root = Path(__file__).resolve().parents[1]
        self.usage = runpy.run_path(str(root / "extensions/usagebar/ai_usagebar_kit.py"))

    def test_compact_report(self):
        entries = [
            {"id": "openai@perfil", "metric": {"percent": 0}, "stale": True},
            {"id": "other", "metric": {"percent": 25}},
            {"id": "other", "metric": {"value": "privado"}, "error": "privado"},
            {"id": "offline", "error": "privado"},
        ]
        self.assertEqual(self.usage["usage_rows"](entries), [
            ("OpenAI", "0% usado · anterior"), ("Other", "25% usado")
        ])

    def test_dashboard_uses_workarea_and_keeps_dragged_position(self):
        position = self.usage["dashboard_position"]
        area = SimpleNamespace(x=0, y=0, width=1920, height=1040)
        self.assertEqual(position(area, 440, 600), (1464, 424))
        self.assertEqual(position(area, 440, 600, (30, 200)), (30, 200))
        area = SimpleNamespace(x=-1280, y=32, width=1280, height=688)
        self.assertEqual(position(area, 440, 600), (-456, 104))
        self.assertEqual(position(area, 440, 600, (30, -20)), (-440, 32))
        self.assertEqual(position(area, 1400, 800), (-1280, 32))

    def test_share_actions_and_fallback(self):
        try:
            from gi.repository import Gio
        except ImportError:
            self.skipTest("PyGObject ausente")
        tray = Mock()
        bus = Mock()
        with (
            patch.object(Path, "is_file", return_value=False),
            patch.object(Gio, "bus_get_sync", return_value=bus),
            patch.object(Gio, "bus_own_name_on_connection") as own,
            patch.object(Gio, "bus_watch_name_on_connection") as watch,
        ):
            publish = self.usage["share_usage"](tray)
        self.assertEqual(own.call_args.args[1], indicator.USAGE_BUS)
        path, actions = bus.export_action_group.call_args.args
        self.assertEqual(path, indicator.USAGE_PATH)
        publish({"entries": [{"id": "openai", "metric": {"percent": 38}}]})
        self.assertEqual(actions.get_action_state("dashboard").unpack(), [("OpenAI", "38% usado")])
        tray.trigger_refresh.assert_not_called()
        for action in ("attach", "dashboard", "refresh", "tui"):
            actions.activate_action(action, None)
        tray.show_window.assert_called_once_with()
        tray.trigger_refresh.assert_called_once_with()
        tray.launch_tui.assert_called_once_with()
        tray.xapp_icon.set_visible.assert_called_once_with(False)
        watch.call_args.args[-1]()
        tray.xapp_icon.set_visible.assert_called_with(True)


class PanelTests(unittest.TestCase):
    def test_shortcuts_and_service_notices(self):
        import shutil
        import tempfile
        import time

        if not shutil.which("broadwayd"):
            self.skipTest("Requer GTK Broadway")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(PATH="/usr/bin:/bin", HOME=tmp, XDG_RUNTIME_DIR=tmp,
                       GDK_BACKEND="broadway", BROADWAY_DISPLAY=":89")
            icons = home / ".local/share/agent-kit/icons"
            icons.mkdir(parents=True)
            runtime = Path(indicator.__file__).parent
            shutil.copy(runtime / "robot.svg", icons / "agent-kit-attention.svg")
            shutil.copy(runtime / "robot.svg", icons / "agent-kit-ready.svg")
            shutil.copy(runtime / "indicator.css", icons)
            with subprocess.Popen(["broadwayd", "-u", str(home / "web"), ":89"], env=env) as daemon:
                try:
                    for _ in range(100):
                        if (home / "broadway90.socket").exists():
                            break
                        time.sleep(.02)
                    subprocess.run(["/usr/bin/python3", "-B", "-c", """
from unittest.mock import Mock, patch
import indicator, chat_window as chat, gi
gi.require_version('XApp', '1.0')
from gi.repository import Gtk, GLib, XApp
data = dict(records=4, active=1, pending=0, notices=1, invalid=0, last_backup=0)
def run(app, argv):
    app.register(None)
    app.activate()
    tray = app.indicator
    tray.render(data)
    icon.set_primary_menu.assert_not_called()
    icon.set_secondary_menu.assert_not_called()
    toggle = next(c.args[1] for c in icon.connect.call_args_list if c.args[0] == 'button-release-event')
    toggle(icon, 500, 500, 1, 0, Gtk.PositionType.BOTTOM)
    assert tray.panel.get_visible() and Gtk.grab_get_current() is None
    screen = tray.panel.get_screen()
    rounded = screen.is_composited() and screen.get_rgba_visual() is not None
    assert tray.panel.get_style_context().has_class('rounded') == rounded
    if rounded:
        assert tray.panel.get_visual() == screen.get_rgba_visual()
    assert tray.header.get_sensitive()
    with patch.object(GLib, 'spawn_async') as spawn:
        tray.header.clicked()
        assert '--avisos' in spawn.call_args.args[0]
        assert not tray.panel.get_visible()
    return 0
icon = Mock()
with patch.object(XApp, 'StatusIcon', return_value=icon), patch.object(Gtk.Application, 'run', run), \\
        patch.object(indicator, 'snapshot', return_value=data):
    indicator.main()

seen = []
def request(session, op='hook', **kw):
    if op == 'status':
        return data
    if op == 'inbox':
        return None if seen else [dict(id='abc', kind='proposal', text='Ideia <teste>',
                                       at='2026-12-21T14:22:03Z')]
    if op == 'ack':
        seen.append(kw['id'])
        return 'ok'
    assert op == 'hook'
def visit(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from visit(child)
def inspect():
    for window in Gtk.Window.list_toplevels():
        if isinstance(window, Gtk.Dialog) and window.get_visible():
            widgets = list(visit(window))
            labels = [w.get_text() for w in widgets if isinstance(w, Gtk.Label)]
            if 'Ideia <teste>' in labels and not seen:
                assert 'Proposta' in labels and '1' in labels
                assert any('2026 · ' in text for text in labels)
                assert window.get_header_bar().get_show_close_button()
                next(w for w in widgets if isinstance(w, Gtk.Button)
                     and w.get_accessible().get_name() == 'Marcar como lido').clicked()
            if 'Nenhum aviso pendente.' in labels:
                assert 'Tudo em dia' in labels and 'Proposta' not in labels
                window.response(Gtk.ResponseType.CLOSE)
                return False
    return True
window = chat.ChatWindow(None)
window.new(True)
assert not window.service_button.get_sensitive()
window.new()
assert window.service_button.get_sensitive()
GLib.timeout_add(20, inspect)
with patch.object(chat, 'request', request):
    window.service_button.clicked()
assert seen == ['abc']
window.destroy()
"""], env=env, cwd=runtime, timeout=10, check=True)
                finally:
                    daemon.terminate()
