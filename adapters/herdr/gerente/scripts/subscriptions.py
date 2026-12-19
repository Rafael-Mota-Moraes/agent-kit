"""Medição das assinaturas sem iniciar conversa nem gravar credenciais."""

import hashlib
import json
import os
import select
import subprocess
import time
from datetime import datetime, timezone

import profiles
from ledger import BASE, save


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


def peak(now=None):
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return now.weekday() < 5 and (1 <= now.hour < 4 or 6 <= now.hour < 10)


def workspace(data):
    info = data.get("workspace")
    value = info.get("id") if isinstance(info, dict) else None
    if isinstance(value, str) and value:
        return hashlib.sha256(value.encode()).hexdigest()


def billing(data, confirm=False):
    """Confirmação humana por espaço. O Console não expõe estas opções nos medidores."""
    key = workspace(data)
    if not key:
        return False
    path = BASE / ("billing-" + key + ".json")
    connection = data.get("_go_connection")
    if not connection:
        return False
    fingerprint = hashlib.sha256(connection.encode()).hexdigest()
    if confirm:
        BASE.mkdir(exist_ok=True, parents=True, mode=0o700)
        save(path, {"balance_off": True, "reload_off": True, "checked_at": int(time.time()),
                    "connection": fingerprint})
    try:
        record = json.loads(path.read_text())
        return (record.get("balance_off") is True and record.get("reload_off") is True
                and record.get("connection") == fingerprint)
    except (ValueError, OSError, AttributeError):
        return False


def go_access(data):
    meters = profiles.allowance(data)
    if not meters or not data.get("_go_connection"):
        return "unavailable"
    if any(m["limited"] or m["percent"] >= 100 for m in meters.values()):
        return "limited"
    if not billing(data):
        return "billing_unverified"
    if any(m["percent"] >= 95 for m in meters.values()):
        return "reserve"
    return "ready"


def read():
    data = profiles.console()
    return {"codex": codex(), "go": profiles.allowance(data), "go_access": go_access(data),
            "billing_confirmed": billing(data), "deepseek_peak": peak(),
            "observed_at": int(time.time())}


def headroom(state):
    account = state.get("codex")
    if not account or account["limited"]:
        return 0
    return 100 - max(w["percent"] for w in account["windows"])
