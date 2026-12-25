"""Exercise the real installer, daemon, JSON hooks and MCP without calling a model."""

import json
import os
from hashlib import sha256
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
        worker = ROOT / "adapters/runtime/codex-worker.py"
        args = json.loads(self.cli("python3", worker, "modelo", data='{"task":"research"}'))
        self.assertEqual(args[:2], ["--no-daemon", "exec"])
        self.assertIn('forced_login_method="chatgpt"', args)
        self.assertIn("--ignore-user-config", args)
        self.assertIn("--no-read-memories", args)
        self.assertEqual(args[args.index("--web-search") + 1], "live")
        self.assertEqual(args[args.index("--effort") + 1], "medium")
        self.assertEqual(args[args.index("--reasoning-summary") + 1], "none")
        self.assertEqual(args[-3:], ["--model", "modelo", "-"])
        for kind in ("reflect", "review"):
            result = subprocess.run(["python3", worker], env=self.env, cwd=self.home,
                                    input=json.dumps({"task": kind}), text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Tarefa não suportada", result.stderr)

    def test_upgrade_removes_only_owned_legacy_code(self):
        root = self.home / ".local/share/agent-kit"
        owned = {}
        for name in ("chat/chat.py", "chat/background.py", "chat/identity.md", "bridge/ledger.py",
                     "chat/microphone.py", "conversations/history.sqlite", "voice.json"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("anterior")
            owned[str(path)] = sha256(path.read_bytes()).hexdigest()
        manifest = root / "installation.json"
        manifest.write_text(json.dumps(owned))
        (root / "chat/microphone.py").write_text("local")
        instructions = self.home / ".codex/AGENTS.md"
        instructions.parent.mkdir()
        instructions.write_text("Meus ajustes\n<!-- agent-kit-runtime -->\n## Agente pessoal\n<!-- /agent-kit-runtime -->")
        cmd = (ROOT / "install.sh", "runtime")
        self.cli(*cmd, "--dry-run")
        self.assertTrue((root / "chat/chat.py").exists())
        output = self.cli(*cmd, data="s\n")
        self.assertIn("Arquivo modificado preservado", output)
        self.assertIn("Meus ajustes", instructions.read_text())
        self.assertIn("Memória e coordenação", instructions.read_text())
        self.assertNotIn("Agente pessoal", instructions.read_text())
        self.assertFalse((self.home / ".codex/hooks.json").exists())
        for name in ("chat/chat.py", "chat/background.py", "chat/identity.md", "bridge/ledger.py"):
            self.assertFalse((root / name).exists())
        self.assertEqual((root / "chat/microphone.py").read_text(), "local")
        self.assertEqual((root / "conversations/history.sqlite").read_text(), "anterior")
        self.assertEqual((root / "voice.json").read_text(), "anterior")
        self.assertNotIn("/chat/", manifest.read_text())
        self.assertIn("Arquivos a gravar: 0", self.cli(*cmd, "--dry-run"))

    def test_claude_preserves_and_removes_only_own_mcp(self):
        config = self.home / ".claude.json"
        args = (ROOT / "install.sh", "claude")
        config.write_text(json.dumps({"mcpServers": {"agent_kit": {"command": "outro"}}}))
        result = subprocess.run(args, input="s\n", env=self.env, cwd=self.home, text=True,
                                capture_output=True, timeout=180)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("preservado", result.stderr)
        self.assertFalse((self.home / ".claude").exists())
        config.write_text(json.dumps({"other": 1, "mcpServers": {"x": {"command": "x"}}}))
        self.cli(*args, data="s\n")
        self.cli(ROOT / "install.sh", "--remove-runtime", data="s\n")
        self.assertEqual(json.loads(config.read_text()),
                         {"other": 1, "mcpServers": {"x": {"command": "x"}}})

    def test_claude_skills_respect_plugin(self):
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text('{"enabledPlugins": {"mattpocock-skills@mattpocock": false}}')
        plan = self.cli(ROOT / "install.sh", "--dry-run", "claude")
        self.assertIn("gerido pelo plugin do Claude Code", plan)
        self.assertIn("~/.claude/skills/gerente/SKILL.md", plan)
        self.assertNotIn("~/.claude/skills/tdd", plan)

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
        self.assertFalse(chat.exists())
        for path in (codex / "AGENTS.md", self.home / ".claude/CLAUDE.md"):
            self.assertIn("Memória e coordenação", path.read_text())
            self.assertNotIn("Agente pessoal", path.read_text())
        self.assertTrue(os.access(indicator, os.X_OK))
        self.assertTrue((self.home / ".claude/skills/tdd/SKILL.md").is_file())
        server = json.loads((self.home / ".claude.json").read_text())["mcpServers"]["agent_kit"]
        self.assertEqual((server["command"], server["args"]), (str(self.bin), ["mcp"]))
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
            self.assertEqual(json.loads(self.cli(self.bin, "status"))["pending"], 0)
            self.assertIn("error", mcp("propose", text="teste"))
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
            for path in runtime.rglob("*"):
                if path.is_file():
                    self.assertFalse(b"NUNCA_PERSISTIR" in path.read_bytes(), str(path))
        finally:
            proc.terminate()
            proc.wait(timeout=10)
        self.cli(ROOT / "install.sh", "--remove-runtime", data="s\n")
        self.assertFalse(chat.exists())
        self.assertFalse(self.bin.exists())
        self.assertFalse(desktop.exists())
        self.assertFalse(indicator.exists())
        self.assertFalse(list(icons.glob("*.svg")))
        self.assertFalse((icons / "indicator.css").exists())
        self.assertTrue((runtime / "palace").is_dir())
        self.assertEqual(tomllib.loads((codex / "config.toml").read_text()), {"model": "existing"})
        self.assertEqual(
            json.loads((codex / "hooks.json").read_text())["hooks"]["Stop"], [{"hooks": [old]}]
        )
