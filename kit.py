"""Consulta e exporta o kit sem alterar a configuração dos clientes."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parent
PROFILES = ("portable", "codex", "opencode", "herdr")


def render(skill):
    """Entrega um texto único para uso em um chat sem suporte a skills."""
    text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    if text.startswith("---\n"):
        _, end, text = text[4:].partition("\n---\n")
        if not end:
            raise ValueError("Cabeçalho da skill sem fechamento.")
    general = (ROOT / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    return general.rstrip() + "\n\n" + text.strip()


def copy_tracked(source, target):
    # Usa o índice para selecionar os nomes e a árvore atual para ler o conteúdo.
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", source], cwd=ROOT,
        stdout=subprocess.PIPE, check=True,
    )
    if not result.stdout:
        raise ValueError(f"Sem arquivos versionados em {source}.")
    for name in result.stdout.rstrip(b"\0").split(b"\0"):
        path = ROOT / os.fsdecode(name)
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Esperado arquivo regular em {path}.")
        dest = target / path.relative_to(ROOT / source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)


def build(folder, profile):
    instructions = ROOT / "INSTRUCTIONS.md"
    copy_tracked("skills", folder / "skills")
    manager = folder / "skills/gerente"
    if profile == "portable":
        shutil.copy2(instructions, folder)
        return

    rules = instructions.read_text(encoding="utf-8")
    if profile == "opencode":
        rules += "\n" + (ROOT / "adapters/opencode/jev.md").read_text(encoding="utf-8")
    elif profile == "codex":
        (manager / "agents").mkdir(exist_ok=True)
        shutil.copy2(ROOT / "adapters/codex/openai.yaml", manager / "agents")
    elif profile == "herdr":
        copy_tracked("adapters/herdr/gerente", manager)
        copy_tracked("adapters/herdr/bin", folder / "bin")
        copy_tracked("adapters/codex/profiles", folder / "profiles")
        shutil.copy2(ROOT / "adapters/herdr/codex.zsh", folder)
        with (manager / "SKILL.md").open("a", encoding="utf-8") as stream:
            stream.write("\n## Operação no Herdr\n\n"
                         "Antes de delegar, siga o [procedimento do Herdr](HERDR.md). "
                         "Resolva os caminhos a partir da pasta desta skill.\n")
    (folder / "AGENTS.md").write_text(rules, encoding="utf-8")


def export(destination, profile):
    # Cria o destino de modo exclusivo, inclusive se outro processo o ocupar.
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        build(destination, profile)
    except BaseException:
        shutil.rmtree(destination)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="mostra integrações e dependências")
    chat = commands.add_parser("render", help="imprime uma skill em Markdown")
    chat.add_argument("skill", choices=sorted(p.parent.name for p in
                      (ROOT / "skills").glob("*/SKILL.md")))
    bundle = commands.add_parser("export", help="gera uma pasta nova sem instalar")
    bundle.add_argument("destination", type=Path)
    bundle.add_argument("--profile", choices=PROFILES, default="portable")
    args = parser.parse_args()
    try:
        if args.command == "list":
            with (ROOT / "catalog.toml").open("rb") as stream:
                for item in tomllib.load(stream).values():
                    print(item["name"], item["version"], "·", ", ".join(item["local"]))
                    print("  Requer ou integra", ", ".join(item["external"]))
        elif args.command == "render":
            print(render(args.skill))
        else:
            export(args.destination, args.profile)
            print(args.destination.absolute())
    except FileExistsError as error:
        parser.error(f"O caminho já existe e foi preservado. {error.filename}")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
