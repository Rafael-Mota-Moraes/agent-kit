"""Avatar flutuante do Cinnamon. Este módulo não recebe mensagens nem credenciais."""

from dataclasses import replace
from math import pi, sin
from pathlib import Path
from time import monotonic

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

if __package__:
    from .avatar import MAX_SIZE, MIN_SIZE, Profile
else:
    from avatar import MAX_SIZE, MIN_SIZE, Profile


def decode(data):
    if not data:
        return None
    if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError
    w, h = (int.from_bytes(data[i:i+4], "big") for i in (16, 20))
    if not 0 < w * h <= 16777216 or max(w, h) > 8192:
        raise ValueError
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    ratio = min(1, 960 / max(w, h))
    loader.set_size(max(1, round(w * ratio)), max(1, round(h * ratio)))
    loader.write(data)
    loader.close()
    image = loader.get_pixbuf()
    if image is None:
        raise ValueError
    return image


def import_png(path):
    if not path.is_file() or not 0 < path.stat().st_size <= 16 << 20:
        raise ValueError
    image = decode(path.read_bytes())
    if image is None:
        raise ValueError
    # Salva pixels normalizados sem o caminho original nem os metadados do arquivo.
    return bytes(image.save_to_bufferv("png", [], [])[1])


def rounded(ctx, x, y, w, h, radius, color):
    ctx.new_sub_path()
    for i, (cx, cy) in enumerate(((x+w-radius, y+radius), (x+w-radius, y+h-radius),
                                 (x+radius, y+h-radius), (x+radius, y+radius))):
        ctx.arc(cx, cy, radius, (i-1)*pi/2, i*pi/2)
    ctx.close_path()
    if isinstance(color, cairo.Pattern):
        ctx.set_source(color)
    else:
        ctx.set_source_rgba(*color)
    ctx.fill()


def robot(ctx, t, level, thinking):
    shell = cairo.LinearGradient(19, 0, 79, 87)
    shell.add_color_stop_rgb(0, 1, .95, 1)
    shell.add_color_stop_rgb(.5, .78, .62, 1)
    shell.add_color_stop_rgb(1, .42, .18, .94)
    ink, light, violet = (.13, .06, .22), (.98, .93, 1), (.58, .31, 1)
    rounded(ctx, 34, 61, 32, 25, 12, ink)
    rounded(ctx, 35, 62, 30, 23, 11, shell)
    rounded(ctx, 45, 72, 10, 5, 2.5, ink)
    rounded(ctx, 47, 73, 6, 2, 1, light)
    for side in (-1, 1):
        y = 65 + 2*sin(t*2.6 + side) - level*5
        rounded(ctx, 44+side*24, y, 12, 15, 6, ink)
        rounded(ctx, 45+side*24, y+1, 10, 13, 5, shell)
    ctx.save()
    ctx.translate(50, 42)
    ctx.rotate(.04*sin(t*1.7) + (.12 if thinking else 0))
    ctx.translate(-50, -42)
    rounded(ctx, 48.5, 10, 3, 14, 1.5, violet)
    rounded(ctx, 46, 7, 8, 8, 4, shell)
    rounded(ctx, 48, 8.5, 3, 2, 1, light)
    rounded(ctx, 10, 35, 80, 21, 8, ink)
    rounded(ctx, 11, 36, 78, 19, 7, violet)
    rounded(ctx, 16, 19, 68, 49, 18, ink)
    rounded(ctx, 17, 20, 66, 47, 17, shell)
    rounded(ctx, 23, 28, 54, 32, 13, ink)
    rounded(ctx, 24, 29, 52, 30, 12, (.055, .035, .105))
    if thinking:
        for i in range(3):
            rounded(ctx, 36+i*11, 42-3*sin(6*t-i), 5, 5, 2.5, light)
    else:
        blink = abs(t % 4.5 - 4.3) < .08
        for x in (35, 60):
            rounded(ctx, x, 42 if blink else 37, 5, 1.6 if blink else 10,
                    .8 if blink else 2.5, light)
            rounded(ctx, x-1, 48, 7, 2, 1, (.86, .52, 1, .65))
        if level > .08:
            rounded(ctx, 46, 47, 8, 2+6*level, 1+3*level, light)
        else:
            ctx.set_source_rgb(*light)
            ctx.set_line_width(1.7)
            ctx.arc(50, 46, 4, .2*pi, .8*pi)
            ctx.stroke()
    ctx.restore()


