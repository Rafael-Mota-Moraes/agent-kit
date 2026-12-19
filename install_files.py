"""Planeja alterações por arquivo e conserva cópias privadas antes de gravar."""

from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib


@dataclass(frozen=True)
class File:
    data: bytes
    mode: int


def read(path):
    if path.is_symlink():
        raise ValueError(f"Link simbólico preservado em {path}.")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Esperado um arquivo comum em {path}.")
    return File(path.read_bytes(), path.stat().st_mode & 0o777)


def write(path, file):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(file.data)
            tmp.close()
            name.chmod(file.mode)
            os.replace(name, path)
        finally:
            name.unlink(missing_ok=True)


class Plan:
    def __init__(self, home):
        self.home = home.resolve()
        self.changes = {}
        self.unchanged = 0
        self.notes = []

    def check(self, path):
        if not path.is_relative_to(self.home) or path.resolve() != path:
            raise ValueError(f"Caminho externo ou com link simbólico preservado em {path}.")

    def add(self, path, data, executable=False, merge=None):
        self.check(path)
        before = read(path)
        if merge and (before or merge is append_block):
            old = before.data.decode() if before else ""
            data = merge(old, data.decode()).encode()
        mode = before.mode if before else 0o600
        after = File(data, mode | 0o100 if executable else mode)
        if before == after:
            self.unchanged += 1
        else:
            self.changes[path] = (before, after)

    def remove(self, path):
        self.check(path)
        before = read(path)
        if before:
            self.changes[path] = (before, None)

    def copy(self, source, target, merge=None):
        self.add(target, source.read_bytes(), bool(source.stat().st_mode & 0o100), merge)

    def tree(self, folder, target):
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                self.copy(path, target / path.relative_to(folder))

    def apply(self):
        # O resumo pode ficar aberto enquanto outro processo modifica um arquivo.
        for path, (before, _) in self.changes.items():
            self.check(path)
            if read(path) != before:
                raise ValueError(f"{path} mudou desde a prévia. Revise novamente.")
        backup = None
        for path, (before, _) in self.changes.items():
            if before:
                if backup is None:
                    base = self.home / ".local/state/agent-kit/backups"
                    self.check(base)
                    base.mkdir(mode=0o700, parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-")
                    backup = Path(tempfile.mkdtemp(prefix=stamp, dir=base))
                    print(f"Backup em {backup}")
                write(backup / path.relative_to(self.home), File(before.data, 0o700 if before.mode & 0o100 else 0o600))
        written = []
        try:
            for path, (before, after) in self.changes.items():
                self.check(path)
                if read(path) != before:
                    raise ValueError(f"{path} mudou durante a instalação.")
                if after is None:
                    path.unlink()
                else:
                    write(path, after)
                written.append(path)
        except (OSError, ValueError, KeyboardInterrupt):
            for path in reversed(written):
                before, after = self.changes[path]
                self.check(path)
                if read(path) == after:
                    if before:
                        write(path, before)
                    else:
                        path.unlink()
            raise


def append_block(old, new):
    """Atualiza somente o bloco do kit ou reconhece a instalação anterior."""
    shell = new.startswith("if [[")
    start, end = (("# >>> agent-kit >>>", "# <<< agent-kit <<<") if shell else
                  ("<!-- agent-kit -->", "<!-- /agent-kit -->"))
    block = f"{start}\n{new.rstrip()}\n{end}"
    if start in old or end in old:
        if old.count(start) != 1 or old.count(end) != 1 or old.index(start) > old.index(end):
            raise ValueError("Marcadores agent-kit inconsistentes. Confira a configuração.")
        return old[:old.index(start)] + block + old[old.index(end) + len(end):]
    # A versão anterior do OpenCode usava outro nível nos títulos.
    normalized = re.sub(r"(?m)^#+ ", "", old)
    if new.strip() in old or (not shell and re.sub(r"(?m)^#+ ", "", new.strip()) in normalized):
        return old
    if shell and re.search(r"(?m)^\s*(?:function\s+codex\b|codex\s*\(\s*\))", old):
        raise ValueError("Já existe outra função codex no Zsh. Desmarque a integração Zsh.")
    return (old + "\n\n" if old else "") + block + "\n"


def preferences(old, new):
    """Edita apenas as opções escalares conhecidas e confere o TOML inteiro."""
    values = tomllib.loads(old)
    result = old
    for section, options in tomllib.loads(new).items():
        if isinstance(options, dict):
            name = section
            table = values.setdefault(name, {})
        else:
            name, table, options = "", values, {section: options}
        if not isinstance(table, dict):
            raise ValueError(f"Seção {name} incompatível com as preferências.")
        for key, value in options.items():
            if table.get(key) == value:
                continue
            entry = next(line for line in new.splitlines() if line.startswith(key + " = "))
            lines = result.splitlines(keepends=True)
            current, position = "", 0 if not name else None
            for i, line in enumerate(lines):
                if line.lstrip().startswith("["):
                    current = line.partition("#")[0].strip()
                    if current == f"[{name}]":
                        position = i + 1
                elif current == (f"[{name}]" if name else "") and re.match(rf"^\s*{key}\s*=", line):
                    comment = line.partition("#")[2]
                    lines[i] = entry + ("  #" + comment if comment else "\n")
                    break
            else:
                if position is None:
                    lines.append(f"\n[{name}]\n{entry}\n")
                else:
                    if position and not lines[position - 1].endswith("\n"):
                        lines[position - 1] += "\n"
                    lines.insert(position, entry + "\n")
            result = "".join(lines)
            table[key] = value
    if tomllib.loads(result) != values:
        raise ValueError("Mescla TOML ambígua. Desmarque as preferências e confira o arquivo.")
    return result


def json_settings(old, new):
    """Conserva chaves de outros perfis e provedores."""
    def combine(target, updates):
        for key, value in updates.items():
            if isinstance(value, dict):
                section = target.setdefault(key, {})
                if not isinstance(section, dict):
                    raise ValueError(f"Configuração incompatível em {key}.")
                combine(section, value)
            else:
                target[key] = value

    settings = json.loads(old)
    if not isinstance(settings, dict):
        raise ValueError("Esperado um objeto JSON de configuração.")
    combine(settings, json.loads(new))
    if settings == json.loads(old):
        return old
    return json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
