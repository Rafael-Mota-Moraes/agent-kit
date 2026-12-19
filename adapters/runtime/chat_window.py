#!/usr/bin/python3
"""Janela de conversa do indicador do Cinnamon."""

import sqlite3
import sys
from threading import Thread
from time import monotonic
from uuid import uuid4

import gi
import desktop
import openai_voice as voice

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango
from avatar import Meter
from microphone import MicrophoneError, Recording
from vtuber import VTuber
from chat import ChatError, DATA, History, LIMIT, PrivateRequested, Reply, Speech, action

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
        self.recording = None
        self.connect("key-press-event", self.shortcut)
        self.connect("window-state-event", self.window_state)
        self.voice = voice.Settings(DATA / "voice.json")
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
        self.actions.set_valign(Gtk.Align.END)
        composer.add(self.actions)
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
        self.mic = button("audio-input-microphone", "Falar pelo microfone (Ctrl+M)",
                          self.toggle_mic, "mic")
        self.review = button("media-playback-stop", "Revisar", self.toggle_mic, "record", True)
        self.send = button("go-up", "Enviar mensagem", self.submit, "send")
        self.stop = button("media-playback-stop", "Parar resposta", self.cancel, "send")
        for control in (self.mic, self.review, self.send, self.stop):
            control.set_valign(Gtk.Align.END)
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

    def closed(self, *_):
        if self.recording:
            self.recording.cancel()
            self.recording = None
        self.stop_speech()
        self.vtuber.close()
        if self.job:
            self.job.cancel()
            self.job = None
        self.history.db.close()

    def changed(self, *_):
        self.placeholder.set_visible(not self.buffer.get_char_count())
        self.send.set_sensitive(bool(self.text()))
        if not self.job and not self.recording and not self.private:
            self.hint.set_text({
                "foto": "Descreva a imagem  ·  A geração usa sua cota do Codex",
                "melhorar": "Envia o código do chat ao Codex  ·  Testa uma cópia e aguarda sua revisão",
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
        if self.recording:
            self.discard_voice()
        self.session, self.private = session, private
        self.update_voice()
        self.turns = [] if private else self.history.turns(session)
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
            self.message(answer, attachment=self.attachments.get(index))
        if pending:
            self.message(pending, True)
        self.messages.show_all()
        GLib.idle_add(self.bottom)

    def message(self, text, user=False, attachment=None):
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
                self.render_attachment(answer, *attachment)
            self.last_listen = listen = style(Gtk.Button(), "quiet")
            listen.set_halign(Gtk.Align.START)
            self.speech_icon(listen, False)
            listen.connect("clicked", self.toggle_speech, text)
            answer.add(listen)
            row.pack_start(answer, True, True, 0)
        self.messages.add(row)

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
            ("applications-engineering", "Propor melhoria no chat", "/melhorar"),
        ):
            box.add(button(symbol, title, lambda p=prefix: select(p), "secondary", True))
        popover.connect("closed", lambda widget: widget.destroy())
        popover.show_all()
        popover.popup()

    def render_attachment(self, box, kind, data):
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
            control = button("text-x-generic", "Revisar alterações", lambda: self.review_patch(data), "quiet", True)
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

    def review_patch(self, data):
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
        for name in voice.VOICES:
            voices.append(name, "OpenAI · " + name.title())
        voices.append("local", "Local · Sem uso da API")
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

    def toggle_speech(self, control, text):
        if self.recording:
            return
        if self.speech:
            same = self.speaker is control
            self.stop_speech()
            if same:
                return
        if not self.private and self.voice.needs_setup():
            if not self.configure_voice():
                return
        try:
            playback = self.voice.reader(self.private) or Speech()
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

    def submit(self):
        if self.recording:
            self.recording.stop(send=True)
            return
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
        command = desktop.parse(question)
        mode = action(question)
        if self.private and (command or mode != "chat"):
            self.idle("As ações do agente estão disponíveis em conversas normais.")
            return
        if (command and not command[1].strip()) or question.casefold() in ("/google", "/abrir", "/fechar"):
            self.idle("Complete o comando antes de enviar.")
            return
        self.navigation.set_sensitive(False)
        self.listing.set_sensitive(False)
        self.delete.set_sensitive(False)
        self.editor.set_editable(False)
        self.buffer.set_text("")
        self.actions.hide()
        self.mic.hide()
        self.send.hide()
        self.stop.show()
        self.notice.set_text("Consultando o sistema…" if command else {
            "foto": "Gerando imagem…", "melhorar": "Preparando e testando uma proposta…",
            "aprender": "Guardando preferência…",
        }.get(mode, "Pensando…"))
        self.status.show()
        self.spinner.show()
        self.spinner.start()
        self.draw_messages(question)
        self.job = job = Reply()
        self.update_avatar()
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
        if command:
            self.finish(job, question, desktop.execute(command, self.confirm_close), "")
            return
        Thread(target=work, daemon=True).start()

    def switch_private(self, job, question, notice):
        if job is self.job:
            self.pending = None
            self.new(True)
            self.buffer.set_text(question)
            self.idle(notice, unread=True)

    def cancel(self):
        if self.job:
            self.job.cancel()
            self.finish(self.job, self.pending, "", "Envio interrompido.")

    def finish(self, job, question, answer, notice):
        if job is not self.job:
            return
        self.pending = None
        if answer:
            if job.attachment:
                self.attachments[len(self.turns)] = job.attachment
            self.turns.append((question, answer))
            if not self.private:
                try:
                    self.history.append(self.session, question, answer, job.attachment)
                    self.refresh_history()
                except sqlite3.Error:
                    notice = "Não foi possível salvar esta resposta no histórico."
        else:
            self.buffer.set_text(question)
        self.draw_messages()
        self.idle(notice, unread=True)
        if (answer and not self.private and self.vtuber.overlay
                and self.vtuber.profile.automatic and not self.voice.needs_setup()):
            self.toggle_speech(self.last_listen, answer)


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
    app = Gtk.Application(application_id="org.agentkit.Chat",
                          flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    app.add_main_option("vtuber", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                        "Configurar o avatar flutuante", None)

    def launch(application, command):
        window = activate(application)
        if window and command.get_options_dict().contains("vtuber"):
            GLib.idle_add(window.vtuber.configure)
        return 0

    app.connect("activate", activate)
    app.connect("command-line", launch)
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
