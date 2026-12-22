"""Sondas locais de metadados. Nunca executam o recurso examinado."""
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import stat as filemode
import sys
from time import time

TTL = 86400
CATALOG = {
    "chat": ("Conversa", "Gerar respostas em texto", "aplicativo", "Codex CLI", "Acesso ao Codex"),
    "foto": ("Imagem", "Gerar imagem", "aplicativo", "Codex CLI e image_gen", "Pedido explícito e acesso ao provedor"),
    "aprender": ("Preferência", "Registrar uma preferência", "memória", "Serviço Agent Kit", "Pedido explícito"),
    "codex": ("Codex", "Iniciar CLI", "ferramenta", "Executável no PATH", "Login e cota"),
    "herdr": ("Herdr", "Organizar terminais", "integração", "hc", "Sessão própria"),
    "melhorar": ("Oficina", "Preparar proposta", "habilidade", "Codex, gerente e Bubblewrap", "Consentimento"),
    "microfone": ("Microfone", "Transcrever fala", "dispositivo", "PulseAudio, Whisper", "Ativação manual"),
    "voz": ("Voz", "Leitura em voz alta", "aplicativo", "Piper ou Speech Dispatcher ou provedor", "Escolha de voz"),
    "whisper": ("Whisper", "Transcrição local", "modelo", "ggml-small-q5_1", "Microfone ativado"),
    "helena": ("Helena", "Síntese local", "modelo", "helena.onnx", "Leitura solicitada"),
    "open": ("Abrir", "Solicitar abertura de aplicativo", "aplicativo", "Gio", "Pedido explícito"),
    "close": ("Fechar", "Solicitar fechamento", "aplicativo", "Wnck e X11", "Confirmação da janela"),
    "google": ("Google", "Abrir busca no navegador", "integração", "Gio e navegador", "Pedido explícito"),
    "avatar": ("Avatar", "Exibir robô", "aplicativo", "GTK", "Ativação manual"),
    "python": ("Python", "Interpretar o chat", "ferramenta", "Python 3", "Processo local"),
}
for skill in ("gerente", "code-review", "tdd", "diagnosing-bugs", "codebase-design", "research", "handoff"):
    CATALOG["skill-" + skill] = (skill, "Procedimento local", "habilidade", "SKILL.md", "Cliente compatível")

# Os nomes externos não entram em prompts. Inventarie somente categorias e revisões
# de metadados. Nenhum SKILL.md, servidor ou dispositivo é executado.
SURFACES = {
    "skills": ("Habilidades locais", "habilidade", "SKILL.md nas pastas dos clientes"),
    "mcp": ("Servidores MCP declarados", "integração", "seções MCP do cliente Codex"),
    "audio-in": ("Entradas de som", "dispositivo", "Linux ALSA"),
    "audio-out": ("Saídas de som", "dispositivo", "Linux ALSA"),
    "video": ("Interfaces de vídeo", "dispositivo", "Linux Video4Linux"),
    "models": ("Modelos locais de voz", "modelo", "arquivos ONNX ou Whisper do Kit"),
}
for key, (label, category, dependency) in SURFACES.items():
    CATALOG[key] = (label, "Descoberta local de metadados", category, dependency, "Não autoriza uso")
for model in ("gpt-realtime-2.1-mini", "gpt-realtime-2.1"):
    CATALOG[model] = (model, "Opção de voz remota", "modelo", "API Realtime", "Configuração e consentimento")


