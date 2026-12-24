"""Integra o painel do Cinnamon ao indicador do Agent Kit."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import threading

from tray_model import plain_name

AGY_WINDOW_SECS = {"5h": 18000, "weekly": 604800}


def agy_binary(home=None):
    """Resolve apenas o binário local padrão do Antigravity CLI."""
    candidate = Path(home or Path.home()) / ".local/bin/agy"
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


def reset_detail(reset_at, now=None):
    if not isinstance(reset_at, str) or not reset_at:
        return ""
    try:
        target = datetime.fromisoformat(reset_at.replace("Z", "+00:00"))
        seconds = (target - (now or datetime.now(timezone.utc))).total_seconds()
    except (ValueError, TypeError):
        return ""
    if seconds <= 0:
        return ""
    minutes = max(1, int(seconds // 60))
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f"Resets in {days}d {hours}h"
    if hours:
        return f"Resets in {hours}h {minutes}m"
    return f"Resets in {minutes}m"


def antigravity_entry(payload, stale=False, now=None):
    """Converte a saída JSON de `agy usage --json` para o formato do painel."""
    if not isinstance(payload, dict) or payload.get("status") != "SUCCESS":
        return None
    command = payload.get("command")
    data = command.get("data") if isinstance(command, dict) else None
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        return None

    ordered = []
    for group in groups:
        if not isinstance(group, dict):
            continue
        group_name = plain_name(group.get("name") or "", 40)
        low_group = group_name.lower()
        is_gemini = low_group.startswith("gemini")
        if is_gemini:
            short_group = "Gemini"
        elif "claude" in low_group and "gpt" in low_group:
            short_group = "Claude/GPT"
        else:
            short_group = group_name
        buckets = group.get("buckets")
        if not isinstance(buckets, list):
            continue
        for bucket in buckets:
            if not isinstance(bucket, dict):
                continue
            remaining = bucket.get("remaining_fraction")
            if type(remaining) not in (int, float) or not (0 <= remaining <= 1):
                continue
            used = round((1.0 - float(remaining)) * 100, 1)
            window = bucket.get("window")
            window_secs = AGY_WINDOW_SECS.get(window)
            if window in AGY_WINDOW_SECS:
                suffix = window
            else:
                suffix = plain_name(bucket.get("name") or window or "quota", 24)
            metric = {
                "label": f"{short_group} {suffix}".strip(),
                "percent": used,
                "value": f"{used:g}%",
                "headline": "percent",
            }
            if window_secs is not None:
                metric["window_secs"] = window_secs
            reset_at = bucket.get("reset_time")
            if isinstance(reset_at, str) and reset_at:
                metric["reset_at"] = reset_at
                detail = reset_detail(reset_at, now=now)
                if detail:
                    metric["detail"] = detail
            # Deixa Gemini sem grupo para o resumo compacto priorizar a cota principal.
            if not is_gemini and group_name:
                metric["group"] = group_name
            rank = (0 if is_gemini else 1, 0 if window == "5h" else 1 if window == "weekly" else 2)
            ordered.append((rank, metric))

    if not ordered:
        return None
    ordered.sort(key=lambda item: item[0])
    return {
        "id": "antigravity",
        "brand": "antigravity",
        "name": "antigravity",
        "display_name": "Google (Antigravity)",
        "status": "ready",
        "stale": stale,
        "error": None,
        "metrics": [metric for _, metric in ordered],
    }


def fetch_antigravity(timeout=8, binary=None):
    """Consulta apenas percentuais e horários de reset via CLI oficial `agy`."""
    executable = binary if binary is not None else agy_binary()
    if not executable:
        return None
    try:
        res = subprocess.run(
            [executable, "usage", "--json"],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return None
        return antigravity_entry(json.loads(res.stdout))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def merge_entries(data, extra):
    """Inclui a coleta do Antigravity sem sobrescrever um provedor nativo ativo."""
    from tray_model import entry_vendor

    if not extra:
        return data
    base = dict(data or {})
    entries = list(base.get("entries") or [])
    for index, entry in enumerate(entries):
        if entry_vendor(entry).split("@", 1)[0] == "antigravity":
            if entry.get("status") == "ready":
                return data
            entries[index] = extra
            base["entries"] = entries
            return base
    entries.append(extra)
    base["entries"] = entries
    return base


def usage_rows(entries):
    """Só nomes de provedores e medições. O restante fica no painel original."""
    from tray_model import entry_vendor, summary_metric

    names = {"openai": "OpenAI", "antigravity": "Google"}
    rows = []
    for entry in entries:
        vendor = entry_vendor(entry).split("@", 1)[0]
        name = names.get(vendor) or plain_name(vendor, 20).capitalize()
        metric = summary_metric(entry) or {}
        pct = metric.get("percent")
        if type(pct) in (int, float) and 0 <= pct <= 100:
            value = f"{pct:g}% usado"
        else:
            continue
        if entry.get("stale"):
            value += " · anterior"
        rows.append((name, value))
    return rows[:5]


def dashboard_position(area, width, height, previous=None):
    """Dentro da área útil, inclusive em telas à esquerda do monitor principal."""
    right = area.x + area.width - width
    bottom = area.y + area.height - height
    x, y = previous if previous is not None else (right - 16, bottom - 16)
    return max(area.x, min(x, right)), max(area.y, min(y, bottom))


def share_usage(app):
    """O painel continua dono da coleta, da janela e dos atalhos originais."""
    # No login o Cinnamon pode iniciar o painel antes do monitor XApp.
    icon = app.xapp_icon or app.status_icon
    if icon is None:
        return None

    from gi.repository import Gio, GLib
    from tray_model import dashboard_entries

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return None

    data = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    path = data / "agent-kit/icons/indicator.css"
    if path.is_file():
        from gi.repository import Gtk

        style = Gtk.CssProvider()
        style.load_from_path(str(path))
        app.window.get_style_context().add_class("kit-usage")
        Gtk.StyleContext.add_provider_for_screen(
            app.window.get_screen(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
        )

    actions = Gio.SimpleActionGroup()
    dashboard = Gio.SimpleAction.new_stateful("dashboard", None, GLib.Variant("a(ss)", []))
    dashboard.connect("activate", lambda *_: app.show_window())
    actions.add_action(dashboard)

    def attach():
        icon.set_visible(False)

    for key, handler in (("attach", attach), ("refresh", app.trigger_refresh), ("tui", app.launch_tui)):
        action = Gio.SimpleAction.new(key, None)
        action.connect("activate", lambda *_, run=handler: run())
        actions.add_action(action)

    Gio.bus_watch_name_on_connection(
        bus, "org.agentkit.Indicator", Gio.BusNameWatcherFlags.NONE, None,
        lambda *_: icon.set_visible(True),
    )
    bus.export_action_group("/org/agentkit/UsageBar", actions)
    Gio.bus_own_name_on_connection(bus, "org.agentkit.UsageBar", Gio.BusNameOwnerFlags.NONE)

    def publish(report):
        rows = usage_rows(dashboard_entries(report))
        dashboard.set_state(GLib.Variant("a(ss)", rows or [("Uso", "Sem métricas disponíveis")]))

    if callable(getattr(type(app), "_on_data_received", None)):
        original_receive = app._on_data_received
        state = {"entry": None, "base_data": None, "fetching": False, "reentering": False}

        def finish(entry):
            state["fetching"] = False
            if entry is not None:
                state["entry"] = entry
            elif state["entry"] is not None:
                state["entry"] = {**state["entry"], "stale": True}
            else:
                return False
            if state["base_data"] is not None:
                merged = merge_entries(state["base_data"], state["entry"])
                app.latest_data = merged
                app.window.render_data(merged)
                if (getattr(app, "indicator", None) or getattr(app, "status_icon", None)
                        or getattr(app, "xapp_icon", None)):
                    app.update_menu_summary(merged)
                publish(merged)
            return False

        def start_fetch():
            if state["fetching"]:
                return
            state["fetching"] = True

            def worker():
                GLib.idle_add(finish, fetch_antigravity())

            threading.Thread(target=worker, daemon=True).start()

        def receive(report):
            if state["reentering"]:
                return original_receive(report)
            state["base_data"] = report
            merged = merge_entries(report, state["entry"])
            state["reentering"] = True
            try:
                return original_receive(merged)
            finally:
                state["reentering"] = False
                start_fetch()

        app._on_data_received = receive

    return publish
