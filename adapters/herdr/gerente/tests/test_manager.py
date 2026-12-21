"""Cenários locais sem rede, serviços do usuário ou inferência."""

import fnmatch
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
import profiles
from control import can_retry
from profiles import check_files, profile

# Os executáveis simulados exercitam o mesmo caminho de lançamento sem enviar prompts.
OC = r"""#!/usr/bin/python3
import os,sys,json,pathlib
from pathlib import Path
a=sys.argv
root=Path(os.environ["FIXTURES"])
models=json.loads((root/"models.json").read_text())
if a[1]=="models":
    print(*(m["providerID"]+"/"+m["id"] for m in models),sep="\n")
elif a[1]=="api":
    if a[3]=="/api/experimental/usage/limits":
        print(json.dumps(dict(data=json.loads(os.getenv("GO_LIMITS","null")))))
    elif a[3]=="/api/integration":
        print(json.dumps(dict(data=[{"id":"opencode-go","connections":[] if os.getenv("GO_OFF") else [{"id":os.getenv("GO_ID","test-id")}]}])))
    else:
        print(json.dumps(dict(data=models)))
elif a[1]=="debug":
    agents=json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])["agents"]
    if os.getenv('BAD_PERMISSIONS'):
        next(iter(agents.values()))["permissions"].append(dict(action="edit",resource="*",effect="allow"))
    print(json.dumps([dict(id=k,**v) for k,v in agents.items()]))
elif a[1]=="mini":
    assert "--standalone" in a and "--auto" not in a
    assert a[a.index("--agent")+1] in json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])["agents"]
    (root/"request").write_text(json.dumps(a))
else: sys.exit(4)
"""
CURL = r"""#!/usr/bin/python3
import json,os,sys
from pathlib import Path
provider = "opencode-go" if "/go/" in sys.argv[-1] else "opencode"
if os.getenv("DOWN") == provider:
    sys.exit(22)
print((Path(os.environ["FIXTURES"]) / (provider + ".public")).read_text())
"""
HC = r"""#!/usr/bin/python3
import os,sys,json,subprocess
from pathlib import Path
a=sys.argv
root=Path(os.environ["FIXTURES"])
if a[1]=="run":
    arg=lambda x:a[a.index(x)+1]
    name=arg("--name")
    tag=arg("--label").split("=")[1]
    data=dict(address=name,parent=arg("--parent"),name=name,labels=dict(gerente=tag),
              state="finished",status=dict(state="done"))
    cwd=arg("--cwd")
    subprocess.run(a[a.index("--")+1:],cwd=cwd,check=True)
    (root/name).write_text(json.dumps(data))
    print(json.dumps(data))
elif a[1]=="get": print((root/a[-1]).read_text())
elif a[1]=="ls": print(json.dumps(dict(terminals=[])))
else: sys.exit(4)
"""


