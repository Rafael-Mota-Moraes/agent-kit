#!/usr/bin/python3
"""Janela de conversa do indicador do Cinnamon."""

from contextlib import closing
from datetime import datetime
from pathlib import Path
import socket
import sqlite3
import subprocess
import improvements as upgrades
import background
import workshop
import sys
from threading import Event, Thread
from time import monotonic, strftime
from uuid import uuid4

import gi
import desktop
import openai_voice as voice

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango
from avatar import Meter
from microphone import MicrophoneError, Recording
from vtuber import VTuber
from chat import ChatError, DATA, History, LIMIT, PrivateRequested, Reply, Speech, action, improvement_draft, request
from chat import diagnostics, conversation, continuation_draft, goals, insights, capabilities, maintenance, observe
from chat import Inbox, autonomy_panel, learning_monitor, suggests_improvement

ROBOT = str(DATA / "icons/agent-kit-ready.svg")


def style(widget, name):
    widget.get_style_context().add_class(name)
    return widget


def bind_composer_focus(editor, composer):
    # O GTK 3 não propaga o foco do editor para a caixa externa.
    context = composer.get_style_context()

    def update(*_):
        if editor.has_focus():
            context.add_class("focused")
        else:
            context.remove_class("focused")

    editor.connect("notify::has-focus", update)
    update()


def column(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


def label(text, name):
    return style(Gtk.Label(label=text, xalign=0), name)


def icon(name):
    return Gtk.Image.new_from_icon_name(name + "-symbolic", Gtk.IconSize.BUTTON)


def robot(size):
    return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(ROBOT, size, size, True))


def button(symbol, title, action, name, show_text=False):
    widget = style(Gtk.Button(), name)
    if show_text:
        row = Gtk.Box(spacing=10)
        row.add(icon(symbol))
        row.add(Gtk.Label(label=title))
        widget.add(row)
    else:
        widget.add(icon(symbol))
        widget.set_tooltip_text(title)
    widget.get_accessible().set_name(title)
    widget.connect("clicked", lambda *_: action())
    return widget


def scroll(child):
    pane = Gtk.ScrolledWindow()
    pane.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    pane.add(child)
    return pane


def service_notices(parent=None):
    """Avisos globais do Kit, separados do histórico e das notificações do chat."""
    dialog = style(Gtk.Dialog(title="Avisos do serviço", transient_for=parent, modal=bool(parent),
                              destroy_with_parent=True, use_header_bar=True,
                              default_width=630, default_height=520), "kit-chat")
    style(dialog, "notices")
    bar = dialog.get_header_bar()
    bar.set_show_close_button(True)
    bar.set_decoration_layout(":close")
    bar.set_custom_title(Gtk.Box())
    heading = Gtk.Box(spacing=12)
    heading.add(style(icon("preferences-system-notifications"), "bell"))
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
    items = style(column(12), "notice-list")
    content.pack_start(scroll(items), True, True, 0)
    foot = style(Gtk.Box(spacing=9), "notice-foot")
    foot.add(icon("dialog-information"))
    tip = label("Marcar como lido preserva o registro e não aprova propostas.", "note")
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
        image = icon("dialog-warning") if warning else robot(64)
        image.set_pixel_size(36)
        art = Gtk.Overlay()
        art.set_halign(Gtk.Align.CENTER)
        art.set_margin_bottom(8)
        art.add(style(image, "notice-art"))
        if not warning:
            check = style(icon("object-select"), "notice-check")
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
        row = style(column(10), "notice-card")
        top = Gtk.Box(spacing=10)
        kind = record["kind"]
        tag = label(kinds.get(kind, "Aviso"), "notice-tag")
        if kind in kinds:
            style(tag, kind)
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
        except ChatError as exc:
            GLib.idle_add(render, {}, [], str(exc))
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


class ImprovementLog(Gtk.Expander):
    """Eventos locais da execução. Não entram no texto enviado ao modelo."""

    def __init__(self, saved=None):
        super().__init__(label="Log da implementação")
        self.entries = saved or ""
        self.view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
                                 wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=12, right_margin=12,
                                 top_margin=8, bottom_margin=8, pixels_below_lines=4)
        style(self.view, "diff")
        self.view.get_buffer().set_text(self.entries)
        pane = scroll(self.view)
        pane.set_min_content_height(134)
        pane.set_max_content_height(170)
        pane.set_propagate_natural_height(True)
        self.add(pane)
        if saved is None:
            self.set_expanded(True)
            self.started = monotonic()
            self.tick()
            timer = GLib.timeout_add_seconds(1, self.tick)
            self.connect("destroy", lambda *_: GLib.source_remove(timer))

    def tick(self):
        minutes, seconds = divmod(int(monotonic() - self.started), 60)
        self.set_label(f"Log da implementação  ·  {minutes:02d}:{seconds:02d}")
        return True

    def record(self, text):
        line = strftime("%H:%M:%S") + "   " + text
        self.entries += ("\n" if self.entries else "") + line
        buf = self.view.get_buffer()
        buf.set_text(self.entries)
        buf.place_cursor(buf.get_end_iter())
        self.view.scroll_mark_onscreen(buf.get_insert())


class ChatWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Agent Kit", default_width=970, default_height=690)
        self.set_icon_from_file(ROBOT)
        self.set_position(Gtk.WindowPosition.CENTER)
        style(self, "kit-chat")
        self.worker = None
        self.history = History(DATA / "conversations")
        self.window_lock = background.window_lock(DATA / "conversations")
        self.job = None
        self.speech = None
        self.recording = None
        self.connect("key-press-event", self.shortcut)
        self.connect("window-state-event", self.window_state)
        self.voice = voice.Settings(DATA / "voice.json")
        self.installing = False
        self.connect("delete-event", lambda *_: self.installing)
        self.connect("destroy", self.closed)
        title = Gtk.HeaderBar(show_close_button=True)
        brand = Gtk.Box(spacing=9)
        brand.add(robot(28))
        brand.add(label("Agent Kit", "brand"))
        title.set_custom_title(brand)
        self.set_titlebar(title)
        layout = Gtk.Box()
        self.add(layout)

        side = style(column(8), "sidebar")
        side.set_size_request(234, -1)
        layout.add(side)
        self.navigation = column(6)
        self.navigation.add(button("list-add", "Nova conversa", self.new, "primary", True))
        self.navigation.add(button("changes-prevent", "Conversa privada",
                                   lambda: self.new(True), "secondary", True))
        side.add(self.navigation)
        side.add(label("Recentes", "section"))
        self.listing = column(3)
        side.pack_start(scroll(self.listing), True, True, 0)
        self.service_button = button("dialog-information", "Avisos do serviço",
                                     lambda: service_notices(self), "secondary", True)
        side.add(self.service_button)
        self.avatar_menu = button("face-smile", "Avatar flutuante",
                                  lambda: self.vtuber.configure(), "secondary", True)
        side.add(self.avatar_menu)
        self.voice_menu = button("audio-volume-high", "Voz", self.configure_voice, "secondary", True)
        side.add(self.voice_menu)
        side.add(label("Codex  ·  Chat pessoal", "source"))

        main = column()
        layout.pack_start(main, True, True, 0)
        top = style(Gtk.Box(spacing=8), "topic")
        self.title_label = label("", "subject")
        self.title_label.set_ellipsize(Pango.EllipsizeMode.END)
        top.pack_start(self.title_label, True, True, 0)
        self.inbox = Inbox()
        self.inbox_dialog = None
        self.inbox_scope = str(uuid4())
        self.inbox_button = button("mail-unread", "Caixa de entrada (0)", self.show_inbox,
                                   "secondary", True)
        top.add(self.inbox_button)
        self.delete = button("user-trash", "Excluir do histórico", self.forget, "quiet")
        top.add(self.delete)
        main.add(top)
        self.messages = style(column(20), "messages")
        self.feed = scroll(self.messages)
        main.pack_start(self.feed, True, True, 0)

        self.status = style(Gtk.Box(spacing=9), "status")
        self.spinner = Gtk.Spinner()
        self.status.add(self.spinner)
        self.notice = label("", "muted")
        self.notice.set_line_wrap(True)
        self.status.pack_start(self.notice, True, True, 0)
        self.level = style(Gtk.ProgressBar(), "mic-level")
        self.level.set_valign(Gtk.Align.CENTER)
        self.level.set_size_request(100, -1)
        self.discard = button("edit-delete", "Descartar", self.discard_voice, "quiet", True)
        for widget in (self.level, self.discard):
            self.status.add(widget)
        main.add(self.status)
        composer = style(Gtk.Box(spacing=8), "composer")
        self.actions = button("list-add", "Ações do agente", self.choose_action, "mic")
        self.actions.set_valign(Gtk.Align.CENTER)
        composer.add(self.actions)
        self.editor = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False)
        bind_composer_focus(self.editor, composer)
        self.editor.set_pixels_below_lines(4)
        self.editor.set_input_hints(Gtk.InputHints.NO_SPELLCHECK)
        self.editor.connect("key-press-event", self.key)
        self.buffer = self.editor.get_buffer()
        self.buffer.connect("changed", self.changed)
        self.editor.get_accessible().set_name("Mensagem")
        self.placeholder = label("Escreva uma mensagem…", "placeholder")
        self.placeholder.set_valign(Gtk.Align.START)
        overlay = Gtk.Overlay()
        pane = scroll(self.editor)
        pane.set_min_content_height(47)
        pane.set_max_content_height(145)
        pane.set_propagate_natural_height(True)
        overlay.add(pane)
        overlay.add_overlay(self.placeholder)
        overlay.set_overlay_pass_through(self.placeholder, True)
        composer.pack_start(overlay, True, True, 0)
        self.mic = button("audio-input-microphone", "Falar pelo microfone (Ctrl+M)",
                          self.toggle_mic, "mic")
        self.review = button("media-playback-stop", "Revisar", self.toggle_mic, "record", True)
        self.send = button("go-up", "Enviar mensagem", self.submit, "send")
        self.stop = button("media-playback-stop", "Parar resposta", self.cancel, "send")
        for control in (self.mic, self.review, self.send, self.stop):
            control.set_valign(Gtk.Align.CENTER)
            composer.add(control)
        main.add(composer)
        self.hint = label("", "hint")
        self.hint.set_xalign(0.5)
        main.add(self.hint)
        self.show_all()
        self.vtuber = None
        self.new()
        self.vtuber = VTuber(self, DATA / ".vtuber/profile.json")
        self.connect("notify::is-active", self.focus_changed)

        self.timer = GLib.timeout_add_seconds(60, self.schedule)

    def closed(self, *_):
        self.withdraw_inbox()
        GLib.source_remove(self.timer)
        if self.worker:
            self.worker.cancel()
            self.worker = None
        if self.recording:
            self.recording.cancel()
            self.recording = None
        self.stop_speech()
        self.vtuber.close()
        if self.job:
            self.job.cancel()
            self.job = None
        self.history.db.close()
        self.window_lock.close()

    def changed(self, *_):
        self.placeholder.set_visible(not self.buffer.get_char_count())
        self.send.set_sensitive(bool(self.text()))
        if not self.job and not self.recording and not self.private:
            self.hint.set_text({
                "foto": "Descreva a imagem  ·  A geração usa sua cota do Codex",
                "melhorar": "Codex via ChatGPT  ·  Até duas tentativas em cópia isolada  ·  Você aprova antes de instalar",
                "aprender": "Salva a preferência na memória compartilhada do agente",
            }.get(action(self.text()), "Enter para enviar  ·  Shift + Enter para pular linha"))

    def text(self):
        return self.buffer.get_text(*self.buffer.get_bounds(), False).strip()

    def shortcut(self, _, event):
        if event.keyval == Gdk.KEY_Escape and self.recording:
            self.discard_voice()
            return True
        if event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval in (Gdk.KEY_m, Gdk.KEY_M):
            self.toggle_mic()
            return True
        return False

    def window_state(self, _, event):
        if self.recording and event.changed_mask & event.new_window_state & Gdk.WindowState.ICONIFIED:
            self.discard_voice()

    def focus_changed(self, *_):
        if self.is_active() and self.vtuber.overlay:
            self.vtuber.overlay.message.hide()

    def update_avatar(self, unread=False):
        if self.vtuber and self.vtuber.overlay:
            self.vtuber.overlay.update_controls(unread)

    def key(self, _, event):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not event.state & Gdk.ModifierType.SHIFT_MASK:
            self.submit()
            return True
        return False

    def new(self, private=False):
        self.open_session("chat-" + uuid4().hex, private)

    def open_session(self, session, private=False):
        if private and self.worker:
            self.worker.cancel()
        if self.recording:
            self.discard_voice()
        self.approval = None
        self.session, self.private = session, private
        self.service_button.set_sensitive(private is False)
        if private:
            self.withdraw_inbox()
            if self.inbox_dialog:
                self.inbox_dialog.response(Gtk.ResponseType.CLOSE)
        self.refresh_inbox()
        self.update_voice()
        self.turns = [] if private else self.history.turns(session)
        self.logs = {} if private else self.history.logs(session)
        self.attachments = {} if private else self.history.attachments(session)
        self.buffer.set_text("")
        self.refresh_history()
        self.draw_messages()
        self.idle()

    def refresh_history(self):
        for child in self.listing.get_children():
            child.destroy()
        recent = self.history.recent()
        if not recent:
            self.listing.add(label("Nenhuma conversa salva", "empty"))
        for session, title in recent:
            row = style(Gtk.Button(), "current" if session == self.session else "thread")
            name = Gtk.Label(label=" ".join(title.split()), xalign=0)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            row.add(name)
            row.connect("clicked", lambda _, key=session: self.open_session(key))
            self.listing.add(row)
        self.listing.show_all()
        self.delete.set_visible(bool(self.turns) and not self.private)
        if self.private:
            self.title_label.set_text("Conversa privada")
        else:
            title = " ".join(self.turns[0][0].split())[:80] if self.turns else "Nova conversa"
            self.title_label.set_text(title)

    def forget(self):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, text="Excluir do histórico?")
        dialog.format_secondary_text("A conversa sairá desta lista. As propostas e as memórias do Kit serão mantidas.")
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Excluir", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            try:
                self.history.remove(self.session)
                self.new()
            except sqlite3.Error:
                self.idle("Não foi possível excluir a conversa.")

    def draw_messages(self, pending=None):
        self.stop_speech()
        self.last_listen = None
        for child in self.messages.get_children():
            child.destroy()
        if not self.turns and not pending:
            welcome = style(column(12), "welcome")
            welcome.set_valign(Gtk.Align.CENTER)
            welcome.set_halign(Gtk.Align.CENTER)
            welcome.add(robot(74))
            heading = "Conversa privada" if self.private else "Sobre o que vamos conversar?"
            welcome.add(label(heading, "greeting"))
            detail = ("O agente pode consultar suas memórias.\nA conversa termina quando você sair dela."
                      if self.private else "Podemos organizar ideias, pensar em uma decisão\nou só conversar um pouco.")
            sub = label(detail, "intro")
            sub.set_justify(Gtk.Justification.CENTER)
            for child in (sub, *welcome.get_children()):
                child.set_halign(Gtk.Align.CENTER)
            welcome.add(sub)
            self.messages.pack_start(welcome, True, True, 0)
        for index, (question, answer) in enumerate(self.turns):
            self.message(question, True)
            self.message(answer, attachment=self.attachments.get(index), index=index)
        if pending:
            self.message(pending, True)
        self.messages.show_all()
        GLib.idle_add(self.bottom)

    def message(self, text, user=False, attachment=None, index=None):
        row = Gtk.Box(spacing=12)
        if not user:
            avatar = robot(30)
            avatar.set_valign(Gtk.Align.START)
            row.add(avatar)
        body = label(text, "question" if user else "answer")
        body.set_selectable(True)
        body.set_line_wrap(True)
        body.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        body.set_max_width_chars(54 if user else 74)
        if user:
            row.pack_end(body, False, True, 0)
        else:
            answer = column()
            answer.add(body)
            if attachment:
                self.render_attachment(answer, *attachment, index)
            if not self.private and index in self.logs:
                answer.add(ImprovementLog(self.logs[index]))
            self.last_listen = listen = style(Gtk.Button(), "quiet")
            listen.set_halign(Gtk.Align.START)
            self.speech_icon(listen, False)
            listen.connect("clicked", self.toggle_speech, text)
            controls = Gtk.Box(spacing=6)
            controls.add(listen)
            if not self.private and index is not None:
                self.implementation_button(controls, index, attachment)
            answer.add(controls)
            if not self.private and index is not None and capabilities.QUERY.search(self.turns[index][0]):
                self.feedback(answer, "resposta", lambda: f"{self.session}/{index}")
            row.pack_start(answer, True, True, 0)
        self.messages.add(row)

    def implementation_button(self, controls, index, attachment):
        source = index
        title = "Implementar"
        question, answer = self.turns[index]
        if index in self.logs:
            if attachment and attachment[0] == "retry":
                reference = attachment[1]
                if not reference.isdigit() or len(reference) > 10:
                    return
                source = int(reference)
                title = "Tentar novamente"
            elif (not attachment and question == "Implemente essa sugestão."
                  and answer == "Conteúdo sensível na proposta. Preparação suspensa."):
                # O log antigo não indica qual botão foi usado. Identifique a opção explicitamente.
                source = index - 1
                title = "Implementar sugestão anterior"
            else:
                return
            if not 0 <= source < index or source in self.logs:
                return
        turn = self.turns[source]
        if not suggests_improvement(turn[1], self.attachments.get(source)):
            return
        implement = button("applications-engineering", title,
                           lambda: self.submit(suggestion=source), "secondary", True)
        implement.set_tooltip_text("Preparar, testar e instalar esta sugestão com backup. O chat será reiniciado.")
        self.editor.bind_property("editable", implement, "sensitive", GObject.BindingFlags.SYNC_CREATE)
        controls.add(implement)

    def choose_action(self):
        popover = style(Gtk.Popover.new(self.actions), "agent-actions")
        box = column(4)
        box.set_border_width(10)
        popover.add(box)

        def select(prefix):
            popover.popdown()
            self.buffer.set_text(prefix + " " + self.text())
            self.buffer.place_cursor(self.buffer.get_end_iter())
            self.editor.grab_focus()

        for symbol, title, prefix in (
            ("camera-photo", "Gerar foto", "/foto"),
            ("system-search", "Pesquisar no Google", "/google"),
            ("application-x-executable", "Abrir aplicativo", "/abrir"),
            ("window-close", "Fechar janela…", "/fechar"),
            ("starred", "Lembrar preferência", "/aprender"),
            ("dialog-information", "Diagnóstico local do chat", "/diagnostico"),
        ):
            box.add(button(symbol, title, lambda p=prefix: select(p), "secondary", True))
        popover.connect("closed", lambda widget: widget.destroy())
        popover.show_all()
        popover.popup()

    def render_attachment(self, box, kind, data, index):
        if kind == "png":
            try:
                w, h = (int.from_bytes(data[i:i+4], "big") for i in (16, 20))
                if not 0 < w * h <= 16777216 or max(w, h) > 8192:
                    raise ValueError
                loader = GdkPixbuf.PixbufLoader.new_with_type("png")
                scale = min(1, 390 / w, 320 / h)
                loader.set_size(max(1, round(w * scale)), max(1, round(h * scale)))
                loader.write(data)
                loader.close()
                preview = Gtk.Image.new_from_pixbuf(loader.get_pixbuf())
                preview.set_halign(Gtk.Align.START)
                box.add(preview)
            except (GLib.Error, ValueError):
                box.add(label("Prévia indisponível.", "muted"))
            control = button("document-save", "Salvar imagem", lambda: self.save_file(kind, data), "quiet", True)
        elif kind == "patch":
            control = button("text-x-generic", "Revisar alterações", lambda: self.review_patch(data, index), "quiet", True)
        else:
            return
        control.set_halign(Gtk.Align.START)
        box.add(control)

    def save_file(self, kind, data):
        dialog = Gtk.FileChooserDialog(title="Salvar uma cópia", transient_for=self, modal=True,
                                       action=Gtk.FileChooserAction.SAVE, local_only=True)
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Salvar", Gtk.ResponseType.OK)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name("imagem.png" if kind == "png" else "proposta.patch")
        try:
            if dialog.run() == Gtk.ResponseType.OK and dialog.get_filename():
                GLib.file_set_contents(dialog.get_filename(), data)
        except GLib.Error:
            self.notice.set_text("Não foi possível salvar o arquivo.")
            self.status.show()
        finally:
            dialog.destroy()

    def schedule(self):
        if self.private or self.job or self.recording or self.worker or not self.get_visible():
            return True
        self.worker = job = Reply()
        session = self.session

        def work():
            try:
                message = maintenance(session, job, private=False)
            except (OSError, sqlite3.Error, ChatError, upgrades.Error, ValueError):
                message = "Acompanhamento indisponível. Confira o serviço do Kit."
            GLib.idle_add(self.scheduled, job, session, message)

        Thread(target=work, daemon=True).start()
        return True

    def scheduled(self, job, session, message):
        if self.worker is job:
            self.worker = None
            if message and not self.private and not self.job and self.session == session and not self.recording:
                if self.add_notice(message, job.notice_goal):
                    self.notice.set_text(message)
                    self.status.show()
                    self.update_avatar(unread=True)

    def add_notice(self, message, goal, *, test=False):
        previous = self.inbox.items(private=self.private)
        item = self.inbox.add(message, goal, private=self.private)
        if not item:
            return
        self.refresh_inbox(update_list=False)
        if self.inbox_dialog:
            self.fill_inbox()
        app = self.get_application()
        if app and app.get_is_registered():
            if len(previous) == 50:
                app.withdraw_notification(self.notice_id(previous[-1].number))
            if test or not self.is_active():
                notification = Gio.Notification.new("Agent Kit")
                notification.set_body("Novo aviso na Caixa de entrada.")
                target = GLib.Variant("(si)", (self.inbox_scope, item.number))
                notification.set_default_action_and_target_value("app.open-notice", target)
                app.send_notification(self.notice_id(item.number), notification)
        return item

    def send_test_notice(self):
        if (self.private is not False or not self.inbox_dialog or self.job
                or self.recording or self.installing):
            return
        items = self.inbox.items(private=self.private)
        number = items[0].number + 1 if items else 1
        self.add_notice(f"Notificação de teste #{number}.", None, test=True)

    def notice_id(self, number):
        return f"inbox-{self.inbox_scope}-{number}"

    def withdraw_inbox(self):
        app = self.get_application()
        if app and app.get_is_registered():
            for item in self.inbox.items(private=False):
                app.withdraw_notification(self.notice_id(item.number))

    def refresh_inbox(self, *, update_list=True):
        title = "Caixa de entrada"
        if self.private is False:
            title += f" ({self.inbox.unread(private=self.private)})"
        self.inbox_button.get_child().get_children()[1].set_text(title)
        self.inbox_button.get_accessible().set_name(title)
        self.inbox_button.set_sensitive(self.private is False)
        self.inbox_button.set_tooltip_text("Disponível em conversas normais" if self.private
                                           else "Consultar notificações")
        if self.private is False and self.inbox_dialog:
            self.inbox_dialog.set_title(title)
            if update_list:
                self.fill_inbox()

    def mark_notice_read(self, number):
        if self.inbox.mark_read(number, private=self.private):
            self.refresh_inbox(update_list=False)
            if self.inbox_dialog:
                self.fill_inbox()
            app = self.get_application()
            if app and app.get_is_registered():
                app.withdraw_notification(self.notice_id(number))

    def show_notice(self, message):
        if self.private is not False:
            return
        dialog = style(Gtk.MessageDialog(transient_for=self, modal=True, text="Caixa de entrada",
                                         destroy_with_parent=True, buttons=Gtk.ButtonsType.CLOSE), "kit-chat")
        dialog.format_secondary_text(message)
        dialog.run()
        dialog.destroy()

    def open_notice(self, number):
        if self.private is not False or self.job or self.recording or self.installing:
            return
        item = self.inbox.find(number, private=self.private)
        if item is None:
            return
        if self.inbox_dialog:
            self.inbox_dialog.response(Gtk.ResponseType.CLOSE)
        self.present()
        try:
            if self.inbox.open(number, self.objectives, self.show_notice, private=self.private):
                self.mark_notice_read(number)
        except (sqlite3.Error, OSError):
            self.show_notice("Não foi possível consultar o item relacionado.")

    def fill_inbox(self):
        for child in self.inbox_list.get_children():
            child.destroy()
        items = self.inbox.items(private=self.private)
        if not items:
            self.inbox_list.add(label("Nenhuma notificação nesta janela.", "empty"))
        for item in items:
            row = column(5)
            heading = "Lida" if item.read else "Não lida"
            row.add(label(heading, "muted" if item.read else "subject"))
            description = label(item.message, "intro")
            description.set_line_wrap(True)
            description.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            description.set_max_width_chars(58)
            row.add(description)
            controls = Gtk.Box(spacing=8)
            title = "Abrir objetivo" if item.goal else "Abrir aviso"
            controls.add(button("go-next", title, lambda n=item.number: self.inbox_dialog.response(n),
                                "secondary", True))
            if not item.read:
                controls.add(button("emblem-ok", "Marcar como lida",
                                    lambda n=item.number: self.mark_notice_read(n), "quiet", True))
            row.add(controls)
            self.inbox_list.add(row)
        self.inbox_list.show_all()

    def show_inbox(self):
        if self.private is not False or self.job or self.recording or self.installing:
            return
        if self.inbox_dialog:
            self.inbox_dialog.present()
            return
        dialog = self.inbox_dialog = style(Gtk.Dialog(title="Caixa de entrada", transient_for=self,
            modal=True, default_width=560, default_height=440, destroy_with_parent=True), "kit-chat")
        dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
        test_button = button("mail-unread", "Enviar notificação de teste",
                             self.send_test_notice, "secondary", True)
        dialog.get_content_area().pack_start(test_button, False, False, 8)
        self.inbox_list = column(16)
        self.inbox_list.set_border_width(16)
        dialog.get_content_area().pack_start(scroll(self.inbox_list), True, True, 0)
        self.refresh_inbox(update_list=False)
        self.fill_inbox()
        dialog.show_all()
        result = dialog.run()
        self.inbox_dialog = None
        dialog.destroy()
        if result > 0:
            self.open_notice(result)

    def consent(self, renew=False, draft=None):
        title = "Retomar objetivo?" if renew else "Preparar um objetivo em etapas?"
        dialog = style(Gtk.MessageDialog(transient_for=self, modal=True, text=title), "kit-chat")
        dialog.format_secondary_text(
            "Por 7 dias, no chat normal ou com a opção abaixo, o Kit poderá enviar o pedido, o código "
            "do chat e os testes da proposta ao Codex. Até 48 consultas com verificação de cota, incluindo "
            "revisões e correções. O plano e as decisões ficam no histórico de propostas e as sínteses no Palácio. "
            "Cada instalação e reversão exige sua confirmação.")
        if draft:
            preview = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            preview.get_buffer().set_text(draft)
            pane = scroll(preview)
            pane.set_min_content_height(135)
            dialog.get_content_area().add(pane)
            pane.show_all()
        background_option = Gtk.CheckButton(label="Continuar pelo indicador com o chat fechado, no mesmo prazo e cota")
        dialog.get_content_area().add(background_option)
        background_option.show()
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        if not renew:
            dialog.add_button("Conversar", 3)
            dialog.add_button("Só uma proposta", 1)
        dialog.add_button("Autorizar etapas", 2)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        result = dialog.run()
        self.background_session = self.session if result == 2 and background_option.get_active() else None
        dialog.destroy()
        return result

    def show_learning_monitor(self, parent, *, autonomy=False):
        if self.private is not False:
            return
        reader = autonomy_panel if autonomy else learning_monitor
        title = "Painel de Autonomia" if autonomy else "Monitor de Aprendizado"
        content = reader(self.history.db, private=self.private)
        dialog = style(Gtk.Dialog(title=title, transient_for=parent, modal=True,
                                  default_width=760, default_height=520, destroy_with_parent=True), "kit-chat")
        dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
        box = dialog.get_content_area()
        box.set_border_width(18)
        box.set_spacing(12)
        box.add(label("Somente leitura · Consultar este resumo não autoriza alterações.", "muted"))
        view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                            left_margin=14, right_margin=14, top_margin=14, pixels_below_lines=5)
        style(view, "diff")
        view.get_buffer().set_text(content)
        box.pack_start(scroll(view), True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def objectives(self, selected=None):
        if self.private:
            return
        db = self.history.db
        env = capabilities.environment(DATA)
        dialog = style(Gtk.Dialog(title="Objetivos e avaliação", transient_for=self, modal=True,
                                  default_width=850, default_height=610, destroy_with_parent=True), "kit-chat")
        box = dialog.get_content_area()
        box.set_border_width(18)
        box.set_spacing(12)
        combo = Gtk.ComboBoxText()
        box.add(combo)
        view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                            left_margin=14, right_margin=14, top_margin=14, pixels_below_lines=5)
        style(view, "diff")
        box.pack_start(scroll(view), True, True, 0)
        row = Gtk.Box(spacing=8)
        controls = {}
        for code, title in enumerate(("Pausar", "Retomar", "Cancelar objetivo", "Ver proposta",
                                      "Novo objetivo", "Fechar"), 1):
            item = style(Gtk.Button(label=title), "secondary")
            item.connect("clicked", lambda _, n=code: dialog.response(n))
            row.add(item)
            controls[code] = item
        box.add(row)
        combo.append("0", "Capacidades, indicadores e oportunidades")
        for gid, state, title in db.execute("""SELECT id,state,original FROM goals WHERE environment=?
                ORDER BY state IN (?,?),updated DESC,id DESC""", (env, goals.DONE, goals.CANCELLED)):
            combo.append(str(gid), f'{gid} · {state} · {" ".join(title.split())[:70]}')

        def display(*_):
            gid = int(combo.get_active_id())
            state = db.execute("SELECT state FROM goals WHERE id=?", (gid,)).fetchone()
            state = state[0] if state else ""
            controls[1].set_visible(state in (goals.READY, goals.RUNNING, goals.WAITING))
            controls[2].set_visible(state in (goals.BLOCKED, goals.PAUSED))
            controls[3].set_visible(bool(gid) and state not in (goals.CANCELLED, goals.DONE))
            controls[4].set_visible(bool(db.execute("SELECT 1 FROM goal_patches WHERE goal=?", (gid,)).fetchone()))
            content = goals.detail(db, gid) if gid else insights.overview(db, env)
            buf = view.get_buffer()
            if buf.get_text(*buf.get_bounds(), False) != content:
                buf.set_text(content)
            return True

        combo.connect("changed", display)
        dialog.show_all()
        if selected is None:
            combo.set_active(1 if len(combo.get_model()) > 1 else 0)
        elif not combo.set_active_id(str(selected)):
            dialog.destroy()
            self.show_notice("O objetivo deste aviso não está disponível neste ambiente.")
            return
        timer = GLib.timeout_add_seconds(3, display)
        result = dialog.run()
        GLib.source_remove(timer)
        gid = int(combo.get_active_id())
        dialog.destroy()
        if result == 5:
            self.buffer.set_text("Inicie um objetivo " + self.text())
            self.editor.grab_focus()
        elif result == 4 and gid:
            latest = db.execute("SELECT max(proposal) FROM goal_patches WHERE goal=?", (gid,)).fetchone()[0]
            GLib.idle_add(self.improvements, latest)
        elif result in (1, 2, 3) and gid:
            if result == 2 and self.consent(True) != 2:
                return
            if result == 3:
                confirm = Gtk.MessageDialog(transient_for=self, modal=True, text="Cancelar este objetivo?",
                                            buttons=Gtk.ButtonsType.OK_CANCEL)
                confirm.format_secondary_text("A proposta pendente será rejeitada. O histórico será preservado.")
                confirm.set_default_response(Gtk.ResponseType.CANCEL)
                accepted = confirm.run() == Gtk.ResponseType.OK
                confirm.destroy()
                if not accepted:
                    return
            try:
                running = db.execute("SELECT state FROM goals WHERE id=?", (gid,)).fetchone() == (goals.RUNNING,)
                goals.control(db, gid, ("pausar", "retomar", "cancelar")[result - 1], env,
                              background_session=self.background_session if result == 2 else None)
                if running and self.worker:
                    self.worker.cancel()
                if result == 2:
                    self.schedule()
                self.idle("Objetivo atualizado.")
            except (upgrades.Error, sqlite3.Error):
                self.idle("O estado mudou. Revise o objetivo no histórico de propostas.")

    def feedback(self, parent, metric, subject):
        actions = Gtk.Box(spacing=6)
        parent.add(actions)
        for value, title in enumerate(("Incorreta", "Correta") if metric == "resposta" else ("Não ajudou", "Ajudou")):
            item = style(Gtk.Button(label=title), "quiet")

            def rate(_, outcome=bool(value)):
                if not self.private:
                    insights.evaluate(self.history.db, capabilities.environment(DATA), metric, outcome, subject())
                    actions.set_sensitive(False)

            item.connect("clicked", rate)
            actions.add(item)

    def improvements(self, selected=None):
        if self.private or self.job or self.recording:
            return
        self.stop_speech()
        self.approval = None
        items = upgrades.proposals(self.history.db)
        dialog = style(Gtk.Dialog(title="Histórico de propostas", transient_for=self, modal=True,
                                  default_width=830, default_height=620, destroy_with_parent=True), "kit-chat")
        box = dialog.get_content_area()
        box.set_border_width(20)
        box.set_spacing(12)
        top = Gtk.Box(spacing=12)
        heading = label("Propostas", "greeting")
        top.pack_start(heading, True, True, 0)
        top.add(button("view-list", "Objetivos e avaliação", lambda: dialog.response(7), "secondary", True))
        top.add(button("list-add", "Nova proposta", lambda: dialog.response(1), "secondary", True))
        top.add(button("window-close", "Fechar", lambda: dialog.response(-1), "quiet"))
        box.add(top)
        monitors = Gtk.Box(spacing=8)
        monitors.add(button("dialog-information", "Monitor de Aprendizado",
                            lambda: self.show_learning_monitor(dialog), "secondary", True))
        monitors.add(button("view-list", "Painel de Autonomia",
                            lambda: self.show_learning_monitor(dialog, autonomy=True), "secondary", True))
        box.add(monitors)
        if items:
            top.add(button("view-refresh", "Retomar pedido", lambda: dialog.response(8), "secondary", True))
            chooser = Gtk.ComboBoxText()
            for item in items:
                title = " ".join(item.goal.removeprefix("/melhorar").split())[:58]
                chooser.append(str(item.number), f"#{item.number}  ·  {item.state}  ·  {title}")
            box.add(chooser)
            report = label("", "intro")
            report.set_line_wrap(True)
            report.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            report.set_max_width_chars(84)
            report.set_lines(3)
            report.set_ellipsize(Pango.EllipsizeMode.END)
            box.add(report)
            view = Gtk.TextView(editable=False, monospace=True, left_margin=12, top_margin=12)
            style(view, "diff")
            buf = view.get_buffer()
            for mark, color in (("+", "#acf2ca"), ("-", "#ffafb9"), ("@", "#c39fff")):
                buf.create_tag(mark, foreground=color)
            pane = Gtk.ScrolledWindow()
            pane.add(view)
            box.pack_start(pane, True, True, 0)
            row = Gtk.Box(spacing=8)
            box.add(row)
            controls = {}
            for code, symbol, title in (
                (2, "document-save", "Salvar .patch"), (3, "edit-delete", "Rejeitar"),
                (4, "document-edit", "Solicitar ajustes"), (5, "edit-undo", "Reverter"),
                (6, "emblem-ok", "Aprovar e aplicar"),
            ):
                control = button(symbol, title, lambda n=code: dialog.response(n),
                                 "primary" if code == 6 else "secondary", True)
                row.add(control)
                controls[code] = control

            try:
                _, files = workshop.snapshot()
            except (OSError, ValueError, TypeError, upgrades.Error):
                files = None

            rating = Gtk.Box()
            box.add(rating)
            self.feedback(rating, "benefício", lambda: chooser.get_active_id())

            def display(combo):
                item = items[combo.get_active()]
                warning = ""
                if item.state == upgrades.PENDING:
                    if item.failed:
                        warning = "Testes reprovados. Clique em Corrigir para gerar e testar uma nova versão pelo Codex."
                    elif files is None:
                        warning = "Código local divergente ou indisponível. Verifique a instalação."
                    else:
                        try:
                            upgrades.decode_patch(files, item.patch, item.number)
                        except (upgrades.Error, ValueError):
                            warning = "A versão mudou. Solicite ajustes antes de aplicar."
                controls[6].set_sensitive(not warning)
                controls[6].set_visible(item.state == upgrades.PENDING and not item.failed)
                adjust = "Corrigir" if item.failed else "Solicitar ajustes"
                controls[4].get_child().get_children()[1].set_text(adjust)
                controls[4].get_accessible().set_name(adjust)
                summary = item.report.replace("Nenhuma alteração aplicada.", "").strip()
                report.set_text((warning + "\n" if warning else "") + summary)
                parent = f" · Revisão de #{item.parent}" if item.parent else ""
                lines = [f"#{item.number} · {item.state}{parent} · {item.fingerprint[:12]}",
                         *upgrades.events(self.history.db, item.number), "", "Alterações", ""]
                buf.set_text("\n".join(lines) + "\n")
                for line in item.patch.decode(errors="replace").splitlines(True):
                    if line[0] in "+-@":
                        buf.insert_with_tags_by_name(buf.get_end_iter(), line, line[0])
                    else:
                        buf.insert(buf.get_end_iter(), line)
                buf.insert(buf.get_end_iter(), f"\nPedido original\n{item.goal}\n\n{item.report}")
                view.scroll_to_iter(buf.get_start_iter(), 0, True, 0, 0)
                for code in (3, 4):
                    controls[code].set_visible(item.state == upgrades.PENDING)
                controls[5].set_visible(item.state == upgrades.APPLIED)
                rating.set_visible(item.state == upgrades.APPLIED)
                rating.get_children()[0].set_sensitive(True)

            chooser.connect("changed", display)
        else:
            box.add(label("Suas propostas e decisões vão aparecer aqui.", "intro"))
        dialog.show_all()
        if items:
            chooser.set_active_id(str(selected or items[0].number))
        result = dialog.run()
        item = items[chooser.get_active()] if items else None
        dialog.destroy()
        if result == 8:
            if self.text():
                self.idle("Envie ou limpe o rascunho antes de criar o objetivo.")
                return
            self.buffer.set_text("Inicie um objetivo com estes requisitos anteriores. " +
                                 "Reavalie o código atual e resolva apenas as lacunas restantes.\n" +
                                 item.goal.removeprefix("/melhorar "))
            self.editor.grab_focus()
        elif result == 7:
            self.objectives()
        elif result == 1:
            self.buffer.set_text("/melhorar " + self.text())
            self.buffer.place_cursor(self.buffer.get_end_iter())
            self.editor.grab_focus()
        elif result == 2:
            self.save_file("patch", item.patch)
        elif result in (3, 4, 5, 6):
            verb = {3: "rejeitar", 4: "ajustar", 5: "reverter", 6: "aplicar"}[result]
            if result == 4:
                if self.text():
                    self.idle("Envie ou limpe o rascunho antes de solicitar ajustes.")
                    return
                if item.failed:
                    self.buffer.set_text(f"Corrija a proposta {item.number}")
                    self.submit()
                    return
                self.buffer.set_text(f"Ajuste a proposta {item.number}: ")
                self.buffer.place_cursor(self.buffer.get_end_iter())
                self.editor.grab_focus()
                return
            if self.text():
                self.idle("Envie ou limpe o rascunho antes de alterar a proposta.")
                return
            title = {3: "Rejeitar", 5: "Reverter", 6: "Aprovar e aplicar"}[result]
            confirm = style(Gtk.MessageDialog(transient_for=self, modal=True,
                            text=f"{title} a proposta #{item.number}?"), "kit-chat")
            confirm.format_secondary_text(
                f"Versão {item.fingerprint[:12]}" + (" · O histórico será mantido." if result == 3 else
                "\nO Kit vai modificar o repositório, instalar o código e reiniciar o chat. "
                "O código instalado terá as permissões do chat."))
            follow = None
            linked = self.history.db.execute("SELECT goal FROM steps WHERE proposal=?", (item.number,)).fetchone()
            if result == 6 and linked:
                confirm.format_secondary_text(f"Versão {item.fingerprint[:12]} · objetivo {linked[0]}. "
                    "Modifica o repositório e reinicia o chat com suas permissões. "
                    "A revisão e as próximas preparações usam a cota autorizada.")
            elif result == 6:
                follow = Gtk.CheckButton(label="Após reiniciar, preparar uma próxima proposta pelo Codex")
                follow.set_active(False)
                follow.set_tooltip_text("Usa sua cota uma vez para reavaliar o objetivo e o relatório. "
                                        "A próxima instalação exigirá nova confirmação.")
                confirm.get_content_area().add(follow)
                follow.show()
            confirm.add_button("Cancelar", Gtk.ResponseType.CANCEL)
            style(confirm.add_button(title, Gtk.ResponseType.OK), "primary")
            confirm.set_default_response(Gtk.ResponseType.CANCEL)
            accepted = confirm.run() == Gtk.ResponseType.OK
            continue_once = accepted and follow is not None and follow.get_active()
            confirm.destroy()
            if accepted:
                self.approval = (verb, item.number, item.fingerprint), monotonic(), continue_once
                self.buffer.set_text(f"{verb} proposta {item.number}" if result == 3 else
                                     f"Confirmo {verb} a proposta {item.number}")
                self.submit()

    def update_progress(self, job, text):
        if self.job is not job or self.private:
            return
        text = "Detalhes omitidos por segurança." if goals.SECRET.search(text) else " ".join(text.split())[:300]
        self.notice.set_text(text)
        if job.log:
            scroll = self.feed.get_vadjustment()
            follow = scroll.get_upper() - scroll.get_page_size() - scroll.get_value() < 24
            job.log.record(text)
            if follow:
                GLib.idle_add(self.bottom)

    def manage(self, job, operation, approval):
        verb, number, detail = operation
        with closing(sqlite3.connect(DATA / "conversations/history.sqlite")) as db:
            item = upgrades.get(db, number)
            request(self.session, event="start")
            if request(self.session, "session").get("Mode") != "normal":
                raise upgrades.Error("A operação requer sessão normal.")
            if verb == "ajustar":
                job.parent = number
                return job.improve(upgrades.revision(item, detail))
            if verb == "rejeitar":
                upgrades.reject(db, item)
                return f"Proposta #{number} rejeitada. Histórico preservado."
            root = Path((DATA / "chat/source.txt").read_text().strip())
            if not root.is_absolute() or root.resolve() != root:
                raise upgrades.Error("Repositório do Kit indisponível.")
            files = [str(root / name) for name in (*workshop.TARGETS, upgrades.test_name(number))]
            try:
                request(self.session, event="start")
                status = request(self.session, "claim", files=files, text=f"Instalar melhoria #{number}")
                if not isinstance(status, dict) or not status.get("Files"):
                    raise ChatError("Reserva recusada.")
            except ChatError:
                raise upgrades.Error("Não consegui reservar os arquivos. Confira o serviço e as tarefas ativas.")
            try:
                detail = upgrades.deploy(db, root, DATA, item, verb, approval, job, job.restart)
                job.progress(detail)
                return detail
            finally:
                try:
                    request(self.session, "release")
                except ChatError:
                    pass

    def review_patch(self, data, index):
        row = self.history.db.execute("""SELECT id FROM proposals WHERE turn=(
            SELECT id FROM turns WHERE session=? ORDER BY id LIMIT 1 OFFSET ?) AND patch=?""",
            (self.session, index, data)).fetchone()
        if row:
            self.improvements(row[0])
            return
        dialog = Gtk.Dialog(title="Revisar proposta", transient_for=self, modal=True,
                            default_width=820, default_height=610, destroy_with_parent=True)
        dialog.add_button("Fechar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Salvar .patch", Gtk.ResponseType.OK)
        view = Gtk.TextView(editable=False, monospace=True, left_margin=12, top_margin=12)
        view.get_buffer().set_text(data.decode(errors="replace"))
        pane = Gtk.ScrolledWindow()
        pane.add(view)
        dialog.get_content_area().pack_start(pane, True, True, 0)
        dialog.show_all()
        result = dialog.run()
        dialog.destroy()
        if result == Gtk.ResponseType.OK:
            self.save_file("patch", data)

    def confirm_close(self, titles):
        self.present()
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, text="Fechar esta janela?",
                                   destroy_with_parent=True)
        choices = Gtk.ComboBoxText()
        for title in titles:
            choices.append_text((title or "Sem título")[:100])
        choices.set_active(0)
        dialog.get_content_area().add(choices)
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Fechar janela", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.show_all()
        try:
            if dialog.run() == Gtk.ResponseType.OK:
                return choices.get_active()
        finally:
            dialog.destroy()

    def update_voice(self):
        name = "Local" if self.private or self.voice.voice == "local" else self.voice.voice.title()
        title = "Voz · " + name
        self.voice_menu.get_child().get_children()[1].set_text(title)
        self.voice_menu.get_accessible().set_name(title)
        self.voice_menu.set_sensitive(not self.private)
        self.voice_menu.set_tooltip_text("Leitura local no modo privado" if self.private
                                        else "Escolher voz e configurar a API da OpenAI")

    def configure_voice(self):
        if self.private:
            return False
        self.stop_speech()
        dialog = Gtk.Dialog(title="Voz de leitura", transient_for=self, modal=True,
                            destroy_with_parent=True, resizable=False)
        style(dialog, "kit-chat")
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        apply = style(dialog.add_button("Salvar", Gtk.ResponseType.OK), "primary")
        box = column(10)
        box.set_border_width(18)
        box.set_size_request(420, -1)
        dialog.get_content_area().add(box)
        box.add(label("Voz gerada por IA", "subject"))
        voices = Gtk.ComboBoxText()
        voices.append("local", "Local · Sem uso da API")
        for name in voice.VOICES:
            voices.append(name, "API paga · " + name.title())
        voices.set_active_id(self.voice.voice)
        box.add(voices)
        cloud = column(10)
        cloud.add(label("Modelo", "muted"))
        models = Gtk.ComboBoxText()
        for name in voice.MODELS:
            models.append(name, name.replace("gpt-realtime-", "GPT Realtime ").replace("-mini", " mini"))
        models.set_active_id(self.voice.model)
        cloud.add(models)
        cloud.add(label("Chave da API da OpenAI", "muted"))
        key = Gtk.Entry(visibility=False, input_purpose=Gtk.InputPurpose.PASSWORD)
        key.set_placeholder_text("Manter chave atual" if self.voice.key or self.voice.saved
                                 else "Cole a chave aqui")
        cloud.add(key)
        remember = Gtk.CheckButton(label="Guardar a chave no chaveiro deste computador")
        remember.set_active(self.voice.saved)
        cloud.add(remember)
        link = Gtk.LinkButton.new_with_label("https://platform.openai.com/api-keys",
                                             "Criar chave na OpenAI ↗")
        link.set_halign(Gtk.Align.START)
        cloud.add(link)
        note = label("Cada leitura envia a resposta escolhida à OpenAI. A API é cobrada "
                     "separadamente do ChatGPT. Conversas privadas usam a voz local.", "muted")
        note.set_line_wrap(True)
        note.set_max_width_chars(46)
        cloud.add(note)
        box.add(cloud)
        warning = label("", "muted")
        warning.set_line_wrap(True)
        warning.set_max_width_chars(46)
        box.add(warning)

        def select(*_):
            online = voices.get_active_id() != "local"
            cloud.set_visible(online)
            apply.set_label("Usar OpenAI" if online else "Usar voz local")
            warning.hide()

        voices.connect("changed", select)
        dialog.show_all()
        select()
        saved = False
        while dialog.run() == Gtk.ResponseType.OK:
            try:
                self.voice.apply(voices.get_active_id(), models.get_active_id(),
                                 key.get_text(), remember.get_active())
            except (voice.VoiceError, OSError) as error:
                warning.set_text(str(error) if isinstance(error, voice.VoiceError)
                                 else "Não foi possível salvar a preferência de voz.")
                warning.show()
                continue
            saved = True
            break
        key.set_text("")
        dialog.destroy()
        self.update_voice()
        return saved

    @staticmethod
    def speech_icon(control, playing):
        title = "Parar leitura" if playing else "Ouvir resposta"
        control.set_image(icon("media-playback-stop" if playing else "audio-volume-high"))
        control.set_always_show_image(True)
        control.set_tooltip_text(title)
        control.get_accessible().set_name(title)

    def stop_speech(self):
        if self.speech:
            self.speech.cancel()
            self.speech = None
            self.speech_icon(self.speaker, False)
            self.speaker = None

    def toggle_speech(self, control, text, *, automatic=False):
        if self.recording:
            return
        if self.speech:
            same = self.speaker is control
            self.stop_speech()
            if same:
                return
        if not automatic and not self.private and self.voice.needs_setup():
            if not self.configure_voice():
                return
        try:
            playback = self.voice.reader(self.private, automatic=automatic) or Speech()
        except voice.VoiceError as error:
            self.notice.set_text(str(error))
            self.status.show()
            return
        if not self.job:
            self.notice.set_text("")
            self.status.hide()
        if self.vtuber.overlay:
            playback.meter = Meter()
        self.speech = playback
        self.speaker = control
        self.speech_icon(control, True)

        def play():
            warning = ""
            try:
                playback.play(text)
            except (ChatError, voice.VoiceError) as error:
                warning = str(error)
            GLib.idle_add(self.speech_done, playback, warning)

        # Ao fechar a janela, aguarde o cancelamento da fala no serviço local.
        Thread(target=play).start()

    def speech_done(self, playback, warning):
        if playback is not self.speech:
            return
        self.stop_speech()
        if not self.private:
            observe("voz", "falha" if warning else "sucesso")
        if warning:
            self.notice.set_text(warning)
            self.status.show()

    def bottom(self):
        if not self.feed.get_realized():
            return
        adj = self.feed.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())

    def toggle_mic(self):
        if self.job:
            return
        if self.recording:
            self.recording.stop()
            return
        self.stop_speech()
        self.recording = recording = Recording(DATA / "voice/whisper")
        for widget in (self.navigation, self.listing, self.delete, self.avatar_menu, self.voice_menu):
            widget.set_sensitive(False)
        self.editor.set_editable(False)
        self.actions.hide()
        self.mic.hide()
        self.review.show()
        self.send.set_sensitive(True)
        self.send.set_tooltip_text("Parar e enviar a fala")
        self.send.get_accessible().set_name("Parar e enviar a fala")
        self.hint.set_text("Revisar para editar  ·  ↑ para enviar a fala  ·  Esc para descartar")
        self.notice.set_text("Abrindo o microfone…")
        self.status.show()
        self.discard.show()
        self.level.set_fraction(0)
        self.level.show()
        self.update_avatar()
        GLib.timeout_add(80, self.mic_level, recording)

        def work():
            try:
                text = recording.run(lambda: GLib.idle_add(self.transcribing, recording))
                error = ""
            except MicrophoneError as failure:
                text, error = "", str(failure)
            GLib.idle_add(self.voice_ready, recording, text, error)

        Thread(target=work).start()

    def mic_level(self, recording):
        if self.recording is not recording or recording.finish.is_set():
            return False
        if recording.started is not None:
            elapsed = int(monotonic() - recording.started)
            duration = f"{elapsed // 60}:{elapsed % 60:02d}"
            self.notice.set_text(f"Ouvindo  ·  {duration}")
            if self.vtuber.overlay:
                self.vtuber.overlay.clock.set_text(duration)
            self.level.set_fraction(recording.level)
        return True

    def transcribing(self, recording):
        if self.recording is recording:
            self.update_avatar()
            self.review.hide()
            self.send.set_sensitive(False)
            self.level.hide()
            self.spinner.show()
            self.spinner.start()
            self.notice.set_text("Transcrevendo neste computador…")
            self.hint.set_text("Esc para descartar")

    def discard_voice(self):
        if self.recording:
            self.recording.cancel()
            self.recording = None
            self.idle("Gravação descartada.")

    def voice_ready(self, recording, text, error):
        if self.recording is not recording:
            return
        self.recording = None
        if not self.private:
            observe("microfone", "sucesso" if text else "falha")
            observe("whisper", "sucesso" if text else "parcial")
        if text:
            draft = self.buffer.get_text(*self.buffer.get_bounds(), False)
            gap = " " if draft and not draft[-1].isspace() else ""
            self.buffer.insert(self.buffer.get_end_iter(), gap + text)
            self.buffer.place_cursor(self.buffer.get_end_iter())
            self.editor.scroll_mark_onscreen(self.buffer.get_insert())
        self.idle(error, unread=not recording.send or bool(error))
        if text and recording.send:
            self.submit()

    def idle(self, notice="", unread=False):
        self.job = None
        self.update_avatar(unread)
        self.level.hide()
        self.discard.hide()
        self.review.hide()
        self.actions.set_visible(not self.private)
        self.mic.show()
        self.avatar_menu.set_sensitive(True)
        self.voice_menu.set_sensitive(not self.private)
        self.send.set_tooltip_text("Enviar mensagem")
        self.send.get_accessible().set_name("Enviar mensagem")
        self.hint.set_text("Sem histórico ou gravação no Kit  ·  Mensagens enviadas ao Codex"
                           if self.private else "Enter para enviar  ·  Shift + Enter para pular linha")
        self.navigation.set_sensitive(True)
        self.listing.set_sensitive(True)
        self.delete.set_sensitive(True)
        self.editor.set_editable(True)
        self.spinner.stop()
        self.spinner.hide()
        self.status.set_visible(bool(notice))
        self.notice.set_text(notice)
        self.stop.hide()
        self.send.show()
        self.changed()
        self.editor.grab_focus()

    def submit(self, *, suggestion=None):
        from_suggestion = suggestion is not None
        if from_suggestion and (self.private or self.recording or self.job or not 0 <= suggestion < len(self.turns)):
            return
        if self.recording:
            self.recording.stop(send=True)
            return
        question = "Implemente essa sugestão." if from_suggestion else self.text()
        if self.job or not question:
            return
        if question.casefold() in ("modo privado", "conversa privada"):
            if not self.private:
                self.new(True)
            else:
                self.buffer.set_text("")
            return
        if self.private and question.casefold() == "modo normal":
            self.new()
            return
        if len(question) > LIMIT:
            self.idle("Divida a mensagem em partes de até 32 mil caracteres.")
            return
        if not self.private and goals.SECRET.search(question):
            self.idle("Possível segredo. Remova os dados sensíveis antes de enviar.")
            return
        confirmed = upgrades.confirmation(question)
        operation = confirmed or upgrades.parse(question)
        command = None if operation else desktop.parse(question)
        mode = action(question)
        if self.private and (command or operation or mode != "chat"):
            self.idle("As ações do agente estão disponíveis em conversas normais.")
            return
        if (command and not command[1].strip()) or question.casefold() in ("/google", "/abrir", "/fechar"):
            self.idle("Complete o comando antes de enviar.")
            return
        pending, self.approval = self.approval, None
        approval = None
        if pending and not confirmed and question.lower().rstrip(".!") in ("não", "cancelar", "cancele"):
            self.buffer.set_text("")
            self.idle("Operação cancelada. Nenhuma alteração aplicada.")
            return
        if pending and not confirmed and question.lower().startswith("confirm"):
            self.idle("Confirmação não reconhecida. Nada foi aplicado. Peça a operação novamente.")
            return
        if operation:
            verb, number, detail = operation
            try:
                item = upgrades.get(self.history.db, number) if number is not None else None
                if verb in ("listar", "ver"):
                    self.buffer.set_text("")
                    self.improvements(number)
                    return
                if verb in ("aplicar", "reverter"):
                    if verb == "aplicar":
                        item.require_ready()
                    else:
                        item.require(upgrades.APPLIED)
                    if not confirmed:
                        self.buffer.set_text("")
                        self.job = job = Reply()
                        reference = f"número {number}" if verb == "reverter" else str(number)
                        self.finish(job, question, (
                            f"Proposta #{number} · {item.fingerprint[:12]}\n{item.report}\n\n"
                            "Revise o código no histórico de propostas. Esta operação modifica o repositório e "
                            "reinicia o chat com as permissões do seu usuário. Para prosseguir, diga ou escreva "
                            f"“Confirmo {verb} a proposta {reference}” em até dois minutos."), "")
                        self.approval = (verb, number, item.fingerprint), monotonic()
                        return
                    if not pending or monotonic() - pending[1] > 120:
                        raise upgrades.Error("Peça a operação novamente antes de confirmar.")
                    approval = pending[0]
                if verb == "ajustar" and not detail and not item.failed:
                    raise upgrades.Error("Complete a mensagem com o ajuste que deseja.")
            except upgrades.Error as error:
                self.idle(str(error))
                return
        supervised = False
        choice = None
        draft = None
        if from_suggestion or (mode == "melhorar" and not operation and question != "/melhorar"
                               and not getattr(self, "legacy", False)):
            try:
                draft = improvement_draft(question, [self.turns[suggestion]] if from_suggestion else self.turns)
            except ChatError as error:
                self.idle(str(error))
                return
            if from_suggestion:
                if not draft:
                    return
            else:
                choice = self.consent(draft=draft)
                if choice not in (1, 2, 3):
                    return
                supervised = choice == 2
        self.installing = bool(approval)
        self.navigation.set_sensitive(False)
        self.listing.set_sensitive(False)
        self.delete.set_sensitive(False)
        self.editor.set_editable(False)
        if not from_suggestion:
            self.buffer.set_text("")
        self.actions.hide()
        self.mic.hide()
        self.send.hide()
        self.stop.set_visible(not self.installing)
        self.notice.set_text("Consultando o sistema…" if command else {
            "foto": "Gerando imagem…", "melhorar": "Preparando e testando uma proposta…",
            "aprender": "Guardando preferência…", "propostas": "Conferindo a proposta…",
        }.get(mode, "Pensando…"))
        self.status.show()
        self.spinner.show()
        self.spinner.start()
        self.draw_messages(question)
        self.job = job = Reply()
        job.from_suggestion = from_suggestion
        if ((mode == "melhorar" and choice != 3 and not supervised)
                or (operation and verb in ("aplicar", "reverter", "ajustar"))):
            job.log = ImprovementLog()
            self.messages.add(job.log)
            job.log.show_all()
            job.log.record("Solicitação recebida. Verificando o ambiente…")
        job.progress = lambda text: GLib.idle_add(self.update_progress, job, text)
        job.supervised = supervised
        if supervised:
            job.background_session = self.background_session
        job.conversation_only = choice == 3
        if from_suggestion:
            job.suggestion_index = suggestion
            job.clarify = lambda prompt: self.clarify(job, prompt)
        if from_suggestion or choice in (1, 2):
            job.improvement_goal = draft
        job.restart = Restart()
        if (approval and verb == "aplicar" and approval == (verb, number, item.fingerprint)
                and len(pending) == 3 and pending[2] is True and not self.private):
            job.restart.follow = number
        self.update_avatar()
        args = self.session, list(self.turns), question, self.private

        def work():
            try:
                if operation:
                    answer, notice = self.manage(job, operation, approval), ""
                else:
                    answer, notice = job.run(*args)
            except upgrades.Error as error:
                job.restart.abort()
                job.restart = None
                if operation:
                    job.progress(str(error))
                answer, notice = (f"Proposta #{number} · {error}", "") if operation else ("", str(error))
            except (sqlite3.Error, subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError):
                job.restart.abort()
                job.restart = None
                answer, notice = "", ("Falha ao processar a melhoria. Confira o painel." if operation else
                                      "Falha na comunicação com o Codex. Tente novamente.")
            except PrivateRequested as error:
                GLib.idle_add(self.switch_private, job, question, str(error))
                return
            except ChatError as error:
                answer, notice = "", str(error)
            GLib.idle_add(self.finish, job, question, answer, notice)

        self.pending = question
        if command:
            answer = desktop.execute(command, self.confirm_close)
            if "cancelado" not in answer:
                observe(command[0], "parcial" if answer.startswith("Solicitei") else "falha")
            self.finish(job, question, answer, "")
            return
        Thread(target=work, daemon=True).start()

    def switch_private(self, job, question, notice):
        if job is self.job:
            self.pending = None
            self.new(True)
            self.buffer.set_text(question)
            self.idle(notice, unread=True)

    def cancel(self):
        if self.job and not self.installing:
            self.job.cancel()
            self.finish(self.job, self.pending, "", "Envio interrompido.")

    def clarify(self, job, prompt):
        """Pausa só a preparação. O editor e seu rascunho continuam separados."""
        ready = Event()
        result = []

        def show():
            if self.job is not job or job.cancelled.is_set():
                return
            entry = Gtk.Entry(placeholder_text="Responda aqui para continuar")
            row = Gtk.Box(spacing=6)
            row.pack_start(entry, True, True, 0)

            def send(*_):
                reply = entry.get_text().strip()
                if not reply or goals.SECRET.search(reply):
                    self.notice.set_text("Escreva uma resposta sem dados sensíveis.")
                    return
                result.append(reply)
                row.destroy()
                self.message(reply, True)
                self.messages.show_all()
                self.update_progress(job, "Resposta recebida. Continuando a implementação…")
                ready.set()

            entry.connect("activate", send)
            row.add(button("go-up", "Responder", send, "secondary", True))
            self.message(prompt)
            self.messages.add(row)
            self.messages.show_all()
            self.update_progress(job, "Aguardando um esclarecimento na conversa.")
            entry.grab_focus()
            GLib.idle_add(self.bottom)

        GLib.idle_add(show)
        while not ready.wait(.2):
            if job.cancelled.is_set():
                raise upgrades.Error("Implementação interrompida.")
        return result[0]

    def install_suggestion(self, job, question, report):
        # Só o resultado do trabalho iniciado pelo clique atual pode chegar aqui.
        kind, patch = job.attachment
        job.attachment = None
        if self.private or job.cancelled.is_set() or kind != "patch" or not job.improvement_goal:
            self.finish(job, question, "", "Implementação interrompida.")
            return
        try:
            with self.history.db as db:
                number = upgrades.register(db, None, job.improvement_goal, report, patch, None)
                upgrades.log(db, number, "Implementar · autorização para esta sugestão pelo botão do chat.")
        except (sqlite3.Error, upgrades.Error):
            self.finish(job, question, "", "Não consegui registrar a melhoria. Nada foi instalado.")
            return
        approval = ("aplicar", number, upgrades.digest(patch))
        self.installing = True
        self.stop.hide()
        self.update_progress(job, f"Proposta #{number} pronta. Conferindo a versão para instalar…")

        def install():
            try:
                detail = self.manage(job, ("aplicar", number, ""), approval)
                answer = f"{detail}\n{report}"
            except (upgrades.Error, ChatError, OSError, sqlite3.Error, ValueError, subprocess.SubprocessError) as error:
                job.restart.abort()
                job.restart = None
                reason = str(error) if isinstance(error, (upgrades.Error, ChatError)) else "Confira o histórico de propostas."
                answer = f"Não consegui instalar a melhoria #{number}. {reason}"
                job.progress(answer)
            GLib.idle_add(self.finish, job, question, answer, "")

        Thread(target=install, daemon=True).start()

    def finish(self, job, question, answer, notice):
        if job is not self.job:
            return
        if job.from_suggestion and answer and job.attachment:
            self.install_suggestion(job, question, answer)
            return
        self.pending = None
        self.installing = False
        if answer and conversation.local_read(question):
            self.draw_messages()
            self.idle()
            dialog = Gtk.Dialog(title="Consulta local", transient_for=self, modal=True,
                                default_width=720, default_height=520, destroy_with_parent=True)
            dialog.add_button("Fechar", Gtk.ResponseType.CLOSE)
            text = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            text.get_buffer().set_text(answer)
            dialog.get_content_area().pack_start(scroll(text), True, True, 0)
            dialog.show_all()
            dialog.run()
            dialog.destroy()
            return
        # Um trabalhador cancelado ainda pode produzir um anexo depois do clique em Parar.
        attachment = job.attachment if answer and not job.cancelled.is_set() else None
        if job.log and not answer:
            self.update_progress(job, notice or "Implementação interrompida.")
            if job.from_suggestion:
                answer = self.notice.get_text()
                notice = ""
                if not job.cancelled.is_set() and job.suggestion_index is not None:
                    attachment = ("retry", str(job.suggestion_index).encode())
        log = job.log.entries if job.log else None
        if answer:
            if log:
                self.logs[len(self.turns)] = log
            if attachment:
                self.attachments[len(self.turns)] = attachment
            self.turns.append((question, answer))
            if not self.private:
                try:
                    answer = self.history.append(self.session, question, answer, attachment, job.parent,
                                                 job.improvement_goal, log)
                    self.turns[-1] = (question, answer)
                    self.refresh_history()
                except (sqlite3.Error, upgrades.Error):
                    notice = "Não foi possível salvar esta resposta no histórico."
        elif not job.from_suggestion:
            self.buffer.set_text(question)
        restart = getattr(job, "restart", None)
        if restart and restart.channel:
            app = self.get_application()
            draft = self.buffer.get_text(*self.buffer.get_bounds(), False)
            app.handover = restart.channel, self.session, restart.follow, draft
            self.destroy()
            app.quit()
            return
        self.draw_messages()
        self.idle(notice, unread=True)
        if answer and job.supervised:
            self.schedule()
        if (answer and not job.cancelled.is_set() and not (attachment and attachment[0] == "patch")
                and not upgrades.parse(question) and not upgrades.confirmation(question)
                and not self.private and self.vtuber.overlay
                and self.vtuber.profile.automatic):
            self.toggle_speech(self.last_listen, answer, automatic=True)


