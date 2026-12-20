#!/usr/bin/python3
"""Indicador do Cinnamon. O chat abre sob demanda em uma janela própria."""

import json
import os
import re
from datetime import datetime
from pathlib import Path
import subprocess
from threading import Thread

BINARY = Path(__file__).with_name("agent-kit")
ICONS = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "agent-kit/icons"
INTERVAL = 15
USAGE_BUS = "org.agentkit.UsageBar"
USAGE_PATH = "/org/agentkit/UsageBar"


def snapshot():
    try:
        raw = subprocess.check_output([BINARY, "status"], timeout=4, stderr=subprocess.DEVNULL)
        data = json.loads(raw)
        counts = ("records", "active", "pending", "notices", "invalid", "last_backup")
        if isinstance(data, dict) and all(type(data.get(k)) is int and data[k] >= 0 for k in counts):
            return data
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return None


def summary(data):
    """Somente contagens e estados públicos. Avisos brutos podem conter caminhos."""
    if data is None:
        return "offline", "Sem resposta", [("Serviço local", "Indisponível")]
    if data.get("warning") or data["invalid"] or data["notices"]:
        icon, title = "attention", "Atenção"
    elif data.get("busy"):
        icon, title = "busy", "Processando"
    else:
        icon, title = "ready", "Disponível"

    rows = [
        ("Serviço local", "Processando" if data.get("busy") else "Ativo"),
        ("Sessões ativas", str(data["active"])),
        ("Tarefas na fila", str(data["pending"])),
        ("Registros no palácio", f'{data["records"]:,}'.replace(",", ".")),
    ]
    if data["last_backup"]:
        stamp = datetime.fromtimestamp(data["last_backup"])
        rows.append(("Último backup", stamp.strftime("%d/%m às %H:%M")))
    if data["invalid"]:
        rows.append(("Registros inválidos", str(data["invalid"])))
    if data.get("warning"):
        rows.append(("Alerta do serviço", "Verificar"))
    if data["notices"]:
        rows.append(("Avisos", "5+" if data["notices"] >= 5 else str(data["notices"])))
    return icon, title, rows


def percentage(value):
    match = re.fullmatch(r"(\d+(?:[.,]\d+)?)% usado(?: · anterior)?", value)
    if match:
        number = float(match[1].replace(",", "."))
        if 0 <= number <= 100:
            return number / 100
    return None


