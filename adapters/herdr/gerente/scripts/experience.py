"""Resultados por projeto e pausas temporárias compartilhadas pelos terminais."""

from collections import defaultdict
from datetime import datetime
import re
from statistics import median

import discovery
import ledger
import profiles

MIN_SAMPLES = 5
WINDOW = 30 * 60
COOLDOWN = 30 * 60


def linked(project_id):
    # Apenas identificadores de métricas locais. O texto livre nunca vira política ou comando.
    result = set()
    marker = "<!-- gerente-project " + project_id + " -->"
    for path in (ledger.BASE / "experiencias").glob("*.md"):
        if path.is_symlink():
            continue
        try:
            body = path.read_text()
        except (OSError, ValueError):
            continue
        if marker in body:
            result.update(re.findall(r"\]\(\.\./([0-9]{10}-[a-f0-9]{10})/metrics\.json\)", body))
    return result


def records():
    for path in sorted(ledger.BASE.glob("*/metrics.json")):
        try:
            data = ledger.load(path)
            if isinstance(data, dict) and isinstance(data.get("by_agent"), list):
                yield path.parent.name, data
        except (OSError, ValueError):
            continue


def service_failure(usage):
    if usage.get("pending") or usage.get("cost"):
        return False
    error = usage.get("error")
    if str(usage.get("code")) in ("429", "402"):
        return False
    if error in ("provider.free-limit", "provider.go-limit", "provider.go-active",
                 "provider.budget-limit", "provider.model-budget-limit", "provider.rate-limit"):
        return False
    return (str(usage.get("code")) in ("404", "410", "500", "502", "503", "504")
            or error in ("provider.transport", "provider.model-not-found", "provider.unavailable"))


def cooldowns(runs=(), now=None):
    now = ledger.stamp() if now is None else now
    failures = defaultdict(dict)

    def collect(attempt):
        at = attempt.get("failure_at")
        if (type(at) is int and now - WINDOW - COOLDOWN < at <= now and attempt.get("tag")
                and attempt.get("model")):
            failures[attempt["model"]][attempt["tag"]] = at

    for _, record in records():
        for attempt in record["by_agent"]:
            collect(attempt)
    for run in runs:
        for job in run["jobs"].values():
            for attempt in job["attempts"]:
                collect(attempt)
    paused = {}
    for model, events in failures.items():
        times = sorted(events.values())
        if len(times) >= 2 and times[-1] - times[-2] <= WINDOW and times[-1] + COOLDOWN > now:
            paused[model] = datetime.fromtimestamp(times[-1] + COOLDOWN).astimezone().isoformat()
    return paused


def samples(job, inventory, root):
    project_id = discovery.project(root)
    legacy = linked(project_id)
    grouped = defaultdict(list)
    for key, data in records():
        if data.get("project") != project_id and not (not data.get("project") and key in legacy):
            continue
        for a in data["by_agent"]:
            model = a.get("model")
            if (model not in inventory or a.get("role") != job["role"]
                    or (a.get("complexity") or "standard") != job["complexity"]
                    or a.get("result") not in ("accepted", "rejected")
                    or a.get("failure_at") or a.get("incident")
                    or (a.get("identity") and a["identity"] != inventory[model].get("identity"))):
                continue
            grouped[model].append(a)
    stats = {}
    for model, group in grouped.items():
        group = group[-20:]
        accepted = [a for a in group if a["result"] == "accepted"]
        stats[model] = {"samples": len(group), "accepted": len(accepted),
                        "recent_rejections": sum(a["result"] == "rejected" for a in group[-MIN_SAMPLES:]),
                        "acceptance": round(len(accepted) / len(group), 3)}
        for field in ("response_seconds", "tokens", "rework"):
            values = [a[field] for a in accepted if type(a.get(field)) in (float, int) and a[field] >= 0]
            measured = None
            if len(values) >= MIN_SAMPLES:
                measured = sum(values) / len(values) if field == "rework" else median(values)
            stats[model][field] = measured
    return stats


def rank(models, job, inventory, root):
    stats = samples(job, inventory, root)
    # Compare apenas métricas disponíveis para todos os concorrentes com amostra.
    scores = {}
    for go in (True, False):
        pool = [m for m in models if profiles.is_go(m) == go and stats.get(m, {}).get("samples", 0) >= MIN_SAMPLES]
        if len(pool) < 2:
            continue
        for m in pool:
            scores[m] = 0.6 * (1 - stats[m]["acceptance"])
        for field, weight in (("rework", 0.2), ("response_seconds", 0.15), ("tokens", 0.05)):
            if any(stats[m][field] is None for m in pool):
                continue
            maximum = max(stats[m][field] for m in pool)
            if maximum:
                for m in pool:
                    scores[m] += weight * stats[m][field] / maximum
    for m, score in scores.items():
        stats[m]["penalty"] = round(score, 5)
    author = job.get("review_model", models[0] if models else None)

    def key(m):
        facts = inventory[m]
        factor = discovery.peak_factor(facts["cost"].get("multipliers"))
        # Despriorize qualidade ruim antes de insistir até a segunda opção completar sua amostra.
        recent = stats.get(m, {})
        unreliable = recent.get("samples", 0) >= MIN_SAMPLES and recent["recent_rejections"] >= 2
        return (not profiles.is_go(m), factor, unreliable, job["role"] == "reviewer" and m == author,
                scores.get(m, 1))

    return sorted(models, key=key), stats
