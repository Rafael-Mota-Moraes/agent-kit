"""Instala as personalizações selecionadas no diretório pessoal."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib

from install_files import Plan, append_block, json_settings, preferences
import kit
import menu
import runtime_install


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    detail: str
    commands: tuple[str, ...] = ()


ITEMS = (
    Item("portable", "Kit portátil", "Instruções e skills em ~/.local/share/agent-kit/portable para usar em qualquer cliente."),
    Item("codex", "Codex · instruções e skills", "Instala regras e skills. Respeita a configuração do plugin de Matt Pocock.", ("codex",)),
    Item("opencode", "OpenCode · instruções e skills", "Inclui as orientações para Jev, as skills e o atalho opencode2.", ("opencode",)),
    Item("local", "OpenCode · provedor Qwen local", "Configura providers.local em 127.0.0.1:18080. Mantém o modelo principal atual.", ("opencode",)),
    Item("herdr", "Herdr · gerente com delegação", "Instala no Codex a versão completa, quatro perfis e herdr-delegate. Não abre agentes.", ("hc", "codex", "opencode", "curl", "zsh")),
    Item("zsh", "Herdr · integração com Zsh", "Acrescenta a função codex ao .zshenv para terminais do Herdr.", ("hc", "codex", "zsh")),
    Item("appearance", "Herdr · aparência", "Aplica o tema escuro e ajustes de som, fonte e espaçamento do terminal.", ("herdr-app",)),
    Item("memory", "AI Memory · preferências", "Aplica idioma inglês e limites de consolidação. Não ativa serviço, coleta ou hooks.", ("ai-memory",)),
    Item("tray", "AI Usage Bar · painel de consumo", "Inclui o cartão do OpenCode e integra o painel ao robô quando ativo. Requer o painel Cinnamon 1.48.1 ou USAGEBAR_SRC.", ("ai-usagebar", "opencode")),
    Item("providers", "AI Usage Bar · provedores", "Desativa Z.ai, OpenRouter e Anthropic nas preferências pessoais.", ("ai-usagebar",)),
    Item("qwen", "Qwen · comando local", "Instala o comando qwen e exemplos do OpenCode, sem baixar pesos ou trocar o modelo.", ("llama-server",)),
    Item("runtime", "Agente pessoal · serviço local", "Compila em Go, instala serviço, palácio e integra os clientes selecionados.", ("go", "git", "gcc")),
    Item("claude", "Claude Code · integração", "Instala os hooks e instruções do agente local.", ("claude",)),
    Item("indicator", "Agente pessoal · bandeja do Cinnamon", "Inclui o serviço e mostra o estado no painel ao entrar no Cinnamon.", ("go", "git", "gcc")),
)
KEYS = {item.key for item in ITEMS}


def tray(plan, bindir, temp):
    extension = kit.ROOT / "extensions/usagebar-opencode"
    source = os.getenv("USAGEBAR_SRC")
    base = Path(source) / "linux-mint" if source else bindir
    launcher = base / "ai-usagebar-tray"
    model = base / "tray_model.py"
    if not launcher.is_file() or not model.is_file():
        raise ValueError("Falta o painel Cinnamon. Defina USAGEBAR_SRC com os fontes do AI Usage Bar 1.48.1 ou desmarque tray.")
    target = temp / launcher.name
    shutil.copyfile(launcher, target)
    patched = "3420bafc169565b2a375b34e0e92ef9846abfb17f922a545da3cf3aa2b482108"
    integrated = "e2e725aec4e08beda08c820a602b72eeb217ffc39a95c7af44889ee3a950f3d6"
    movable = "9e73721d4b1f08bd40c846f9121e3f381dd0d24b06effbc92bdeb293837918e5"
    if sha256(target.read_bytes()).hexdigest() not in (patched, integrated, movable):
        subprocess.run(["git", "apply", extension / "tray.patch"], cwd=temp, check=True)
    if sha256(target.read_bytes()).hexdigest() == patched:
        subprocess.run(["git", "apply", extension / "indicator.patch"], cwd=temp, check=True)
    if sha256(target.read_bytes()).hexdigest() == integrated:
        subprocess.run(["git", "apply", extension / "window.patch"], cwd=temp, check=True)
    if (sha256(target.read_bytes()).hexdigest() != movable or
            sha256(model.read_bytes()).hexdigest() != "aecbd919fa05149ee3eb9b9c3e63cf7d40cea61fe603742bd29a164ba00fda72"):
        raise ValueError("Painel diferente da versão 1.48.1. Confira USAGEBAR_SRC ou desmarque tray.")
    plan.copy(model, bindir / model.name)
    plan.copy(extension / "ai_usagebar_opencode.py", bindir / "ai_usagebar_opencode.py")
    plan.add(bindir / launcher.name, target.read_bytes(), executable=True)


def install_skills(plan, source, target, *, codex=None, full=False):
    bundled = set(kit.catalog()["mattpocock"]["skills"])
    plugin = False
    if codex:
        config = codex / "config.toml"
        plan.check(config)
        if config.is_file():
            plugins = tomllib.loads(config.read_text()).get("plugins", {})
            # Uma desativação explícita também vale para a cópia avulsa.
            plugin = "mattpocock-skills@mattpocock" in plugins
        if plugin:
            plan.notes.append("Matt Pocock gerido pelo plugin do Codex. Sem cópias duplicadas.")

    for skill in sorted(source.iterdir()):
        if not skill.is_dir():
            continue
        dest = target / skill.name
        if skill.name in bundled:
            if plugin:
                continue
            plan.check(dest)
            if dest.exists():
                # Não mesclar scripts e instruções de duas origens diferentes.
                license_file = dest / "LICENSE"
                plan.check(license_file)
                if not license_file.is_file() or license_file.read_bytes() != (skill / "LICENSE").read_bytes():
                    plan.notes.append(f"Skill existente de outra origem preservada em {dest}.")
                    continue
        if codex and skill.name == "gerente" and not full and (dest / "scripts/gerente").exists():
            plan.notes.append("Gerente completo existente preservado. Marque Herdr para atualizá-lo.")
            continue
        plan.tree(skill, dest)


def prepare(selected, home, temp, args=None):
    plan = Plan(home)
    adapters = kit.ROOT / "adapters"
    bindir = home / ".local/bin"
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    if args and args.remove_runtime:
        runtime_install.prepare(plan, home, temp, {"codex","opencode","claude"}, removing=True)
        return plan
    missing = {cmd for item in ITEMS if item.key in selected
               for cmd in item.commands if not shutil.which(cmd)}
    if missing:
        plan.notes.append("Fora do PATH ou ausentes: " + ", ".join(sorted(missing)))
    if "portable" in selected:
        kit.build(temp / "portable", "portable")
        plan.tree(temp / "portable", data / "agent-kit/portable")
    if selected & {"herdr", "codex"}:
        folder = temp / "codex"
        full = "herdr" in selected
        kit.build(folder, "herdr" if full else "codex")
        if full:
            plan.tree(folder / "profiles", codex)
            plan.tree(folder / "bin", bindir)
        install_skills(plan, folder / "skills", codex / "skills", codex=codex, full=full)
        if "codex" in selected:
            plan.copy(folder / "AGENTS.md", codex / "AGENTS.md", append_block)
    if "opencode" in selected:
        folder = temp / "opencode"
        kit.build(folder, "opencode")
        install_skills(plan, folder / "skills", config / "opencode/skills")
        plan.copy(folder / "AGENTS.md", config / "opencode/AGENTS.md", append_block)
        shortcut = home / ".opencode/bin/opencode2"
        plan.copy(adapters / "opencode/opencode2", shortcut)
        if not shortcut.with_name("opencode").is_file():
            plan.notes.append("O atalho opencode2 espera o cliente em ~/.opencode/bin/opencode.")
    if "herdr" in selected and not (bindir / "hc").is_file():
        plan.notes.append("O lançador herdr-delegate requer ~/.local/bin/hc.")
    if "zsh" in selected:
        zdot = Path(os.environ.get("ZDOTDIR") or home)
        plan.copy(adapters / "herdr/codex.zsh", zdot / ".zshenv", append_block)
        if not (bindir / "herdr-delegate").exists() and "herdr" not in selected:
            plan.notes.append("Para delegar, instale também o gerente do Herdr.")
    if "appearance" in selected:
        plan.copy(adapters / "herdr/settings.json", config / "herdr-app/settings.json", json_settings)
    if "local" in selected:
        plan.copy(adapters / "opencode/qwen-provider.json", config / "opencode/opencode.json", json_settings)
    if "memory" in selected:
        memory = Path(os.environ.get("AI_MEMORY_DATA_DIR") or data / "ai-memory")
        plan.copy(adapters / "ai-memory/preferences.toml", memory / "config.toml", preferences)
    if "providers" in selected:
        plan.copy(kit.ROOT / "extensions/usagebar-opencode/providers.toml",
                  config / "ai-usagebar/config.toml", preferences)
    if "tray" in selected:
        tray(plan, bindir, temp)
    if "qwen" in selected:
        folder = data / "agent-kit/qwen"
        for name in ("qwen", "weights.py", "README.md"):
            plan.copy(kit.ROOT / "tools/qwen" / name, folder / name)
        for name in ("qwen-project.json", "qwen-provider.json"):
            plan.copy(adapters / "opencode" / name, folder / name)
        script = f'#!/bin/sh\nexec {shlex.quote(str(folder / "qwen"))} "$@"\n'
        plan.add(bindir / "qwen", script.encode(), executable=True)
    if selected & {"runtime", "claude", "indicator"}:
        runtime_install.prepare(plan, home, temp, selected, sources=args.source if args else (),
                                backup=args.backup_dir if args else None,
                                background=args.background_codex if args else False)
    return plan


def preview(plan):
    print("\nAGENT KIT   /   Prévia\n")
    for path, (before, after) in plan.changes.items():
        print("  Remover  " if after is None else "  Atualizar" if before else "  Criar    ", "~/" + str(path.relative_to(plan.home)))
    print(f"\nArquivos a gravar: {len(plan.changes)}   ·   Já em dia: {plan.unchanged}")
    if any(before for before, _ in plan.changes.values()):
        print("Os arquivos alterados terão backup em ~/.local/state/agent-kit/backups/.")
    for note in plan.notes:
        print("  !", note)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="listar os componentes")
    parser.add_argument("--dry-run", action="store_true", help="apenas mostrar a prévia")
    parser.add_argument("--personal", action="store_true", help="detectar clientes e fontes de desenvolvimento para revisão")
    parser.add_argument("--source", action="append", default=[], help="fonte autorizada tipo=/pasta")
    parser.add_argument("--backup-dir", help="pasta privada já montada para snapshots")
    parser.add_argument("--background-codex", action="store_true", help="autorizar trabalho autônomo via assinatura Codex")
    parser.add_argument("--boot", action="store_true", help="ativar no boot, inclui linger da conta de usuário")
    parser.add_argument("--activate", action="store_true", help="habilitar e iniciar serviço de usuário")
    parser.add_argument("--remove-runtime", action="store_true", help="remover serviço e pontes, preservando dados")
    parser.add_argument("items", nargs="*", metavar="componente", help="nomes de --list para pular o menu")
    args = parser.parse_args()
    if args.list:
        for item in ITEMS:
            print(f"{item.key:12} {item.label}\n             {item.detail}")
        return 0
    if args.personal:
        clients, sources = runtime_install.discover(Path.home())
        args.items = sorted(set(args.items) | clients)
        args.source += sources
    if args.boot:
        args.activate = True
    if args.remove_runtime:
        if args.items or args.activate or args.source or args.backup_dir or args.background_codex:
            parser.error("Use --remove-runtime separadamente.")
        args.items = ["runtime"]
    selected = set(args.items)
    if args.activate or args.source or args.backup_dir or args.background_codex:
        selected.add("runtime")
    if selected - KEYS:
        parser.error("Componente desconhecido. Veja --list.")
    while True:
        if not args.items and not (args.activate or args.source or args.backup_dir or args.background_codex):
            selected = menu.choose(ITEMS, selected)
        if not selected:
            print("Nenhum arquivo alterado.")
            return 0
        try:
            with tempfile.TemporaryDirectory(prefix="agent-kit-") as tmp:
                plan = prepare(selected, Path.home().resolve(), Path(tmp), args)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            if args.items or args.dry_run:
                raise
            print(f"Não foi possível preparar a instalação. {exc}")
            if input("Enter para rever as opções ou Q para sair > ").strip().lower() == "q":
                return 1
            continue
        preview(plan)
        if args.boot:
            print("  loginctl enable-linger · serviços da conta poderão iniciar sem login e continuar após logout")
        if args.activate or args.remove_runtime:
            print("  systemd --user ·", "desativar" if args.remove_runtime else "ativar e reiniciar", "agent-kit.service")
        if args.dry_run or (not plan.changes and not args.activate):
            print("Nenhum arquivo alterado.")
            return 0
        answer = input("\nInstalar? [s] sim  [v] voltar  [Enter] cancelar > ").strip().lower()
        if answer == "v":
            if args.remove_runtime:
                return 0
            args.items = []
            if args.activate or args.source or args.backup_dir or args.background_codex:
                selected = menu.choose(ITEMS, selected)
                if not selected:
                    return 0
                selected.add("runtime")
            continue
        if answer not in ("s", "sim"):
            print("Instalação cancelada.")
            return 0
        if args.remove_runtime and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl","--user","disable","--now","agent-kit.service"], check=True)
        plan.apply()
        if args.boot:
            subprocess.run(["loginctl","enable-linger"], check=True)
        if args.activate:
            subprocess.run(["systemctl","--user","daemon-reload"], check=True)
            subprocess.run(["systemctl","--user","enable","agent-kit.service"], check=True)
            subprocess.run(["systemctl","--user","restart","agent-kit.service"], check=True)

        print(f"Instalação concluída. Arquivos gravados: {len(plan.changes)}.")
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nInstalação interrompida.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Falha na instalação. {error}")
