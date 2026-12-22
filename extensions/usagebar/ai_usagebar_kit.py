"""Integra o painel do Cinnamon ao indicador do Agent Kit."""

import os
from pathlib import Path

from tray_model import plain_name


def usage_rows(entries):
    """Só nomes de provedores e medições. O restante fica no painel original."""
    from tray_model import entry_vendor, summary_metric

    rows = []
    for entry in entries:
        vendor = entry_vendor(entry).split("@", 1)[0]
        name = "OpenAI" if vendor == "openai" else plain_name(vendor, 20).capitalize()
        metric = summary_metric(entry) or {}
        pct = metric.get("percent")
        if type(pct) in (int, float) and 0 <= pct <= 100:
            value = f"{pct:g}% usado"
        else:
            continue
        if entry.get("stale"):
            value += " · anterior"
        rows.append((name, value))
    return rows[:5]


def dashboard_position(area, width, height, previous=None):
    """Dentro da área útil, inclusive em telas à esquerda do monitor principal."""
    right = area.x + area.width - width
    bottom = area.y + area.height - height
    x, y = previous if previous is not None else (right - 16, bottom - 16)
    return max(area.x, min(x, right)), max(area.y, min(y, bottom))


def share_usage(app):
    """O painel continua dono da coleta, da janela e dos atalhos originais."""
    from gi.repository import Gio, GLib
    from tray_model import dashboard_entries

    data = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    path = data / "agent-kit/icons/indicator.css"
    if path.is_file():
        from gi.repository import Gtk

        style = Gtk.CssProvider()
        style.load_from_path(str(path))
        app.window.get_style_context().add_class("kit-usage")
        Gtk.StyleContext.add_provider_for_screen(
            app.window.get_screen(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
        )

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    actions = Gio.SimpleActionGroup()
    dashboard = Gio.SimpleAction.new_stateful("dashboard", None, GLib.Variant("a(ss)", []))
    dashboard.connect("activate", lambda *_: app.show_window())
    actions.add_action(dashboard)

    def attach():
        app.xapp_icon.set_visible(False)

    for key, handler in (("attach", attach), ("refresh", app.trigger_refresh), ("tui", app.launch_tui)):
        action = Gio.SimpleAction.new(key, None)
        action.connect("activate", lambda *_, run=handler: run())
        actions.add_action(action)

    Gio.bus_watch_name_on_connection(
        bus, "org.agentkit.Indicator", Gio.BusNameWatcherFlags.NONE, None,
        lambda *_: app.xapp_icon.set_visible(True),
    )
    bus.export_action_group("/org/agentkit/UsageBar", actions)
    Gio.bus_own_name_on_connection(bus, "org.agentkit.UsageBar", Gio.BusNameOwnerFlags.NONE)

    def publish(data):
        rows = usage_rows(dashboard_entries(data))
        dashboard.set_state(GLib.Variant("a(ss)", rows or [("Uso", "Sem métricas disponíveis")]))

    return publish
