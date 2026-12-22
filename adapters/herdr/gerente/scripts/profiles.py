"""Escopo de edição e papéis para a Gerente."""

import os
import re
import shutil
import subprocess
from pathlib import Path

ROLES = {
    "investigator": "Mapeie evidências, causas possíveis e dependências com arquivo e linha.",
    "developer": "Implemente a menor alteração que atenda ao aceite e indique riscos.",
    "tester": "Cubra comportamento observável, bordas e regressões. Separe execução de proposta.",
    "reviewer": "Revise de forma independente. Priorize falhas reproduzíveis e cite arquivo e linha.",
    "writer": "Documente o comportamento comprovado e aponte divergências.",
}
READONLY = {"investigator", "reviewer"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def binary(name):
    path = shutil.which(name)
    require(path, f"{name} indisponível no PATH.")
    return os.path.abspath(path)


def output(args, **kw):
    result = subprocess.run(
        args, check=False, capture_output=True, text=True, timeout=kw.pop("timeout", 35), **kw
    )
    # Não registrar comandos, saída de configuração nem credenciais em erros.
    require(
        result.returncode == 0,
        f"Falha em {Path(args[0]).name} {args[1]} (código {result.returncode}).",
    )
    return result.stdout


def check_files(role, paths, root):
    require(not paths if role in READONLY else paths, "Escopo incompatível com o perfil.")
    for path in paths:
        parts = Path(path).parts
        require(
            re.fullmatch(r"[\w][\w./ -]*", path)
            and ".." not in parts
            and str(Path(path)) == path
            and not path.endswith(" ")
            and all(not p.startswith(".") for p in parts),
            "Use arquivos relativos exatos, sem curingas.",
        )
        file = root / path
        require(
            file.resolve() == file and (not file.exists() or file.is_file()),
            f"Caminho inválido ou com link simbólico: {path}",
        )
        require(
            not re.search(
                r"(?i)(^|/)(agents\.md|credentials[^/]*|secrets?[^/]*)$|\.(key|pem)$",
                path,
            ),
            f"Arquivo reservado ao gerente: {path}",
        )
        if role == "tester":
            require(
                re.search(r"(^|/)(tests?|specs?|__tests__)/|(^|/)test_|[._-](test|spec)s?\.", path),
                f"O testador só edita testes: {path}",
            )
        if role == "writer":
            require(
                file.suffix.lower() in {".md", ".rst", ".adoc", ".txt"},
                "Informe arquivo de documentação.",
            )
