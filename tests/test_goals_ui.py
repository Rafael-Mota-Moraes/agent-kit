"""Abre GTK em display Broadway descartável e sem serviço de usuário."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


class Panel(unittest.TestCase):
    @unittest.skipUnless(shutil.which("broadwayd"), "Requer GTK Broadway")
    def test_objectives_and_private_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(PATH="/usr/bin:/bin", HOME=tmp, XDG_RUNTIME_DIR=tmp,
                       GDK_BACKEND="broadway", BROADWAY_DISPLAY=":86")
            icons = home / ".local/share/agent-kit/icons"
            icons.mkdir(parents=True)
            runtime = Path(__file__).resolve().parents[1] / "adapters/runtime"
            shutil.copy(runtime / "robot.svg", icons / "agent-kit-ready.svg")
            with subprocess.Popen(["broadwayd", "-u", str(home / "web"), ":86"], env=env) as daemon:
                try:
                    for _ in range(100):
                        if (home / "broadway87.socket").exists():
                            break
                        time.sleep(.02)
                    subprocess.run(["/usr/bin/python3", "-B", "-c", """
import chat_window as ui
from gi.repository import GLib, Gtk
window = ui.ChatWindow(None)
assert not any(w.get_accessible().get_name() == "Melhorias" for w in window.navigation.get_children())
env = ui.capabilities.environment(ui.DATA)
db = window.history.db
gid = ui.goals.create(db, "Ajustar leitura", env, consent=True)
def respond(response):
    def fire():
        dialogs = [d for d in Gtk.Window.list_toplevels() if isinstance(d, Gtk.Dialog) and d.get_visible()]
        if not dialogs:
            return True
        dialogs[-1].response(response)
        return False
    GLib.timeout_add(30, fire)
respond(1)
window.objectives()
assert db.execute("SELECT state FROM goals").fetchone()[0] == ui.goals.PAUSED
respond(2)
assert window.consent() == 2
from unittest.mock import patch
import time
question = "Implementa uma melhoria pra gente acompanhar isso então"
window.turns = [("Como acompanhar o aprendizado?", "Sugiro um monitor diário.")]
def submit(choice):
    window.buffer.set_text(question)
    respond(choice)
    window.submit()
    wait_for_reply()
def wait_for_reply():
    deadline = time.monotonic() + 3
    while window.job and time.monotonic() < deadline:
        GLib.MainContext.default().iteration(False)
        time.sleep(.005)
    assert not window.job
def improve(job, goal):
    job.attachment = ("patch", b"teste")
    return "Para revisar"
with patch.object(window, "schedule"), patch("chat.memory", return_value=[]), patch("chat.request"), \
     patch("chat.codex_path", return_value=("codex", "/bin")), patch.object(ui.Reply, "improve", improve), \
     patch.object(ui.Reply, "generate", return_value="Só conversa") as generate:
    submit(-1)
    assert window.text() == question
    submit(2)
    assert window.turns[-1][0] == question
    goal, = db.execute("SELECT original FROM goals ORDER BY id DESC LIMIT 1").fetchone()
    assert question in goal and "monitor diário" in goal
    window.turns.pop()
    submit(1)
    assert db.execute("SELECT goal FROM proposals").fetchone() == (goal,)
    generate.assert_not_called()
    submit(3)
    assert window.turns[-1] == (question, "Só conversa")
    assert db.execute("SELECT count(*) FROM proposals").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM goals").fetchone()[0] == 2
    def implement_buttons(widget, title="Implementar"):
        if isinstance(widget, Gtk.Button) and widget.get_accessible().get_name() == title:
            yield widget
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                yield from implement_buttons(child, title)
    window.new()
    window.history.append(window.session, "Como acompanhar?", "Sugiro criar um Monitor de Aprendizado.")
    window.history.append(window.session, "Sugiro criar um botão", "Entendido.")
    window.history.append(window.session, "E a voz?", "Posso ajustar o volume.", ("chat", b"1"))
    window.history.append(window.session, "Explique", "Sugiro criar um monitor.", ("chat", b"0"))
    window.open_session(window.session)
    first, second = implement_buttons(window.messages)
    window.buffer.set_text("rascunho em edição")
    with patch.object(window, "consent", side_effect=AssertionError("não deve perguntar")), \
         patch.object(window, "manage", return_value="Instalada") as manage:
        first.clicked()
        live = window.job.log
        assert live.get_expanded() and "Solicitação recebida" in live.entries
        window.update_progress(window.job, "senha: fictícia")
        assert "fictícia" not in live.entries and "omitidos" in live.entries
        window.job.attachment = ("patch", b"resultado tardio")
        window.cancel()
        assert not window.job and window.text() == "rascunho em edição"
        assert "interrompido" in window.logs[len(window.turns)-1]
        manage.assert_not_called()
        first, second = implement_buttons(window.messages)
        with patch.object(ui.Reply, "improve", side_effect=ui.ChatError("Proposta descartada.")):
            first.clicked()
            wait_for_reply()
        manage.assert_not_called()
        window.open_session(window.session)
        window.buffer.set_text("rascunho em edição")
        retry, = implement_buttons(window.messages, "Tentar novamente")
        retry.clicked()
        wait_for_reply()
        manage.assert_called_once()
        job, operation, authorization = manage.call_args.args
        assert operation == ("aplicar", 2, "")
        assert authorization == ("aplicar", 2, ui.upgrades.digest(b"teste"))
        assert window.turns[-1][1].startswith("Instalada")
        assert db.execute("SELECT count(*) FROM proposals").fetchone()[0] == 2
    goal, = db.execute("SELECT goal FROM proposals ORDER BY id DESC LIMIT 1").fetchone()
    assert "Monitor de Aprendizado" in goal and "volume" not in goal
    assert "rascunho" not in goal and window.text() == "rascunho em edição"
    assert all(btn.get_sensitive() for btn in implement_buttons(window.messages))
    generate.assert_called_once()
    window.new()
    window.history.append(window.session, "Como ficaria?", "Sugiro redesenhar a interface.")
    window.history.append(window.session, "Implemente essa sugestão.",
                          "Conteúdo sensível na proposta. Preparação suspensa.", log="Registro anterior")
    window.open_session(window.session)
    legacy, = implement_buttons(window.messages, "Implementar sugestão anterior")
    with patch.object(window, "submit") as select:
        legacy.clicked()
        select.assert_called_once_with(suggestion=0)
