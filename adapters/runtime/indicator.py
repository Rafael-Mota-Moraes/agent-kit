#!/usr/bin/python3
"""Indicador do Cinnamon. Apenas consulta o estado local, sem abrir uma sessão."""

import json
import os
from datetime import datetime
from pathlib import Path
import subprocess
from threading import Thread

BINARY = Path(__file__).with_name("agent-kit")
ICONS = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "agent-kit/icons"
INTERVAL = 15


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


def main():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("XApp", "1.0")
    from gi.repository import GLib, Gtk, XApp

    GLib.set_prgname("agent-kit-indicator")
    app = Gtk.Application(application_id="org.agentkit.Indicator")

    class Indicator:
        def __init__(self):
            self.loading = False
            self.menu = Gtk.Menu()
            self.card = Gtk.Grid(column_spacing=24, row_spacing=6, margin=8)
            header = Gtk.MenuItem()
            header.add(self.card)
            self.menu.append(header)
            self.menu.append(Gtk.SeparatorMenuItem())
            refresh = Gtk.MenuItem(label="Atualizar agora")
            refresh.connect("activate", self.refresh)
            self.menu.append(refresh)
            hide = Gtk.MenuItem(label="Ocultar até o próximo login")
            hide.connect("activate", lambda *_: app.quit())
            self.menu.append(hide)
            self.menu.show_all()
            self.icon = XApp.StatusIcon()
            self.icon.set_name("agent-kit")
            self.icon.set_primary_menu(self.menu)
            self.icon.set_secondary_menu(self.menu)
            self.icon.set_visible(False)
            self.refresh()
            GLib.timeout_add_seconds(INTERVAL, self.refresh)

        def refresh(self, *_):
            if not Path(__file__).exists():
                app.quit()
                return False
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
            heading = Gtk.Label(xalign=0)
            heading.set_markup(f"<b>Agent Kit</b>   ·   {title}")
            self.card.attach(heading, 0, 0, 2, 1)
            rows.append(("Consulta", datetime.now().strftime("%H:%M:%S")))
            for i, (key, value) in enumerate(rows, 1):
                self.card.attach(Gtk.Label(label=key, xalign=0), 0, i, 1, 1)
                self.card.attach(Gtk.Label(label=value, xalign=1), 1, i, 1, 1)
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
