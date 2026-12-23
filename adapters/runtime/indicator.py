#!/usr/bin/python3
"""Indicador do Cinnamon para o serviço local e o AI Usage Bar."""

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


def request(session, op="hook", **fields):
    payload = dict(session=session, op=op, cwd="", **fields)
    raw = subprocess.check_output(
        [BINARY, "request"], input=json.dumps(payload).encode(),
        stderr=subprocess.DEVNULL, timeout=6,
    )
    return json.loads(raw)


def main():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    gi.require_version("XApp", "1.0")
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, XApp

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
        icons = {
            "OpenAI": "openai.svg",
            "Google": "antigravity.svg",
            "Antigravity": "antigravity.svg",
        }
        filename = icons.get(name)
        if filename:
            path = Path.home() / ".local/share/ai-usagebar/tray/icons" / filename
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

    def panel_button(run, name):
        item = styled(Gtk.Button(), name)

        def clicked(widget):
            widget.get_toplevel().hide()
            run()

        item.connect("clicked", clicked)
        return item

    def action(icon, title, run, trailing=None):
        item = panel_button(run, "action")
        box = Gtk.Box(spacing=11)
        box.add(symbol(icon))
        box.add(label(title))
        if trailing:
            box.pack_end(trailing, False, False, 0)
        item.add(box)
        return item

    def button(icon, title, action, name, show_text=False):
        widget = styled(Gtk.Button(), name)
        if show_text:
            row = Gtk.Box(spacing=10)
            row.add(symbol(icon))
            row.add(Gtk.Label(label=title))
            widget.add(row)
        else:
            widget.add(symbol(icon))
            widget.set_tooltip_text(title)
        widget.get_accessible().set_name(title)
        widget.connect("clicked", lambda *_: action())
        return widget

    def scroll(child):
        pane = Gtk.ScrolledWindow()
        pane.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        pane.add(child)
        return pane

    def service_notices():
        dialog = styled(Gtk.Dialog(title="Avisos do serviço", use_header_bar=True,
                                   default_width=630, default_height=520), "notices")
        bar = dialog.get_header_bar()
        bar.set_show_close_button(True)
        bar.set_decoration_layout(":close")
        bar.set_custom_title(Gtk.Box())
        heading = Gtk.Box(spacing=12)
        heading.add(styled(symbol("preferences-system-notifications"), "bell"))
        heading.add(label("Avisos do serviço", "notice-title"))
        count = label("", "notice-count")
        count.set_valign(Gtk.Align.CENTER)
        count.set_no_show_all(True)
        heading.add(count)
        bar.pack_start(heading)
        update = button("view-refresh", "Atualizar", lambda: refresh(), "refresh")
        bar.pack_end(update)

        content = dialog.get_content_area()
        content.set_border_width(0)
        items = styled(column(12), "notice-list")
        content.pack_start(scroll(items), True, True, 0)
        foot = styled(Gtk.Box(spacing=9), "notice-foot")
        foot.add(symbol("dialog-information"))
        tip = label("Marcar como lido preserva o registro na memória.", "note")
        tip.set_line_wrap(True)
        foot.pack_start(tip, True, True, 0)
        content.add(foot)
        foot.show_all()
        foot.set_no_show_all(True)
        kinds = {"proposal": "Proposta", "conflict": "Conflito", "goal": "Objetivo",
                 "reminder": "Lembrete", "intention": "Intenção", "interest": "Interesse",
                 "library": "Pesquisa"}

        def paragraph(text):
            widget = label(text, "notice-text")
            widget.set_line_wrap(True)
            widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            widget.set_max_width_chars(60)
            widget.set_selectable(True)
            return widget

        def message(title, detail, warning=False):
            section = column(9)
            section.set_valign(Gtk.Align.CENTER)
            section.set_halign(Gtk.Align.CENTER)
            image = symbol("dialog-warning") if warning else symbol("preferences-system-notifications")
            image.set_pixel_size(36)
            art = Gtk.Overlay()
            art.set_halign(Gtk.Align.CENTER)
            art.set_margin_bottom(8)
            art.add(styled(image, "notice-art"))
            if not warning:
                check = styled(symbol("object-select"), "notice-check")
                check.set_halign(Gtk.Align.END)
                check.set_valign(Gtk.Align.END)
                art.add_overlay(check)
            section.add(art)
            for text, name in ((title, "notice-title"), (detail, "intro")):
                line = label(text, name)
                line.set_xalign(0.5)
                line.set_justify(Gtk.Justification.CENTER)
                line.set_line_wrap(True)
                section.add(line)
            items.pack_start(section, True, True, 0)

        def card(record):
            row = styled(column(10), "notice-card")
            top = Gtk.Box(spacing=10)
            kind = record["kind"]
            tag = label(kinds.get(kind, "Aviso"), "notice-tag")
            if kind in kinds:
                styled(tag, kind)
            tag.set_valign(Gtk.Align.CENTER)
            top.add(tag)
            try:
                stamp = datetime.fromisoformat(record.get("at", "")).astimezone()
            except (TypeError, ValueError, OverflowError):
                pass
            else:
                top.add(label(stamp.strftime("%d/%m/%Y · %H:%M"), "notice-date"))
            read = button("object-select", "Marcar como lido",
                          lambda: refresh(record["id"]), "read-notice", True)
            top.pack_end(read, False, False, 0)
            row.add(top)
            row.add(paragraph(record["text"]))
            return row

        def render(status, notices, error):
            if not dialog.get_visible():
                return False
            for child in items.get_children():
                child.destroy()
            update.set_sensitive(True)
            count.set_text("5+" if len(notices) >= 5 else str(len(notices)))
            count.set_visible(bool(notices))
            foot.set_visible(bool(notices))
            if error:
                message("Não foi possível carregar os avisos", error, True)
            elif status.get("warning") or status.get("invalid"):
                detail = "Execute agent-kit doctor para verificar a instalação."
                if status.get("invalid"):
                    detail = f"Registros inválidos: {status['invalid']}. " + detail
                message("Alerta do serviço", detail, True)
            elif not notices:
                message("Tudo em dia", "Nenhum aviso pendente.")
            for record in notices:
                items.add(card(record))
            items.show_all()
            return False

        def load(key):
            session = "indicator-notices"
            try:
                status = request(session, "status")
                request(session, event="start")
                try:
                    if key:
                        request(session, "ack", id=key)
                    notices = request(session, "inbox") or []
                finally:
                    request(session, event="end")
            except (ValueError, OSError, subprocess.SubprocessError):
                GLib.idle_add(render, {}, [], "Confira se o serviço local está ativo.")
            else:
                GLib.idle_add(render, status, notices, "")

        def refresh(key=None):
            for child in items.get_children():
                child.destroy()
            update.set_sensitive(False)
            foot.hide()
            count.hide()
            spinner = Gtk.Spinner()
            spinner.set_size_request(32, 32)
            spinner.set_valign(Gtk.Align.CENTER)
            spinner.start()
            items.pack_start(spinner, True, True, 0)
            items.show_all()
            Thread(target=load, args=(key,), daemon=True).start()

        refresh()
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    class Indicator:
        def __init__(self):
            self.css_version = (ICONS / "indicator.css").stat().st_mtime_ns
            self.loading = False
            # Gtk.Menu captura o teclado no X11 e bloqueia os atalhos do Cinnamon.
            self.panel = styled(Gtk.Window(title="Agent Kit", decorated=False, resizable=False,
                                           skip_taskbar_hint=True, skip_pager_hint=True), "agent-kit")
            # O X11 precisa do canal alfa antes de criar a janela para compor os cantos.
            screen = self.panel.get_screen()
            visual = screen.get_rgba_visual()
            if visual is not None and screen.is_composited():
                self.panel.set_visual(visual)
                styled(self.panel, "rounded")
            self.panel.set_type_hint(Gdk.WindowTypeHint.UTILITY)
            self.panel.set_keep_above(True)
            self.panel.connect("delete-event", lambda window, *_: window.hide_on_delete())
            self.panel.connect("key-press-event", self.key_press)
            self.menu = column(0)
            self.panel.add(self.menu)
            self.card = styled(column(14), "summary")
            self.card.set_size_request(338, -1)
            self.header = panel_button(self.open_notices, "alerts")
            self.header.get_accessible().set_name("Ver avisos do serviço")
            self.header.add(self.card)
            self.menu.add(self.header)
            self.usage = None
            self.usage_card = column(13)
            dashboard = panel_button(lambda: self.usage_action("dashboard"), "usage")
            dashboard.add(self.usage_card)
            terminal = action("utilities-terminal", "Abrir consumo no terminal",
                              lambda: self.usage_action("tui"))
            self.usage_items = (dashboard, terminal)
            for item in self.usage_items:
                self.menu.add(item)
            self.timestamp = label("", "faint")
            self.menu.add(action("view-refresh", "Atualizar agora", self.refresh_all, self.timestamp))
            self.menu.add(styled(Gtk.Separator(), "rule"))
            self.menu.add(action("view-conceal", "Ocultar até o próximo login", app.quit))
            self.menu.add(action("window-close", "Fechar painel", self.panel.hide))
            self.menu.show_all()
            for item in self.usage_items:
                item.set_no_show_all(True)
            self.usage_gone()
            Gio.bus_watch_name(Gio.BusType.SESSION, USAGE_BUS, Gio.BusNameWatcherFlags.NONE,
                               self.usage_ready, self.usage_gone)
            self.icon = XApp.StatusIcon()
            self.icon.set_name("agent-kit")
            self.icon.connect("button-release-event", self.toggle)
            self.icon.set_visible(False)
            self.refresh()
            GLib.timeout_add_seconds(INTERVAL, self.refresh)

        def toggle(self, icon, x, y, button, timestamp, side):
            if button not in (1, 3):
                return False
            if self.panel.get_visible():
                self.panel.hide()
                return True
            area = self.panel.get_display().get_monitor_at_point(x, y).get_workarea()
            size = self.panel.get_preferred_size()[1]
            if side == Gtk.PositionType.BOTTOM:
                y -= size.height
            elif side == Gtk.PositionType.RIGHT:
                x -= size.width
            x = max(area.x, min(x, area.x + area.width - size.width))
            y = max(area.y, min(y, area.y + area.height - size.height))
            self.panel.move(x, y)
            self.panel.present_with_time(timestamp)
            return True

        def key_press(self, window, event):
            if event.keyval == Gdk.KEY_Escape:
                window.hide()
                return True
            return False

        def open_notices(self):
            self.header.set_sensitive(False)
            try:
                service_notices()
            finally:
                self.header.set_sensitive(True)
                self.refresh()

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
            self.card.add(line(label("Ver avisos do serviço", "link"), styled(symbol("go-next"), "link")))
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
