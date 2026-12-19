"""Ações locais solicitadas diretamente pela pessoa, sem comandos de shell."""

import os
import re
import unicodedata
from urllib.parse import urlencode

ALIASES = {
    "calculadora": "calculator", "chrome": "google chrome", "google chrome": "google chrome",
    "navegador web firefox": "firefox", "mozilla firefox": "firefox", "nemo": "arquivos",
    "vs code": "visual studio code", "vscode": "visual studio code", "code": "visual studio code",
    "gnome terminal": "terminal", "gnome terminal server": "terminal",
    "gnome calculator": "calculator", "xed": "editor de texto",
}


def normalize(name):
    text = unicodedata.normalize("NFKD", name.casefold())
    text = " ".join(re.findall(r"[a-z0-9]+", text))
    return ALIASES.get(text, text)


def parse(text):
    if "\n" in text:
        return None
    text = re.sub(r"^(?:por favor[ ,]+)?(?:(?:vo[cç][eê] )?pode )?", "", text.strip(), flags=re.I)
    hit = re.fullmatch(r"(?:/google|(?:pesquis[ae]r?|busc[ae]r?|procur[ae]r?) no google)"
                       r"[\s,:]+(?:por )?(.+)", text, re.I)
    if not hit:
        hit = re.fullmatch(r"(?:pesquis[ae]r?|busc[ae]r?|procur[ae]r?) (.+) no google[.?!]?", text, re.I)
    if hit:
        return "google", hit[1].strip()
    hit = re.fullmatch(r"(/abrir|abr[ae]|abrir|/fechar|fech[ae]r?) (?:o |a )?(.{1,80}?)"
                       r"(?:,? por favor)?[.!?]?", text, re.I)
    if hit:
        return ("open" if hit[1].lower().lstrip("/").startswith("abr") else "close"), hit[2]
    return None


def matches(target, names):
    return bool(normalize(target)) and any(normalize(name) == normalize(target) for name in names if name)


def close_window(target, confirm):
    import gi
    try:
        gi.require_version("Wnck", "3.0")
        gi.require_version("GdkX11", "3.0")
        from gi.repository import Gdk, GdkX11, Wnck
    except (ValueError, ImportError):
        return "O fechamento de janelas requer Wnck 3 e uma sessão X11."
    display = Gdk.Display.get_default()
    if not isinstance(display, GdkX11.X11Display):
        return "O fechamento de janelas requer uma sessão X11."
    screen = Wnck.Screen.get_default()
    if not screen:
        return "Não consegui consultar janelas nesta sessão."
    screen.force_update()
    windows = []
    for win in reversed(screen.get_windows_stacked()):
        if win.is_skip_tasklist() or win.get_pid() == os.getpid():
            continue
        app = win.get_application()
        if matches(target, (win.get_class_group_name(), win.get_class_instance_name(),
                            app.get_name() if app else "", win.get_name())):
            windows.append(win)
    if not windows:
        return "Não encontrei uma janela desse aplicativo."
    choice = confirm([win.get_name() for win in windows])
    if choice is None:
        return "Fechamento cancelado."
    win = windows[choice]
    screen.force_update()
    if win not in screen.get_windows():
        return "A janela já foi fechada."
    win.close(display.get_user_time())
    return "Solicitei o fechamento da janela. Confira se o aplicativo pede para salvar alterações."


def execute(command, confirm):
    from gi.repository import Gio, GLib
    kind, target = command
    try:
        if kind == "close":
            return close_window(target, confirm)
        if kind == "google" or normalize(target) in ("google", "navegador"):
            uri = "https://www.google.com/"
            if kind == "google":
                uri += "search?" + urlencode({"q": target})
            Gio.AppInfo.launch_default_for_uri(uri, None)
            return "Solicitei a abertura do Google no navegador."
        if normalize(target) == "terminal" and os.access("/usr/bin/x-terminal-emulator", os.X_OK):
            GLib.spawn_async(["/usr/bin/x-terminal-emulator"], working_directory=os.path.expanduser("~"))
            return "Solicitei a abertura do terminal."
        apps = [app for app in Gio.AppInfo.get_all() if app.should_show() and
                matches(target, (app.get_display_name(), app.get_name(),
                                 (app.get_id() or "").removesuffix(".desktop").split(".")[-1]))]
        if not apps:
            return "Não encontrei esse aplicativo. Use o nome que aparece no menu do sistema."
        if len(apps) > 1:
            return "Há vários aplicativos com esse nome. Tente o nome completo do menu."
        apps[0].launch([], None)
        return "Solicitei a abertura de " + apps[0].get_display_name() + "."
    except GLib.Error:
        return "O sistema não conseguiu concluir a ação."
