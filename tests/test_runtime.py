"""Exercise the real installer, daemon, JSON hooks and MCP without calling a model."""

import json
import os
import sqlite3
import subprocess
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="kit-home-")
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.home),
            "GOCACHE": subprocess.check_output(["go", "env", "GOCACHE"], text=True).strip(),
            "GOMODCACHE": subprocess.check_output(["go", "env", "GOMODCACHE"], text=True).strip(),
        }
        self.bin = self.home / ".local/bin/agent-kit"

    def cli(self, *args, data=""):
        return subprocess.run(
            args,
            input=data,
            env=self.env,
            text=True,
            check=True,
            stdout=subprocess.PIPE,
            cwd=self.home,
            timeout=180,
        ).stdout

    def test_background_worker_requires_chatgpt(self):
        cli = self.home / "codex"
        cli.write_text("""#!/usr/bin/python3
import json, sys
from pathlib import Path
if "--help" in sys.argv:
    print("--web-search --effort --no-read-memories --reasoning-summary --verbosity")
    sys.exit(0)
Path("result.json").write_text(json.dumps(sys.argv[1:]))
""")
        cli.chmod(0o700)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]
        for kind in ("research", "reflect", "review"):
            args = json.loads(self.cli("python3", ROOT / "adapters/runtime/codex-worker.py", "modelo",
                                      data=json.dumps({"task": kind})))
            self.assertEqual(args[:2], ["--no-daemon", "exec"])
            self.assertIn('forced_login_method="chatgpt"', args)
            self.assertIn("--ignore-user-config", args)
            self.assertIn("--no-read-memories", args)
            self.assertEqual(args[args.index("--web-search") + 1], "live" if kind == "research" else "disabled")
            self.assertEqual(args[args.index("--effort") + 1], "low" if kind == "reflect" else "medium")
            self.assertEqual("--verbosity" in args, kind == "reflect")
            self.assertEqual(args[args.index("--reasoning-summary") + 1], "none")
            self.assertEqual(args[-3:], ["--model", "modelo", "-"])

    def test_lifecycle(self):
        codex = self.home / ".codex"
        codex.mkdir()
        (codex / "config.toml").write_text('model = "existing"\n')
        old = {"type": "command", "command": "echo old"}
        (codex / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [old]}]}}))
        args = (ROOT / "install.sh", "runtime", "codex", "claude", "indicator")
        self.cli(*args, data="s\n")
        self.assertIn("Nenhum arquivo alterado", self.cli(*args))
        indicator = self.bin.with_name("agent-kit-indicator")
        desktop = self.home / ".config/autostart/agent-kit-indicator.desktop"
        icons = self.home / ".local/share/agent-kit/icons"
        chat = icons.parent / "chat"
        self.assertEqual((icons.parent / "bridge/codex_exec.py").read_bytes(),
                         (ROOT / "adapters/runtime/codex_exec.py").read_bytes())
        for name in ("chat.py", "codex_exec.py", "chat_window.py", "openai_voice.py", "avatar.py", "vtuber.py", "microphone.py",
                     "desktop.py", "workshop.py", "improvements.py", "goals.py", "capabilities.py", "insights.py", "background.py", "conversation.py", "identity.md"):
            self.assertEqual((chat / name).read_bytes(), (ROOT / "adapters/runtime" / name).read_bytes())
        self.assertTrue(os.access(indicator, os.X_OK))
        self.assertIn(f'Exec="{indicator}"', desktop.read_text())
        self.assertEqual(len({p.read_bytes() for p in icons.glob("*.svg")}), 4)
        self.assertEqual((icons / "indicator.css").read_bytes(),
                         (ROOT / "adapters/runtime/indicator.css").read_bytes())
        self.assertIn("Arquivos a gravar: 0", self.cli(ROOT / "install.sh", "runtime"))
        cfg = tomllib.loads((codex / "config.toml").read_text())
        self.assertEqual(cfg["model"], "existing")
        self.assertEqual(cfg["mcp_servers"]["agent_kit"]["command"], str(self.bin))
        proc = subprocess.Popen([self.bin, "serve"], env=self.env, cwd=self.home)
        try:
            runtime = self.home / ".local/share/agent-kit/runtime"
            for _ in range(100):
                if (runtime / "kit.sock").exists() or proc.poll() is not None:
                    break
                time.sleep(0.03)
            self.assertIsNone(proc.poll())

            def hook(client, event, text=""):
                payload = {
                    "session_id": "test",
                    "cwd": str(self.home),
                    "hook_event_name": event,
                    "prompt": text,
                    "last_assistant_message": text,
                }
                return self.cli(self.bin, "hook", client, data=json.dumps(payload))

            hook("codex", "UserPromptSubmit", "Projeto Auriverde usa Delphi.")
            hook("codex", "Stop", "Combinado.")
            context = json.loads(
                hook("claude", "UserPromptSubmit", "Qual a linguagem do Auriverde?")
            )["hookSpecificOutput"]["additionalContext"]
            self.assertIn("Delphi", context)
            session = context.split("sessão ")[1].split(" ")[0]

            def mcp(name, **kwargs):
                request = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": {"session": session, **kwargs}},
                }
                return json.loads(self.cli(self.bin, "mcp", data=json.dumps(request) + "\n"))

            self.assertFalse(mcp("search", text="Delphi")["result"]["isError"])
            self.assertIn("error", mcp("forget"))
            hook("claude", "UserPromptSubmit", "modo privado")
            self.assertTrue(mcp("remember", text="não salve")["result"]["isError"])
            hook("claude", "Stop", "NUNCA_PERSISTIR")
            hook("claude", "UserPromptSubmit", "modo isolado")
            self.assertTrue(mcp("search", text="Delphi")["result"]["isError"])
            self.assertNotIn(
                "NUNCA_PERSISTIR", "".join(p.read_text() for p in runtime.rglob("*.json*"))
            )
            self.assertEqual(json.loads(self.cli(self.bin, "status"))["records"], 3)
            # Ponte instalada, executada fora de um projeto com o serviço de teste.
            self.cli("python3", "-B", "-c", f"""
import sys
sys.path.insert(0, {str(chat)!r})
import chat
context = chat.memory("chat-teste", "Como está o Auriverde?", False)
assert "Delphi" in context
chat.request("chat-teste", event="stop", text="Usa Delphi.")
private = chat.memory("chat-privado", "normal, NUNCA_PERSISTIR Auriverde", True)
assert "Delphi" in private
assert chat.request("chat-privado", "session")["Mode"] == "private"
assert chat.request("chat-teste", "session")["Focus"] == ["pessoal"]
""")
            self.assertEqual(json.loads(self.cli(self.bin, "status"))["records"], 5)
            self.cli("python3", "-B", "-c", f"""
import sys
sys.path.insert(0, {str(chat)!r})
import chat
answer, _ = chat.Reply().run("chat-teste", [], "/aprender Prefiro parágrafos breves.", False)
assert "Guardei" in answer
assert "Prefiro parágrafos breves" in chat.memory("chat-novo", "Olá!", False)
""")
            self.cli(self.bin, "start")
            first = self.cli(self.bin, "capabilities")
            self.assertIn("terminal-", first)
            self.assertNotIn(str(self.home), first)
            n = json.loads(self.cli(self.bin, "status"))["records"]
            self.assertEqual(first, self.cli(self.bin, "capabilities"))
            self.assertEqual(json.loads(self.cli(self.bin, "status"))["records"], n)
            self.assertNotIn("Inventário local", hook("claude", "SessionStart"))
            skill = codex / "skills/tdd/SKILL.md"
            self.assertTrue(skill.is_file())
            report = hook("codex", "SessionStart")
            self.assertIn("Inventário local codex-", report)
            self.assertIn("skill/tdd rev-", report)
            hook("claude", "UserPromptSubmit", "modo normal")
            self.assertIn("Inventário local claude-", hook("claude", "SessionStart"))
            self.cli("python3", "-B", "-c", f"""
import sys
sys.path.insert(0, {str(chat)!r})
import chat, goals, capabilities, insights, workshop
history = chat.History(chat.DATA / "conversations")
db = history.db
env = capabilities.environment(chat.DATA)
gid = goals.create(db, "Revise a margem do avatar", env, consent=True)
goals.control(db, gid, "pausar", env)
assert chat.maintenance("chat-teste", chat.Reply(), private=False) == ""
assert db.execute("SELECT count(*) FROM projections").fetchone()[0] >= 2
assert "Pausado" in str(chat.request("chat-teste", "search", text="margem"))
chat.observe("foto", "falha")
chat.maintenance("chat-teste", chat.Reply(), private=False)
assert "falha" in str(chat.request("chat-teste", "search", text="Capacidades"))
import json
chat.request("chat-teste", "remember", kind="experience", text="Atenuar o brilho do ensaio")
for question, value in [("O que aprendeu recentemente?", "Atenuar o brilho do ensaio"),
                        ("Quais são os objetivos ativos?", "Revise a margem do avatar")]:
    context = chat.memory("chat-teste", question, False, chat.conversation.topics(question))
    message = chat.prompt(context, [], question, False)
    assert value in message
    assert "Prefiro parágrafos breves" in message
info = json.loads(chat.diagnostics(context))
assert info["reiniciar chat"] is False and info["reiniciar serviço"] is False
assert info["chat instalado"] == info["repositório"]
assert "inventário local" in info["prévia sem envio"]["campos"]
assert "Atenuar" not in str(info)

rev, files = workshop.snapshot()
assert workshop.check(chat.Reply(), files, "test_*.py").passed
""")
            # O processo de origem termina. A fila usa o serviço real de teste e um CLI local sintético.
            self.cli("python3", "-B", "-c", f"""
import sys
sys.path.insert(0, {str(chat)!r})
import chat, goals, capabilities
session = "chat-" + "b"*32
chat.request(session, event="start")
history = chat.History(chat.DATA / "conversations")
goals.create(history.db, "Adicionar função exemplo ao avatar", capabilities.environment(chat.DATA),
             consent=True, background_session=session)
history.db.close()
""")
            fake = self.home / "codex"
            fake.write_text("""#!/usr/bin/python3
import json, sys
message = sys.stdin.read()
if "Decomponha" in message:
    answer = dict(steps=[dict(title="Exemplo", acceptance="Retorna 7", refs=[1], deps=[], priority=1, risk="baixo")])
else:
    answer = dict(summary="Exemplo", edits=[dict(file="adapters/runtime/avatar.py",
        before="from array import array",
        after="from array import array\\n\\ndef exemplo():\\n    return 7\\n")],
        tests="import unittest\\nfrom adapters.runtime import avatar\\nclass Test(unittest.TestCase):\\n"
              "    def test_exemplo(self): self.assertEqual(avatar.exemplo(), 7)\\n")
print(json.dumps(dict(type="item.completed",item=dict(type="agent_message",text=json.dumps(answer)))))
""")
            fake.chmod(0o700)
            self.env["PATH"] = str(self.home) + ":/usr/bin:/bin"
            meter = chat.parent / "bridge/meter.py"
            old_meter = meter.read_bytes()
            try:
                meter.write_text("print('codex')")
                for _ in range(2):
                    self.cli("/usr/bin/python3", "-sB", chat / "background.py")
                with sqlite3.connect(chat.parent / "conversations/history.sqlite") as db:
                    self.assertEqual(db.execute("SELECT state FROM goals WHERE id=2").fetchone(),
                                     ("Aguardando aprovação",))
                    self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 1)
                    self.assertEqual(db.execute("SELECT count(*) FROM deployments").fetchone()[0], 0)
            finally:
                meter.write_bytes(old_meter)
                self.env["PATH"] = os.environ["PATH"]
            for path in runtime.rglob("*"):
                if path.is_file():
                    self.assertFalse(b"NUNCA_PERSISTIR" in path.read_bytes(), str(path))
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        profile = icons.parent / ".vtuber/profile.json"
        profile.parent.mkdir(mode=0o700)
        profile.write_text("perfil local de teste")
        self.cli(ROOT / "install.sh", "--remove-runtime", data="s\n")
        self.assertEqual(profile.read_text(), "perfil local de teste")
        for name in ("source.txt", "desktop.py", "workshop.py", "insights.py", "goals.py", "capabilities.py", "background.py", "conversation.py"):
            self.assertFalse((chat / name).exists())
        self.assertFalse((chat / "avatar.py").exists())
        self.assertFalse((chat / "vtuber.py").exists())
        self.assertFalse((chat / "microphone.py").exists())
        self.assertFalse(self.bin.exists())
        self.assertFalse(desktop.exists())
        self.assertFalse(indicator.exists())
        self.assertFalse((chat / "chat_window.py").exists())
        self.assertFalse((chat / "chat.py").exists())
        self.assertFalse((chat / "openai_voice.py").exists())
        self.assertFalse(list(icons.glob("*.svg")))
        self.assertFalse((icons / "indicator.css").exists())
        self.assertTrue((runtime / "palace").is_dir())
        self.assertEqual(tomllib.loads((codex / "config.toml").read_text()), {"model": "existing"})
        self.assertEqual(
            json.loads((codex / "hooks.json").read_text())["hooks"]["Stop"], [{"hooks": [old]}]
        )