respond(-1)
window.improvements()
window.new(True)
window.turns = [("Sugestões?", "Sugiro criar um monitor.")]
window.draw_messages()
assert not list(implement_buttons(window.messages))
assert not window.logs
window.improvements()
window.schedule()
assert window.worker is None
window.destroy()
"""], cwd=runtime, env=env, timeout=12, check=True)
                finally:
                    daemon.terminate()

    @unittest.skipUnless(shutil.which("broadwayd") and shutil.which("dbus-run-session"), "Requer GTK e D-Bus")
    def test_installed_window(self):
        from test_conversation import QUESTIONS
        import json
        import os
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            build = dict(HOME=tmp, PATH=os.environ["PATH"])
            for name in ("GOCACHE", "GOMODCACHE"):
                build[name] = subprocess.check_output(["go", "env", name], text=True).strip()
            subprocess.run([root / "install.sh", "indicator"], env=build, input="s\n", text=True,
                           stdout=subprocess.DEVNULL, check=True, timeout=90)
            cli = home / ".local/bin/codex"
            cli.write_text("""#!/usr/bin/python3
import json, sys
body = json.loads(sys.stdin.read().rsplit("\\n", 1)[-1])
assert body["consulta ao Palácio"] == "estruturada"
keys = ["inventário local", "inventário local", "memórias", "histórico de melhorias",
        "objetivos recentes", "prioridades sugeridas", "inventário local", "autoavaliação da fila"]
index = """ + repr(QUESTIONS) + """.index(body["mensagem atual"])
assert keys[index] in body
assert body["estado operacional"]["ativos"] == 0
if index == 2:
    assert "filtro sintético" in str(body["memórias"])
assert "--output-schema" in sys.argv
answer = json.dumps(dict(answer="Verificado "+str(index), implementable=False))
print(json.dumps(dict(type="item.completed",item=dict(type="agent_message",text=answer))))
""")
            cli.chmod(0o700)
            env = dict(PATH="/usr/bin:/bin", HOME=tmp, XDG_RUNTIME_DIR=tmp, NO_AT_BRIDGE="1", GIO_USE_VFS="local",
                       GDK_BACKEND="broadway", BROADWAY_DISPLAY=":87")
            folder = home / ".local/share/agent-kit/chat"
            # O clique pode gravar nas fontes. Use uma origem descartável até para o teste da janela.
            source = home / "repo"
            for name in ("adapters/runtime", "tests"):
                shutil.copytree(root / name, source / name, ignore=shutil.ignore_patterns("__pycache__"))
            (folder / "source.txt").write_text(str(source))
            with subprocess.Popen(["broadwayd", "-u", str(home / "web"), ":87"], env=env) as display, \
                 subprocess.Popen([home / ".local/bin/agent-kit", "serve"], env=env, cwd=home) as service:
                try:
                    for _ in range(100):
                        if (home / "broadway88.socket").exists() and list(home.glob("agent-kit-*.sock")):
                            break
                        time.sleep(.03)
                    subprocess.run(["dbus-run-session", "--", "/usr/bin/python3", "-B", "-c", """
import json, sys, time, subprocess
import chat_window as ui
from gi.repository import Gtk, GLib, Gdk
window = ui.ChatWindow(None)
ui.request(window.session, event="start")
ui.request(window.session, "remember", kind="experience", text="O filtro sintético é útil")
for i, question in enumerate(json.loads(sys.argv[1])):
    window.buffer.set_text(question)
    window.submit()
    deadline = time.monotonic()+7
    while window.job and time.monotonic()<deadline:
        GLib.MainContext.default().iteration(False)
        time.sleep(.005)
    assert window.turns[-1] == (question, "Verificado "+str(i)), i
