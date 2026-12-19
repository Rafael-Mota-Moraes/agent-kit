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


if __name__ == "__main__":
    print(json.dumps(windows(sys.argv[1])))