def metadata(home, data, sysfs=Path("/sys/class")):
    from itertools import islice
    roots = (".agents/skills", ".codex/skills")
    patterns = {
        "skills": [(home / root, "*/SKILL.md") for root in roots],
        "audio-in": [(sysfs / "sound", "pcmC*c")],
        "audio-out": [(sysfs / "sound", "pcmC*p")],
        "video": [(sysfs / "video4linux", "video[0-9]*")],
        "models": [(data / "voice", "*/*.onnx"), (data / "voice", "*/ggml*.bin")],
    }
    for key, specs in patterns.items():
        entries = set()
        try:
            for root, pattern in specs:
                for item in islice(root.glob(pattern), 512):
                    if key in ("models", "skills") and not item.is_file():
                        continue
                    info = item.stat()
                    entries.add((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
            yield key, entries
        except OSError:
            continue

    # Não leia valores, argumentos, URLs, variáveis ou arquivos de autenticação.
    config = home / ".codex/config.toml"
    try:
        if config.is_file() and not config.is_symlink() and config.stat().st_size <= 1 << 20:
            with config.open("rb") as stream:
                servers = {sha256(line.strip()).hexdigest() for line in stream
                           if re.fullmatch(rb"\[mcp_servers\.[a-zA-Z0-9_-]{1,80}\]", line.strip())}
            yield "mcp", servers
        elif not config.exists():
            yield "mcp", set()
    except OSError:
        pass


def scan_groups(db, data, env, now):
    for key, group in metadata(Path.home(), data):
        version = "rev-" + sha256(repr(sorted(group)).encode()).hexdigest()[:12]
        record(db, env, key, "encontrado" if group else "não localizado", now, version if group else None)
        db.execute("INSERT OR REPLACE INTO discovery_counts VALUES(?,?,?,?)", (env, key, len(group), now))


QUERY = re.compile(
    r"\b(?:inventário|modelos disponíveis|dispositivos|habilidades|servidores MCP|capacidades?|ferramentas?|funcionalidades?|recursos disponíveis|"
    r"o que (?:você )?(?:pode|consegue|sabe) fazer|(?:você )?(?:consegue|pode) (?:gerar|abrir|fechar|usar|acessar)|"
    r"quais (?:estão disponíveis|funcionavam|dependem de autorização|apresentam falhas|precisam ser verificadas)|"
    r"o que (?:deixou de funcionar|precisa de autorização))\b", re.I)
MODES = ("chat", "terminal", "projeto")


def environment(data, surface="chat", project=""):
    if surface not in MODES:
        raise ValueError("Ambiente inválido")
    source = data / "chat/source.txt"
    if not project and source.is_file() and not source.is_symlink():
        with source.open("rb") as file:
            project = sha256(file.read(8192)).hexdigest()
    material = (os.uname().nodename, os.getuid(), str(data.resolve()), project)
    return surface + "-" + sha256(repr(material).encode()).hexdigest()[:16]


def initialize(db, env):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS capability_state (
            environment TEXT, capability TEXT, discovery TEXT, discovered INTEGER,
            outcome TEXT, checked INTEGER, success INTEGER, failure INTEGER,
            PRIMARY KEY(environment, capability))""")
        db.execute("""CREATE TABLE IF NOT EXISTS capability_changes (
            id INTEGER PRIMARY KEY, environment TEXT, capability TEXT,
            evidence TEXT, observed INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS capability_meta (
            environment TEXT, capability TEXT, version TEXT, successes INTEGER DEFAULT 0,
            failures INTEGER DEFAULT 0, partial INTEGER DEFAULT 0,
            PRIMARY KEY(environment,capability))""")
        db.execute("""CREATE TABLE IF NOT EXISTS diagnostics(
            environment TEXT, capability TEXT, reason TEXT, at INTEGER,
            PRIMARY KEY(environment,capability))""")
        db.execute("""CREATE TABLE IF NOT EXISTS discovery_counts(
            environment TEXT, capability TEXT, amount INTEGER, at INTEGER,
            PRIMARY KEY(environment,capability))""")
        db.execute("""CREATE TABLE IF NOT EXISTS capability_usage(
            id INTEGER PRIMARY KEY,environment TEXT, capability TEXT, outcome TEXT, at INTEGER)""")
        db.execute("CREATE INDEX IF NOT EXISTS usage_history ON capability_usage(environment,at)")
        # Evidência legada sem máquina identificada não comprova o ambiente atual.
        db.executemany("INSERT OR IGNORE INTO capability_state(environment,capability) VALUES(?,?)",
                       [(env, key) for key in ("chat", "foto", "aprender")])


def record(db, env, key, evidence, now, version=None, reason=None):
    if key not in CATALOG or evidence not in ("encontrado", "não localizado", "sucesso", "falha", "parcial"):
        return
    pair = (env, key)
    db.execute("INSERT OR IGNORE INTO capability_state(environment,capability) VALUES(?,?)", pair)
    db.execute("INSERT OR IGNORE INTO capability_meta(environment,capability) VALUES(?,?)", pair)
    discovery, outcome, old = db.execute("""SELECT discovery,outcome,version FROM capability_state
        JOIN capability_meta USING(environment,capability) WHERE environment=? AND capability=?""", pair).fetchone()
    changed = False
    if evidence in ("encontrado", "não localizado"):
        changed = version is not None and old != version
        previous = None if changed else discovery
        if changed or evidence == "não localizado":
            db.execute("""UPDATE capability_state SET outcome=NULL,checked=NULL
                       WHERE environment=? AND capability=?""", pair)
            db.execute("UPDATE capability_meta SET version=? WHERE environment=? AND capability=?",
                       (version, *pair))
        db.execute("UPDATE capability_state SET discovery=?,discovered=? WHERE environment=? AND capability=?",
                   (evidence, now, *pair))
    else:
        db.execute("INSERT INTO capability_usage VALUES(NULL,?,?,?,?)", (env, key, evidence, now))
        previous = outcome
        success, failure = evidence == "sucesso", evidence == "falha"
        db.execute("""UPDATE capability_state SET outcome=?,checked=?,
            success=CASE WHEN ? THEN ? ELSE success END,failure=CASE WHEN ? THEN ? ELSE failure END
            WHERE environment=? AND capability=?""", (evidence, now, success, now, failure, now, *pair))
        db.execute("""UPDATE capability_meta SET successes=successes+?, failures=failures+?,partial=partial+?
                   WHERE environment=? AND capability=?""", (success, failure, evidence == "parcial", *pair))
    if evidence != "encontrado" or changed:
        db.execute("DELETE FROM diagnostics WHERE environment=? AND capability=?", pair)
        if evidence == "falha" and reason in ("permissão negada", "cota", "login", "inicialização", "tempo"):
            db.execute("INSERT INTO diagnostics VALUES(?,?,?,?)", (*pair, reason, now))
    if previous != evidence:
        db.execute("INSERT INTO capability_changes VALUES(NULL,?,?,?,?)", (*pair, evidence, now))


SKILL_ROOTS = (("pasta compartilhada", ".agents/skills"), ("Codex", ".codex/skills"))


def skill_locations(key):
    if key in CATALOG and key.startswith("skill-"):
        for label, root in SKILL_ROOTS:
            path = Path.home() / root / key[6:] / "SKILL.md"
            if path.is_file():
                yield label, path


def discover(db, data, binary, env, *, mode, now=None):
    if mode != "normal":
        return
    now = int(time()) if now is None else now
    probes = dict(chat=binary, foto=binary, codex=binary, python=sys.executable,
                  aprender=Path.home() / ".local/bin/agent-kit",
                  herdr=shutil.which("hc"), melhorar=shutil.which("/usr/bin/bwrap"),
                  microfone=shutil.which("parec"), whisper=data / "voice/whisper/ggml-small-q5_1.bin",
                  helena=data / "voice/helena/helena.onnx", avatar=data / "chat/avatar.py")
    for key in CATALOG:
        if key.startswith("skill-"):
            probes[key] = next((path for _, path in skill_locations(key)), None)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM capability_usage WHERE environment=? AND at<?", (env, now-90*TTL))
        scan_groups(db, data, env, now)
        for key in CATALOG:
            if key not in probes:
                db.execute("INSERT OR IGNORE INTO capability_state(environment,capability) VALUES(?,?)", (env, key))
                continue
            path = probes[key]
            try:
                stat = Path(path).stat() if path else None
            except FileNotFoundError:
                stat = None
            except OSError:
                continue
            version = None
            if stat and not filemode.S_ISREG(stat.st_mode):
                stat = None
            if stat:
                version = ("Python " + sys.version.split()[0] if key == "python" else
                           "rev-" + sha256(str((str(path), stat.st_size, stat.st_mtime_ns)).encode()).hexdigest()[:12])
            record(db, env, key, "encontrado" if stat else "não localizado", now, version)


def inventory(db, env, now):
    if __package__:
        from . import goals
    else:
        import goals
    grant = db.execute("""SELECT id FROM goals WHERE environment=? AND expires>? AND calls<?
        AND state IN (?,?,?) ORDER BY id LIMIT 1""",
        (env, now, goals.MAX_CALLS, goals.READY, goals.RUNNING, goals.WAITING)).fetchone()
    counts = dict(db.execute("SELECT capability,amount FROM discovery_counts WHERE environment=? AND at>? AND at<=?",
                             (env, now-TTL, now)))
    diagnostics = dict(db.execute("SELECT capability,reason FROM diagnostics WHERE environment=? AND at>? AND at<=?",
                                  (env, now-TTL, now)))
    result = []
    for key, discovery, discovered, outcome, checked, success, failure, version in db.execute("""
            SELECT capability,discovery,discovered,outcome,checked,success,failure,version
            FROM capability_state LEFT JOIN capability_meta USING(environment,capability)
            WHERE environment=? ORDER BY capability""", (env,)):
        if key not in CATALOG or discovery not in (None, "encontrado", "não localizado"):
            continue
        if outcome not in (None, "sucesso", "falha", "parcial"):
            continue
        if any(v is not None and type(v) is not int for v in (discovered, checked, success, failure)):
            continue
        if not re.fullmatch(r"rev-[a-f0-9]{12}|Python [\d.]+", version or ""):
            version = None
        name, purpose, category, dependency, permission = CATALOG[key]
        amount = counts.get(key)
        if key in SURFACES and type(amount) is int and 0 <= amount <= 1536:
            name += f" ({amount} detectados)"
        found = discovered is not None and 0 <= now - discovered < TTL
        ran = checked is not None and 0 <= now - checked < TTL
        last = max((v for v in (discovered, checked) if v is not None), default=None)
        missing = found and discovery == "não localizado"
        present = found and discovery == "encontrado"
        availability = "desconhecida"
        if ran and outcome == "sucesso":
            availability = "observada na execução"
        elif missing:
            availability = "não localizado no PATH" if key in ("chat", "foto", "codex", "herdr") else "não localizado"
        authorization = "desconhecida"
        reason = diagnostics.get(key)
        if reason not in ("permissão negada", "cota", "login", "inicialização", "tempo"):
            reason = None
        if key == "mcp" and present:
            availability = "declarado no Codex, sessão não verificada"
        if reason == "permissão negada":
            authorization = "execução negada pelo sistema na tentativa"
            availability = "indisponível na tentativa"
        elif key == "melhorar":
            authorization = (f"somente preparação do objetivo {grant[0]}" if grant else "sem preparação contínua")
        elif key in ("open", "close", "google", "microfone"):
            authorization = "requer ação da pessoa nesta sessão"
        result.append({
            "id": key, "nome": name, "descrição": purpose, "categoria": category,
            "finalidade": purpose, "ambiente": env, "dispositivo": env.split("-")[-1],
            "versão": version if found else None, "dependências": dependency, "permissões necessárias": permission,
            "existência": "evidenciada" if present or (ran and outcome == "sucesso") else "desconhecida",
            "instalação": "detectada" if present and key != "mcp" else "desconhecida",
            "disponibilidade": availability, "autorização": authorization,
            "diagnóstico": reason,
            "funcionamento": outcome if ran and outcome else "desconhecido",
            "última verificação": last, "descoberta": discovery, "data da descoberta": discovered,
            "evidência": outcome if checked is not None and checked == last else discovery,
            "último sucesso": success, "última falha": failure,
            "desatualizado": last is not None and not 0 <= now - last < TTL,
            "conflito histórico": bool(success and (missing or outcome == "falha")),
            "válido até": checked + TTL if ran else None,
            "execução expirada": checked is not None and not ran,
            "limitações": "Detecção de arquivo ou dependência local. Não prova acesso, serviço ou dispositivo ativo.",
        })
    return result


def other_environments(records):
    """Extrai só categorias reconhecidas de históricos dos hooks. Nunca importa permissões."""
    lines = []
    known = ("agent-kit", "codex", "claude", "hc", "bwrap", "git", "python3",
             "skill/gerente", "skill/code-review", "skill/tdd", "skill/diagnosing-bugs", "skill/research",
             "skill/handoff", "skill/codebase-design")
    seen = set()
    for record in records or ():
        if not isinstance(record, dict) or record.get("kind") != "observation":
            continue
        match = re.fullmatch(r"inventory/((?:terminal|codex|claude)-[0-9a-f]{12})",
                             str(record.get("source", "")))
        if not match or match[1] in seen:
            continue
        text = str(record.get("text", ""))
        if not text.startswith(f"Inventário local {match[1]} · "):
            continue
        found = [name for name in known if re.search(r"(?:^| )" + re.escape(name) +
                                                      r" rev-[a-f0-9]{8}(?:,|$)", text)]
        stamp = str(record.get("at", ""))[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
            continue
        lines.append(f"{match[1]} · {stamp} · " + (", ".join(found) or "sem detecções"))
        seen.add(match[1])
    return ("Histórico de outros ambientes. Não comprova funcionamento nem acesso nesta sessão.\n"
            + ("\n".join(lines) or "Sem observações compatíveis."))
