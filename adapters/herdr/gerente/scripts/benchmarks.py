"""Compara tempos de parede de entregas do mesmo tipo."""

from statistics import median

MIN_DELIVERIES = 5
STRATEGIES = ("solo", "codex", "opencode", "mixed")
FIELDS = ("seconds", "integration_seconds", "validation_seconds", "fixes", "solo_seconds")


def _summary(values):
    """A mediana e o total cobrem apenas as observações disponíveis."""
    return {
        "samples": len(values),
        "median": median(values) if values else None,
        "total": sum(values) if values else None,
    }


def _measure(deliveries):
    samples = {key: [] for key in FIELDS}
    samples["estimated_saved_seconds"] = []
    for delivery in deliveries:
        # O tempo de parede já inclui integração e validação.
        for key in FIELDS:
            value = delivery.get(key)
            if value is not None:
                samples[key].append(value)
        estimate, elapsed = delivery.get("solo_seconds"), delivery.get("seconds")
        if estimate is not None and elapsed is not None:
            samples["estimated_saved_seconds"].append(estimate - elapsed)

    return {
        "delivered": len(deliveries),
        **{key: _summary(values) for key, values in samples.items()},
        "vs_solo": None,
    }


def report(records):
    """Agrupa entregas concluídas com tipo e estratégia conhecidos.

    A economia estimada usa pares da mesma entrega. A comparação com solo
    usa a diferença das medianas observadas, positiva quando há economia.
    """
    groups = {}
    excluded = 0
    for record in records:
        cohort, strategy = record.get("cohort"), record.get("strategy")
        if record.get("outcome") != "delivered" or not cohort or strategy not in STRATEGIES:
            excluded += 1
            continue
        groups.setdefault(cohort, {}).setdefault(strategy, []).append(record)

    cohorts = {}
    for cohort, strategies in groups.items():
        stats = {key: _measure(rows) for key, rows in strategies.items()}
        cohorts[cohort] = stats
        if "solo" not in stats or stats["solo"]["seconds"]["samples"] < MIN_DELIVERIES:
            continue
        baseline = stats["solo"]["seconds"]["median"]
        for strategy, metrics in stats.items():
            if strategy == "solo" or metrics["seconds"]["samples"] < MIN_DELIVERIES:
                continue
            saved = baseline - metrics["seconds"]["median"]
            metrics["vs_solo"] = {
                "saved_seconds": saved,
                "saved_percent": round(100 * saved / baseline, 2) if baseline else None,
            }

    return {"minimum_deliveries": MIN_DELIVERIES, "excluded": excluded, "cohorts": cohorts}