class Portrait(Gtk.DrawingArea):
    def __init__(self, profile, state):
        super().__init__()
        self.state = state
        self.load(profile)
        self.connect("draw", self.paint)
        self.timer = GLib.timeout_add(40, self.tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self.timer))

    def tick(self):
        if self.get_mapped():
            self.queue_draw()
        return True

    def load(self, profile):
        self.idle, self.talking = decode(profile.idle), decode(profile.talking)

    def paint(self, _, ctx):
        t = monotonic()
        thinking, level = self.state()
        w, h = self.get_allocated_width(), self.get_allocated_height()
        unit = min(w, h) / 100
        ctx.save()
        ctx.translate((w-100*unit)/2, (h-100*unit)/2)
        ctx.scale(unit, unit)
        rounded(ctx, 30, 91, 40, 3, 1.5, (.15, .05, .25, .24))
        ctx.translate(0, 1.5*sin(t*2.5)-3*level)
        image = self.talking if level > .09 and self.talking else self.idle
        if image:
            iw, ih = image.get_width(), image.get_height()
            k = 88 / max(iw, ih)
            ctx.save()
            ctx.translate((100-iw*k)/2, 91-ih*k)
            ctx.scale(k, k)
            Gdk.cairo_set_source_pixbuf(ctx, image, 0, 0)
            ctx.paint()
            ctx.restore()
        else:
            robot(ctx, t, level, thinking)
        ctx.restore()


class Overlay(Gtk.Window):
    def __init__(self, owner):
        super().__init__(title="Avatar do Agent Kit", decorated=False, resizable=False)
        self.owner = owner
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_app_paintable(True)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.connect("draw", self.background)
        self.drag = None
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.connect("button-press-event", self.press)
        self.connect("motion-notify-event", self.motion)
        self.connect("configure-event", self.moved)
        self.connect("delete-event", self.dismiss)
        self.portrait = Portrait(owner.profile, owner.state)
        layer = Gtk.Overlay()
        layer.add(self.portrait)
        self.add(layer)
        controls = Gtk.Box(spacing=4, halign=Gtk.Align.END, valign=Gtk.Align.END)
        controls.get_style_context().add_class("avatar-controls")
        layer.add_overlay(controls)

        def button(icon, title, action):
            control = Gtk.Button.new_from_icon_name(icon + "-symbolic", Gtk.IconSize.BUTTON)
            control.set_tooltip_text(title)
            control.get_accessible().set_name(title)
            control.connect("clicked", lambda *_: action())
            controls.add(control)
            return control

        chat = owner.chat
        self.message = button("mail-unread", "Ver conversa", self.show_chat)
        self.discard = button("window-close", "Descartar gravação", chat.discard_voice)
        self.clock = Gtk.Label(label="0:00")
        controls.add(self.clock)
        self.spinner = Gtk.Spinner()
        controls.add(self.spinner)
        self.mic = button("audio-input-microphone", "Falar com o agente", chat.toggle_mic)
        self.send = button("go-up", "Parar e enviar a fala", self.send_voice)
        self.review = button("document-edit", "Revisar com o rascunho no chat", self.send_voice)
        for item in (self.mic, self.send, self.review):
            item.get_style_context().add_class("primary")
        size = owner.profile.size
        self.set_default_size(size, size)
        self.portrait.set_size_request(size, size)
        display = self.get_display()
        pos = owner.profile.position
        monitor = display.get_monitor_at_point(*pos) if pos else display.get_primary_monitor()
        self.move(*owner.profile.place((monitor or display.get_monitor(0)).get_workarea()))
        self.show_all()
        self.update_controls()

    def show_chat(self):
        self.owner.chat.deiconify()
        self.owner.chat.present_with_time(Gtk.get_current_event_time())

    def send_voice(self):
        chat = self.owner.chat
        if not chat.recording:
            return
        # Nunca envie junto um rascunho que pode estar oculto na janela minimizada.
        if chat.text():
            chat.toggle_mic()
            self.show_chat()
        else:
            chat.submit()

    def update_controls(self, unread=False):
        chat = self.owner.chat
        recording = chat.recording
        listening = recording is not None and not recording.finish.is_set()
        busy = chat.job is not None or (recording is not None and not listening)
        draft = listening and bool(chat.text())
        self.mic.set_visible(not busy and not listening)
        self.message.set_visible(unread and not chat.is_active() and not busy and not listening)
        self.discard.set_visible(recording is not None)
        self.send.set_visible(listening and not draft)
        self.review.set_visible(draft)
        self.clock.set_visible(listening)
        if listening:
            self.clock.set_text("0:00")
        self.spinner.set_visible(busy)
        self.spinner.set_property("active", busy)

    def background(self, _, ctx):
        ctx.save()
        ctx.set_operator(cairo.OPERATOR_SOURCE)
        if self.is_composited():
            ctx.set_source_rgba(0, 0, 0, 0)
        else:
            ctx.set_source_rgb(.09, .07, .14)
        ctx.paint()
        ctx.restore()
        return False

    def moved(self, _, event):
        position = (event.x, event.y)
        if self.owner.profile.position != position:
            self.owner.profile.position = position
            self.owner.save_position()

    def dismiss(self, *_):
        self.owner.chat.discard_voice()
        self.owner.disable()
        return True

    def press(self, _, event):
        self.drag = None
        if event.button == 2:
            self.show_chat()
            self.owner.chat.toggle_mic()
        elif event.button == 3:
            self.owner.configure()
        elif event.button == 1 and event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            self.show_chat()
        elif event.button == 1:
            self.drag = int(event.x_root), int(event.y_root)
        return True

    def motion(self, _, event):
        if self.drag and event.state & Gdk.ModifierType.BUTTON1_MASK:
            if self.drag_check_threshold(*self.drag, int(event.x_root), int(event.y_root)):
                self.begin_move_drag(1, *self.drag, event.time)
                self.drag = None
        return True


