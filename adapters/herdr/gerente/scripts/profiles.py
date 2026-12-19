"""Catálogo, escopo de edição e perfis do OpenCode 2 para a Gerente."""

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

# Preferências iniciais para desempate. A política de admissão fica em discovery.py.
GO_MODELS = {
    "opencode-go/hy4-flash": "Hy4 flash",
    "opencode-go/deepseek-v4.1-flash": "DeepSeek V4.1 Flash 1214",
}
FREE_MODELS = {
    "opencode/deepseek-v4.1-flash-free": "DeepSeek V4.1 Flash 1214 Free",
    "opencode/hy4-flash-free": "Hy4 flash Free",
}
MODELS = {**GO_MODELS, **FREE_MODELS}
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


def console():
    """Obtém as janelas do Console sem ler arquivos de autenticação."""
    try:
        raw = output([binary("opencode"), "api", "GET", "/api/experimental/usage/limits"], timeout=8)
        data = json.loads(raw).get("data")
        if not isinstance(data, dict):
            return {}
        data["_go_connection"] = go_connection(binary("opencode"))
        return data
    except (ValueError, AttributeError, OSError, subprocess.SubprocessError):
        return {}


def allowance(data=None):
    try:
        go = (console() if data is None else data).get("go")
        if not go:
            return None
        result = {}
        for key in ("rolling", "weekly", "monthly"):
            meter = go[key]
            pct = meter["percent"]
            if (type(pct) not in (int, float) or not 0 <= pct <= 100
                    or type(meter["limited"]) is not bool
                    or type(meter["resetsAt"]) not in (int, float)
                    or not time.time() * 1000 < meter["resetsAt"] < 253402214400000):
                return None
            result[key] = {"percent": pct, "limited": meter["limited"], "resetsAt": meter["resetsAt"]}
        return result
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        return None


def go_connection(oc):
    try:
        integrations = json.loads(output([oc, "api", "GET", "/api/integration"], timeout=8))["data"]
        ids = [c["id"] for i in integrations if i.get("id") == "opencode-go"
               for c in i["connections"]]
        if len(ids) == 1 and isinstance(ids[0], str) and ids[0]:
            return ids[0]
    except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.SubprocessError):
        pass
    return None


def is_go(model):
    return model.startswith("opencode-go/")


def catalog(*, executable=False):
    from discovery import scan
    return scan(executable=executable)["eligible"]


def variant(model, job):
    """Usa apenas variantes existentes. Não reduz o esforço de uma revisão crítica."""
    if not is_go(model):
        return None
    level = job.get("complexity", "standard")
    if level == "standard":
        return None
    choices = ("high",) if level == "complex" else ("none", "low")
    data = json.loads(output([binary("opencode"), "api", "GET", "/api/model"]))["data"]
    for entry in data:
        if (entry.get("providerID"), entry.get("id")) == tuple(model.split("/")):
            variants = {v.get("id") for v in entry.get("variants") or []}
            return next((v for v in choices if v in variants), None)
    return None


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
                r"(?i)(^|/)(agents\.md|opencode\.jsonc?|credentials[^/]*|secrets?[^/]*)$|\.(key|pem)$",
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


def profile(job, model):
    role = job["role"]
    rules = []

    def rule(action, resource, effect):
        rules.append({"action": action, "resource": resource, "effect": effect})

    rule("*", "*", "deny")
    for action in ["read", "glob", "grep"]:
        rule(action, "*", "allow")
    for target in ["*.env*", "*.pem", "*.key", "*credentials*", "*secret*", ".git/*", "*/.git/*"]:
        rule("read", target, "deny")
    for path in job["files"]:
        rule("edit", path, "allow")
    # O gerente executa os testes sensíveis. Apenas o testador pode pedir um comando de teste.
    if role == "tester" and job.get("test"):
        rule("shell", job["test"], "ask")
    if role in READONLY:
        for cmd in (
            "git status --short",
            "git diff --no-ext-diff --no-textconv",
            "git diff --cached --no-ext-diff --no-textconv",
        ):
            rule("shell", cmd, "allow")
    agent = "gerente-" + role + "-" + job["attempts"][-1]["tag"]
    info = {"mode": "primary", "system": ROLES[role], "permissions": rules}
    return agent, {"model": model, "agents": {agent: info}}


def environment(job, model):
    agent, config = profile(job, model)
    env = os.environ.copy()
    require(
        not env.get("OPENCODE_CONFIG_CONTENT"),
        "Configuração inline preexistente. Confira antes de delegar.",
    )
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(config, ensure_ascii=False)
    raw = output([binary("opencode"), "debug", "agents", "--standalone"], env=env, cwd=job["cwd"])
    effective = next((a for a in json.loads(raw) if a["id"] == agent), {})
    rules = effective.get("permissions", [])
    expected = config["agents"][agent]
    # Regras adicionais só podem restringir, nunca ampliar o perfil.
    start = max((i for i, r in enumerate(rules) if r == expected["permissions"][0]), default=-1)
    end = start + len(expected["permissions"])
    require(
        start >= 0
        and rules[start:end] == expected["permissions"]
        and all(r.get("effect") == "deny" for r in rules[end:])
        and effective.get("mode") == "primary"
        and effective.get("system") == expected["system"],
        "Perfil efetivo divergente. Não iniciar a sessão.",
    )
    return agent, env


def prompt(job):
    role = job["role"]
    tools = "Use read, glob e grep. O gerente já conferiu branch e estado do Git."
    if role in READONLY:
        tools += (" Se precisar do Git, só estas consultas exatas são permitidas, "
                  "sem acrescentar caminhos, filtros ou outros argumentos:\n"
                  "git status --short\ngit diff --no-ext-diff --no-textconv\n"
                  "git diff --cached --no-ext-diff --no-textconv\n"
                  "Se o terminal negar uma consulta, prossiga com read, grep ou glob.")
        focus = ("Siga a execução até o efeito final. Distinga defeito reproduzível de hipótese. "
                 "Se não houver falha confirmada, encerre com as lacunas de teste.")
    else:
        tools += " Use edit nos arquivos reservados. Não tente shell fora do teste autorizado."
        focus = ("Após confirmar o contrato, implemente o primeiro caso antes de ampliar a busca. "
                 "Se faltar uma dependência, indique qual e encerre.")
    return f"""Atue em pt-BR. Use identificadores em inglês. {ROLES[role]}
{tools}
Leia primeiro os arquivos indicados. Evite reler trechos inalterados. {focus}
Após compactação, confira o objetivo e os arquivos reservados antes de prosseguir.
Objetivo: {job["task"]}
Contexto e dependências: {job["context"]}
Arquivos permitidos para escrita: {json.dumps(job["files"], ensure_ascii=False)}
Aceite: {job["accept"]}
Verificação: {job["test"] or "Inspeção. O gerente executará as verificações do projeto."}
Respeite os AGENTS.md aplicáveis. Não altere arquivos alheios, modelo ou permissões.
Não subdelegue, não faça commits, pushes nem ações externas. Não leia nem exponha segredos.
Assim que cumprir o aceite ou bloquear, responda brevemente com resultado, arquivos e linhas, testes
executados e resultados, pendências e riscos. O gerente acompanha pelo Herdr."""
