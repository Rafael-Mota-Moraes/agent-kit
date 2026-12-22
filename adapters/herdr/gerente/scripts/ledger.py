"""Estado privado por entrega, tempos e contadores de uso."""

import json
import os
import re
import tempfile
import time
from pathlib import Path

import benchmarks
from profiles import require

BASE = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "gerente"


def stamp():
    return int(time.time())


def save(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def load(path):
    require(path.is_file(), "Entrega ausente. Use begin ou confira o identificador.")
    return json.loads(path.read_text())


def codex_count():
    thread = os.getenv("CODEX_THREAD_ID", "")
    if not re.fullmatch("[a-fA-F0-9-]{32,36}", thread):
        return None
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    try:
        path = next((home / "sessions").glob("**/*-" + thread + ".jsonl"))
        # Ler apenas o final do registro desta conversa, sem salvar mensagens.
        with path.open("rb") as f:
            f.seek(max(0, path.stat().st_size - 4 * 1024**2))
            for line in reversed(f.readlines()):
                if b"token_count" not in line:
                    continue
                try:
                    event = json.loads(line).get("payload") or {}
                    if event.get("type") == "token_count" and event.get("info"):
                        return event["info"]["total_token_usage"]["total_tokens"]
                except (ValueError, AttributeError, KeyError, TypeError):
                    continue
    except (StopIteration, OSError):
        pass
    return None


def snapshot(run):
    jobs = list(run["jobs"].values())
    attempts = [a for j in jobs for a in j["attempts"]]
    results = [j.get("result") for j in jobs]
    start, end = run["baseline"], codex_count()
    from routing import classify
    counts = [a.get("usage", {}).get("tokens") for a in attempts]
    return {
        "strategy": classify(attempts),
        **{k: run.get(k) for k in ("cohort", "solo_seconds", "integration_seconds",
                                   "validation_seconds", "fixes")},
        "seconds": stamp() - run["start"],
        "jobs": len(jobs),
        "accepted": results.count("accepted"),
        "retries": sum(max(0, len(j["attempts"]) - 1) for j in jobs),
        "blocks": sum(bool(a.get("blocked")) for a in attempts),
        "alerts": alerts(run),
        "conflicts": run["conflicts"],
        "rework": run["rework"],
        "codex_tokens": end - start
        if os.getenv("CODEX_THREAD_ID") == run["thread"]
        and None not in (start, end)
        and end >= start
        else None,
        "missing_usage": counts.count(None),
        "by_agent": [
            {
                "role": j["role"],
                "tag": a.get("tag"),
                "name": a.get("name"),
                "rework": j.get("rework", 0) if a == j["attempts"][-1] else None,
                "model": a["model"],
                "seconds": a.get("end", stamp()) - a["start"],
                "tokens": a.get("usage", {}).get("tokens"),
                "response_seconds": a.get("usage", {}).get("response_seconds"),
                "access": a.get("engine"),
                "complexity": j.get("complexity"),
                "variant": a.get("variant"),
                "speed": a.get("speed"),
                "estimate": j.get("estimate"),
                "result": j.get("result") if a == j["attempts"][-1] else "retry",
            }
            for j in jobs
            for a in j["attempts"]
        ],
    }


def history():
    records = [load(p) for p in sorted(BASE.glob("*/metrics.json"))]
    groups = {}
    for delivery in records:
        for a in delivery["by_agent"]:
            key = a["role"] + " " + a["model"]
            stats = groups.setdefault(
                key, {"attempts": 0, "accepted": 0, "seconds": 0, "tokens": 0, "missing_usage": 0}
            )
            stats["attempts"] += 1
            stats["accepted"] += int(a["result"] == "accepted")
            stats["seconds"] += a["seconds"]
            stats["tokens"] += a["tokens"] or 0
            stats["missing_usage"] += int(a["tokens"] is None)
    for stats in groups.values():
        stats["acceptance_rate"] = round(stats["accepted"] / stats["attempts"], 3)
        stats["mean_seconds"] = round(stats["seconds"] / stats["attempts"], 1)
    return {"groups": groups, "deliveries": records, "benchmarks": benchmarks.report(records)}


def previous_limits():
    """Recupera só incidentes com prazo ainda válido, sem carregar sessões antigas."""
    from datetime import datetime

    now = stamp()
    active = {}
    for path in sorted(BASE.glob("*/metrics.json")):
        try:
            notices = load(path).get("alerts", [])
        except (OSError, ValueError, AttributeError):
            continue
        for item in notices:
            try:
                kind, model = item["kind"], item["model"]
                if kind != "rate" or not model.startswith("codex/") or item.get("inherited"):
                    continue
                until = datetime.fromisoformat(item["retry_at"])
                if until.tzinfo is None or until.timestamp() <= now:
                    continue
                key = (kind, model)
                if key not in active or until > active[key][0]:
                    active[key] = (until, dict(item, inherited=True, paused=True))
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
    return [notice for _, notice in active.values()]


def alerts(run):
    from datetime import datetime

    messages = {
        "budget": "Limite de orçamento atingido. Suspenda novas delegações nesta entrega.",
        "rate": "HTTP 429 sem causa confirmada. Pause novas chamadas e confira o terminal.",
        "unexpected_cost": "Custo positivo registrado. Suspenda delegações e confira o consumo.",
    }
    notices = []
    now = stamp() * 1000
    for job in run["jobs"].values():
        for attempt in job["attempts"]:
            for kind, until in attempt.get("incidents", {}).items():
                if kind not in messages:
                    continue
                if not isinstance(until, int) or not 0 < until < 253402214400000:
                    until = None
                notices.append(
                    {
                        "kind": kind,
                        "name": attempt["name"],
                        "model": attempt["model"],
                        "message": messages[kind],
                        "retry_at": datetime.fromtimestamp(until / 1000)
                        .astimezone()
                        .isoformat(timespec="seconds")
                        if until
                        else None,
                        "paused": kind in ("unexpected_cost", "budget")
                        or until is None
                        or until > now,
                    }
                )
    return notices