from unittest.mock import patch
from pathlib import Path
source = Path.home() / "repo"
assert Path("source.txt").read_text() == str(source)
window.history.append(window.session, "Melhorar o avatar", "Sugiro adicionar um limite de tamanho.")
window.open_session(window.session)
window.buffer.set_text("rascunho preservado")
def children(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from children(child)
implement, = [w for w in children(window.messages)
              if isinstance(w, Gtk.Button) and w.get_accessible().get_name() == "Implementar"]
test = "import unittest\\nfrom adapters.runtime import avatar\\nclass Size(unittest.TestCase):\\n    def test_marker(self):\\n        self.assertEqual(avatar.TEST_SIZE, 320)\\n"
proposal = dict(summary="Redesenha o avatar com limite de tamanho.", edits=[dict(file="adapters/runtime/avatar.py",
                before="MIN_SIZE, MAX_SIZE = 120, 420", after="MIN_SIZE, MAX_SIZE = 120, 420\\nTEST_SIZE = 320")], tests=test)
clarification = dict(summary="Qual tamanho?", edits=[], tests="")
with patch.object(ui.Reply, "propose", side_effect=[json.dumps(clarification), json.dumps(proposal)]) as model, \
     patch.object(ui.Restart, "__call__") as restart, patch.object(window, "consent") as consent:
    implement.clicked()
    assert window.job.log.get_expanded()
    deadline = time.monotonic()+20
    replied = False
    while window.job and time.monotonic()<deadline:
        GLib.MainContext.default().iteration(False)
        if not replied:
            for widget in children(window.messages):
                if isinstance(widget, Gtk.Entry):
                    widget.set_text("320 pixels")
                    widget.emit("activate")
                    replied = True
                    break
        time.sleep(.005)
    assert replied and not window.job
    assert model.call_count == 2 and "320 pixels" in model.call_args.args[-1]
    consent.assert_not_called()
    assert "aplicada" in window.turns[-1][1], (window.turns[-1], window.notice.get_text())
    assert "Redesenha o avatar" in window.turns[-1][1]
    restart.assert_called_once()
    assert window.text() == "rascunho preservado"
    proposals = ui.upgrades.proposals(window.history.db)
    assert len(proposals) == 1 and proposals[0].state == ui.upgrades.APPLIED
    assert "320 pixels" in proposals[0].goal and "rascunho" not in proposals[0].goal
    log = window.history.logs(window.session)[len(window.turns)-1]
    assert "320 pixels" not in log and "rascunho" not in log and "Qual tamanho?" not in log
    assert "Aguardando um esclarecimento" in log
    assert log.index("Mudança validada") < log.index("Salvando backup") < log.index("Chat reiniciado")
    window.open_session(window.session)
    saved, = [w for w in children(window.messages) if isinstance(w, ui.ImprovementLog)]
    assert not saved.get_expanded() and saved.entries == log
    assert (source/"adapters/runtime/avatar.py").read_bytes() == Path("avatar.py").read_bytes()
    assert (source/"tests/test_proposal_1.py").is_file()
window.destroy()
# A janela residente atende pelo barramento privado. Um cliente Gio evita
# abrir uma segunda conexão gráfica no servidor de teste Broadway.
del sys.argv[1:]
from gi.repository import Gio
reports = []
def inspect():
    client = subprocess.Popen([sys.executable, "-c", '''
from gi.repository import Gio, GLib
app = Gio.Application(application_id="org.agentkit.Chat", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
app.add_main_option("diagnostico", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, "Teste", None)
raise SystemExit(app.run(["chat", "--diagnostico"]))
'''], text=True, stdout=subprocess.PIPE)
    def collect():
        if client.poll() is None:
            return True
        reports.append(client.communicate()[0])
        Gio.Application.get_default().get_active_window().destroy()
        return False
    GLib.timeout_add(50, collect)
    return False
GLib.timeout_add(300, inspect)
GLib.timeout_add_seconds(8, lambda: Gio.Application.get_default().quit())
ui.main()
# Esvazie os eventos de destruição antes de desconectar o display descartável.
for _ in range(40):
    GLib.MainContext.default().iteration(False)
    time.sleep(.01)
Gdk.Display.get_default().sync()
info = json.loads(reports[0])
assert info["reiniciar chat"] is False and info["reiniciar serviço"] is False
assert info["última chamada normal"]["resultado"] == "resposta recebida"
assert "filtro sintético" not in reports[0] and "Verificado" not in reports[0]
""", json.dumps(QUESTIONS)], cwd=folder, env=env, timeout=55, check=True)
                finally:
                    service.terminate()
                    display.terminate()
            self.assertIn(display.returncode, (0, -15))
