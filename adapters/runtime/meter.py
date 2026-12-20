#!/usr/bin/env python3
"""Normalize subscription telemetry. Missing or unsafe readings suspend work."""

import json
import sys

sys.dont_write_bytecode = True
import subscriptions


def windows(provider):
    if provider == "codex":
        state = subscriptions.codex()
        if not state or state["limited"]:
            return []
        return [
            {"Percent": w["percent"], "Minutes": w["minutes"], "ResetsAt": w["resetsAt"] // 1000}
            for w in state["windows"]
        ]
    if provider == "go":
        data = subscriptions.profiles.console()
        if subscriptions.go_access(data) != "ready":
            return []
        return [
            {
                "Percent": w["percent"],
                "Minutes": {"rolling": 300, "weekly": 10080, "monthly": 43200}[key],
                "ResetsAt": int(w["resetsAt"] / 1000),
            }
            for key, w in subscriptions.profiles.allowance(data).items()
        ]
    return []


def chat_slot():
    """A reserva do chat é mantida pelo processo pai até o fim da geração."""
    import ledger
    import routing
    from pathlib import Path

    state = {"codex": subscriptions.codex()}
    if not state["codex"] or state["codex"]["limited"]:
        return "login"
    jobs = []
    for pointer in ledger.BASE.glob("*.active"):
        run = ledger.load(Path(ledger.load(pointer)))
        if any(a["paused"] and a["kind"] in ("rate", "budget", "unexpected_cost")
               for a in ledger.alerts(run)):
            return "paused"
        jobs.extend(j for j in run["jobs"].values() if not j.get("result"))
    if len(jobs) >= 3:
        return "busy"
    try:
        return routing.decide({"allow_codex": True, "jobs": dict(enumerate(jobs))},
                              {"engine": "codex", "chat": True}, state)
    except ValueError:
        return "reserve"


if __name__ == "__main__" and sys.argv[1] == "chat":
    print(chat_slot())
elif __name__ == "__main__":
    print(json.dumps(windows(sys.argv[1])))