def main():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    gi.require_version("XApp", "1.0")
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, XApp

    GLib.set_prgname("agent-kit-indicator")
    app = Gtk.Application(application_id="org.agentkit.Indicator")

    css = Gtk.CssProvider()
    css.load_from_path(str(ICONS / "indicator.css"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    def styled(widget, *classes):
        for name in classes:
            widget.get_style_context().add_class(name)
        return widget

    def label(text, *classes, center=False):
        return styled(Gtk.Label(label=text, xalign=0.5 if center else 0), *classes)

    def column(spacing):
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)

    def line(left, right):
        row = Gtk.Box(spacing=16)
        row.pack_start(left, False, False, 0)
        row.pack_end(right, False, False, 0)
        return row

    def symbol(name):
        return Gtk.Image.new_from_icon_name(name + "-symbolic", Gtk.IconSize.MENU)

    def brand(name):
        asset = {"OpenAI": "openai", "OpenCode": "opencode"}.get(name)
        if asset:
            path = Path.home() / ".local/share/ai-usagebar/tray/icons" / f"{asset}.svg"
            try:
                svg = path.read_bytes().replace(b"#ffffff", b"#dfd2fa")
                loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
                loader.set_size(17, 17)
                loader.write(svg)
                loader.close()
                return Gtk.Image.new_from_pixbuf(loader.get_pixbuf())
            except (OSError, GLib.Error):
                pass
        return styled(symbol("applications-science"), "link")

    def action(icon, title, run, trailing=None):
        item = styled(Gtk.MenuItem(), "action")
        box = Gtk.Box(spacing=11)
        box.add(symbol(icon))
        box.add(label(title))
        if trailing:
            box.pack_end(trailing, False, False, 0)
        item.add(box)
        item.connect("activate", lambda *_: run())
        return item

    class Indicator:
        def __init__(self):
            self.css_version = (ICONS / "indicator.css").stat().st_mtime_ns
            self.loading = False
            self.menu = styled(Gtk.Menu(), "agent-kit")
            self.menu.set_reserve_toggle_size(False)
            self.card = styled(column(14), "summary")
            self.card.set_size_request(338, -1)
            header = Gtk.MenuItem(sensitive=False)
            header.add(self.card)
            self.menu.append(header)
            chat = action("chat-message-new", "Conversar com o agente", self.open_chat,
                          symbol("go-next"))
            self.menu.append(styled(chat, "chat-link"))
            self.menu.append(action("face-smile", "Avatar flutuante",
                                    lambda: self.open_chat("--vtuber")))
            self.usage = None
            self.usage_card = column(13)
            dashboard = styled(Gtk.MenuItem(), "usage")
            dashboard.add(self.usage_card)
            dashboard.connect("activate", lambda *_: self.usage_action("dashboard"))
            terminal = action("utilities-terminal", "Abrir consumo no terminal",
                              lambda: self.usage_action("tui"))
            self.usage_items = (dashboard, terminal)
            for item in self.usage_items:
                self.menu.append(item)
            self.timestamp = label("", "faint")
            self.menu.append(action("view-refresh", "Atualizar agora", self.refresh_all, self.timestamp))
            self.menu.append(styled(Gtk.SeparatorMenuItem(), "rule"))
            self.menu.append(action("view-conceal", "Ocultar até o próximo login", app.quit))
            self.menu.show_all()
            for item in self.usage_items:
                item.set_no_show_all(True)
            self.usage_gone()
            Gio.bus_watch_name(Gio.BusType.SESSION, USAGE_BUS, Gio.BusNameWatcherFlags.NONE,
                               self.usage_ready, self.usage_gone)
            self.icon = XApp.StatusIcon()
            self.icon.set_name("agent-kit")
            self.icon.set_primary_menu(self.menu)
            self.icon.set_secondary_menu(self.menu)
            self.icon.set_visible(False)
            self.refresh()
            GLib.timeout_add_seconds(INTERVAL, self.refresh)

        def open_chat(self, *options):
            GLib.spawn_async(["/usr/bin/python3", "-B", str(ICONS.parent / "chat/improvements.py"),
                              *options])

        def usage_gone(self, *_):
            self.usage = None
            for item in self.usage_items:
                item.hide()

        def usage_ready(self, bus, name, owner):
            self.usage = Gio.DBusActionGroup.get(bus, owner, USAGE_PATH)
            self.usage.connect("action-added::dashboard", self.usage_added)
            self.usage.connect("action-state-changed::dashboard", self.render_usage)
            if self.usage.has_action("dashboard"):
                self.usage_added(self.usage, "dashboard")

        def usage_added(self, group, name):
            if group is self.usage:
                self.render_usage(group, name, group.get_action_state(name))
                self.usage_action("attach")

        def usage_action(self, name):
            if self.usage:
                self.usage.activate_action(name, None)

        def render_usage(self, group, name, state):
            if group is not self.usage:
                return
            for child in self.usage_card.get_children():
                self.usage_card.remove(child)
            link = Gtk.Box(spacing=5)
            link.add(label("Abrir painel", "link"))
            link.add(styled(symbol("go-next"), "link"))
            self.usage_card.add(line(label("AI Usage Bar", "section"), link))
            rows = state.unpack()
            if not rows:
                self.usage_card.add(label("Carregando…", "caption"))
            for provider, value in rows:
                block = column(8)
                identity = Gtk.Box(spacing=8)
                if provider != "Uso":
                    identity.add(brand(provider))
                identity.add(label(provider))
                block.add(line(identity, label(value, "value")))
                fraction = percentage(value)
                if fraction is not None:
                    block.add(Gtk.ProgressBar(fraction=fraction))
                self.usage_card.add(block)
            self.usage_card.show_all()
            for item in self.usage_items:
                item.show()

        def refresh_all(self, *_):
            self.refresh()
            self.usage_action("refresh")

        def refresh(self, *_):
            if not Path(__file__).exists():
                app.quit()
                return False
            sheet = ICONS / "indicator.css"
            if sheet.exists() and sheet.stat().st_mtime_ns != self.css_version:
                css.load_from_path(str(sheet))
                self.css_version = sheet.stat().st_mtime_ns
            if not self.loading:
                self.loading = True
                Thread(target=lambda: GLib.idle_add(self.render, snapshot()), daemon=True).start()
            return True

        def render(self, data):
            self.loading = False
            state, title, rows = summary(data)
            path = str(ICONS / f"agent-kit-{state}.svg")
            self.icon.set_icon_name(path)
            self.icon.set_tooltip_text(f"Agent Kit · {title}\nClique para ver detalhes")
            self.icon.set_visible(True)
            for child in self.card.get_children():
                self.card.remove(child)
            identity = Gtk.Box(spacing=10)
            image = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 40, 40, True)
            identity.add(Gtk.Image.new_from_pixbuf(image))
            identity.add(label("Agent Kit", "title"))
            badge = label("●  " + title, "state", state)
            badge.set_valign(Gtk.Align.CENTER)
            self.card.add(line(identity, badge))
            if data:
                metrics = styled(Gtk.Box(homogeneous=True), "metrics")
                for caption, (_, value) in zip(("Sessões", "Na fila", "Registros"), rows[1:4]):
                    stat = styled(column(2), "metric")
                    stat.add(label(value, "number", center=True))
                    stat.add(label(caption, "caption", center=True))
                    metrics.add(stat)
                self.card.add(metrics)
                details = rows[4:]
                if state == "attention" and data.get("busy"):
                    details.append(rows[0])
            else:
                details = rows
            if details:
                info = column(6)
                for key, value in details:
                    kind = "caption" if key == "Último backup" else "notice"
                    info.add(line(label(key, kind), label(value, kind)))
                self.card.add(info)
            self.timestamp.set_text(datetime.now().strftime("%H:%M:%S"))
            self.card.show_all()
            return False

    def activate(application):
        if not hasattr(application, "indicator"):
            application.hold()
            application.indicator = Indicator()
        else:
            application.indicator.refresh()

    app.connect("activate", activate)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
