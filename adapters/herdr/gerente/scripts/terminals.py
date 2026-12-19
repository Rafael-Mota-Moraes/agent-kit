"""Encerra somente auxiliares desta entrega após gravar o resultado."""

import json
import os
import re
import subprocess

from profiles import binary, output


def hc(command, *args):
    return output([binary("hc"), command, "--json", *args], timeout=8)


def same(item, attempt, parent, cwd):
    created = attempt.get("created_ms")
    return (type(created) is int and created > 0 and item.get("created_ms") == created
            and item.get("address") == attempt["address"] and item.get("name") == attempt["name"]
            and item.get("parent") == parent and item.get("cwd") == cwd
            and item.get("labels", {}).get("gerente") == attempt["tag"]
            and item.get("keep") is False and item.get("rm") is False)


def retire(attempt, parent, cwd):
    address = attempt.get("address")
    if (not isinstance(address, str) or not re.fullmatch("t[a-z0-9]+", address)
            or address == parent or parent != os.getenv("HC_TERMINAL_ID")):
        return "unverified"
    # O fim do pai também pode encerrar filhos. Nunca faça isso implicitamente.
    children = json.loads(hc("ls"))["terminals"]
    if any(t.get("parent") == address for t in children):
        return "has_children"
    item = json.loads(hc("get", address))
    if not same(item, attempt, parent, cwd):
        return "unverified"
    if item["state"] == "live":
        status = item.get("status") or {}
        if (status.get("app") != attempt.get("engine") or status.get("state") not in ("idle", "done")
                or type(item.get("turn")) is not int or item["turn"] <= 0
                or item["turn"] != attempt.get("closed_turn")
                or item.get("pid") != attempt.get("closed_pid") or not item.get("pid")):
            return "changed_or_busy"
        hc("kill", address)
        item = json.loads(hc("get", address))
    if item["state"] != "finished" or not same(item, attempt, parent, cwd):
        return "not_finished"
    hc("rm", address)
    return "removed"


def finish(run, outcome, keep, worktrees):
    report = []
    for job in run["jobs"].values():
        for attempt in job["attempts"]:
            result = "preserved"
            if (outcome == "delivered" and not keep and job["cwd"] not in worktrees
                    and (job.get("result") == "accepted" or job.get("resolved"))
                    and not attempt.get("usage", {}).get("pending")
                    and not {"budget", "unexpected_cost"}.intersection(attempt.get("incidents", {}))):
                try:
                    result = retire(attempt, run["parent"], job["cwd"])
                except (ValueError, OSError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
                    # A entrega já está salva. Não repita ações após uma resposta incerta.
                    result = "unconfirmed"
            report.append({"name": attempt["name"], "address": attempt.get("address"), "result": result})
    return report
