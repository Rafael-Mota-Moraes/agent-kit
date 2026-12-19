"""Consumo de todos os modelos e cota do Go do OpenCode 2 no painel do Cinnamon."""

import json
import os
import subprocess
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from tray_model import installed_binary, plain_name, tr

CARD_ID = "opencode-local"
# O modelo de uma sessão pode mudar. Cada resposta guarda o modelo usado.
MESSAGES = """
    FROM session_message
    WHERE type IN ('assistant', 'compaction')
      AND json_type(data, '$.tokens') = 'object'
"""
USAGE = """
    SELECT time_created, session_id,
           coalesce(json_extract(data, '$.tokens.input'), 0)
         + coalesce(json_extract(data, '$.tokens.output'), 0)
         + coalesce(json_extract(data, '$.tokens.reasoning'), 0)
         + coalesce(json_extract(data, '$.tokens.cache.read'), 0)
         + coalesce(json_extract(data, '$.tokens.cache.write'), 0),
           json_extract(data, '$.cost')
""" + MESSAGES + " AND time_created >= ? AND time_created < ?"
LAST_MODEL = "SELECT json_extract(data, '$.model.id')" + MESSAGES + """
    AND time_created < ? ORDER BY time_created DESC, id DESC LIMIT 1
"""


def number(value):
    return format(value, ",d").replace(",", tr(",", "."))


def read_sections(db, now):
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    periods = (
        (tr("Today", "Hoje"), midnight),
        (tr("This week", "Nesta semana"), midnight - timedelta(days=midnight.weekday())),
        (tr("This month", "Neste mês"), midnight.replace(day=1)),
        (tr("All time", "Total local"), None),
    )
    starts = [int(start.timestamp() * 1000) if start else 0 for _, start in periods]
    end = int(now.timestamp() * 1000) + 1
    totals = [0] * len(periods)
    costs = [0.0] * len(periods)
    sessions = [set() for _ in periods]
    for created, session, tokens, cost in db.execute(USAGE, (min(starts), end)):
        for i, start in enumerate(starts):
            if created >= start:
                totals[i] += tokens
                sessions[i].add(session)
                if costs[i] is not None:
                    costs[i] = None if cost is None else costs[i] + cost

    last = db.execute(LAST_MODEL, (end,)).fetchone()
    if not last:
        return [{"type": "text", "value": tr("No local usage recorded.", "Sem uso registrado no OpenCode.")}]

    sections = [{"type": "text", "label": tr("Last model", "Último modelo"),
                 "value": plain_name(last[0] or "—", 40)}]
    for i, (label, _) in enumerate(periods):
        count = len(sessions[i])
        unit = tr("session", "sessão") if count == 1 else tr("sessions", "sessões")
        cost = costs[i]
        amount = (tr("Cost unavailable", "Custo não informado") if cost is None
                  else tr(f"Est. ${cost:.2f}", f"Est. US$ {cost:.2f}".replace(".", ",")))
        sections.append({"type": "metric", "headline": "value", "label": label,
                         "value": f"{number(totals[i])} tokens",
                         "detail": f"{number(count)} {unit}  •  {amount}"})
    sections.append({"type": "text", "value": tr(
        "Includes reasoning and cache tokens. Week starts Monday.",
        "Inclui raciocínio e cache. A semana começa na segunda-feira.")})
    return sections


def read_quota():
    """O Console informa percentuais, sem conversão para tokens."""
    binary = Path.home() / ".opencode/bin/opencode"
    if not binary.is_file():
        binary = installed_binary("opencode")
    try:
        result = subprocess.run(
            [str(binary), "api", "GET", "/api/experimental/usage/limits"],
            capture_output=True, timeout=8, check=True,
        )
        data = json.loads(result.stdout)["data"]["go"]
        return data if isinstance(data, dict) else {}
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError):
        return {}


def quota_sections(meters, now):
    sections = [{"type": "heading", "label": tr("Go quota", "Cota do Go")}]
    for key, label in (("rolling", tr("Rolling window", "Janela móvel")),
                       ("weekly", tr("Weekly", "Semanal")),
                       ("monthly", tr("Monthly", "Mensal"))):
        meter = meters.get(key)
        if not isinstance(meter, dict):
            continue
        pct, reset = meter.get("percent"), meter.get("resetsAt")
        limited = meter.get("limited")
        if (type(pct) not in (int, float) or not 0 <= pct <= 100
                or type(limited) is not bool or type(reset) not in (int, float)
                or not now.timestamp() * 1000 < reset < 253402214400000):
            continue
        stamp = datetime.fromtimestamp(reset / 1000, tz=now.tzinfo).strftime("%d/%m %H:%M")
        remaining = tr(f"{100-pct:g}% left", f"{100-pct:g}% restante")
        if limited:
            remaining = tr("Limit reached", "Limite atingido")
        sections.append({"type": "metric", "label": label, "percent": pct,
                         "headline": "value", "value": remaining,
                         "detail": tr(f"Resets {stamp}", f"Renova em {stamp}")})
    if len(sections) < 4:
        sections.append({"type": "text", "value": tr(
            "Some Go limits are unavailable.", "Há limites do Go indisponíveis.")})
    return sections


def local_card(path=None, now=None):
    now = now or datetime.now()
    card = {"id": CARD_ID, "name": "opencode-local", "brand": "opencode-go", "display_name": "OpenCode",
            "plan": tr("All models", "Todos os modelos")}
    try:
        if path is None:
            base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
            path = base / "opencode/opencode.db"
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro",
                                     uri=True, timeout=0.5)) as db:
            db.execute("PRAGMA query_only = ON")
            db.execute("BEGIN")
            sections = read_sections(db, now)
        card["sections"] = sections
        today = next((s["value"] for s in sections if s["type"] == "metric"), None)
        if today:
            card["metrics"] = [{"headline": "value", "value": tr(f"{today} today", f"{today} hoje")}]
    except (sqlite3.Error, OSError, TypeError, ValueError, OverflowError):
        card["error"] = tr("OpenCode local history unavailable.",
                           "Histórico local do OpenCode indisponível.")
    card.setdefault("sections", []).extend(quota_sections(read_quota(), now))
    return card


def with_local_card(report, card):
    entries = [entry for entry in report.get("entries") or [] if entry.get("id") != CARD_ID]
    return {**report, "entries": [*entries, card]}
