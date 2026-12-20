"""Exercise the real installer, daemon, JSON hooks and MCP without calling a model."""

import json
import os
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

    def test_lifecycle(self):
        codex = self.home / ".codex"
        codex.mkdir()
        (codex / "config.toml").write_text('model = "existing"\n')
        old = {"type": "command", "command": "echo old"}
        (codex / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [old]}]}}))
        args = (ROOT / "install.sh", "runtime", "codex", "opencode", "claude", "indicator")
        self.cli(*args, data="s\n")
        self.assertIn("Nenhum arquivo alterado", self.cli(*args))
        indicator = self.bin.with_name("agent-kit-indicator")
        desktop = self.home / ".config/autostart/agent-kit-indicator.desktop"
        icons = self.home / ".local/share/agent-kit/icons"
        chat = icons.parent / "chat"
        for name in ("chat.py", "chat_window.py", "openai_voice.py", "avatar.py", "vtuber.py", "microphone.py",
                     "desktop.py", "workshop.py", "improvements.py", "identity.md"):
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
        oc = json.loads((self.home / ".config/opencode/opencode.json").read_text())
        self.assertIn("agent_kit", oc["mcp"]["servers"])
        self.assertIn(
            "agent-kit", (self.home / ".config/opencode/plugins/agent-kit.ts").read_text()
        )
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
            occtx = json.loads(
                hook("opencode", "UserPromptSubmit", "Qual a linguagem do Auriverde?")
            )["context"]
            self.assertIn("Delphi", occtx)
            session = occtx.split("sessão ")[1].split(" ")[0]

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
            hook("opencode", "UserPromptSubmit", "modo privado")
            self.assertTrue(mcp("remember", text="não salve")["result"]["isError"])
            hook("opencode", "Stop", "NUNCA_PERSISTIR")
            hook("opencode", "UserPromptSubmit", "modo isolado")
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
        for name in ("source.txt", "desktop.py", "workshop.py"):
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
