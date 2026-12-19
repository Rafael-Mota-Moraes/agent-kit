#!/usr/bin/python3
"""Janela de conversa do indicador do Cinnamon."""

import sqlite3
from threading import Thread
from uuid import uuid4

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango
from chat import ChatError, DATA, History, LIMIT, PrivateRequested, Reply, Speech

ROBOT = str(DATA / "icons/agent-kit-ready.svg")


def style(widget, name):
    widget.get_style_context().add_class(name)
    return widget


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


class ChatWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Agent Kit", default_width=970, default_height=690)
        self.set_icon_from_file(ROBOT)
        self.set_position(Gtk.WindowPosition.CENTER)
        style(self, "kit-chat")
        self.history = History(DATA / "conversations")
        self.job = None
        self.speech = None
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
        side.add(label("Codex  ·  Chat pessoal", "source"))

        main = column()
        layout.pack_start(main, True, True, 0)
        top = style(Gtk.Box(spacing=8), "topic")
        self.title_label = label("", "subject")
        self.title_label.set_ellipsize(Pango.EllipsizeMode.END)
        top.pack_start(self.title_label, True, True, 0)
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
        main.add(self.status)
        composer = style(Gtk.Box(spacing=8), "composer")
        self.editor = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False)
        self.editor.set_pixels_below_lines(3)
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
        self.send = button("go-up", "Enviar mensagem", self.submit, "send")
        self.stop = button("media-playback-stop", "Parar resposta", self.cancel, "send")
        for control in (self.send, self.stop):
            control.set_valign(Gtk.Align.END)
            composer.add(control)
        main.add(composer)
        self.hint = label("", "hint")
        self.hint.set_xalign(0.5)
        main.add(self.hint)
        self.show_all()
        self.new()

    def closed(self, *_):
        self.stop_speech()
        if self.job:
            self.job.cancel()
            self.job = None
        self.history.db.close()

    def changed(self, *_):
        self.placeholder.set_visible(not self.buffer.get_char_count())
        self.send.set_sensitive(bool(self.text()))

    def text(self):
        return self.buffer.get_text(*self.buffer.get_bounds(), False).strip()

    def key(self, _, event):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not event.state & Gdk.ModifierType.SHIFT_MASK:
            self.submit()
            return True
        return False

    def new(self, private=False):
        self.open_session("chat-" + uuid4().hex, private)

    def open_session(self, session, private=False):
        self.session, self.private = session, private
        self.turns = [] if private else self.history.turns(session)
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
            self.hint.set_text("Sem histórico ou gravação no Kit  ·  Mensagens enviadas ao Codex")
        else:
            title = " ".join(self.turns[0][0].split())[:80] if self.turns else "Nova conversa"
            self.title_label.set_text(title)
            self.hint.set_text("Enter para enviar  ·  Shift + Enter para pular linha")

    def forget(self):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, text="Excluir do histórico?")
        dialog.format_secondary_text("A conversa sairá desta lista. As memórias do Agent Kit serão mantidas.")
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
        for question, answer in self.turns:
            self.message(question, True)
            self.message(answer)
        if pending:
            self.message(pending, True)
        self.messages.show_all()
        GLib.idle_add(self.bottom)

    def message(self, text, user=False):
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
            listen = style(Gtk.Button(), "quiet")
            listen.set_halign(Gtk.Align.START)
            self.speech_icon(listen, False)
            listen.connect("clicked", self.toggle_speech, text)
            answer.add(listen)
            row.pack_start(answer, True, True, 0)
        self.messages.add(row)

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

    def toggle_speech(self, control, text):
        if self.speech:
            same = self.speaker is control
            self.stop_speech()
            if same:
                return
        self.speech = playback = Speech()
        self.speaker = control
        self.speech_icon(control, True)

        def play():
            warning = ""
            try:
                playback.play(text)
            except ChatError as error:
                warning = str(error)
            GLib.idle_add(self.speech_done, playback, warning)

        # Ao fechar a janela, aguarde o cancelamento da fala no serviço local.
        Thread(target=play).start()

    def speech_done(self, playback, warning):
        if playback is not self.speech:
            return
        self.stop_speech()
        if warning:
            self.notice.set_text(warning)
            self.status.show()

    def bottom(self):
        if not self.feed.get_realized():
            return
        adj = self.feed.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())

    def idle(self, notice=""):
        self.job = None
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

    def submit(self):
        question = self.text()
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
        self.navigation.set_sensitive(False)
        self.listing.set_sensitive(False)
        self.delete.set_sensitive(False)
        self.editor.set_editable(False)
        self.buffer.set_text("")
        self.send.hide()
        self.stop.show()
        self.notice.set_text("Pensando…")
        self.status.show_all()
        self.spinner.start()
        self.draw_messages(question)
        self.job = job = Reply()
        args = self.session, list(self.turns), question, self.private

        def work():
            try:
                answer, notice = job.run(*args)
            except PrivateRequested as error:
                GLib.idle_add(self.switch_private, job, question, str(error))
                return
            except ChatError as error:
                answer, notice = "", str(error)
            except (OSError, ValueError, KeyError, TypeError):
                answer, notice = "", "Falha na comunicação com o Codex. Tente novamente."
            GLib.idle_add(self.finish, job, question, answer, notice)

        self.pending = question
        Thread(target=work, daemon=True).start()

    def switch_private(self, job, question, notice):
        if job is self.job:
            self.pending = None
            self.new(True)
            self.buffer.set_text(question)
            self.idle(notice)

    def cancel(self):
        if self.job:
            self.job.cancel()
            self.finish(self.job, self.pending, "", "Envio interrompido.")

    def finish(self, job, question, answer, notice):
        if job is not self.job:
            return
        self.pending = None
        if answer:
            self.turns.append((question, answer))
            if not self.private:
                try:
                    self.history.append(self.session, question, answer)
                    self.refresh_history()
                except sqlite3.Error:
                    notice = "Não foi possível salvar esta resposta no histórico."
        else:
            self.buffer.set_text(question)
        self.draw_messages()
        self.idle(notice)


def activate(app):
    try:
        window = app.get_active_window() or ChatWindow(app)
        window.present()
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
    app = Gtk.Application(application_id="org.agentkit.Chat")
    app.connect("activate", activate)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
