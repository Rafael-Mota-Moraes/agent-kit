"""Coordena uma entrega por vez em cada terminal pai."""

import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

import ledger
import routing
import subscriptions
import terminals
import work
from ledger import BASE, load, save, stamp
from profiles import READONLY, ROLES, binary, check_files, output, require


def nonnegative(raw):
    n = int(raw)
    if n < 0:
        raise argparse.ArgumentTypeError("Use um número não negativo.")
    return n


def positive(raw):
    if int(raw) < 1:
        raise argparse.ArgumentTypeError("Use um teto positivo.")
    return int(raw)


def resources():
    try:
        cpus = len(os.sched_getaffinity(0))
        load = os.getloadavg()[0]
        available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:")) // 1024
        return cpus, load, available
    except (AttributeError, OSError, ValueError, StopIteration):
        return None


def capacity(run, others):
    def count(item):
        return sum(not j.get("result") for j in item["jobs"].values())
    local = count(run)
    total = local + sum(map(count, others))
    sample = resources()
    if sample is None:
        free = 1 - total
    else:
        cpus, load, mib = sample
        # Reserve espaço para o coordenador e limite também rajadas antes de a carga subir.
        free = min(max(1, cpus - 1) - total, max(1, cpus - 1) - math.floor(load),
                   (mib - 2048) // 1024 - total)
    recent = list(run["jobs"].values())[-4:]
    if sum(bool(j.get("rework")) or j.get("result") == "rejected" for j in recent) >= 2:
        free = min(free, 1 - local)
    if run.get("limit"):
        free = min(free, run["limit"] - local)
    return dict(free=max(0, free), active=local, global_active=total, resources=sample)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("models", "metrics", "quota"):
        commands.add_parser(cmd)
    commands.add_parser("catalog", help="Mostra os perfis locais do Codex")
    stage = commands.add_parser("stage")
    stage.add_argument("phase", choices=("integration", "validation", "work"))
    finish = commands.add_parser("finish")
    finish.add_argument("--fixes", type=nonnegative)
    finish.add_argument("--keep-terminals", action="store_true", help="Mantém os terminais desta entrega")
    finish.add_argument("--outcome", choices=("delivered", "partial", "cancelled"), required=True)
    start = commands.add_parser("begin")
    start.add_argument("name")
    start.add_argument("--allow-codex", action="store_true")
    start.add_argument("--cohort")
    start.add_argument("--solo-seconds", type=nonnegative)
    start.add_argument("--limit", type=positive)
    start.add_argument("--codex-limit", type=positive)
    start.add_argument("--auto-fill", action="store_true")
    commands.add_parser("dispatch")
    commands.add_parser("dequeue").add_argument("name")
    add = argparse.ArgumentParser(add_help=False)
    add.add_argument("name")
    add.add_argument("role", choices=ROLES)
    add.add_argument("task")
    add.add_argument("--context", default="Consulte as instruções locais aplicáveis.")
    add.add_argument("--accept", required=True)
    add.add_argument("--file", action="append", default=[])
    add.add_argument("--isolate", action="store_true")
    add.add_argument("--review", help="Trabalho cujo diretório será revisado")
    add.add_argument("--engine", choices=("auto", "codex"), default="auto")
    add.add_argument("--complexity", choices=tuple(routing.CODEX), default="standard")
    add.add_argument("--urgent", action="store_true")
    add.add_argument("--estimate", type=nonnegative, help="Segundos previstos para fazer essa parte sozinho")
    commands.add_parser("delegate", parents=[add])
    queue = commands.add_parser("enqueue", parents=[add])
    queue.add_argument("--after", action="append", default=[])
    queue.add_argument("--shared", action="store_true")
    commands.add_parser("status")
    for name in ("close", "patch", "integrate", "cleanup", "rework", "conflict"):
        sub = commands.add_parser(name)
        sub.add_argument("name")
        if name == "close":
            sub.add_argument("result", choices=("accepted", "rejected", "cancelled"))
            sub.add_argument("--resolved", action="store_true",
                             help="A recusa ou o cancelamento já foi tratado e não exige investigação")
        if name == "integrate":
            sub.add_argument("digest", help="SHA-256 do patch revisado")
    return parser.parse_args()


def valid(name):
    require(
        re.fullmatch("[a-z0-9][a-z0-9_-]{0,27}", name),
        "Nome inválido. Use 1 a 28 caracteres a-z, 0-9, _ ou -.",
    )


def emit(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def info(run, attempt, *, closing=False):
    result = json.loads(
        output([binary("hc"), "get", "--json", attempt.get("address") or attempt["name"]])
    )
    require(
        result.get("parent") == run["parent"]
        and result.get("labels", {}).get("gerente") == attempt["tag"]
        and result.get("name") == attempt["name"],
        "Terminal ausente ou vínculo divergente. Confira hc ls --all.",
    )
    attempt["address"] = result["address"]
    attempt.setdefault("created_ms", result.get("created_ms"))
    if closing:
        attempt["closed_turn"] = result.get("turn")
        attempt["closed_pid"] = result.get("pid")
    state = (result.get("status") or {}).get("state") or "unknown"
    if result["state"] == "finished":
        attempt.setdefault("end", (result.get("finished_ms") or stamp() * 1000) // 1000)
        attempt["exit_code"] = result.get("exit_code")
        state = "finished"
    if state == "blocked":
        attempt["blocked"] = True
    attempt["state"] = state
    if attempt.get("engine") == "codex":
        attempt.setdefault("usage", {})
        if state in ("done", "idle") and (result.get("turn") or 0) > 0:
            completed = (result.get("status_ms") or stamp() * 1000) / 1000
            attempt["usage"]["response_seconds"] = round(max(0, completed - attempt["start"]), 1)
        elif state in ("done", "idle"):
            state = attempt["state"] = "starting"
    return state


def neighbors(run):
    # Cada reserva permanece válida até o aceite ou cancelamento pelo gerente de origem.
    for pointer in BASE.glob("*.active"):
        other = load(Path(load(pointer)))
        if other.get("key", pointer.stem) != run.get("key"):
            yield other


def pauses(run):
    return ledger.previous_limits() + [
        n for current in (run, *neighbors(run)) for n in ledger.alerts(current) if n["paused"]
    ]


def launch(run, path, job, model, selected):
    tag = secrets.token_hex(6)
    name = job["name"]
    attempt = {
        "usage": {},
        "name": name,
        "engine": "codex",
        "speed": "fast" if job.get("urgent") else "default",
        "variant": routing.CODEX[job["complexity"]][2],
        "model": model,
        "tag": tag,
        "start": stamp(),
        "executable": str(selected[0]),
        "state": "pending",
    }
    job["attempts"].append(attempt)
    save(path, run)
    # Salve a intenção antes de chamar hc. Erro de transporte não garante que nada iniciou.
    result = routing.codex_launch(job, attempt, selected)
    attempt["address"] = result["address"]
    save(path, run)
    info(run, attempt)
    save(path, run)
    return attempt


def direct(args):
    return (args.engine == "auto" and not args.urgent and args.estimate is not None
            and args.estimate < 65 and args.role not in READONLY)


def enqueue(run, path, args):
    valid(args.name)
    require(not direct(args), "Faça diretamente a edição curta antes de cadastrar dependentes.")
    queue = run.setdefault("queue", {})
    known = run["jobs"].keys() | queue.keys()
    require(args.name not in known, "Nome já reservado.")
    require(args.task.strip() and args.accept.strip(), "Informe objetivo e aceite.")
    check_files(args.role, args.file, Path(run["root"]))
    require(not (args.shared and args.isolate), "Escolha apenas um modo de edição.")
    require(not args.isolate or args.file, "Isole apenas edições.")
    require(not args.review or args.review in known, "Alvo de revisão desconhecido.")
    require(set(args.after) <= known, "Cadastre as dependências primeiro.")
    queue[args.name] = vars(args)
    save(path, run)
    emit({"queued": args.name, "after": args.after})


def owns_files(job):
    return not job.get("result") or (job.get("result") == "accepted" and job.get("base")
                                    and not job.get("integrated"))


def waiting(run, task):
    for name in task["after"]:
        dep = run["jobs"].get(name, {})
        if dep.get("result") != "accepted":
            return f"{name} aguarda aceite"
        if dep.get("base") and not dep.get("integrated"):
            return f"{name} aguarda integração"
    if task["review"]:
        target = run["jobs"].get(task["review"], {})
        if target.get("result") != "accepted" or target.get("cleaned"):
            return "Revisão aguarda alvo aceito e disponível"
    if any(set(task["file"]) & set(j["files"]) for j in run["jobs"].values()
           if owns_files(j)):
        return "Arquivo reservado"
    return None


def dispatch(run, path):
    require(not run.get("stage"), "Retome stage work antes de despachar a fila.")
    queue = run.get("queue", {})
    started, blocked = [], {}
    slots = capacity(run, neighbors(run))["free"]
    for name, task in list(queue.items()):
        reason = waiting(run, task)
        if reason or len(started) >= slots:
            blocked[name] = reason or "Sem vaga"
            continue
        try:
            result = delegate(run, path, argparse.Namespace(**task), queued=True)
        except ValueError as error:
            if name in run["jobs"]:
                raise  # O terminal pode ter iniciado. Preserve a reserva.
            blocked[name] = str(error)
            continue
        if result.get("decision") == "direct":
            blocked[name] = result["reason"]
        else:
            started.append(result)
    return {"started": started, "blocked": blocked, "pending": list(queue)}


def delegate(run, path, args, *, queued=False):
    valid(args.name)
    jobs = run["jobs"]
    require(args.name not in jobs, "Nome já usado nesta entrega.")
    active = [j for j in jobs.values() if not j.get("result")]
    require(queued or args.name not in run.get("queue", {}), "Nome já na fila.")
    require(args.task.strip() and args.accept.strip(), "Informe objetivo e aceite.")
    root = Path(run["root"])
    check_files(args.role, args.file, root)
    require(not args.isolate or args.file, "Isole apenas edições.")
    require(
        not args.review or (args.role == "reviewer" and args.review in jobs),
        "Escolha um trabalho existente para revisão.",
    )
    cwd = jobs[args.review]["cwd"] if args.review else str(root)
    if args.review:
        target = jobs[args.review]
        require(target["role"] not in READONLY, "Escolha uma implementação para revisão.")
        if not target.get("result"):
            require(
                info(run, target["attempts"][-1]) in ("idle", "done", "finished"),
                "Aguarde a implementação antes de revisar.",
            )
        args.context += (
            " Revise estes arquivos sem assumir que a solução está correta: "
            + ", ".join(target["files"])
        )
    if args.file and (root / ".git").exists():
        require(
            not set(args.file).intersection(work.changes(root)),
            "O arquivo já tem alterações locais. Reserve-o ao gerente ou use outra base.",
        )
    if any(set(args.file) & set(j["files"]) for j in jobs.values() if owns_files(j)):
        if not queued:
            run["conflicts"] += 1
            save(path, run)
        raise ValueError("Outro trabalho aberto já é responsável por esse arquivo.")
    job = {
        "name": args.name,
        "role": args.role,
        "task": args.task,
        "accept": args.accept,
        "context": args.context,
        "files": args.file,
        "cwd": cwd,
        "review": args.review,
        "engine": args.engine,
        "complexity": args.complexity,
        "isolate": args.isolate,
        "estimate": args.estimate,
        "urgent": args.urgent,
        "attempts": [],
    }
    for other in active:
        info(run, other["attempts"][-1])
    save(path, run)
    if direct(args):
        return {"decision": "direct", "reason": "A estimativa é menor que o tempo típico até editar."}
    others = list(neighbors(run))
    reserved = [j for other in others for j in other["jobs"].values() if not j.get("result")]
    require(capacity(run, others)["free"], "Sem vaga por recursos ou teto da entrega.")
    for other in others:
        if other["root"] == run["root"]:
            require(not any(set(j["files"]) & set(args.file) for j in other["jobs"].values()
                            if owns_files(j)), "Arquivo reservado em outra entrega.")
    require(not any(n["kind"] in ("budget", "unexpected_cost", "rate") for n in pauses(run)),
            "Delegações suspensas por alerta de consumo. Confira status e quota.")
    state = subscriptions.read()
    routing.decide(run, job, state, codex_reserved=sum(
        j["attempts"][-1].get("engine") == "codex" for j in reserved
    ))
    selected = routing.codex_profile(job)
    model = "codex/" + routing.CODEX[args.complexity][1]
    if (queued and args.file and not args.shared
            and (root / ".git").exists() and not work.changes(root)):
        job["isolate"] = True
    if job["isolate"]:
        work.isolate(job, root, path.parent / "trees" / args.name)
    if queued:
        del run["queue"][args.name]
    jobs[args.name] = job
    try:
        attempt = launch(run, path, job, model, selected)
    except Exception:
        if not job["attempts"]:
            del jobs[args.name]
            if queued:
                run["queue"][args.name] = vars(args)
        raise
    return {**attempt, "alerts": ledger.alerts(run), "subscriptions": state, "cwd": job["cwd"]}


def status(run, path):
    for job in run["jobs"].values():
        if job.get("result"):
            continue
        a = job["attempts"][-1]
        try:
            info(run, a)
        except (ValueError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
            a["state"] = "unconfirmed"
            print(
                "Confira o endereço antes de agir:",
                job["name"],
                type(exc).__name__,
                file=sys.stderr,
            )
            continue
    save(path, run)
    emit(
        {
            "delivery": run["name"],
            **subscriptions.read(),
            "previous_limits": ledger.previous_limits(),
            "other_alerts": [n for other in neighbors(run) for n in ledger.alerts(other) if n["paused"]],
            "limit": run["limit"],
            "codex_limit": run.get("codex_limit"),
            "capacity": capacity(run, neighbors(run)),
            "auto_fill": run.get("auto_fill", False),
            "queue": {n: q["after"] for n, q in run.get("queue", {}).items()},
            "jobs": [
                {
                    "name": j["name"],
                    "role": j["role"],
                    "cwd": j["cwd"],
                    "files": j["files"],
                    "result": j.get("result"),
                    "current": j["attempts"][-1],
                }
                for j in run["jobs"].values()
            ],
            "metrics": ledger.snapshot(run),
        }
    )


def job_action(run, path, args):
    require(args.name in run["jobs"], "Trabalho inexistente.")
    job = run["jobs"][args.name]
    command = args.command
    if command in ("conflict", "rework"):
        if command == "rework":
            job["rework"] = job.get("rework", 0) + 1
        run["conflicts" if command == "conflict" else "rework"] += 1
    elif command == "close":
        require(not job.get("result"), "Trabalho já encerrado.")
        a = job["attempts"][-1]
        try:
            state = info(run, a, closing=True)
        except ValueError:
            # Só libere a reserva quando o Herdr confirmar que não há terminal vivo.
            live = json.loads(output([binary("hc"), "ls", "--json"]))["terminals"]
            require(
                args.result == "cancelled"
                and not any(
                    t.get("name") == a["name"] or t.get("address") == a.get("address") for t in live
                ),
                "Não foi possível confirmar o encerramento.",
            )
            state = "finished"
        require(state in ("idle", "done", "finished"), "O agente ainda não confirmou a parada.")
        if args.result == "accepted":
            require(
                a.get("exit_code") in (0, None)
                and not a.get("usage", {}).get("error")
                and str(a.get("usage", {}).get("code")) != "429",
                "A última tentativa falhou. Confira a entrega antes de prosseguir.",
            )
        a.setdefault("end", stamp())
        job["result"] = args.result
        job["resolved"] = args.resolved and state != "unconfirmed"
    elif command == "cleanup":
        require(job.get("result"), "Encerre o trabalho antes de remover o worktree.")
        tree = work.check_tree(job)
        for other in run["jobs"].values():
            if other["cwd"] == job["cwd"]:
                require(
                    info(run, other["attempts"][-1]) == "finished",
                    "Feche antes os terminais neste worktree.",
                )
        work.prepare_cleanup(job, tree, run["root"])
        work.git(run["root"], "worktree", "remove", str(tree))
        job["cleaned"] = True
    else:
        require(
            info(run, job["attempts"][-1]) in ("done", "idle", "finished"),
            "Aguarde o agente antes de gerar o patch.",
        )
        diff = work.patch(job)
        digest = hashlib.sha256(diff).hexdigest()
        if command == "patch":
            print(diff.decode(errors="replace"))
            print("SHA-256", digest)
        else:
            require(
                args.digest == digest
                and job.get("result") == "accepted"
                and not job.get("integrated"),
                "Aceite a entrega e informe o SHA-256 exato do patch revisado.",
            )
            work.integrate(job, Path(run["root"]), diff)
            job["integrated"] = digest
    save(path, run)


def main():
    os.umask(0o077)
    args = cli()
    if args.command == "quota":
        emit({**subscriptions.read(), "previous_limits": ledger.previous_limits()})
        return
    if args.command in ("models", "catalog"):
        if args.command == "models":
            emit([model for _, model, _ in routing.CODEX.values()])
        else:
            emit({level: dict(profile=profile, model=model, effort=effort)
                  for level, (profile, model, effort) in routing.CODEX.items()})
        return
    if args.command == "metrics":
        emit(ledger.history())
        return
    parent = os.getenv("HC_TERMINAL_ID")
    require(parent and os.getenv("HC_TERMINAL_SOCKET"), "Abra o Codex em um terminal do Herdr.")
    root = str(Path.cwd())
    key = hashlib.sha256(
        json.dumps([os.getenv("HC_TERMINAL_SOCKET"), parent, root]).encode()
    ).hexdigest()[:24]
    BASE.mkdir(exist_ok=True, parents=True, mode=0o700)
    pointer = BASE / (key + ".active")
    # Serializa a reserva, inclusive entre dois pais. Os agentes continuam em paralelo.
    with (BASE / "dispatch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.command == "begin":
            valid(args.name)
            if args.cohort:
                valid(args.cohort)
            require(not pointer.exists(), "Entrega ativa. Use status.")
            folder = BASE / (str(stamp()) + "-" + secrets.token_hex(5))
            folder.mkdir()
            path = folder / "run.json"
            run = {
                "key": key,
                "root": root,
                "parent": parent,
                "name": args.name,
                "thread": os.getenv("CODEX_THREAD_ID"),
                "allow_codex": args.allow_codex,
                "cohort": args.cohort,
                "solo_seconds": args.solo_seconds,
                "subscriptions_start": subscriptions.read(),
                "baseline": ledger.codex_count(),
                "start": stamp(),
                "limit": args.limit,
                "codex_limit": args.codex_limit,
                "auto_fill": args.auto_fill,
                "queue": {},
                "jobs": {},
                "conflicts": 0,
                "rework": 0,
            }
            save(path, run)
            save(pointer, str(path))
            emit({"delivery": args.name, "limit": args.limit, "folder": str(folder),
                  "capacity": capacity(run, neighbors(run)), "codex_limit": args.codex_limit,
                  "auto_fill": args.auto_fill,
                  "subscriptions": run["subscriptions_start"]})
            return
        path = Path(load(pointer))
        run = load(path)
        run.setdefault("key", key)
        require(run["root"] == root and run["parent"] == parent, "Terminal ou pasta divergente.")
        if args.command == "delegate":
            emit(delegate(run, path, args))
        elif args.command == "enqueue":
            enqueue(run, path, args)
        elif args.command == "dispatch":
            emit(dispatch(run, path))
        elif args.command == "dequeue":
            require(args.name in run.get("queue", {}), "Nome ausente da fila.")
            require(not any(args.name in q["after"] for q in run["queue"].values()),
                    "Remova primeiro as tarefas dependentes.")
            del run["queue"][args.name]
            save(path, run)
        elif args.command == "status":
            status(run, path)
        elif args.command == "stage":
            routing.checkpoint(run, None if args.phase == "work" else args.phase)
            save(path, run)
        elif args.command == "finish":
            require(not run.get("queue") or args.outcome != "delivered", "Há tarefas na fila.")
            require(
                all(j.get("result") for j in run["jobs"].values()),
                "Há agentes pendentes de aceite.",
            )
            require(
                args.outcome != "delivered"
                or all(
                    j.get("integrated") or not j.get("base") or j.get("result") != "accepted"
                    for j in run["jobs"].values()
                ),
                "Integre os patches aceitos ou indique entrega parcial.",
            )
            routing.checkpoint(run, None)
            run["fixes"] = args.fixes
            summary = dict(
                project=hashlib.sha256(run["root"].encode()).hexdigest()[:24],
                subscriptions_start=run.get("subscriptions_start"),
                subscriptions_end=subscriptions.read(),
                name=run["name"], start=run["start"], outcome=args.outcome, **ledger.snapshot(run)
            )
            summary["worktrees"] = [
                j["cwd"] for j in run["jobs"].values() if j.get("base") and not j.get("cleaned")
            ]
            metrics = path.with_name("metrics.json")
            save(metrics, summary)
            summary["terminals"] = terminals.finish(run, args.outcome, args.keep_terminals, summary["worktrees"])
            save(metrics, summary)
            pointer.unlink()
            path.unlink()
            emit(summary)
        else:
            job_action(run, path, args)
            if (args.command in ("close", "integrate") and run.get("auto_fill")
                    and run.get("queue") and not run.get("stage")):
                emit(dispatch(run, path))
