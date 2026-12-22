"""Métricas locais e projeções históricas. Nenhum dado do Palácio aciona a fila."""
from hashlib import sha256
import re
from time import time

if __package__:
    from . import capabilities, goals
else:
    import capabilities, goals


def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS projections(
        environment TEXT, topic TEXT, digest TEXT, record TEXT, PRIMARY KEY(environment,topic));
    CREATE TABLE IF NOT EXISTS pending_projection(
        environment TEXT, topic TEXT, digest TEXT, PRIMARY KEY(environment,topic));
    CREATE TABLE IF NOT EXISTS evaluations(
        environment TEXT, at INTEGER, metric TEXT, outcome INTEGER, subject TEXT,
        UNIQUE(environment,metric,subject));
    CREATE TABLE IF NOT EXISTS change_windows(
        id INTEGER PRIMARY KEY, environment TEXT, proposal INTEGER, action TEXT, at INTEGER, boundary INTEGER);
    CREATE TABLE IF NOT EXISTS suggestions(
        environment TEXT, topic TEXT, last INTEGER, PRIMARY KEY(environment,topic));
    """)


def evaluate(db, env, metric, outcome, subject=None):
    if metric not in ("resposta", "benefício", "correção", "recuperação") or type(outcome) is not bool:
        return
    with db:
        key = sha256(subject.encode()).hexdigest() if subject else None
        db.execute("INSERT OR REPLACE INTO evaluations VALUES(?,?,?,?,?)",
                   (env, int(time()), metric, int(outcome), key))


def mark_change(db, env, proposal, action):
    boundary = db.execute("SELECT coalesce(max(id),0) FROM capability_usage").fetchone()[0]
    db.execute("INSERT INTO change_windows VALUES(NULL,?,?,?,?,?)",
               (env, proposal, action, int(time()), boundary))


def comparisons(db, env):
    """Janelas até sete dias em cada lado, cortadas na alteração vizinha."""
    changes = db.execute("""SELECT proposal,action,at,boundary FROM change_windows
        WHERE environment=? ORDER BY id DESC LIMIT 7""", (env,)).fetchall()
    window = 7 * capabilities.TTL
    now = int(time())
    for i, (number, action, at, pivot) in enumerate(changes[:6]):
        if not 0 <= now - at < 83 * capabilities.TTL:
            continue
        lower = changes[i + 1][3] if i + 1 < len(changes) else 0
        upper = changes[i - 1][3] if i else 2**63-1
        rows = db.execute("""SELECT capability,id>?,sum(outcome='sucesso'),count(*) FROM capability_usage
            WHERE environment=? AND id>? AND id<=? AND at BETWEEN ? AND ? AND outcome!='parcial'
            GROUP BY capability,id>?""", (pivot, env, lower, upper, at-window, min(at+window, now), pivot))
        counts = {}
        for key, side, good, total in rows:
            if key in capabilities.CATALOG:
                counts.setdefault(key, {})[side] = (good, total)
        for key, sides in counts.items():
            before, n = sides.get(0, (0, 0))
            after, m = sides.get(1, (0, 0))
            if min(n, m) < 5:
                continue
            delta = 100 * (after/m - before/n)
            label = "possível regressão" if delta <= -20 else "possível ganho" if delta >= 20 else "sem sinal forte"
            text = (f"#{number} {action} · {capabilities.CATALOG[key][0]} · sucessos {before}/{n} → "
                    f"{after}/{m} ({delta:+.0f} pontos percentuais) · {label}")
            yield key, delta, text


def patterns(db, env):
    """Pares de ações no mesmo ambiente, sem conteúdo, destinos ou argumentos."""
    previous = None
    counts = {}
    now = int(time())
    for key, stamp in db.execute("""SELECT capability,at FROM capability_usage
        WHERE environment=? AND at BETWEEN ? AND ? AND outcome IN ('sucesso','parcial')
        ORDER BY id DESC LIMIT 1000""", (env, now-30*capabilities.TTL, now)):
        if key not in capabilities.CATALOG or key in ("codex", "whisper", "chat", "melhorar"):
            continue
        if previous and 0 <= previous[1]-stamp <= 600 and key != previous[0]:
            pair = (key, previous[0])
            counts[pair] = counts.get(pair, 0) + 1
        previous = key, stamp
    for (first, second), count in counts.items():
        if count >= 3:
            title = capabilities.CATALOG[first][0] + " → " + capabilities.CATALOG[second][0]
            yield (5, first + "/" + second,
                   f"Avaliar atalho com confirmação para {title} ({count} pares em 30 dias) · "
                   "relevância 4, benefício 5, custo 2, risco 2, prioridade 5")


def opportunities(db, env):
    result = list(patterns(db, env))
    for key, delta, text in comparisons(db, env):
        if delta <= -20:
            result.append((8, "regression/" + key, text +
                           " · investigar · relevância 5, benefício 5, custo 1, risco 1, prioridade 8"))
    for key, positives, failures, partial, checked, discovery in db.execute("""
        SELECT capability,successes,failures,partial,checked,discovery FROM capability_meta
        JOIN capability_state USING(environment,capability) WHERE environment=?""", (env,)):
        if key not in capabilities.CATALOG:
            continue
        name = capabilities.CATALOG[key][0]
        if failures >= 2 and failures >= positives:
            benefit, cost, risk, suggestion = 5, 2, 1, f"Investigar {failures} falhas em {name}"
        elif partial >= 3:
            benefit, cost, risk, suggestion = 4, 2, 1, f"Verificar resultado de {name} após a solicitação"
        elif positives >= 5 and key not in ("chat", "python", "codex"):
            benefit, cost, risk, suggestion = 4, 3, 2, f"Avaliar atalho para {name} ({positives} usos)"
        elif checked is None and discovery == "encontrado" and key in ("foto", "melhorar", "microfone"):
            benefit, cost, risk, suggestion = 2, 1, 1, f"Verificar {name}, sem execução medida"
        else:
            continue
        relevance = min(5, 1 + failures + partial + positives)
        score = relevance + benefit - cost - risk
        result.append((score, key, f"{suggestion} · relevância {relevance}, benefício {benefit}, "
                       f"custo {cost}, risco {risk}, prioridade {score}"))
    errors = db.execute("SELECT count(*) FROM evaluations WHERE environment=? AND metric='resposta' AND outcome=0",
                        (env,)).fetchone()[0]
    if errors >= 2:
        result.append((7, "respostas", f"Revisar {errors} respostas contestadas · relevância 5, benefício 5, "
                       "custo 2, risco 1, prioridade 7"))
    return sorted(result, reverse=True)


def suggestion(db, env):
    now = int(time())
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM suggestions WHERE environment=? AND last>?", (env, now-86400)).fetchone():
            return ""
        for score, key, detail in opportunities(db, env):
            if score < 4 or db.execute("SELECT 1 FROM suggestions WHERE environment=? AND topic=? AND last>?",
                                       (env, key, now-30*86400)).fetchone():
                continue
            db.execute("INSERT OR REPLACE INTO suggestions VALUES(?,?,?)", (env, key, now))
            return "Sugestão · " + detail
    return ""


def metrics(db, env):
    states = dict(db.execute("SELECT state,count(*) FROM goals WHERE environment=? GROUP BY state", (env,)))
    proposals = dict(db.execute("""SELECT proposals.state,count(*) FROM proposals JOIN goal_patches p
        ON proposals.id=p.proposal JOIN goals g ON p.goal=g.id WHERE g.environment=? GROUP BY proposals.state""",
        (env,)))
    gaps, failures, interventions = db.execute("""SELECT coalesce(sum(detail LIKE '%parcial%' OR
        detail LIKE '%Lacunas%' OR detail LIKE '%omitiu%'),0),coalesce(sum(detail LIKE '%Falha%'),0),
        coalesce(sum(detail LIKE 'Bloqueado%'),0) FROM goal_events JOIN goals ON goal=id
        WHERE environment=?""", (env,)).fetchone()
    lines = [f"Objetivos concluídos {states.get(goals.DONE,0)}/{sum(states.values())} · "
             f"bloqueios {interventions} · falhas registradas {failures} · lacunas sinalizadas {gaps}",
             f"Propostas aplicadas {proposals.get('Aplicada',0)}/{sum(proposals.values())} · "
             f"rejeitadas {proposals.get('Rejeitada',0)} · revisadas {proposals.get('Substituída',0)} · "
             f"revertidas {proposals.get('Revertida',0)}"]
    for metric, title in (("resposta", "Respostas corretas segundo a pessoa"),
                          ("benefício", "Mudanças úteis segundo a pessoa"),
                          ("correção", "Correções automáticas eficazes"),
                          ("recuperação", "Recuperações eficazes")):
        good, total = db.execute("SELECT sum(outcome),count(*) FROM evaluations WHERE environment=? AND metric=?",
                                 (env, metric)).fetchone()
        lines.append(title + (" · sem avaliações" if not total else f" · {good}/{total}"))
    lines.append("Antes e depois de mudanças · até 7 dias por período, sem inferir causalidade")
    observations = [text for _, _, text in comparisons(db, env)]
    lines.extend(observations or ["Sem amostra suficiente de cinco execuções em cada período."])
    return "\n".join(lines)


def summaries(db, env):
    items = capabilities.inventory(db, env, int(time()))
    if items:
        lines = [f'{r["id"]} {r["instalação"]} {r["disponibilidade"]} {r["funcionamento"]} '
                 f'{r["versão"] or ""}{" conflito histórico" if r["conflito histórico"] else ""}' for r in items]
        yield "inventário", "observation", "Capacidades, validade máxima 24 h. " + " | ".join(lines)
    conflicts = [r["id"] for r in items if r["conflito histórico"]]
    if conflicts or db.execute("SELECT 1 FROM projections WHERE environment=? AND topic='divergências'", (env,)).fetchone():
        yield "divergências", "observation", ("Resultados anteriores divergentes do estado atual · "
                                              + (", ".join(conflicts) if conflicts else "nenhuma divergência atual"))
    for gid, state, original in db.execute("SELECT id,state,original FROM goals WHERE environment=?", (env,)):
        steps = goals.matrix(db, gid)
        count = sum(s["state"] == goals.VERIFIED for s in steps)
        if state in (goals.READY, goals.RUNNING):
            continue
        yield f"objetivo-{gid}", "experience", (f"Objetivo {gid} · {state} · {count}/{len(steps)} verificadas. "
            + " ".join(original.split())[:160] + " · " +
            " | ".join(f'{s["seq"]} {s["state"]} {s["evidence"][:100]}' for s in steps))
    if (db.execute("SELECT 1 FROM evaluations WHERE environment=?", (env,)).fetchone()
            or db.execute("SELECT 1 FROM change_windows WHERE environment=?", (env,)).fetchone()):
        yield "avaliação", "experience", metrics(db, env)
    totals = list(db.execute("""SELECT capability,successes,failures,partial FROM capability_meta
        WHERE environment=? AND successes+failures+partial>0 ORDER BY capability""", (env,)))
    if totals:
        yield "uso", "experience", "Sucessos, falhas e resultados parciais. " + " | ".join(
            f"{key} {ok}/{fail}/{part}" for key, ok, fail, part in totals if key in capabilities.CATALOG)


def publish(db, env, remember, *, mode, search=None):
    if mode != "normal":
        return
    for topic, kind, body in summaries(db, env):
        text = f"Histórico de {env}, sem autorização. {body}"
        digest = sha256(text.encode()).hexdigest()
        row = db.execute("SELECT digest,record FROM projections WHERE environment=? AND topic=?",
                         (env, topic)).fetchone()
        if row and row[0] == digest:
            continue
        if goals.SECRET.search(text):
            continue
        marker = "kitref" + digest[:24]
        fields = dict(kind=kind, source=f"chat/{env}/{topic}", text=text + " · " + marker)
        if row:
            fields.update(replaces=row[1], links=[row[1]])
        pending = db.execute("SELECT digest FROM pending_projection WHERE environment=? AND topic=?",
                             (env, topic)).fetchone()
        result = None
        if pending and search:
            # Uma queda pode ter ocorrido após a gravação no Palácio mas antes do recibo local.
            recovered = search("kitref" + pending[0][:24])
            for entry in recovered or []:
                if (not isinstance(entry, dict) or entry.get("source") != fields["source"]
                        or entry.get("kind") != kind or not re.fullmatch("[a-f0-9]{24}", entry.get("id", ""))
                        or not isinstance(entry.get("text"), str)):
                    continue
                body, sep, tag = entry["text"].rpartition(" · ")
                if not sep or tag != "kitref" + pending[0][:24] or sha256(body.encode()).hexdigest() != pending[0]:
                    continue
                if pending[0] == digest:
                    result = entry
                else:
                    fields.update(replaces=entry["id"], links=[entry["id"]])
                break
        if result is None:
            with db:
                db.execute("INSERT OR REPLACE INTO pending_projection VALUES(?,?,?)", (env, topic, digest))
            result = remember(**fields)
        if not isinstance(result, dict) or not re.fullmatch("[a-f0-9]{24}", result.get("id", "")):
            return
        with db:
            db.execute("INSERT OR REPLACE INTO projections VALUES(?,?,?,?)", (env, topic, digest, result["id"]))
            db.execute("DELETE FROM pending_projection WHERE environment=? AND topic=?", (env, topic))


def overview(db, env):
    lines = [metrics(db, env), "", "Oportunidades estimadas · nenhuma execução automática"]
    lines.extend(item[2] for item in opportunities(db, env)[:5])
    lines.extend(["", "Inventário · " + env, "Detecção de dependência não concede autorização. Validade de 24 h."])
    for item in capabilities.inventory(db, env, int(time())):
        lines.append(f'{item["nome"]} · {item["instalação"]} · {item["disponibilidade"]} · '
                     f'execução {item["funcionamento"]} · {item["dependências"]} · {item["versão"] or "sem versão"}'
                     + f' · autorização {item["autorização"]} · requer {item["permissões necessárias"]}'
                     + (" · " + item["diagnóstico"] if item["diagnóstico"] else "")
                     + (" · divergência histórica" if item["conflito histórico"] else "")
                     + (" · verificação expirada" if item["execução expirada"] else ""))
    return "\n".join(lines)
