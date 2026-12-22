"""Medição da assinatura Codex sem iniciar conversa nem gravar credenciais."""

import json
import os
import select
import subprocess
import time

import profiles


def codex():
    """Consulta o servidor local autenticado, sem solicitar renovação ou créditos."""
    try:
        with subprocess.Popen(
            [profiles.binary("codex"), "app-server", "--listen", "stdio://"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            bufsize=0,
        ) as proc:
            try:
                deadline = time.monotonic() + 10
                pending = b""

                def send(message):
                    proc.stdin.write(json.dumps(message).encode() + b"\n")

                def call(index, method, params):
                    nonlocal pending
                    send({"id": index, "method": method, "params": params})
                    while time.monotonic() < deadline:
                        if b"\n" not in pending:
                            if not select.select([proc.stdout], [], [], max(0, deadline-time.monotonic()))[0]:
                                break
                            block = os.read(proc.stdout.fileno(), 65536)
                            if not block or len(pending) > 2_000_000:
                                break
                            pending += block
                            continue
                        line, pending = pending.split(b"\n", 1)
                        reply = json.loads(line)
                        if reply.get("id") == index:
                            return reply["result"]
                    raise TimeoutError

                call(1, "initialize", {"clientInfo": {"name": "gerente", "version": "3.0"}})
                send({"method": "initialized"})
                account = call(2, "account/read", {"refreshToken": False})["account"]
                if account.get("type") != "chatgpt":
                    return None
                data = call(3, "account/rateLimits/read", {})
                limits = (data.get("rateLimitsByLimitId") or {}).get("codex") or data["rateLimits"]
                if limits.get("limitId") not in (None, "codex"):
                    return None
                windows = []
                for field in ("primary", "secondary"):
                    slot = limits.get(field)
                    if slot is None:
                        continue
                    used, minutes, end = (slot[k] for k in ("usedPercent", "windowDurationMins", "resetsAt"))
                    if (type(used) not in (int, float) or not 0 <= used <= 100
                            or type(minutes) is not int or minutes < 1
                            or type(end) is not int or end <= time.time()):
                        return None
                    windows.append({"percent": used, "minutes": minutes, "resetsAt": end * 1000})
                if not windows:
                    return None
                return {"plan": account.get("planType"), "windows": windows,
                        "limited": bool(limits.get("rateLimitReachedType")) or
                                   any(w["percent"] >= 100 for w in windows)}
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
        return None


def read():
    return {"codex": codex(), "observed_at": int(time.time())}


def headroom(state):
    account = state.get("codex")
    if not account or account["limited"]:
        return 0
    return 100 - max(w["percent"] for w in account["windows"])
