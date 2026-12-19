"""Estado privado por entrega, tempos e contadores de uso."""

import json
import os
import re
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

import benchmarks
from profiles import is_go, require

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


def tool_counts(con, session, start):
    """Extrai só agregados. Caminhos, comandos e conteúdo não saem da consulta."""
    try:
        row = con.execute(
            """WITH calls AS (
                SELECT json_extract(data, '$.name') AS tool,
                       json_extract(data, '$.state.status') AS status,
                       json_extract(data, '$.state.input.path') AS path,
                       json_extract(data, '$.state.input.offset') AS offset,
                       json_extract(data, '$.state.input.limit') AS span,
                       time_updated
                FROM session_part WHERE session_id=? AND type='tool'
            )
            SELECT count(*) FILTER (WHERE tool='read' AND status='completed'),
                   count(*) FILTER (WHERE tool IN ('grep','glob') AND status='completed'),
                   count(*) FILTER (WHERE status='error'),
                   min(time_updated) FILTER (WHERE tool IN ('edit','write','apply_patch')
                                             AND status='completed'),
                   count(*) FILTER (WHERE tool='read' AND status='completed' AND path IS NOT NULL)
                   - count(DISTINCT json_array(path,offset,span))
                     FILTER (WHERE tool='read' AND status='completed' AND path IS NOT NULL)
            FROM calls""", (session,)
        ).fetchone()
        first = row[3]
        return {
            "reads": row[0],
            "searches": row[1],
            "tool_errors": row[2],
            "first_edit_seconds": round(first / 1000 - start, 1)
            if isinstance(first, int) and start is not None and first >= start * 1000 else None,
            "repeated_reads": row[4],
        }
    except sqlite3.Error:
        # Uma mudança de esquema nas ferramentas não pode ocultar limites de consumo.
        return {}


def usage(agent, start=None):
    db = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "opencode/opencode.db"
    try:
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=0.4)) as con:
            matches = con.execute("SELECT id FROM session_v2 WHERE agent=?", (agent,)).fetchall()
            if len(matches) != 1:
                return {}
            session = matches[0][0]
            row = con.execute(
                """SELECT tokens_input + tokens_output + tokens_reasoning +
                tokens_cache_read + tokens_cache_write, cost, tokens_cache_read, tokens_cache_write
                FROM session_v2 WHERE id=?""",
                (session,),
            ).fetchone()
            if not row:
                return {}
            last = (
                con.execute(
                    """SELECT json_extract(data,'$.error.type'), json_extract(data,'$.error.status'),
                   json_extract(data,'$.error.retryAfterMs'), json_extract(data,'$.time.completed'),
                   json_extract(data,'$.retry.error.type'), json_extract(data,'$.retry.error.status'),
                   json_extract(data,'$.retry.at'), json_extract(data,'$.finish')
                FROM session_message WHERE session_id=? AND type='assistant' ORDER BY seq DESC LIMIT 1""",
                    (session,),
                ).fetchone()
                or (None,) * 8
            )
            error, code, delay, completed, retry_error, retry_code, retry_at, finish = last
            # O registro de uma resposta concluída pode conservar tentativas antigas.
            pending = not (error or code or completed or finish) and bool(retry_error or retry_code)
            if pending:
                error, code = retry_error, retry_code
            elif isinstance(completed, int) and isinstance(delay, int) and delay > 0:
                retry_at = completed + delay
            else:
                retry_at = None
            return {
                "tokens": row[0],
                "cost": row[1],
                "response_seconds": round(completed / 1000 - start, 1)
                if finish == "stop" and not error and isinstance(completed, int)
                and start is not None and completed >= start * 1000 else None,
                "cache_read": row[2],
                "cache_write": row[3],
                **tool_counts(con, session, start),
                "error": error,
                "code": code,
                "retry_at_ms": retry_at,
                "pending": pending,
            }
    except (sqlite3.Error, OSError, ValueError):
        return {}


def snapshot(run):
    jobs = list(run["jobs"].values())
    attempts = [a for j in jobs for a in j["attempts"]]
    results = [j.get("result") for j in jobs]
    start, end = run["baseline"], codex_count()
    from routing import classify
    counts = [a.get("usage", {}).get("tokens") for a in attempts if a.get("engine") != "codex"]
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
        "opencode_tokens": sum(c for c in counts if c is not None) if None not in counts else None,
        "missing_usage": counts.count(None),
        "by_agent": [
            {
                "role": j["role"],
                "tag": a.get("tag"),
                "name": a.get("name"),
                "failure_at": a.get("failure_at"),
                "incident": bool(a.get("incidents")),
                "identity": (a.get("selection") or {}).get("identity"),
                "rework": j.get("rework", 0) if a == j["attempts"][-1] else None,
                "model": a["model"],
                "seconds": a.get("end", stamp()) - a["start"],
                "tokens": a.get("usage", {}).get("tokens"),
                "cost": a.get("usage", {}).get("cost"),
                **{key: a.get("usage", {}).get(key) for key in (
                    "cache_read", "cache_write", "reads", "repeated_reads",
                    "searches", "tool_errors", "first_edit_seconds", "response_seconds",
                )},
                "access": ("codex" if a.get("engine") == "codex"
                           else "go" if is_go(a["model"]) else "free"),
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


def observe(attempt):
    """Conserva o incidente para o relatório mesmo se houver troca de modelo."""
    observed = usage(attempt["agent"], attempt.get("start"))
    attempt["usage"] = observed
    error = observed.get("error")
    # Custo positivo exige verificação mesmo quando pode ser uma estimativa.
    go = is_go(attempt["model"])
    if error == "provider.model-budget-limit":
        kind = "model_budget"
    elif error == "provider.go-active":
        kind = "go_active"
    elif go and error == "provider.go-limit":
        kind = "go"
    elif error == "provider.budget-limit" or str(observed.get("code")) == "402":
        kind = "budget"
    elif observed.get("cost", 0) and observed["cost"] > 0:
        kind = "unexpected_cost"
    elif error == "provider.free-limit":
        kind = "free"
    elif error == "provider.rate-limit" or str(observed.get("code")) == "429":
        kind = "rate"
    else:
        return
    incident = attempt.setdefault("incidents", {})
    incident[kind] = observed.get("retry_at_ms")
    if (observed.get("cost") or 0) > 0:
        incident["unexpected_cost"] = None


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
                if kind not in ("free", "go", "go_active", "rate", "model_budget") or item.get("inherited"):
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
        "go": "Limite compartilhado do Go atingido. Pause todos os modelos da assinatura.",
        "go_active": "O provedor pediu a troca da faixa gratuita para o Go. Confira a franquia.",
        "free": "Limite gratuito atingido. Preserve o trabalho e evite reutilizar este modelo.",
        "model_budget": "Orçamento do modelo atingido. Pause a opção afetada.",
        "budget": "Limite de orçamento atingido. Suspenda novas delegações nesta entrega.",
        "rate": "HTTP 429 sem causa confirmada. Pause novas chamadas e confira o terminal.",
        "unexpected_cost": "Custo positivo registrado. Suspenda delegações e confira o consumo.",
    }
    notices = []
    now = stamp() * 1000
    for job in run["jobs"].values():
        for attempt in job["attempts"]:
            for kind, until in attempt.get("incidents", {}).items():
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
