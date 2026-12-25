"""Integração opcional do serviço de usuário nos clientes selecionados."""

import json
import os
import shlex
import shutil
import subprocess
import time
import tomllib
from hashlib import sha256
from pathlib import Path

import kit

BASE = kit.ROOT / "adapters/runtime"
SERVER = "agent_kit"
EVENTS = ["SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "PreCompact", "SessionEnd"]
BEGIN = "<!-- agent-kit-runtime -->"
END = "<!-- /agent-kit-runtime -->"


def block(old, body, start=BEGIN, end=END):
    if start in old or end in old:
        if old.count(start) != 1 or old.count(end) != 1 or old.index(end) < old.index(start):
            raise ValueError("Bloco agent-kit-runtime inconsistente.")
        left, _, rest = old.partition(start)
        right = rest.partition(end)[2]
    else:
        left, right = old + ("\n" if old and not old.endswith("\n") else ""), "\n"
    return left + (start + "\n" + body.rstrip() + "\n" + end if body else "") + right


def configs(plan, home, clients, binary, removing=False):
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    cmd = str(binary)
    instructions = "" if removing else (BASE / "instructions.md").read_text()

    def edit(path, change):
        plan.check(path)
        if removing and not path.is_file():
            return
        current = plan.changes.get(path)
        text = current[1].data.decode() if current else path.read_text() if path.is_file() else ""
        updated = change(text)
        if updated != text:
            plan.add(path, updated.encode())

    def hooks(text, client):
        if removing and "hook " + client not in text:
            return text
        data = json.loads(text or "{}")
        command = shlex.join([cmd, "hook", client])
        for event in EVENTS:
            entries = data.setdefault("hooks", {}).setdefault(event, [])
            item = {"matcher": "", "hooks": [{"type": "command", "command": command}]}
            if removing:
                if item in entries:
                    entries.remove(item)
            elif item not in entries:
                entries.append(item)
        if data == json.loads(text or "{}"):
            return text
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    def mcp(text):
        body = f'[mcp_servers.{SERVER}]\ncommand = {json.dumps(cmd)}\nargs = ["mcp"]'
        start, end = "# >>> agent-kit-runtime >>>", "# <<< agent-kit-runtime <<<"
        if start not in text and removing:
            return text
        if start not in text and SERVER in tomllib.loads(text).get("mcp_servers", {}):
            raise ValueError("Servidor agent_kit existente preservado.")
        result = block(text, "" if removing else body, start, end)
        tomllib.loads(result)
        return result

    folder = home / ".claude"
    for client, path in (("codex", codex / "AGENTS.md"), ("claude", folder / "CLAUDE.md")):
        # Atualize também blocos do serviço já instalado, sem ativar outros clientes.
        if client in clients:
            edit(path, lambda old: block(old, instructions) if instructions or BEGIN in old else old)
        elif path.is_file() and path.resolve() == path:
            edit(path, lambda old: block(old, instructions) if BEGIN in old else old)
    if "codex" in clients:
        edit(codex / "hooks.json", lambda old: hooks(old, "codex"))
        edit(codex / "config.toml", mcp)
    def claude_mcp(text):
        data = json.loads(text or "{}")
        servers = data.get("mcpServers", {})
        item = {"type": "stdio", "command": cmd, "args": ["mcp"], "env": {}}
        current = servers.get(SERVER)
        if removing:
            if current != item:
                return text
            del servers[SERVER]
        elif current == item:
            return text
        elif current is not None:
            raise ValueError("Servidor agent_kit existente preservado em ~/.claude.json.")
        else:
            data.setdefault("mcpServers", {})[SERVER] = item
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    if "claude" in clients:
        edit(folder / "settings.json", lambda old: hooks(old, "claude"))
        # O Claude Code guarda os servidores MCP do usuário fora de ~/.claude.
        edit(home / ".claude.json", claude_mcp)


def indicator_files(binary, config, data):
    launcher = binary.with_name("agent-kit-indicator")
    command = str(launcher).replace("%", "%%")
    if any(c in command for c in "\r\n"):
        raise ValueError("Caminho incompatível com a inicialização do Cinnamon.")
    for char in ('\\', '"', '$', '`'):
        command = command.replace(char, '\\' + char)
    command = command.replace('\\', '\\\\')
    desktop = f"""[Desktop Entry]
Type=Application
Name=Agent Kit
Comment=Memória, sessões e avisos do Agent Kit
Exec="{command}"
OnlyShowIn=X-Cinnamon;Cinnamon;
Terminal=false
"""
    files = {
        launcher: (BASE / "indicator.py").read_bytes(),
        data / "icons/indicator.css": (BASE / "indicator.css").read_bytes(),
        config / "autostart/agent-kit-indicator.desktop": desktop.encode(),
    }
    robot = (BASE / "robot.svg").read_bytes()
    faces = {
        "ready": b"M15 21v4M25 21v4",
        "busy": b"M14 23v.1M20 23v.1M26 23v.1",
        "attention": b"M20 19v4M20 27v.1",
        "offline": b"M13 24h4M23 24h4",
    }
    for state, eyes in faces.items():
        svg = robot.replace(faces["ready"], eyes)
        if state == "offline":
            svg = svg.replace(b"#c29aff", b"#92859f").replace(b"#8d54fb", b"#57486d")
        files[data / f"icons/agent-kit-{state}.svg"] = svg
    return files


def prepare(plan, home, temp, clients, removing=False, sources=(), backup=None, background=False):
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share") / "agent-kit"
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    binary = home / ".local/bin/agent-kit"
    service = config / "systemd/user/agent-kit.service"
    configs(plan, home, clients, binary, removing)
    modules = {name: BASE / name for name in ("meter.py", "codex-worker.py", "codex_exec.py")}
    for name in ("subscriptions", "profiles"):
        modules[name + ".py"] = kit.ROOT / f"adapters/herdr/gerente/scripts/{name}.py"
    manifest = data / "installation.json"
    plan.check(manifest)
    owned = json.loads(manifest.read_text()) if manifest.is_file() else {}
    paths = [service, binary, *(data / "bridge" / key for key in modules)]
    indicator = binary.with_name("agent-kit-indicator")
    if "indicator" in clients or str(indicator) in owned:
        for path, content in indicator_files(binary, config, data).items():
            paths.append(path)
            if not removing:
                plan.add(path, content, executable=path == indicator)
        if not removing:
            plan.notes.append("Indicador no login do Cinnamon. Requer GTK 3 e XApp.")
    # Retire apenas arquivos conhecidos e intactos, mesmo com um manifesto adulterado.
    legacy = [
        *(data / "chat" / name for name in (
            "source.txt", "identity.md", "chat.py", "chat_window.py", "codex_exec.py",
            "openai_voice.py", "avatar.py", "vtuber.py", "microphone.py", "desktop.py",
            "workshop.py", "improvements.py", "goals.py", "capabilities.py", "insights.py",
            "background.py", "conversation.py",
        )),
        *(data / "bridge" / name for name in ("ledger.py", "benchmarks.py", "routing.py")),
    ]
    for path in legacy + (paths if removing else []):
        if str(path) not in owned:
            continue
        plan.check(path)
        if path.is_file():
            if owned[str(path)] == sha256(path.read_bytes()).hexdigest():
                plan.remove(path)
            else:
                plan.notes.append(f"Arquivo modificado preservado em {path}")
    if removing:
        if not owned:
            raise ValueError("Manifesto da instalação ausente. Nada removido.")
        plan.remove(manifest)
        return
    out = temp / "agent-kit"
    subprocess.run(
        [
            "go",
            "build",
            "-mod=readonly",
            "-buildvcs=false",
            "-trimpath",
            "-o",
            out,
            "./cmd/agent-kit",
        ],
        cwd=kit.ROOT,
        check=True,
    )
    plan.add(binary, out.read_bytes(), executable=True)
    for key, src in modules.items():
        plan.add(
            data / "bridge" / key,
            src.read_bytes(),
            executable=key in {"meter.py", "codex-worker.py"},
        )
    root = Path(os.getenv("AGENT_KIT_HOME") or data / "runtime")
    settings = root / "config.json"
    plan.check(settings)
    if root.is_relative_to(kit.ROOT):
        raise ValueError("O palácio precisa ficar fora do repositório do Agent Kit.")
    previous = json.loads(settings.read_text()) if settings.exists() else {}
    prefs = dict(previous)
    prefs.setdefault("IntervalSeconds", 120)
    prefs.setdefault("Retain", 14)
    prefs.setdefault("StopAt", 4)
    prefs.setdefault("ExpiringStopAt", 10)
    prefs.setdefault("Reserve", 20)
    prefs.setdefault("Notify", True)
    prefs.setdefault("Providers", [])
    prefs.setdefault("Sources", [])
    if background:
        if not shutil.which("codex"):
            raise ValueError("Codex ausente no PATH.")
        provider = {
            "Name": "codex",
            "Meter": [str(data / "bridge/meter.py"), "codex"],
            "Command": [str(data / "bridge/codex-worker.py")],
            "Estimate": 1.0,
            "Research": True,
        }
        if not any(p["Name"] == "codex" for p in prefs["Providers"]):
            prefs["Providers"].append(provider)
        plan.notes.append(
            "Autoriza pesquisas solicitadas pela assinatura Codex. Consumo estimado por janela."
        )
    prefs["Sources"] = list(prefs["Sources"])
    for item in sources:
        kind, sep, folder = item.partition("=")
        exists = Path(folder).is_dir()
        if (
            not sep
            or kind not in {"project", "ai-memory", "library", "experience", "history"}
            or not exists
        ):
            raise ValueError(
                "Use --source project=/caminho ou library, experience, history, ai-memory."
            )
        path = Path(folder).absolute()
        plan.check(path)
        if (
            path == home
            or path == root
            or path.is_relative_to(root)
        ):
            raise ValueError("Escolha uma fonte específica fora do palácio.")
        entry = {"Kind": kind, "Path": str(path)}
        if not any(s.get("Kind") == kind and s.get("Path") == str(path) for s in prefs["Sources"]):
            if kind in ("history", "ai-memory"):
                entry["Before"] = int(time.time())
            prefs["Sources"].append(entry)
        plan.notes.append(f"Fonte {kind} autorizada em {path}")
    if backup:
        folder = Path(backup).absolute()
        if not folder.is_dir() or folder.stat().st_mode & 0o077 or folder.resolve() != folder:
            raise ValueError(
                "Defina uma pasta privada (0700), existente e sem links para os backups."
            )
        if folder.is_relative_to(root) or folder.is_relative_to(kit.ROOT):
            raise ValueError("Mantenha o backup fora do palácio e do repositório.")
        prefs["BackupDir"] = str(folder)
        plan.notes.append("Snapshots criptografados em " + prefs["BackupDir"])
    if prefs != previous:
        plan.add(settings, (json.dumps(prefs, ensure_ascii=False, indent=2) + "\n").encode())

    def quote(v):
        return json.dumps(str(v).replace("%", "%%"), ensure_ascii=False)

    extra = list(
        dict.fromkeys(
            str(Path(p).parent.resolve())
            for key in ("node", "codex")
            if (p := shutil.which(key))
            and Path(p).is_absolute()
            and Path(p).parent.resolve().is_relative_to(home)
            and (Path(p).parent.resolve() / key).is_file()
        )
    )
    search = ":".join(
        ["%h/.local/bin", *extra, "/usr/local/bin", "/usr/bin", "/bin"]
    )
    unit = f"""[Unit]
Description=Agent Kit local

[Service]
Type=simple
Environment={quote("AGENT_KIT_HOME=" + str(root))}
Environment="PATH={search}"
ExecStart={quote(binary)} serve
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=yes

[Install]
WantedBy=default.target
"""
    plan.add(service, unit.encode())
    installed = {
        str(path): sha256(
            plan.changes[path][1].data if path in plan.changes else path.read_bytes()
        ).hexdigest()
        for path in paths
    }
    plan.add(manifest, json.dumps(installed, sort_keys=True).encode())
    plan.notes.append("A captura do Kit é independente dos históricos dos clientes e do AI Memory.")
    plan.notes.append(
        "Ativação no login via --activate. Pesquisas dependem de provedor configurado."
    )


def discover(home):
    """Enumerate candidates for the explicit --discover preview, without reading transcripts."""
    data = Path(os.getenv("XDG_DATA_HOME") or home / ".local/share")
    state = Path(os.getenv("XDG_STATE_HOME") or home / ".local/state")
    codex = Path(os.getenv("CODEX_HOME") or home / ".codex")
    memory = Path(os.getenv("AI_MEMORY_DATA_DIR") or data / "ai-memory")
    clients = {"runtime"}
    if "cinnamon" in os.getenv("XDG_CURRENT_DESKTOP", "").lower():
        clients.add("indicator")
    for name, path in (
        ("codex", codex),
        ("claude", home / ".claude"),
    ):
        if path.is_dir() or shutil.which(name):
            clients.add(name)
    if (home / ".local/bin/hc").is_file() and "codex" in clients:
        clients.add("herdr")
    candidates = [
        ("ai-memory", memory / "wiki"),
        ("experience", state / "gerente/experiencias"),
        ("history", codex / "sessions"),
        ("history", home / ".claude/projects"),
    ]
    return clients, [
        f"{kind}={path}" for kind, path in candidates if path.exists() and path.resolve() == path
    ]
