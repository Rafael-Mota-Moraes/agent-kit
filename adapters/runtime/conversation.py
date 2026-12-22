"""Leituras delimitadas para um turno normal. Nenhuma saída é despachada como ação."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from time import time
import unicodedata

if __package__:
    from . import capabilities, goals, insights
else:
    import capabilities, goals, insights


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


TOPICS = {
    "inventário": r"\b(inventario|capacidade|habilidade|ferramenta|limitac|permiss|autorizac|disponiv|indisponiv|"
                  r"verificad|instalad|recurso|integrac|dependencia|acesso|funcion|codex|microfone|avatar|whisper|"
                  r"gerar imagem|ambiente|modelo|mcp|consegue fazer|pode fazer|sabe fazer)",
    "objetivos": r"\b(meta[s]?\b|objetivo|pendenc|pendente|etapa|requisito|plano|andamento|progresso|fila|bloque)",
    "melhorias": r"\b(melhori|proposta|alterac|testes?\b|aplicad|mudanc|revert|rejeitad)|#\d+",
    "memória": r"\b(aprend|lembr|memoria|palacio|prefer|experienc|hipotese|contrad|conflito|decis|decid|"
               r"consolidad|estrategia|ensin|voce sabe sobre|corrigi|licoes|correco)",
    "avaliação": r"\b(metrica|avaliac|desempenho|benefici|resultado|regress|falha|sucesso|antes e depois|taxa|eficacia)",
}


def local_read(question):
    q = question.casefold().strip(" ?.!")
    return q in ("/estado", "/diagnostico", "/diagnóstico", "diagnóstico do chat") or q.startswith("/estado ")


def topics(question, turns=()):
    q = normalize(question)
    result = {key for key, pattern in TOPICS.items() if re.search(pattern, q)}
    if re.search(r"\b(estado atual|seu estado|o que voce recebe|contexto recebido|contexto fornecido|seu contexto|autoconhecimento)", q):
        result.update(("inventário", "objetivos", "melhorias", "avaliação"))
    if capabilities.QUERY.search(question):
        result.add("inventário")
    if re.search(r"\b(evolu|autoavali|aprimor|prioridade|precisa melhorar|desenvolvimento|acompanhar seu)", q):
        result.update(("objetivos", "melhorias", "avaliação"))
    if re.search(r"\b(aprend|experienc|ensinaram|licoes)", q):
        result.add("avaliação")
    if turns and len(q) <= 100 and re.match(r"^(e |quais del|por que|detalhe|explique melhor|continue|mais detalhes)", q):
        result.update(topics(turns[-1][0]))
    return result


def excerpt(value, size=160):
    if not isinstance(value, str) or goals.SECRET.search(value) or "```" in value:
        return "[omitido]"
    return " ".join(value.split())[:size]


def memories(context, selected):
    if not isinstance(context, dict) or not isinstance(context.get("records"), list):
        return [] if selected else context
    result = []
    for record in context["records"]:
        if not isinstance(record, dict):
            continue
        kind = record.get("kind")
        if selected and "memória" not in selected and kind not in ("identity", "preference", "pref"):
            continue
        text = excerpt(record.get("text"), 260)
        if text != "[omitido]":
            result.append(dict(tipo=kind, data=str(record.get("at", ""))[:10],
                               confiança=record.get("confidence"), texto=text))
    return result[:20]


def inventory_rows(items):
    # Colunas comuns em vez de repetir as mesmas chaves para cada recurso.
    keys = ("nome", "categoria", "instalação", "disponibilidade", "funcionamento", "diagnóstico",
            "dependências", "permissões necessárias", "autorização", "versão", "última verificação",
            "último sucesso", "última falha", "execução expirada", "conflito histórico")
    locations = {row["nome"]: [label for label, _ in capabilities.skill_locations(row["id"])]
                 for row in items if row["id"].startswith("skill-")}
    return {"pastas de habilidades, sem ativação no chat": locations, "colunas": keys, "datas": "Unix em segundos, comprovação válida por 24 h",
            "linhas": [[row[key] for key in keys] for row in items]}


def progress(db, env, number):
    rows = db.execute("""SELECT id,state,original FROM goals WHERE environment=?
        ORDER BY id=? DESC,state IN (?,?),updated DESC,id DESC LIMIT 5""",
        (env, number, goals.DONE, goals.CANCELLED))
    result = []
    for gid, state, original in rows:
        steps = goals.matrix(db, gid)
        pending = [s for s in steps if s["state"] != goals.VERIFIED]
        result.append({"id": gid, "estado": state, "objetivo": excerpt(original),
                       "total": len(steps), "verificadas": len(steps)-len(pending),
                       "pendências": [dict(etapa=s["seq"], requisito=excerpt(s["title"], 90),
                            critério=excerpt(s["acceptance"], 90), estado=s["state"], proposta=s["proposal"],
                            prioridade=s["priority"]) for s in pending[:3]],
                       "evidência mais recente": next((excerpt(s["evidence"]) for s in reversed(steps)
                                                       if s["evidence"]), None)})
    return result


# Propostas anteriores à fila pertencem ao histórico local. Não inferir que o
# código ainda esteja ativo a partir de uma aplicação ou teste antigo.
SCOPE = """ FROM proposals p LEFT JOIN goal_patches gp ON gp.proposal=p.id
    LEFT JOIN goals g ON g.id=gp.goal WHERE (gp.goal IS NULL OR g.environment=?)"""


def changes(db, env, number):
    rows = db.execute("""SELECT p.id,p.state,p.report,p.parent,gp.goal,
        (SELECT detail FROM decisions WHERE proposal=p.id ORDER BY rowid DESC LIMIT 1)""" +
        SCOPE + " ORDER BY p.id=? DESC,p.id DESC LIMIT 10", (env, number))
    result = []
    for pid, state, report, parent, gid, detail in rows:
        lines = (report or "").strip().splitlines()
        title = next((line for line in lines if line and not line.startswith("Proposta para revisão")), "")
        test = re.search(r"Suíte (?:passou|falhou) em isolamento(?: \(\d+ testes\))?", report or "")
        count = re.search(r"\b\d+ testes passaram\b", detail or "")
        result.append(dict(proposta=pid, estado=state, anterior=parent, objetivo=gid,
                           resumo=excerpt(title), testes=test[0] if test else None,
                           validação=count[0] if count else None))
    return result


def snapshot(data, selected, question):
    state = {}
    payload = {"estado operacional": state}
    now = int(time())
    match = re.search(r"(?:#|objetivo |proposta |melhoria )(\d{1,9})\b", question, re.I)
    number = int(match[1]) if match else -1
    path = data / "conversations/history.sqlite"
    try:
        env = capabilities.environment(data)
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro", uri=True, timeout=.3)) as db:
            db.execute("BEGIN")
            state.update(ambiente=env, instante=now)
            try:
                items = capabilities.inventory(db, env, now)
                state["capacidades"] = dict(Counter(r["funcionamento"] for r in items))
                state["última descoberta"] = max((r["data da descoberta"] or 0 for r in items), default=0) or None
                state["sucesso em 24h"] = [r["nome"] for r in items if r["funcionamento"] == "sucesso"]
                state["falhas ou parciais em 24h"] = [
                    [r["nome"], r["funcionamento"], r["diagnóstico"]] for r in items
                    if r["funcionamento"] in ("falha", "parcial")][:6]
                if "inventário" in selected:
                    payload["inventário local"] = inventory_rows(items)
            except sqlite3.Error:
                state["capacidades"] = "consulta indisponível"
            states = dict(db.execute("SELECT state,count(*) FROM goals WHERE environment=? GROUP BY state", (env,)))
            state["objetivos por estado"] = states
            state["ativos"] = sum(states.get(k, 0) for k in (goals.READY, goals.RUNNING, goals.WAITING))
            state["propostas locais"] = dict(db.execute("SELECT p.state,count(*)"+SCOPE+" GROUP BY p.state", (env,)))
            state["aplicadas recentes"] = [n for n, in db.execute("SELECT p.id"+SCOPE+
                " AND p.state='Aplicada' ORDER BY p.id DESC LIMIT 5", (env,))]
            if "objetivos" in selected:
                payload["objetivos recentes"] = progress(db, env, number)
            if "melhorias" in selected:
                payload["histórico de melhorias"] = changes(db, env, number)
            state["avaliações"] = {m: [ok, n] for m, ok, n in db.execute(
                "SELECT metric,sum(outcome),count(*) FROM evaluations WHERE environment=? GROUP BY metric", (env,))}
            if "memória" in selected and "avaliação" in selected:
                payload["experiências locais acumuladas, sem prova atual"] = [
                    dict(recurso=capabilities.CATALOG[key][0], sucessos=ok, falhas=bad, parciais=partial)
                    for key, ok, bad, partial in db.execute("""SELECT capability,successes,failures,partial
                    FROM capability_meta WHERE environment=? AND successes+failures+partial>0
                    ORDER BY failures DESC, successes DESC LIMIT 8""", (env,)) if key in capabilities.CATALOG]
            if "avaliação" in selected or "melhorias" in selected:
                payload["autoavaliação da fila"] = insights.metrics(db, env)[:1800]
                payload["prioridades sugeridas"] = [s for _, _, s in insights.opportunities(db, env)[:3]]
    except (sqlite3.Error, OSError, ValueError, TypeError):
        state["alerta"] = "consulta local incompleta, campos ausentes desconhecidos"
    return payload


FILES = ("chat.py", "conversation.py", "chat_window.py", "capabilities.py", "goals.py",
         "insights.py", "workshop.py", "improvements.py", "background.py", "identity.md")


def fingerprint(folder, names=FILES):
    try:
        digest = sha256()
        for name in names:
            with (folder / name).open("rb") as file:
                for chunk in iter(lambda: file.read(65536), b""):
                    digest.update(chunk)
        return digest.hexdigest()[:12]
    except OSError:
        return None


LOADED = fingerprint(Path(__file__).parent)
LAST = None


def trace(message, status):
    global LAST
    fields = json.loads(message.rsplit("\n", 1)[-1])
    LAST = dict(resultado=status, caracteres=len(message), campos=list(fields), instante=int(time()))


def diagnostics(data, binary, context):
    folder = data / "chat"
    try:
        source = Path((folder / "source.txt").read_text().strip()) / "adapters/runtime"
        repo = fingerprint(source)
    except (OSError, ValueError):
        repo = None
    current = fingerprint(folder)
    server = context.get("version") if isinstance(context, dict) else None
    installed = fingerprint(binary.parent, (binary.name,))
    state = snapshot(data, set(), "")["estado operacional"]
    state.pop("ambiente", None)
    return {"chat carregado": LOADED, "chat instalado": current, "repositório": repo,
            "reiniciar chat": LOADED != current if LOADED and current else "desconhecido",
            "serviço carregado": server, "serviço instalado": installed,
            "reiniciar serviço": server != installed if server and installed else "verificar serviço",
            "registros selecionados": len(context.get("records", [])) if server else None,
            "resumo": state, "última chamada normal": LAST}