class Restart:
    """Só entrega a conversa à nova janela quando ela concluir a inicialização."""

    def __init__(self):
        self.channel = self.child = None
        self.follow = None

    def __call__(self):
        self.channel, peer = socket.socketpair()
        with peer:
            self.child = subprocess.Popen(
                ["/usr/bin/python3", "-B", DATA / "chat/chat_window.py", "--handover", str(peer.fileno())],
                pass_fds=(peer.fileno(),), start_new_session=True,
            )
        self.channel.settimeout(15)
        if self.channel.recv(1) != b"1":
            raise upgrades.Error("A nova janela não iniciou.")

    def abort(self):
        if self.channel:
            self.channel.close()
            if self.child and self.child.poll() is None:
                self.child.kill()
                self.child.wait()


def activate(app):
    try:
        window = app.get_active_window() or ChatWindow(app)
        window.present()
        return window
    except (sqlite3.Error, OSError):
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                   text="Não foi possível abrir o histórico de conversas.")
        dialog.run()
        dialog.destroy()
        app.quit()


def main():
    GLib.set_prgname("agent-kit-chat")
    GLib.set_application_name("Agent Kit")
    css = Gtk.CssProvider()
    css.load_from_path(str(DATA / "icons/indicator.css"))
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    if sys.argv[1:] == ["--avisos"]:
        service_notices()
        return 0
    app = Gtk.Application(application_id="org.agentkit.Chat",
                          flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    app.add_main_option("vtuber", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                        "Configurar o avatar flutuante", None)

    app.add_main_option("diagnostico", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                        "Conferir a janela residente, sem enviar uma mensagem", None)
    replacement = None
    follow = None
    if len(sys.argv) == 3 and sys.argv[1] == "--handover":
        with socket.socket(fileno=int(sys.argv[2])) as channel:
            channel.settimeout(30)
            replacement = ChatWindow(None)
            replacement.hide()
            channel.sendall(b"1")
            with channel.makefile("rb") as stream:
                payload = stream.read().decode()
            session, separator, extra = payload.partition("\n")
            number, _, draft = extra.partition("\n")
            if not session:
                return 1
            if separator and number.isascii() and number.isdecimal() and len(number) <= 19:
                follow = int(number)
        del sys.argv[1:]
        replacement.open_session(session)
        replacement.buffer.set_text(draft)

    def launch(application, command):
        nonlocal replacement, follow
        if command.get_options_dict().contains("diagnostico"):
            window = application.get_active_window()
            if not window or window.private:
                command.print_literal("Diagnóstico requer uma janela normal aberta.\n")
                return 1
            try:
                context = request(window.session, event="context", kind="chat")
                if request(window.session, "session")["Mode"] != "normal":
                    return 1
            except ChatError:
                context = None
            command.print_literal(diagnostics(context) + "\n")
            return 0
        if replacement:
            window, replacement = replacement, None
            window.set_application(application)
            window.present()
            if follow is not None:
                number, follow = follow, None
                draft = continuation_draft(window.history.db, number, window.private)
                if draft and not window.job and not window.recording and not window.text():
                    window.buffer.set_text(draft)
                    window.legacy = True
                    window.submit()
                    window.legacy = False
                elif not window.private and not window.job and not window.recording:
                    window.idle("Não foi possível preparar a próxima etapa. Confira o histórico de propostas.",
                                unread=True)
        else:
            window = activate(application)
        if window:
            window.schedule()
        if window and command.get_options_dict().contains("vtuber"):
            GLib.idle_add(window.vtuber.configure)
        return 0

    def open_notification(application_action, target):
        scope, number = target.unpack()
        for window in app.get_windows():
            if isinstance(window, ChatWindow) and window.inbox_scope == scope:
                if window.private is False and window.inbox.find(number, private=window.private):
                    if window.job or window.recording or window.installing:
                        window.present()
                        return
                    active = app.get_active_window()
                    if active is not window and active is not window.inbox_dialog:
                        return
                    window.open_notice(number)
                return

    notification_action = Gio.SimpleAction.new("open-notice", GLib.VariantType.new("(si)"))
    notification_action.connect("activate", open_notification)
    app.add_action(notification_action)
    app.connect("activate", activate)
    app.connect("command-line", launch)
    status = app.run(sys.argv)
    if hasattr(app, "handover"):
        channel, session, number, draft = app.handover
        with channel:
            payload = f"{session}\n{number or ''}\n{draft}"
            channel.sendall(payload.encode())
    return status


if __name__ == "__main__":
    raise SystemExit(main())