class Scenarios(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        self.env = {
            "HOME": str(self.dir),
            "PATH": str(self.dir) + ":/usr/bin:/bin",
            "FIXTURES": str(self.dir),
            "XDG_STATE_HOME": str(self.dir / "state"),
            "XDG_DATA_HOME": str(self.dir / "data"),
            "HC_TERMINAL_ID": "parent",
            "HC_TERMINAL_SOCKET": "mock",
        }
        for name, code in [("opencode", OC), ("hc", HC), ("curl", CURL)]:
            (self.dir / name).write_text(code)
            (self.dir / name).chmod(0o700)
        self.models = [
            {
                "id": k.split("/")[1],
                "modelID": k.split("/")[1],
                "providerID": "opencode",
                "name": v,
                "enabled": True,
                "status": "active",
                "type": "chat",
                "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                "package": "@opencode/ai/providers/openai-compatible",
                "limit": {"context": 200000, "output": 16384},
                "cost": [{"input": 0, "output": 0, "cache": {"read": 0, "write": 0}}],
                "settings": {"baseURL": "https://opencode.ai/inference/openai/v1"},
            }
            for k, v in profiles.FREE_MODELS.items()
        ]
        self.write_models()

    def write_models(self):
        (self.dir / "models.json").write_text(json.dumps(self.models))
        for provider in ("opencode-go", "opencode"):
            data = []
            for m in self.models:
                if m["providerID"] != provider:
                    continue
                cost = m["cost"][0]
                api = {"base_url": m["settings"]["baseURL"], "sdk": {"opencodeai": m["package"]}}
                canonical = ("deepseek/deepseek-v4.1-flash-1214" if m["id"].startswith("deepseek")
                             else "tencent/hy4-flash")
                data.append(dict(id=m["id"], name=m["name"], type="chat", owned_by="opencode",
                    canonical_id=canonical, api={"chat-completions": api},
                    modalities=dict(input=["text"], output=["text"]), limit=m["limit"],
                    capabilities=dict(tools=dict(supported=True)),
                    cost=dict(text=dict(input=dict(price=cost["input"], cache=cost["cache"]),
                                        output=dict(price=cost["output"]))),
                    go=dict(zdr=True, training=False, limited_regions=False, monthly_usage=dict(go=100))))
            (self.dir / (provider + ".public")).write_text(json.dumps({"data": data}))

    def cli(self, *args, ok=True):
        p = subprocess.run(
            [SKILL / "scripts/gerente", *args],
            check=False,
            cwd=self.repo,
            capture_output=True,
            text=True,
            env=self.env,
            timeout=10,
        )
        self.assertEqual(p.returncode == 0, ok, (args, p.stdout, p.stderr))
        self.assertNotIn("Traceback", p.stderr)
        return p.stdout

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True)

    def start(self):
        self.cli("begin", "demo")

    def launch(self, name="dev", *options, ok=True):
        return self.cli(
            "delegate",
            name,
            "developer",
            'Texto "$(echo teste)"\nlinha 2',
            "--file",
            "src/a.py",
            "--accept",
            "Preservar a API",
            *options,
            ok=ok,
        )

    def mock_retirement(self):
        script = HC.replace('elif a[1]=="ls":', '''elif a[1] in ("kill", "rm"):
    path = root/a[-1]
    d = json.loads(path.read_text())
    # Antes de fechar o processo, os resultados precisam estar disponíveis em disco.
    records = [json.loads(p.read_text()) for p in (root/"state/gerente").glob("*/metrics.json")]
    assert any(r["outcome"] == "delivered" and any(i["name"] == d["name"] for i in r["by_agent"])
               for r in records)
    if a[1] == "kill":
        assert d["state"] == "live"
        d.update(state="finished")
        path.write_text(json.dumps(d))
    else:
        assert d["state"] == "finished"
        path.unlink()
elif a[1]=="ls":''')
        script = script.replace('state="finished",status=dict(state="done"))',
            'state="live",status=dict(state="idle",app="opencode"),created_ms=101,'
            'keep=False,rm=False,turn=1,pid=33,cwd=arg("--cwd"))')
        (self.dir / "hc").write_text(script)

    def test_retire_after_delivery_and_store_results(self):
        self.mock_retirement()
        self.start()
        self.launch("t1")
        self.cli("close", "t1", "accepted")
        self.assertTrue((self.dir / "t1").exists())
        summary = json.loads(self.cli("finish", "--outcome", "delivered"))
        self.assertFalse((self.dir / "t1").exists())
        self.assertEqual(summary["terminals"][0]["result"], "removed")
        self.assertEqual(json.loads(self.cli("metrics"))["deliveries"][0], summary)

    def test_preserve_reopened_turn_and_rejected_agent(self):
        self.mock_retirement()
        self.start()
        for name, result in [("t1", "accepted"), ("t2", "rejected")]:
            self.launch(name)
            self.cli("close", name, result)
        path = self.dir / "t1"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), turn=2)))
        summary = json.loads(self.cli("finish", "--outcome", "delivered"))
        self.assertEqual([t["result"] for t in summary["terminals"]], ["changed_or_busy", "preserved"])
        self.assertTrue(path.exists() and (self.dir/"t2").exists())

    def test_resolved_and_opt_out(self):
        self.mock_retirement()
        for name, outcome, options, expected in [
            ("t1", "delivered", [], "removed"), ("t2", "partial", [], "preserved"),
            ("t3", "delivered", ["--keep-terminals"], "preserved")]:
            self.start()
            self.launch(name)
            self.cli("close", name, "cancelled", "--resolved")
            summary = json.loads(self.cli("finish", "--outcome", outcome, *options))
            self.assertEqual(summary["terminals"][0]["result"], expected)

    def test_outside_herdr(self):
        del self.env["HC_TERMINAL_ID"]
        self.cli("begin", "p", ok=False)
        self.assertFalse((self.dir / "request").exists())

    def test_model_policy(self):
        self.assertEqual(json.loads(self.cli("models")), list(profiles.FREE_MODELS))
        self.models[0]["cost"][0]["cache"]["read"] = 0.5
        self.models[1]["settings"]["baseURL"] = "https://example.invalid"
        self.write_models()
        self.assertEqual(json.loads(self.cli("models")), [])
        self.start()
        self.launch(ok=False)
        self.assertFalse((self.dir / "request").exists())

    def add_go(self):
        for model, title in profiles.GO_MODELS.items():
            provider, slug = model.split("/")
            self.models.append(dict(self.models[0], id=slug, modelID=slug, name=title,
                providerID=provider, settings={"baseURL":"https://opencode.ai/inference/go/openai/v1"},
                cost=[{"input":0.07,"output":0.281,"cache":{"read":0.003,"write":0}}]))
        self.write_models()
        meters = {k: dict(percent=0, limited=False, resetsAt=4102444800000)
                  for k in ("rolling", "weekly", "monthly")}
        self.env["GO_LIMITS"] = json.dumps({"workspace":{"id":"fixture"}, "go":meters})
        self.cli("billing-confirmed")

    def test_go_first_with_an_independent_reviewer(self):
        self.add_go()
        self.assertEqual(json.loads(self.cli("models")),list(profiles.MODELS))
        self.start()
        author = json.loads(self.launch())
        self.assertEqual(author["model"], "opencode-go/hy4-flash")
        self.record_usage(author, {})
        review = json.loads(self.cli("delegate","check","reviewer","a","--review","dev","--accept","b"))
        expected = "opencode-go/deepseek-v4.1-flash"  # O catálogo simulado não aplica multiplicador.
        self.assertEqual(review["model"], expected)
        self.assertEqual(json.loads(self.cli("status"))["metrics"]["alerts"], [])

    def test_go_requires_connection_and_official_endpoint(self):
        self.add_go()
        self.env["GO_OFF"]="1"
        self.assertEqual(json.loads(self.cli("models")),list(profiles.FREE_MODELS))
        del self.env["GO_OFF"]
        self.models[-1]["settings"]["baseURL"]="https://example.invalid"
        self.models[-2]["providerID"]="opencode"
        self.write_models()
        self.assertEqual(json.loads(self.cli("models")),list(profiles.FREE_MODELS))

    def test_go_limits_apply_to_every_subscription_model(self):
        self.add_go()
        self.env.pop("GO_LIMITS")
        self.assertIsNone(json.loads(self.cli("quota"))["go"])
        for key in ("rolling","weekly","monthly"):
            meters={k:dict(percent=0,limited=False,resetsAt=4102444800000)
                    for k in ("rolling","weekly","monthly")}
            meters[key].update(percent=100,limited=True)
            self.env["GO_LIMITS"]=json.dumps({"go":meters})
            self.assertEqual(json.loads(self.cli("quota"))["go"],meters)
            self.assertEqual(json.loads(self.cli("models")),list(profiles.FREE_MODELS))

    def test_go_block_falls_back_only_to_verified_free_models(self):
        self.add_go()
        self.start()
        a = json.loads(self.cli("delegate","a","investigator","a","--accept","ok"))
        self.record_usage(a, {"error":{"type":"provider.go-limit","status":429}})
        result=json.loads(self.cli("status","--recover"))
        self.assertEqual(result["metrics"]["alerts"][0]["kind"],"go")
        self.assertIn(result["jobs"][0]["current"]["model"],profiles.FREE_MODELS)

    def test_go_budget_block_prevents_all_models(self):
        self.add_go()
        self.start()
        a = json.loads(self.launch())
        self.record_usage(a, {"error":{"status":402}}, 0.02)
        self.assertEqual(json.loads(self.cli("status"))["metrics"]["alerts"][0]["kind"],"budget")
        self.launch("second",ok=False)

    def test_no_paid_or_unknown_override(self):
        self.start()
        for model in ("opencode/paid", "opencode/new-free", "local/a-free"):
            self.launch("bad", "--model", model, ok=False)
        self.assertFalse((self.dir / "request").exists())

    def test_permissions(self):
        for role in profiles.ROLES:
            files = [] if role in profiles.READONLY else ["tests/a.md"]
            job = {
                "role": role,
                "files": files,
                "attempts": [{"tag": "tag"}],
                "test": "./dev cargo test example",
            }
            agent, data = profile(job, next(iter(profiles.MODELS)))
            rules = data["agents"][agent]["permissions"]

            def effect(action, target, rules=rules):
                return [
                    r["effect"]
                    for r in rules
                    if fnmatch.fnmatchcase(action, r["action"])
                    and fnmatch.fnmatchcase(target, r["resource"])
                ][-1]

            for kind, target in [
                ("external_directory", "/tmp/x"),
                ("shell", "git push"),
                ("edit", "README.md"),
                ("subagent", "build"),
                ("read", ".env"),
                ("webfetch", "https://example.com"),
                ("shell", "hc send t1 x"),
            ]:
                self.assertEqual(effect(kind, target), "deny")
            self.assertEqual(effect("edit", "tests/a.md"), "allow" if files else "deny")
            self.assertEqual(effect("shell", job["test"]), "ask" if role == "tester" else "deny")

    def test_invalid_paths(self):
        (self.repo / "link").symlink_to(self.dir)
        for role, path in [("investigator", "a"), ("tester", "app.py"), ("writer", "run.py")] + [
            ("developer", x)
            for x in ["../a", "/tmp/a", "src/*", ".git/config", "a/.env", "link/file", "AGENTS.md"]
        ]:
            with self.assertRaises(ValueError):
                check_files(role, [path], self.repo)

    def test_effective_permission_mismatch(self):
        self.env["BAD_PERMISSIONS"] = "yes"
        self.start()
        self.launch(ok=False)
        self.assertFalse((self.dir / "request").exists())

    def test_parallel_review_and_conflict(self):
        self.cli("begin", "demo", "--limit", "2")
        self.launch()
        self.assertIn("$(echo teste)", json.loads((self.dir / "request").read_text())[-1])
        self.launch("overlap", ok=False)
        self.cli(
            "delegate",
            "rev",
            "reviewer",
            "Verificar contrato",
            "--review",
            "dev",
            "--accept",
            "Evidências",
        )
        self.cli("delegate", "busy", "investigator", "a", "--accept", "b", ok=False)
        result = json.loads(self.cli("status"))
        self.assertEqual(result["metrics"]["conflicts"], 1)
        self.assertEqual(len({j["current"]["model"] for j in result["jobs"]}), 2)
        self.cli("finish", "--outcome", "delivered", ok=False)
        self.cli("rework", "dev")
        for name in ["rev", "dev"]:
            self.cli("close", name, "accepted")
        self.cli("finish", "--outcome", "delivered")
        history = json.loads(self.cli("metrics"))
        self.assertEqual(history["deliveries"][0]["rework"], 1)
        self.assertEqual(history["deliveries"][0]["missing_usage"], 2)
        self.assertFalse(list((self.dir / "state").rglob("run.json")))

    def test_queue_capacity_and_dependencies(self):
        import control
        from unittest.mock import patch
        run = dict(jobs={}, queue={}, key="fake", limit=None)
        for i in range(43):
            run["queue"][str(i)] = dict(file=[], after=[], review=None, name=str(i))
        def launch(current, path, args, queued):
            del current["queue"][args.name]
            current["jobs"][args.name] = {"files": []}
            return {"name": args.name}
        with patch.object(control, "resources", return_value=(16, 2, 24000)), \
             patch.object(control, "neighbors", return_value=[]), \
             patch.object(control, "delegate", side_effect=launch):
            seen = []
            while run["queue"]:
                batch = control.dispatch(run, None)["started"]
                self.assertEqual(len(batch), min(13, 43-len(seen)))
                for item in batch:
                    seen.append(item["name"])
                    run["jobs"][item["name"]]["result"] = "accepted"
            self.assertEqual(seen, list(map(str, range(43))))
            self.assertEqual(control.capacity(run, [{"jobs":{"busy":{}, "b":{}, "c":{}}}])["free"], 12)
        for sample in [(8, 12, 16000), (8, 0, 2060)]:
            with patch.object(control, "resources", return_value=sample):
                self.assertEqual(control.capacity(run, [])["free"], 0)
        task = dict(after=["0"], review=None, file=[])
        job = run["jobs"]["0"]
        job.update(base="hash")
        self.assertTrue(control.waiting(run, task))
        job.update(integrated="digest")
        self.assertIsNone(control.waiting(run, task))
        job.update(result="rejected")
        self.assertTrue(control.waiting(run, task))

    def test_queue_auto_fill(self):
        self.fake_codex()
        self.cli("begin", "q", "--allow-codex", "--limit", "4", "--codex-limit", "2", "--auto-fill")
        def enqueue(name, *extra, ok=True):
            return self.cli("enqueue", name, "reviewer", "r", "--accept", "ok",
                            "--engine", "codex", *extra, ok=ok)
        enqueue("bad", "--after", "missing", ok=False)
        enqueue("one")
        enqueue("two", "--after", "one")
        enqueue("three")
        enqueue("four")
        self.cli("dequeue", "one", ok=False)
        self.assertEqual(len(json.loads(self.cli("status"))["jobs"]), 0)
        result = json.loads(self.cli("dispatch"))
        self.assertEqual([j["name"] for j in result["started"]], ["one", "three"])
        self.assertEqual(result["pending"], ["two", "four"])
        result = json.loads(self.cli("close", "one", "accepted"))
        self.assertEqual([j["name"] for j in result["started"]], ["two"])
        self.cli("dequeue", "four")
        self.assertEqual(json.loads(self.cli("status"))["queue"], {})

    def test_queue_isolation(self):
        self.git("init", "-q")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-m", "base")
        self.start()
        for name in ("a", "b"):
            self.cli("enqueue", name, "developer", "edit", "--file", "src/a.py", "--accept", "ok")
        result = json.loads(self.cli("dispatch"))
        self.assertEqual(result["pending"], ["b"])
        self.assertNotEqual(Path(result["started"][0]["cwd"]), self.repo)
        self.cli("close", "a", "accepted")
        self.assertEqual(json.loads(self.cli("dispatch"))["pending"], ["b"])
        self.cli("finish", "--outcome", "delivered", ok=False)

    def test_worktree(self):
        self.git("init", "-q")
        self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-m",
            "base",
        )
        self.start()
        (self.repo / "local").write_text("preservar")
        self.launch("dirty", "--isolate", ok=False)
        self.cli(
            "delegate",
            "dirty-file",
            "developer",
            "editar",
            "--file",
            "local",
            "--accept",
            "teste",
            ok=False,
        )
        self.assertEqual((self.repo / "local").read_text(), "preservar")
        (self.repo / "local").unlink()
        self.launch("dev", "--isolate")
        tree = Path(json.loads(self.cli("status"))["jobs"][0]["cwd"])
        (tree / "src").mkdir()
        (tree / "src/a.py").write_text("print(1)\n")
        (tree / "extra").write_text("extra")
        self.cli("patch", "dev", ok=False)
        (tree / "extra").unlink()
        digest = self.cli("patch", "dev").split()[-1]
        self.cli("integrate", "dev", digest, ok=False)
        self.cli("close", "dev", "accepted")
        self.cli("integrate", "dev", "errado", ok=False)
        self.cli("integrate", "dev", digest)
        self.assertEqual((self.repo / "src/a.py").read_text(), "print(1)\n")
        (tree / "src/a.py").write_text("print(2)\n")
        self.cli("cleanup", "dev", ok=False)
        (tree / "src/a.py").write_text("print(1)\n")
        (self.repo / "src/a.py").unlink()
        self.cli("cleanup", "dev", ok=False)
        self.assertTrue((tree / "src/a.py").exists())
        (self.repo / "src/a.py").write_text("print(1)\n")
        self.cli("cleanup", "dev")
        self.assertFalse(tree.exists())
        self.cli("finish", "--outcome", "delivered")

    def test_recovery_and_tokens(self):
        self.start()
        data = json.loads(
            self.cli("delegate", "triage", "investigator", "achar", "--accept", "arquivo e linha")
        )
        self.record_usage(data, {"error": {"type": "provider.free-limit", "status": 429}})

        def recover():
            return json.loads(self.cli("status", "--recover"))

        result = recover()
        self.assertEqual(result["metrics"]["by_agent"][0]["tokens"], 16)
        self.assertNotEqual(result["jobs"][0]["current"]["model"], data["model"])
        self.assertEqual(recover()["metrics"]["retries"], 1)

    def test_retry_guard(self):
        a = {"state": "finished", "usage": {"error": "provider.free-limit"}}
        job = {"model": None, "attempts": [a], "files": []}
        self.assertTrue(can_retry(job))
        for state in ("blocked", "working", "unknown", "idle", "done"):
            self.assertFalse(can_retry({**job, "attempts": [dict(a, state=state)]}))
        self.assertFalse(can_retry(dict(job, attempts=[a, a])))
        self.assertFalse(can_retry(dict(job, files=["a"])))
        self.assertFalse(can_retry(dict(job, model="fixed")))

    def test_wrong_parent(self):
        self.start()
        self.launch()
        path = self.dir / "dev"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), parent="other")))
        result = json.loads(self.cli("status", "--recover"))
        self.assertEqual(result["jobs"][0]["current"]["state"], "unconfirmed")
        self.cli("close", "dev", "accepted", ok=False)

    def test_codex_metrics(self):
        thread = "12345678-1234-1234-1234-123456789000"
        self.env["CODEX_THREAD_ID"] = thread
        log = self.dir / ".codex" / "sessions" / ("rollout-" + thread + ".jsonl")
        log.parent.mkdir(parents=True)

        def record(n):
            log.write_text(
                json.dumps(
                    {
                        "payload": {
                            "type": "token_count",
                            "info": {"total_token_usage": {"total_tokens": n}},
                        }
                    }
                )
                + "\n"
            )

        record(100)
        self.start()
        record(115)
        report = json.loads(self.cli("finish", "--outcome", "partial"))
        self.assertEqual(report["codex_tokens"], 15)

    def test_failed_terminal(self):
        self.start()
        self.launch()
        state = self.dir / "dev"
        state.write_text(json.dumps(dict(json.loads(state.read_text()), exit_code=1)))
        self.cli("close", "dev", "accepted", ok=False)
        self.cli("close", "dev", "rejected")
        self.cli("finish", "--outcome", "partial")

    def test_skill_policy(self):
        import yaml

        policy = yaml.safe_load((SKILL / "agents/openai.yaml").read_text())["policy"]
        self.assertIs(policy.get("allow_implicit_invocation"), False)

    def test_pinned_model(self):
        self.start()
        second = list(profiles.FREE_MODELS)[1]
        entry = json.loads(self.launch("fixed", "--model", second))
        self.assertEqual(entry["model"], second)
        self.models.pop()
        self.write_models()
        self.cli(
            "delegate", "fixed2", "investigator", "a", "--model", second, "--accept", "b", ok=False
        )

    def record_usage(self, data, message, cost=0):
        db = self.dir / "data/opencode/opencode.db"
        db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db) as conn:
            conn.executescript("""CREATE TABLE IF NOT EXISTS session_v2(id,agent,tokens_input,tokens_output,
                tokens_reasoning,tokens_cache_read,tokens_cache_write,cost);
                CREATE TABLE IF NOT EXISTS session_message(session_id,seq,type,data);""")
            conn.execute(
                "INSERT INTO session_v2 VALUES(?,?,3,4,1,6,2,?)",
                (data["agent"], data["agent"], cost),
            )
            conn.execute(
                "INSERT INTO session_message VALUES(?,1,'assistant',?)",
                (data["agent"], json.dumps(message)),
            )

    def test_response_time_is_separate_from_acceptance_and_tool_activity(self):
        self.start()
        a = json.loads(self.launch())
        b = json.loads(self.cli("delegate", "b", "investigator", "b", "--accept", "ok"))
        for entry, reason in [(a, "stop"), (b, "tool-calls")]:
            self.record_usage(entry, {
                "finish": reason, "time": {"completed": entry["start"] * 1000 + 7500},
            })
        results = json.loads(self.cli("status"))["metrics"]["by_agent"]
        self.assertEqual(results[0]["response_seconds"], 7.5)
        self.assertIsNone(results[1]["response_seconds"])
        self.assertIsNone(results[0]["reads"])

    def test_tool_counts_keep_only_aggregates_and_ignore_failed_edits(self):
        self.start()
        data = json.loads(self.launch())
        self.record_usage(data, {})
        with sqlite3.connect(self.dir / "data/opencode/opencode.db") as conn:
            conn.execute("CREATE TABLE session_part(session_id,type,data,time_updated)")
            for i, (tool, state, offset) in enumerate([
                ("read", "completed", 1), ("read", "completed", 1),
                ("read", "completed", 50), ("glob", "completed", 0),
                ("edit", "error", 0), ("edit", "completed", 0),
            ]):
                part = {"name": tool, "state": {"status": state,
                        "input": {"path": "private-example", "offset": offset}}}
                conn.execute("INSERT INTO session_part VALUES(?, 'tool', ?, ?)",
                             (data["agent"], json.dumps(part), (data["start"] + i) * 1000))
        raw = self.cli("status")
        self.assertNotIn("private-example", raw)
        a = json.loads(raw)["metrics"]["by_agent"][0]
        self.assertEqual((a["cache_read"], a["cache_write"]), (6, 2))
        self.assertEqual((a["reads"], a["repeated_reads"], a["searches"]), (3, 1, 1))
        self.assertEqual((a["tool_errors"], a["first_edit_seconds"]), (1, 5))

    def test_previous_go_limit_survives_finish_until_retry(self):
        self.add_go()
        self.start()
        a = json.loads(self.launch())
        self.record_usage(a, {
            "error": {"type": "provider.go-limit", "status": 429, "retryAfterMs": 60000},
            "time": {"completed": 4102444800000},
        })
        self.cli("close", "dev", "rejected")
        self.cli("finish", "--outcome", "partial")
        self.start()
        report = json.loads(self.cli("status"))
        self.assertEqual(report["metrics"]["alerts"], [])
        self.assertTrue(report["previous_limits"][0]["inherited"])
        self.launch("fixed", "--model", "opencode-go/deepseek-v4.1-flash", ok=False)
        self.assertIn(json.loads(self.launch())["model"], profiles.FREE_MODELS)

    def test_expired_limit_has_no_effect_on_new_delivery(self):
        self.add_go()
        self.start()
        a = json.loads(self.launch())
        self.record_usage(a, {
            "error": {"type": "provider.go-limit", "status": 429, "retryAfterMs": 60000},
            "time": {"completed": 1000000000000},
        })
        self.cli("close", "dev", "rejected")
        self.cli("finish", "--outcome", "partial")
        self.start()
        self.assertEqual(json.loads(self.cli("quota"))["previous_limits"], [])
        self.assertIn(json.loads(self.launch())["model"], profiles.GO_MODELS)

    def update_public(self, slug, mutate, provider="opencode-go"):
        path = self.dir / (provider + ".public")
        doc = json.loads(path.read_text())
        mutate(next(m for m in doc["data"] if m["id"] == slug))
        path.write_text(json.dumps(doc))

    def test_catalog_add_remove_rename_and_new_go_selection(self):
        self.add_go()
        first = json.loads(self.cli("catalog"))
        self.assertTrue(first["changes"]["initial"])
        self.assertEqual(first["count"], 4)
        self.assertNotIn("inventory", first)
        self.assertEqual(len(json.loads(self.cli("catalog", "--details"))["inventory"]), 4)
        self.models[-2]["name"] = "Novo título"
        self.models.pop()
        self.models.append(dict(self.models[-1], id="new-2", modelID="new-2", name="New"))
        self.write_models()
        self.update_public("new-2", lambda m: m.update(canonical_id="provider/new-2"))
        report = json.loads(self.cli("catalog"))
        self.assertIn("opencode-go/new-2", report["changes"]["added"])
        self.assertIn("opencode-go/deepseek-v4.1-flash", report["changes"]["removed"])
        self.assertIn("name", report["changes"]["changed"]["opencode-go/hy4-flash"])
        self.assertIn("opencode-go/hy4-flash", report["eligible"])
        self.start()
        agent = json.loads(self.cli("delegate", "r", "reviewer", "revisar", "--accept", "ok"))
        self.assertEqual(agent["model"], "opencode-go/new-2")
        self.record_usage(agent, {"error": {"type": "provider.go-limit", "status": 429}})
        status = json.loads(self.cli("status", "--recover"))
        self.assertEqual(status["metrics"]["alerts"][0]["kind"], "go")
        self.assertIn(status["jobs"][0]["current"]["model"], profiles.FREE_MODELS)
        self.assertEqual(status["metrics"]["by_agent"][0]["access"], "go")

    def test_catalog_eligibility_changes_and_offline(self):
        self.add_go()
        self.cli("catalog")
        self.models[-2]["cost"][0]["input"] = 10
        self.models[-1]["capabilities"] = {"tools": False, "input": ["text"], "output": ["text"]}
        self.write_models()
        changed = json.loads(self.cli("catalog"))
        self.assertEqual(changed["blocked"]["opencode-go/hy4-flash"], "price")
        self.assertEqual(changed["blocked"]["opencode-go/deepseek-v4.1-flash"], "tools")
        self.assertIn("cost", changed["changes"]["changed"]["opencode-go/hy4-flash"])
        self.assertIn("local_capabilities", changed["changes"]["changed"]["opencode-go/deepseek-v4.1-flash"])
        self.env["DOWN"] = "opencode-go"
        report = json.loads(self.cli("catalog"))
        self.assertEqual(report["changes"], {})
        self.assertEqual(report["unavailable"], ["opencode-go"])
        self.env.pop("DOWN")
        self.assertEqual(json.loads(self.cli("catalog"))["changes"], changed["changes"])

    def test_privacy_and_unverified_free_and_unknown_multiplier(self):
        self.add_go()
        self.update_public("hy4-flash", lambda m: m["go"].update(training=True))
        self.update_public("deepseek-v4.1-flash", lambda m: m["cost"].update(multipliers=[{"factor": 3}]))
        self.update_public("hy4-flash-free", lambda m: m.update(canonical_id="unknown"), "opencode")
        report = json.loads(self.cli("catalog"))
        self.assertEqual(report["eligible"], ["opencode/deepseek-v4.1-flash-free"])
        self.assertEqual(report["blocked"]["opencode-go/hy4-flash"], "privacy")
        self.start()
        self.launch("bad", "--model", "opencode-go/hy4-flash", ok=False)
        self.assertFalse((self.dir / "request").exists())

    def test_identity_change_in_child_blocks_before_inference(self):
        self.add_go()
        code = HC.replace('    subprocess.run(', '''    path = root / "opencode-go.public"
    doc = json.loads(path.read_text())
    doc["data"][0]["canonical_id"] = "changed"
    path.write_text(json.dumps(doc))
    subprocess.run(''')
        (self.dir / "hc").write_text(code)
        self.start()
        self.launch(ok=False)
        self.assertFalse((self.dir / "request").exists())

    def test_cooldown_crosses_deliveries_ignores_duplicate_polls_and_pins(self):
        for idx in range(2):
            self.start()
            a = json.loads(self.launch())
            self.record_usage(a, {"error": {"type": "provider.transport", "status": 503}})
            self.cli("status")
            report = json.loads(self.cli("status"))
            self.assertEqual(a["model"] in report["cooldowns"], bool(idx))
            self.cli("close", "dev", "rejected")
            self.cli("finish", "--outcome", "partial")
        self.start()
        self.launch("bad", "--model", a["model"], ok=False)
        self.assertNotEqual(json.loads(self.launch())["model"], a["model"])
        self.assertIn(a["model"], json.loads(self.cli("catalog"))["cooldowns"])

    def test_cooldown_expiration_and_pending(self):
        import experience
        from unittest.mock import patch
        attempts = [dict(tag="one", model="m", failure_at=5000), dict(tag="two", model="m", failure_at=6000)]
        runs = [{"jobs": {"a": {"attempts": attempts}}}]
        with patch.object(experience, "records", return_value=[]):
            self.assertIn("m", experience.cooldowns(runs, now=7799))
            self.assertEqual(experience.cooldowns(runs, now=7800), {})
            attempts[0]["failure_at"] = 3000
            self.assertEqual(experience.cooldowns(runs, now=6100), {})
        self.assertFalse(experience.service_failure(dict(code=503, pending=True)))
        self.assertFalse(experience.service_failure(dict(code=429, error="provider.free-limit")))
        self.assertFalse(experience.service_failure(dict(code=402, error="provider.budget-limit")))

    def test_rank_history_by_project_role_and_complexity(self):
        import discovery
        self.add_go()
        project = discovery.project(self.repo)
        state = self.dir / "state/gerente"
        first, second = profiles.GO_MODELS
        def record(index, project_id):
            rows = [dict(model=m, role="developer", complexity="standard", result="accepted",
                         response_seconds=seconds, rework=rework, tokens=tokens)
                    for m, seconds, rework, tokens in ((first, 170, 1, 3000), (second, 45, 0, 500))]
            if index == 4:
                rows[0]["result"] = "rejected"
            path = state / ("1797613000-%010d" % index)
            path.mkdir()
            (path / "metrics.json").write_text(json.dumps(dict(project=project_id, by_agent=rows)))
        record(0, None)
        record(1, "another")
        for i in range(2, 6):
            record(i, project)
        before = json.loads(self.cli("catalog"))["standard"]["developer"]
        self.assertEqual(before["history"][first]["samples"], 4)
        self.assertEqual(before["order"][0], first)
        notes = state / "experiencias"
        notes.mkdir()
        (notes / "entry.md").write_text(f"<!-- gerente-project {project} -->\n"
            "[result](../1797613000-0000000000/metrics.json)\n[duplicate](../1797613000-0000000000/metrics.json)")
        self.start()
        a = json.loads(self.launch())
        self.assertEqual(a["model"], second)
        self.assertEqual(a["selection"]["history"][second]["samples"], 5)
        self.assertEqual(a["selection"]["history"][first]["acceptance"], 0.8)
        self.cli("rework", "dev")
        self.cli("close", "dev", "accepted")
        b = json.loads(self.launch("hard", "--complexity", "complex"))
        self.assertEqual(b["model"], first)
        self.cli("close", "hard", "accepted")
        metrics = json.loads(self.cli("finish", "--outcome", "delivered"))
        self.assertEqual([a["rework"] for a in metrics["by_agent"]], [1, 0])
        self.assertEqual(metrics["project"], project)

    def test_unknown_challenger_precedes_repeated_rejections(self):
        import experience
        from unittest.mock import patch
        first, second = profiles.GO_MODELS
        inventory = {m: {"cost": {}} for m in (first, second)}
        stats = {first: {"samples": 5, "acceptance": 0.6, "recent_rejections": 2}}
        with patch.object(experience, "samples", return_value=stats):
            order, _ = experience.rank([first, second], {"role": "developer"}, inventory, self.repo)
            self.assertEqual(order[0], second)

    def test_rank_uses_measured_time_tokens_and_rework(self):
        import experience
        from unittest.mock import patch
        first, second = profiles.GO_MODELS
        inventory = {m: {"cost": {}} for m in (first, second)}
        for field in ("response_seconds", "tokens", "rework"):
            stats = {m: dict(samples=5, acceptance=1.0, recent_rejections=0, response_seconds=10,
                             tokens=50, rework=1) for m in (first, second)}
            stats[first][field] *= 2
            with patch.object(experience, "samples", return_value=stats):
                order, _ = experience.rank([first, second], {"role": "developer"}, inventory, self.repo)
                self.assertEqual(order[0], second, field)

    def test_adapter_disagreement_and_duplicate_block_model(self):
        self.add_go()
        self.update_public("deepseek-v4.1-flash", lambda row: row["api"]["chat-completions"]["sdk"].update(
            opencodeai="@opencode/ai/providers/openai/responses"))
        path = self.dir / "opencode-go.public"
        doc = json.loads(path.read_text())
        doc["data"].append(doc["data"][0])
        path.write_text(json.dumps(doc))
        report = json.loads(self.cli("catalog"))
        self.assertEqual(report["blocked"]["opencode-go/deepseek-v4.1-flash"], "adapter")
        self.assertEqual(report["blocked"]["opencode-go/hy4-flash"], "duplicate")
        self.assertEqual(report["available"], list(profiles.FREE_MODELS))

    def fake_codex(self):
        cli = self.dir / "codex"
        cli.write_text("""#!/usr/bin/python3
import sys, os, json
assert sys.argv[1:] == ["app-server", "--listen", "stdio://"]
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    result = {}
    if msg["method"] == "account/read":
        assert not msg["params"]["refreshToken"]
        result = dict(account=dict(type=os.getenv("ACCOUNT", "chatgpt"), planType="prolite", email="PRIVATE"))
    elif msg["method"] == "account/rateLimits/read":
        window = dict(usedPercent=int(os.getenv("PCT", 3)), windowDurationMins=10080, resetsAt=4102444800)
        result = dict(rateLimits=dict(limitId="codex", primary=window))
    print(json.dumps(dict(id=msg["id"], result=result)), flush=True)
""")
        cli.chmod(0o700)
        helper = self.dir / ".local/bin/herdr-delegate"
        helper.parent.mkdir(parents=True)
        helper.write_text("""#!/usr/bin/python3
import json, os, sys
from pathlib import Path
root = Path(os.environ["FIXTURES"])
name = sys.argv[1]
data = dict(address=name, parent=os.environ["HC_TERMINAL_ID"], name=name,
            labels=dict(gerente=os.environ["GERENTE_TAG"]), status=dict(state="done"),
            state="live", turn=int(os.getenv("TURN", 1)))
(root / name).write_text(json.dumps(data))
(root / "profile").write_text(os.environ["GERENTE_CODEX_PROFILE"] + os.environ["GERENTE_READONLY"])
print(json.dumps(data))
""")
        helper.chmod(0o700)
        import routing
        config = self.dir / ".codex"
        config.mkdir()
        for profile, model, effort in routing.CODEX.values():
            for suffix, speed in [("", "default"), ("-fast", "fast")]:
                (config / (profile + suffix + ".config.toml")).write_text(
                    f'model = "{model}"\nmodel_reasoning_effort = "{effort}"\nservice_tier = "{speed}"\n')

    def test_codex_review_and_metrics(self):
        self.fake_codex()
        self.add_go()
        start = self.cli("begin", "demo", "--allow-codex", "--cohort", "audit", "--solo-seconds", "180")
        self.assertNotIn("PRIVATE", start)
        a = json.loads(self.cli("delegate", "review", "reviewer", "a", "--complexity", "complex",
                                "--accept", "ok"))
        self.assertEqual(a["engine"], "codex")
        self.assertEqual((self.dir / "profile").read_text(), "gerente-astra1")
        self.assertIn("response_seconds", a["usage"])
        self.assertEqual(json.loads(self.cli("status", "--recover"))["metrics"]["retries"], 0)
        self.cli("close", "review", "accepted")
        self.cli("stage", "integration")
        self.cli("stage", "validation")
        report = json.loads(self.cli("finish", "--outcome", "delivered", "--fixes", "2"))
        for key in ("integration_seconds", "validation_seconds"):
            self.assertIsInstance(report[key], int)
        self.assertEqual(report["strategy"], "codex")
        self.assertEqual(report["opencode_tokens"], 0)
        self.assertEqual(report["fixes"], 2)
        self.assertEqual(report["subscriptions_end"]["codex"]["windows"][0]["percent"], 3)
        history = self.cli("metrics")
        self.assertNotIn("PRIVATE", history)
        self.assertEqual(json.loads(history)["benchmarks"]["cohorts"]["audit"]["codex"]["delivered"], 1)

    def test_short_task_and_go_variant(self):
        self.add_go()
        self.models[-2]["variants"] = [{"id": "none"}]
        self.write_models()
        self.start()
        self.assertEqual(json.loads(self.launch("dev", "--estimate", "45"))["decision"], "direct")
        self.assertEqual(json.loads(self.cli("status"))["jobs"], [])
        self.launch("dev", "--complexity", "simple", "--model", "opencode-go/hy4-flash")
        args = json.loads((self.dir / "request").read_text())
        self.assertEqual(args[args.index("--model")+1], "opencode-go/hy4-flash#none")

    def test_billing_per_workspace_and_go_reserve(self):
        self.add_go()
        self.start()
        self.cli("billing-forget")
        for status in ("billing_unverified", "workspace", "reserve", "expired", "unavailable"):
            state = json.loads(self.env["GO_LIMITS"])
            if status == "workspace":
                self.cli("billing-confirmed")
                state["workspace"]["id"] = "new"
            elif status == "reserve":
                self.cli("billing-confirmed")
                state["go"]["weekly"]["percent"] = 95
            elif status == "expired":
                state["go"]["weekly"]["resetsAt"] = 1
            elif status == "unavailable":
                del state["go"]["monthly"]
            self.env["GO_LIMITS"] = json.dumps(state)
            self.launch("dev", "--model", "opencode-go/hy4-flash", ok=False)
        self.assertIn(json.loads(self.launch())["model"], profiles.FREE_MODELS)

    def test_go_connection_change_invalidates_confirmation(self):
        self.add_go()
        self.start()
        self.env["GO_ID"] = "new-id"
        self.assertEqual(json.loads(self.cli("quota"))["go_access"], "billing_unverified")
        self.launch("dev", "--model", "opencode-go/hy4-flash", ok=False)
        self.cli("billing-confirmed")
        self.assertEqual(json.loads(self.cli("quota"))["go_access"], "ready")
        self.env["GO_OFF"] = "1"
        self.assertEqual(json.loads(self.cli("quota"))["go_access"], "unavailable")

    def test_codex_reservation_and_scope_across_parents(self):
        self.fake_codex()
        self.cli("begin", "alpha", "--allow-codex")
        self.launch("first", "--engine", "codex")
        self.env["HC_TERMINAL_ID"] = "other"
        self.cli("begin", "beta", "--allow-codex")
        self.env["PCT"] = "89"
        self.launch("duplicate", "--engine", "opencode", ok=False)
        args = ("delegate", "second", "reviewer", "r", "--engine", "codex", "--accept", "ok")
        self.cli(*args, ok=False)
        self.env["HC_TERMINAL_ID"] = "parent"
        self.cli("close", "first", "accepted")
        self.env["HC_TERMINAL_ID"] = "other"
        self.cli(*args)
        self.assertEqual((self.dir / "profile").read_text(), "gerente-sol1")

    def test_codex_auth_fast_and_profile_before_reservation(self):
        self.fake_codex()
        self.start()
        self.launch("dev", "--engine", "codex", ok=False)
        self.cli("finish", "--outcome", "cancelled")
        self.cli("begin", "demo", "--allow-codex")
        self.env["ACCOUNT"] = "apiKey"
        self.launch("dev", "--engine", "codex", ok=False)
        self.env.pop("ACCOUNT")
        self.env["PCT"] = "91"
        self.launch("dev", "--engine", "codex", ok=False)
        self.env["PCT"] = "51"
        args = ("dev", "--engine", "codex", "--urgent", "--complexity", "complex")
        self.launch(*args, ok=False)
        self.env["PCT"] = "50"
        (self.dir / ".codex/gerente-sol.config.toml").unlink()
        self.launch("dev", "--engine", "codex", ok=False)
        self.assertEqual(json.loads(self.cli("status"))["jobs"], [])
        self.assertEqual(json.loads(self.launch(*args))["speed"], "fast")
        self.assertEqual((self.dir / "profile").read_text(), "gerente-astra-fast0")

    def test_codex_turn_zero_cannot_close(self):
        self.fake_codex()
        self.env["TURN"] = "0"
        self.cli("begin", "demo", "--allow-codex")
        self.assertEqual(json.loads(self.launch())["state"], "starting")
        self.cli("close", "dev", "accepted", ok=False)
        self.assertEqual(json.loads(self.cli("status", "--recover"))["metrics"]["retries"], 0)

    def test_positive_cost_blocks_codex_even_with_go_limit(self):
        self.fake_codex()
        self.add_go()
        self.cli("begin", "demo", "--allow-codex")
        a = json.loads(self.launch())
        self.record_usage(a, {"error": {"type": "provider.go-limit", "status": 429}}, 0.10)
        self.cli("delegate", "b", "reviewer", "r", "--engine", "codex", "--accept", "x", ok=False)
        report = json.loads(self.cli("status", "--recover"))["metrics"]
        self.assertIn("unexpected_cost", [n["kind"] for n in report["alerts"]])
        self.assertEqual(report["retries"], 0)

    def test_go_active_switches_to_ready_go_only(self):
        self.start()
        a = json.loads(self.cli("delegate", "free", "investigator", "r", "--accept", "x"))
        self.record_usage(a, {"error": {"type": "provider.go-active", "status": 429}})
        status = json.loads(self.cli("status", "--recover"))
        self.assertEqual(status["metrics"]["alerts"][0]["kind"], "go_active")
        self.assertEqual(status["metrics"]["retries"], 0)
        self.add_go()
        status = json.loads(self.cli("status", "--recover"))
        self.assertIn(status["jobs"][0]["current"]["model"], profiles.GO_MODELS)

    def test_model_budget_does_not_block_another_go_model(self):
        self.add_go()
        self.start()
        a = json.loads(self.launch())
        self.record_usage(a, {"error": {"type": "provider.model-budget-limit", "status": 402}})
        b = json.loads(self.cli("delegate", "b", "reviewer", "r", "--accept", "x"))
        self.assertEqual(b["alerts"][0]["kind"], "model_budget")
        self.assertEqual(b["model"], "opencode-go/deepseek-v4.1-flash")

    def test_peak_utc_and_review(self):
        import routing
        import subscriptions
        from datetime import timezone
        for hour in range(24):
            weekdays = datetime(2026, 12, 18, hour, tzinfo=timezone.utc)
            self.assertEqual(subscriptions.peak(weekdays), hour in (1, 2, 3, 6, 7, 8, 9))
            self.assertFalse(subscriptions.peak(weekdays.replace(day=19)))
        state = {"go_access": "ready", "deepseek_peak": True,
                 "codex": {"limited": False, "windows": [{"percent": 70}]}}
        job = {"complexity": "standard", "engine": "auto", "role": "reviewer"}
        run = {"jobs": {}, "allow_codex": True}
        self.assertEqual(routing.decide(run, job, state), "codex")
        self.assertEqual(routing.decide(run, job, dict(state, deepseek_peak=False)), "opencode")
        self.assertEqual(routing.decide(run, dict(job, isolate=True), state), "opencode")
        self.assertFalse(can_retry({"attempts": [{"state": "unconfirmed"}]}))

    def test_budget_blocks_all_before_recovery(self):
        self.start()
        first = json.loads(self.cli("delegate", "a", "investigator", "a", "--accept", "ok"))
        second = json.loads(self.cli("delegate", "b", "reviewer", "b", "--accept", "ok"))
        self.record_usage(first, {"error": {"type": "provider.free-limit", "status": 429}})
        self.record_usage(second, {"error": {"type": "provider.budget-limit", "status": 429}})
        report = json.loads(self.cli("status", "--recover"))["metrics"]
        self.assertEqual([x["kind"] for x in report["alerts"]], ["free", "budget"])
        self.assertEqual(report["retries"], 0)
        self.cli("close", "b", "rejected")
        self.launch(ok=False)

    def test_limit_with_time_and_alert_after_retry(self):
        self.start()
        data = json.loads(self.cli("delegate", "a", "investigator", "a", "--accept", "ok"))
        self.record_usage(
            data,
            {
                "error": {"type": "provider.free-limit", "status": 429, "retryAfterMs": 60000},
                "time": {"completed": 4102444800000},
            },
        )
        report = json.loads(self.cli("status", "--recover"))["metrics"]
        alert = report["alerts"][0]
        self.assertEqual(datetime.fromisoformat(alert["retry_at"]).timestamp(), 4102444860)
        self.assertTrue(alert["paused"])
        self.assertEqual(report["retries"], 1)
        self.assertEqual(alert["model"], data["model"])
        self.launch("same", "--model", data["model"], ok=False)

    def test_ambiguous_rate_blocks_launch(self):
        self.start()
        a = json.loads(self.launch())
        self.record_usage(a, {"error": {"status": 429}})
        self.cli("delegate", "b", "investigator", "b", "--accept", "ok", ok=False)
        result = json.loads(self.cli("status", "--recover"))
        self.assertEqual(result["metrics"]["alerts"][0]["kind"], "rate")
        self.assertIsNone(result["metrics"]["alerts"][0]["retry_at"])
        self.cli("close", "dev", "accepted", ok=False)

    def test_cost_alert(self):
        self.start()
        a = json.loads(self.launch())
        self.record_usage(a, {}, 0.01)
        report = json.loads(self.cli("status", "--recover"))["metrics"]
        self.assertEqual(report["alerts"][0]["kind"], "unexpected_cost")
        self.cli("delegate", "b", "investigator", "b", "--accept", "ok", ok=False)

    def test_pending_retry_no_duplicate(self):
        self.start()
        a = json.loads(self.cli("delegate", "a", "investigator", "a", "--accept", "ok"))
        self.record_usage(
            a, {"retry": {"at": 4102444800000, "error": {"type": "provider.free-limit"}}}
        )
        report = json.loads(self.cli("status", "--recover"))["metrics"]
        self.assertEqual(report["alerts"][0]["kind"], "free")
        self.assertEqual(report["retries"], 0)

    def test_success_with_stale_retry(self):
        self.start()
        a = json.loads(self.launch())
        self.record_usage(
            a, {"finish": "stop", "retry": {"error": {"type": "provider.free-limit"}}}
        )
        self.assertEqual(json.loads(self.cli("status"))["metrics"]["alerts"], [])
