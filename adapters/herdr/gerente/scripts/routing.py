"""Escolha de frente, esforço e modelo para uma tarefa já autorizada."""

import fcntl
import json
import os
from pathlib import Path
import tomllib
import time

import profiles
import subscriptions

CODEX = {
    "simple": ("gerente-luna", "gpt-6-luna", "medium"),
    "standard": ("gerente-sol", "gpt-6.2-sol", "medium"),
    "complex": ("gerente-astra", "gpt-6.3-astra", "high"),
}


def chat_busy():
    from ledger import BASE
    path = BASE / "chat-codex.lock"
    if not path.exists():
        return False
    with path.open("r") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def decide(run, job, state, *, codex_reserved=0):
    engine = job["engine"]
    if job.get("urgent"):
        profiles.require(engine == "codex" and job["complexity"] == "complex"
                         and not job.get("model") and subscriptions.headroom(state) >= 50,
                         "Fast exige Codex complexo explícito e pelo menos 50% de folga.")
    if job.get("model"):
        profiles.require(engine != "codex", "Modelo OpenCode incompatível com o Codex.")
        return "opencode"
    if engine == "opencode":
        return engine
    available = subscriptions.headroom(state)
    active = sum(not j.get("result") and j["attempts"][-1].get("engine") == "codex"
                 for j in run["jobs"].values())
    eligible = (run.get("allow_codex") and active < (run.get("codex_limit") or float("inf"))
                and active + codex_reserved < available // 10
                and (job.get("chat") or not chat_busy())
                and not job.get("test") and not job.get("isolate"))
    if engine == "codex":
        profiles.require(eligible, "Codex indisponível, sem autorização, sem vaga ou em reserva.")
        return engine
    if not eligible:
        return "opencode"
    if state["go_access"] != "ready":
        return "codex"
    if available >= 30 and (job["complexity"] == "complex"
                            or (state["deepseek_peak"] and job["role"] == "reviewer")):
        return "codex"
    return "opencode"


def codex_profile(job):
    profile, model, effort = CODEX[job["complexity"]]
    helper = Path.home() / ".local/bin/herdr-delegate"
    profiles.require(helper.is_file() and os.access(helper, os.X_OK), "Falta herdr-delegate.")
    config = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / (profile + ".config.toml")
    if job.get("urgent"):
        profile += "-fast"
        config = config.with_name(profile + ".config.toml")
    data = tomllib.loads(config.read_text())
    profiles.require((data.get("model"), data.get("model_reasoning_effort"), data.get("service_tier"))
                     == (model, effort, "fast" if job.get("urgent") else "default"), "Confira o perfil do Codex antes de delegar.")
    return helper, profile


def codex_launch(job, attempt, selected):
    helper, profile = selected
    env = dict(os.environ, GERENTE_CODEX_PROFILE=profile, GERENTE_TAG=attempt["tag"],
               GERENTE_READONLY="1" if job["role"] in profiles.READONLY else "0")
    scope = "Somente leitura." if job["role"] in profiles.READONLY else (
        "Edite só estes arquivos: " + json.dumps(job["files"], ensure_ascii=False))
    prompt = "\n".join((
        "Responda em pt-BR. Use identificadores em inglês.",
        profiles.ROLES[job["role"]], job["task"], job["context"], scope,
        "Aceite: " + job["accept"],
        "Respeite AGENTS.md. Sem operações Git de escrita, segredos ou ações externas.",
        "O gerente valida a integração. Informe os arquivos, evidências e riscos.",
    ))
    return json.loads(profiles.output([str(helper), attempt["name"], prompt],
                                      cwd=job["cwd"], env=env, timeout=75))


def checkpoint(run, stage):
    now = int(time.time())
    if run.get("stage"):
        key = run["stage"] + "_seconds"
        run[key] = (run.get(key) or 0) + max(0, now - run["stage_start"])
    run.update(stage=stage, stage_start=now)


def classify(attempts):
    kinds = {a.get("engine", "opencode") for a in attempts}
    if len(kinds) > 1:
        return "mixed"
    return next(iter(kinds), "solo")
