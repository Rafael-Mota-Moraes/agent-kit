"""Cenários locais sem rede, serviços do usuário ou inferência."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from profiles import check_files

# Os executáveis simulados exercitam o mesmo caminho de lançamento sem enviar prompts.
HC = r"""#!/usr/bin/python3
import os,sys,json
from pathlib import Path
a=sys.argv
root=Path(os.environ["FIXTURES"])
if a[1]=="get": print((root/a[-1]).read_text())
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
        (self.dir / "hc").write_text(HC)
        (self.dir / "hc").chmod(0o700)
        self.fake_codex()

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
        self.cli("begin", "demo", "--allow-codex")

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

    def test_invalid_paths(self):
        (self.repo / "link").symlink_to(self.dir)
        for role, path in [("investigator", "a"), ("tester", "app.py"), ("writer", "run.py")] + [
            ("developer", x)
            for x in ["../a", "/tmp/a", "src/*", ".git/config", "a/.env", "link/file", "AGENTS.md"]
        ]:
            with self.assertRaises(ValueError):
                check_files(role, [path], self.repo)

    def test_parallel_review_and_conflict(self):
        self.cli("begin", "demo", "--allow-codex", "--limit", "2")
        self.launch()
        self.assertIn("$(echo teste)", json.loads((self.dir / "request").read_text())[-1])
        self.launch("overlap", ok=False)
        self.cli(
            "delegate",
            "rev",
            "reviewer",
            "Verificar contrato",
            "--complexity", "complex",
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
        terminal = self.dir / "dev"
        terminal.write_text(json.dumps(dict(json.loads(terminal.read_text()), state="finished")))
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

    def test_wrong_parent(self):
        self.start()
        self.launch()
        path = self.dir / "dev"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), parent="other")))
        result = json.loads(self.cli("status"))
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
        state.write_text(json.dumps(dict(json.loads(state.read_text()), state="finished", exit_code=1)))
        self.cli("close", "dev", "accepted", ok=False)
        self.cli("close", "dev", "rejected")
        self.cli("finish", "--outcome", "partial")

    def test_skill_policy(self):
        import yaml

        policy = yaml.safe_load((SKILL / "agents/openai.yaml").read_text())["policy"]
        self.assertIs(policy.get("allow_implicit_invocation"), False)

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
            labels=dict(gerente=os.environ["GERENTE_TAG"]), status=dict(state="done", app="codex"),
            created_ms=101, keep=False, rm=False, pid=33, cwd=os.getcwd(),
            state="live", turn=int(os.getenv("TURN", 1)))
(root / "request").write_text(json.dumps(sys.argv))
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
        start = self.cli("begin", "demo", "--allow-codex", "--cohort", "audit", "--solo-seconds", "180")
        self.assertNotIn("PRIVATE", start)
        a = json.loads(self.cli("delegate", "review", "reviewer", "a", "--complexity", "complex",
                                "--accept", "ok"))
        self.assertEqual(a["engine"], "codex")
        self.assertEqual((self.dir / "profile").read_text(), "gerente-astra1")
        self.assertIn("response_seconds", a["usage"])
        self.assertEqual(json.loads(self.cli("status"))["metrics"]["retries"], 0)
        self.cli("close", "review", "accepted")
        self.cli("stage", "integration")
        self.cli("stage", "validation")
        report = json.loads(self.cli("finish", "--outcome", "delivered", "--fixes", "2"))
        for key in ("integration_seconds", "validation_seconds"):
            self.assertIsInstance(report[key], int)
        self.assertEqual(report["strategy"], "codex")
        self.assertEqual(report["fixes"], 2)
        self.assertEqual(report["subscriptions_end"]["codex"]["windows"][0]["percent"], 3)
        history = self.cli("metrics")
        self.assertNotIn("PRIVATE", history)
        self.assertEqual(json.loads(history)["benchmarks"]["cohorts"]["audit"]["codex"]["delivered"], 1)

    def test_short_task(self):
        self.start()
        self.assertEqual(json.loads(self.launch("dev", "--estimate", "45"))["decision"], "direct")
        self.assertEqual(json.loads(self.cli("status"))["jobs"], [])
    def test_codex_reservation_and_scope_across_parents(self):
        self.cli("begin", "alpha", "--allow-codex")
        self.launch("first", "--engine", "codex")
        self.env["HC_TERMINAL_ID"] = "other"
        self.cli("begin", "beta", "--allow-codex")
        self.env["PCT"] = "89"
        self.launch("duplicate", "--engine", "codex", ok=False)
        args = ("delegate", "second", "reviewer", "r", "--engine", "codex", "--accept", "ok")
        self.cli(*args, ok=False)
        self.env["HC_TERMINAL_ID"] = "parent"
        self.cli("close", "first", "accepted")
        self.env["HC_TERMINAL_ID"] = "other"
        self.cli(*args)
        self.assertEqual((self.dir / "profile").read_text(), "gerente-sol1")

    def test_codex_auth_fast_and_profile_before_reservation(self):
        self.cli("begin", "demo")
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
        self.env["TURN"] = "0"
        self.cli("begin", "demo", "--allow-codex")
        self.assertEqual(json.loads(self.launch())["state"], "starting")
        self.cli("close", "dev", "accepted", ok=False)
        self.assertEqual(json.loads(self.cli("status"))["metrics"]["retries"], 0)

    def test_automatic_routing_requires_authorization_and_quota(self):
        self.cli("begin", "solo")
        self.launch(ok=False)
        self.cli("finish", "--outcome", "cancelled")
        self.start()
        self.env["PCT"] = "100"
        self.launch(ok=False)
        self.assertFalse((self.dir / "request").exists())
        self.assertEqual(json.loads(self.cli("status"))["jobs"], [])

    def test_catalog_matches_profiles(self):
        import routing
        catalog = json.loads(self.cli("catalog"))
        self.assertEqual(set(catalog), set(routing.CODEX))
        self.assertEqual(json.loads(self.cli("models")), [v["model"] for v in catalog.values()])