class VTuber:
    def __init__(self, chat, path):
        self.chat, self.path = chat, path
        self.overlay = self.dialog = self.timer = None
        try:
            self.profile = Profile.load(path)
            if self.profile.enabled:
                self.overlay = Overlay(self)
        except (OSError, ValueError, TypeError, GLib.Error):
            self.profile = Profile()
            self.warn("Perfil do avatar indisponível. Reconfigure em Avatar flutuante.")

    def state(self):
        meter = getattr(self.chat.speech, "meter", None)
        return self.chat.job is not None, meter.current() if meter else 0

    def warn(self, message):
        self.chat.notice.set_text(message)
        self.chat.status.show()

    def save_position(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(450, self.flush)

    def flush(self):
        self.timer = None
        try:
            self.profile.save(self.path)
        except OSError:
            self.warn("Não foi possível salvar a posição do avatar.")
        return False

    def close(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.flush()
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None

    def disable(self):
        self.close()
        self.profile.enabled = False
        self.flush()

    def configure(self):
        if self.chat.recording:
            return
        if self.dialog:
            self.dialog.present()
            return
        self.chat.present()
        draft = replace(self.profile)
        dialog = self.dialog = Gtk.Dialog(title="Avatar flutuante", transient_for=self.chat,
                                         modal=True, resizable=False, destroy_with_parent=True)
        dialog.get_style_context().add_class("kit-chat")
        if draft.enabled:
            dialog.add_button("Desativar", Gtk.ResponseType.REJECT)
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        apply = dialog.add_button("Salvar" if draft.enabled else "Ativar", Gtk.ResponseType.OK)
        apply.get_style_context().add_class("primary")

        def box(gap):
            return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=gap)

        def label(text, name="muted"):
            item = Gtk.Label(label=text, xalign=0)
            item.get_style_context().add_class(name)
            return item

        body = box(14)
        body.set_border_width(20)
        dialog.get_content_area().add(body)
        body.add(label("Aparência e voz", "brand"))
        row = Gtk.Box(spacing=20)
        body.add(row)
        left = box(4)
        left.get_style_context().add_class("portrait")
        row.add(left)
        demo = Gtk.ToggleButton(label="Simular fala")

        def preview_state():
            return False, .5 + .5*sin(monotonic()*15) if demo.get_active() else 0

        try:
            preview = Portrait(draft, preview_state)
        except (ValueError, GLib.Error):
            draft.idle = draft.talking = b""
            preview = Portrait(draft, preview_state)
        preview.set_size_request(184, 184)
        left.add(preview)
        left.add(demo)
        options = box(8)
        options.set_size_request(280, -1)
        row.add(options)
        options.add(label("Imagens PNG", "subject"))
        idle = Gtk.Button()
        talking = Gtk.Button()
        reset = Gtk.Button(label="Usar robô do Kit")
        for item in (idle, talking, reset):
            options.add(item)
            item.get_style_context().add_class("frame-picker")
        options.add(label("Tamanho na tela", "subject"))
        size = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, MIN_SIZE, MAX_SIZE, 8)
        size.set_value(draft.size)
        size.set_digits(0)
        size.set_value_pos(Gtk.PositionType.RIGHT)
        options.add(size)
        automatic = Gtk.CheckButton(label="Ler novas respostas automaticamente")
        automatic.set_active(draft.automatic)
        body.add(automatic)
        body.add(label("Usa a voz do chat e pode gerar custos na API. Não se aplica ao modo privado."))
        body.add(label("Clique no microfone para falar e na seta para enviar.\n"
                       "Arraste para mover. Clique duas vezes para abrir o chat.\n"
                       "Clique com o botão direito para configurar.\n"
                       "O avatar e os ajustes ficam só neste computador."))
        error = label("", "subject")
        body.add(error)

        def refresh():
            idle.set_label("Trocar imagem em repouso" if draft.idle else "Escolher imagem em repouso")
            talking.set_label("Trocar imagem de fala" if draft.talking else "Adicionar fala (opcional)")
            talking.set_sensitive(bool(draft.idle))
            reset.set_sensitive(bool(draft.idle))
            preview.load(draft)
            error.hide()

        def choose(_, field):
            picker = Gtk.FileChooserDialog(title="Escolha uma imagem PNG", transient_for=dialog,
                                           action=Gtk.FileChooserAction.OPEN, local_only=True)
            picker.add_button("Cancelar", Gtk.ResponseType.CANCEL)
            picker.add_button("Escolher", Gtk.ResponseType.OK)
            png = Gtk.FileFilter()
            png.set_name("Imagens PNG")
            png.add_mime_type("image/png")
            picker.add_filter(png)
            try:
                if picker.run() == Gtk.ResponseType.OK and picker.get_filename():
                    image = import_png(Path(picker.get_filename()))
                    setattr(draft, field, image)
                    if field == "idle":
                        draft.talking = b""
                    refresh()
                    demo.set_active(field == "talking")
            except (OSError, GLib.Error, ValueError):
                error.set_text("Use um PNG válido com até 16 MiB e 16 megapixels.")
                error.show()
            finally:
                picker.destroy()

        def restore(*_):
            draft.idle = draft.talking = b""
            refresh()

        idle.connect("clicked", choose, "idle")
        talking.connect("clicked", choose, "talking")
        reset.connect("clicked", restore)
        dialog.show_all()
        refresh()
        while True:
            result = dialog.run()
            if result == Gtk.ResponseType.REJECT:
                self.disable()
            if result != Gtk.ResponseType.OK:
                break
            draft.enabled, draft.size = True, int(size.get_value())
            draft.automatic = automatic.get_active()
            try:
                draft.save(self.path)
            except OSError:
                error.set_text("Não foi possível salvar o perfil na pasta privada do Kit.")
                error.show()
                continue
            if self.timer:
                GLib.source_remove(self.timer)
                self.timer = None
            self.close()
            self.profile = draft
            self.overlay = Overlay(self)
            break
        dialog.destroy()
        self.dialog = None
