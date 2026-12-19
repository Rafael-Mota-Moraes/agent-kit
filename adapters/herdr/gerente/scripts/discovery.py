"""Cruzamento dos catálogos públicos e local. O histórico nunca autoriza uma execução."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

import ledger
import profiles
import subscriptions

PROVIDERS = {"opencode-go": "go/", "opencode": ""}
FREE_IDENTITIES = {"deepseek/deepseek-v4.1-flash-1214", "tencent/hy4-flash"}
# Teto por unidade da franquia mensal, antes do pico. Inclui apenas texto e cache.
PRICE_LIMITS = (0.003, 0.012, 0.0001, 0)
ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,95}")


def public(provider):
    url = "https://opencode.ai/inference/" + PROVIDERS[provider] + "v1/models"
    try:
        raw = profiles.output([profiles.binary("curl"), "-q", "-fsS", "--max-time", "6",
                               "--max-filesize", "4000000", url], timeout=8)
        rows = json.loads(raw)["data"]
        if not isinstance(rows, list) or not rows:
            return None
        result = {}
        for row in rows:
            if row.get("type") != "chat":
                continue
            slug = row["id"]
            if not ID.fullmatch(slug):
                continue
            if provider == "opencode" and not slug.endswith("-free"):
                continue
            result[slug] = row if slug not in result else None
        return result or None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, AttributeError, TypeError):
        return None


def positive(n):
    return type(n) in (float, int) and math.isfinite(n) and n > 0


def peak_factor(rules):
    if rules is None or rules == []:
        return 1
    # Rejeite uma regra nova até que seu significado seja conhecido.
    standard = {"utc_days": {"in": ["mon", "tue", "wed", "thu", "fri"]},
                "any": [{"all": [{"utc_hours": {"gte": start}}, {"utc_hours": {"lt": end}}]}
                        for start, end in (("01:00", "04:00"), ("06:00", "10:00"))]}
    if rules != [{"when": standard, "factor": 2}]:
        raise ValueError
    return 2 if subscriptions.peak() else 1


def policy(provider, row, local, listed, facts):
    slug = row["id"]
    key = provider + "/" + slug
    go = provider == "opencode-go"
    endpoint = "https://opencode.ai/inference/" + PROVIDERS[provider] + "openai/v1"
    identity = row.get("canonical_id")
    plan = row.get("go") or {}
    facts.update(name=row.get("name"), identity=identity, cost=row.get("cost"),
                 capabilities=row.get("capabilities"), limits=row.get("limit"),
                 privacy={k: plan.get(k) for k in ("training", "zdr", "limited_regions")},
                 allowance=(plan.get("monthly_usage") or {}).get("go"), listed=key in listed)
    if not local or key not in listed:
        return "not_listed"
    facts.update(local_price=local.get("cost"), local_capabilities=local.get("capabilities"),
                 local_limits=local.get("limit"), variants=sorted(v["id"] for v in local.get("variants") or []),
                 adapter=local.get("package"), local_name=local.get("name"), status=local.get("status"), enabled=local.get("enabled"))
    if local["modelID"] != slug or local["enabled"] is not True or local["status"] != "active":
        return "inactive"
    if local["type"] != "chat" or not isinstance(identity, str) or not identity:
        return "identity"
    if (row["owned_by"] != "opencode" or local["settings"]["baseURL"] != endpoint
            or local["settings"].get("provider", provider) != provider):
        return "endpoint"
    adapters = {"@opencode/ai/providers/openai-compatible", "@opencode/ai/providers/openai/responses"}
    if local.get("package") not in adapters or not any(
            api.get("base_url") == endpoint and api.get("sdk", {}).get("opencodeai") == local["package"]
            for api in row["api"].values()):
        return "adapter"
    if go and (plan.get("zdr") is not True or plan.get("training") is not False
               or plan.get("limited_regions") is not False):
        return "privacy"
    if (local["capabilities"]["tools"] is not True or row["capabilities"]["tools"]["supported"] is not True
            or any("text" not in source[k] for k in ("input", "output")
                   for source in (row["modalities"], local["capabilities"]))):
        return "tools"
    if any(type(source["limit"][field]) is not int or source["limit"][field] < minimum
           for source in (row, local) for field, minimum in (("context", 128000), ("output", 8192))):
        return "context"
    if go:
        if not positive(facts["allowance"]):
            return "plan"
    elif identity not in FREE_IDENTITIES:
        return "free_privacy_review"
    cost = row["cost"]
    text = cost["text"]
    if (set(cost) - {"text", "multipliers"} or set(text) != {"input", "output"}
            or set(text["input"]) - {"price", "cache"} or set(text["output"]) != {"price"}):
        return "price_format"
    cache = text["input"].get("cache", {})
    if set(cache) - {"read", "write"}:
        return "price_format"
    prices = (text["input"]["price"], text["output"]["price"], cache.get("read", 0), cache.get("write", 0))
    if any(type(n) not in (int, float) or not math.isfinite(n) or n < 0 for n in prices):
        return "price"
    if local["cost"] != [{"input": prices[0], "output": prices[1],
                          "cache": {"read": prices[2], "write": prices[3]}}]:
        return "price_mismatch"
    if not go:
        return "not_free" if any(prices) or cost.get("multipliers") else None
    if not all(prices[:2]) or any(n > cap * facts["allowance"] for n, cap in zip(prices, PRICE_LIMITS)):
        return "price"
    peak_factor(cost.get("multipliers"))
    return None


def scan(*, executable=True, record=True):
    oc = profiles.binary("opencode")
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {p: pool.submit(public, p) for p in PROVIDERS}
        listed = set(profiles.output([oc, "models", "--standalone"]).splitlines())
        rows = json.loads(profiles.output([oc, "api", "GET", "/api/model"]))["data"]
        profiles.require(isinstance(rows, list) and all(isinstance(r, dict) for r in rows),
                         "Catálogo local inválido.")
        local = {}
        for row in rows:
            p, slug = row.get("providerID"), row.get("id")
            if p in PROVIDERS and isinstance(slug, str) and ID.fullmatch(slug):
                key = p + "/" + slug
                local[key] = row if key not in local else None
        account = profiles.console() if any(m.startswith("opencode-go/") for m in listed) else {}
        access = subscriptions.go_access(account)
        catalogs = {p: f.result() for p, f in pending.items()}
    inventory, eligible, blocked = {}, {}, {}
    for p, public_rows in catalogs.items():
        if public_rows is None:
            continue
        for slug, row in public_rows.items():
            key = p + "/" + slug
            facts = inventory[key] = {}
            try:
                reason = policy(p, row, local.get(key), listed, facts) if row else "duplicate"
            except (TypeError, AttributeError, KeyError, ValueError, OverflowError):
                reason = "metadata"
            facts["policy"] = reason
            if not reason and p == "opencode-go":
                if not account.get("_go_connection") or access == "limited" or (executable and access != "ready"):
                    reason = access
            if reason:
                blocked[key] = reason
            else:
                eligible[key] = facts
    missing = [p for p, rows in catalogs.items() if rows is None]
    changes = track(inventory, missing) if record else {}
    defaults = {model: pos for pos, model in enumerate(profiles.MODELS)}

    def initial(model):
        facts = inventory[model]
        # Ordene novidades pelo consumo de uma carga de texto fixa com cache.
        text = facts["cost"]["text"]
        cost = (text["input"]["price"] + 9 * text["input"].get("cache", {}).get("read", 0)
                + 0.25 * text["output"]["price"])
        return (not profiles.is_go(model), defaults.get(model, len(defaults)),
                cost / facts["allowance"] if profiles.is_go(model) else 0, model)

    order = sorted(eligible, key=initial)
    return {"eligible": order, "blocked": blocked, "unavailable": missing,
            "changes": changes, "inventory": inventory}


def project(root=None):
    return hashlib.sha256(str(root or Path.cwd()).encode()).hexdigest()[:24]


def fingerprint(facts):
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def track(inventory, missing):
    # Não confunda indisponibilidade da API com retirada de todos os modelos.
    if missing:
        return {}
    ledger.BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ledger.BASE / ("catalog-" + project() + ".json")
    try:
        previous = ledger.load(path) if path.exists() else {}
        if not isinstance(previous, dict) or not isinstance(previous.get("inventory"), dict):
            previous = {}
    except ValueError:
        previous = {}
    old = previous.get("inventory", {})
    if old == inventory:
        return previous.get("changes", {})
    changed = {}
    for model in sorted(old.keys() & inventory.keys()):
        a, b = old[model], inventory[model]
        fields = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        if fields:
            changed[model] = fields
    delta = {"at": ledger.stamp(), "initial": not old, "added": sorted(inventory.keys() - old.keys()),
             "removed": sorted(old.keys() - inventory.keys()), "changed": changed}
    ledger.save(path, {"inventory": inventory, "changes": delta})
    return delta
