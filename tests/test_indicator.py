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
    @classmethod
    def setUpClass(cls):
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            cls.gi = None
        else:
            cls.gi = (Gio, GLib)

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
            {"id": "antigravity", "metric": {"percent": 2.3}},
            {"id": "other", "metric": {"percent": 25}},
            {"id": "other", "metric": {"value": "privado"}, "error": "privado"},
            {"id": "offline", "error": "privado"},
        ]
        self.assertEqual(self.usage["usage_rows"](entries), [
            ("OpenAI", "0% usado · anterior"), ("Google", "2.3% usado"), ("Other", "25% usado")
        ])

    def test_antigravity_entry_and_merge(self):
        from datetime import datetime, timezone

        now = datetime(2026, 12, 23, 17, 15, 0, tzinfo=timezone.utc)
        payload = {
            "status": "SUCCESS",
            "command": {"name": "usage", "data": {"groups": [
                {"name": "Gemini Models", "buckets": [
                    {"window": "weekly", "remaining_fraction": 0.986, "reset_time": "2026-12-30T17:15:00Z"},
                    {"window": "5h", "remaining_fraction": 0.977, "reset_time": "2026-12-23T22:15:00Z"},
                    {"window": "bad", "remaining_fraction": True},
                ]},
                {"name": "Claude and GPT models", "buckets": [
                    {"window": "weekly", "remaining_fraction": 1},
                    {"window": "5h", "remaining_fraction": 0.5},
                ]},
            ]}},
        }
        entry = self.usage["antigravity_entry"](payload, now=now)
        self.assertEqual(entry["id"], "antigravity")
        self.assertEqual(entry["display_name"], "Google (Antigravity)")
        self.assertEqual([m["label"] for m in entry["metrics"]], [
            "Gemini 5h", "Gemini weekly", "Claude/GPT 5h", "Claude/GPT weekly"
        ])
        self.assertEqual(entry["metrics"][0]["percent"], 2.3)
        self.assertEqual(entry["metrics"][0]["window_secs"], 18000)
        self.assertEqual(entry["metrics"][0]["detail"], "Resets in 5h 0m")
        self.assertNotIn("group", entry["metrics"][0])
        self.assertEqual(entry["metrics"][1]["percent"], 1.4)
        self.assertEqual(entry["metrics"][1]["window_secs"], 604800)
        self.assertEqual(entry["metrics"][1]["detail"], "Resets in 7d 0h")
        self.assertEqual(entry["metrics"][2]["group"], "Claude and GPT models")
        self.assertIsNone(self.usage["antigravity_entry"]({"status": "ERROR"}))
        self.assertIsNone(self.usage["antigravity_entry"]({"status": "SUCCESS", "command": {"data": {"groups": []}}}))

        merged = self.usage["merge_entries"]({"entries": [{"id": "openai", "status": "ready"}]}, entry)
        self.assertEqual([e["id"] for e in merged["entries"]], ["openai", "antigravity"])
        native = {"id": "antigravity", "status": "ready", "metrics": []}
        self.assertIs(self.usage["merge_entries"]({"entries": [native]}, entry)["entries"][0], native)
        errored = {"id": "antigravity", "status": "error"}
        self.assertIs(self.usage["merge_entries"]({"entries": [errored]}, entry)["entries"][0], entry)

    def test_fetch_antigravity_handles_missing_and_invalid(self):
        self.assertIsNone(self.usage["fetch_antigravity"](binary=""))
        payload = json.dumps({
            "status": "SUCCESS",
            "command": {"data": {"groups": [
                {"name": "Gemini Models", "buckets": [{"window": "5h", "remaining_fraction": 0.75}]}
            ]}},
        })
        ok = SimpleNamespace(returncode=0, stdout=payload)
        bad = SimpleNamespace(returncode=1, stdout="")
        with patch.object(subprocess, "run", side_effect=[ok, bad, OSError()]):
            entry = self.usage["fetch_antigravity"](binary="/fake/agy")
            self.assertEqual(entry["metrics"][0]["percent"], 25.0)
            self.assertIsNone(self.usage["fetch_antigravity"](binary="/fake/agy"))
            self.assertIsNone(self.usage["fetch_antigravity"](binary="/fake/agy"))

    def test_share_usage_wraps_receive_without_recursion(self):
        if self.gi is None:
            self.skipTest("PyGObject ausente")
        Gio, GLib = self.gi

        seen = []

        class FakeTray:
            def __init__(self):
                self.window = Mock()
                self.xapp_icon = Mock()
                self.indicator = None
                self.status_icon = None
                self.latest_data = {}
                self.publish = None

            def show_window(self):
                pass

            def trigger_refresh(self):
                pass

            def launch_tui(self):
                pass

            def update_menu_summary(self, data):
                seen.append(("menu", [e["id"] for e in data["entries"]]))

            def _on_data_received(self, data):
                self.latest_data = data
                self.window.render_data(data)
                if self.publish:
                    self.publish(data)
                seen.append(("receive", [e["id"] for e in data["entries"]]))
                return False

        tray = FakeTray()
        bus = Mock()
        extra = {"id": "antigravity", "brand": "antigravity", "status": "ready", "metric": {"percent": 12}}
        scheduled = []

        class SyncThread:
            def __init__(self, target, daemon=True):
                self.target = target

            def start(self):
                self.target()

        with (
            patch.object(Path, "is_file", return_value=False),
            patch.object(Gio, "bus_get_sync", return_value=bus),
            patch.object(Gio, "bus_own_name_on_connection"),
            patch.object(Gio, "bus_watch_name_on_connection"),
            patch.object(GLib, "idle_add", side_effect=lambda fn, *args: scheduled.append((fn, args))),
            patch.dict(self.usage["share_usage"].__globals__, fetch_antigravity=lambda: extra),
            patch.object(self.usage["share_usage"].__globals__["threading"], "Thread", SyncThread),
        ):
            tray.publish = self.usage["share_usage"](tray)
            tray._on_data_received({"entries": [{"id": "openai", "status": "ready", "metric": {"percent": 40}}]})
            for fn, args in scheduled:
                fn(*args)

        path, actions = bus.export_action_group.call_args.args
        self.assertEqual(path, indicator.USAGE_PATH)
        self.assertEqual(seen[0], ("receive", ["openai"]))
        self.assertEqual(seen[1], ("menu", ["openai", "antigravity"]))
        self.assertEqual(actions.get_action_state("dashboard").unpack(), [
            ("OpenAI", "40% usado"), ("Google", "12% usado")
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
        if self.gi is None:
            self.skipTest("PyGObject ausente")
        for backend in ("xapp_icon", "status_icon"):
            with self.subTest(backend=backend):
                self.check_share_actions(backend)

    def check_share_actions(self, backend):
        Gio, _ = self.gi
        tray = Mock(xapp_icon=None, status_icon=None)
        icon = Mock()
        setattr(tray, backend, icon)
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
        icon.set_visible.assert_called_once_with(False)
        watch.call_args.args[-1]()
        icon.set_visible.assert_called_with(True)

    def test_no_share_without_compatible_icon(self):
        tray = Mock(xapp_icon=None, status_icon=None)
        self.assertIsNone(self.usage["share_usage"](tray))

    def test_standalone_tray_without_session_bus(self):
        if self.gi is None:
            self.skipTest("PyGObject ausente")
        Gio, GLib = self.gi
        tray = Mock(xapp_icon=None)
        with patch.object(Gio, "bus_get_sync", side_effect=GLib.Error("offline")):
            self.assertIsNone(self.usage["share_usage"](tray))
        tray.status_icon.set_visible.assert_not_called()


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
import indicator, gi
gi.require_version('Gtk', '3.0')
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
    labels = [w.get_text() for w in visit(tray.menu) if isinstance(w, Gtk.Label)]
    assert "Conversar com o agente" not in labels and "Avatar flutuante" not in labels
    GLib.timeout_add(20, inspect)
    tray.header.clicked()
    assert not tray.panel.get_visible()
    assert seen == ['abc']
    return 0

seen = []
def request(session, op='hook', **kw):
    if op == 'status':
        return data
    if op == 'inbox':
        return None if seen else [dict(id='abc', kind='reminder', text='Ideia <teste>',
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
                assert 'Lembrete' in labels and '1' in labels
                assert any('2026 · ' in text for text in labels)
                assert window.get_header_bar().get_show_close_button()
                next(w for w in widgets if isinstance(w, Gtk.Button)
                     and w.get_accessible().get_name() == 'Marcar como lido').clicked()
            if 'Nenhum aviso pendente.' in labels:
                assert 'Tudo em dia' in labels and 'Lembrete' not in labels
                window.response(Gtk.ResponseType.CLOSE)
                return False
    return True
icon = Mock()
with (
    patch.object(XApp, 'StatusIcon', return_value=icon),
    patch.object(Gtk.Application, 'run', run),
    patch.object(indicator, 'snapshot', return_value=data),
    patch.object(indicator, 'request', request),
):
    indicator.main()
"""], env=env, cwd=runtime, timeout=10, check=True)
                finally:
                    daemon.terminate()
