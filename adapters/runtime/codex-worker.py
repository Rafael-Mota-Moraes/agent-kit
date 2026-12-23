#!/usr/bin/env python3
"""Background subscription bridge. Only the final JSON document goes to stdout."""

import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import codex_exec

job = json.load(sys.stdin)
if job["task"] not in ("reflect", "review", "research"):
    raise SystemExit("Tarefa não suportada")
# The daemon supplies an isolated empty working directory and a minimal environment.

command = [
    "codex",
    "--no-daemon",
    "exec",
    "-c",
    'forced_login_method="chatgpt"',
    "--ignore-user-config",
    "--no-subagents",
    "--ephemeral",
    "--skip-git-repo-check",
    "--sandbox",
    "read-only",
    "--disable",
    "hooks",
    "--disable",
    "shell_tool",
    "--disable",
    "unified_exec",
    *codex_exec.options("codex", effort="low" if job["task"] == "reflect" else "medium",
                        research=job["task"] == "research"),
    "-o",
    "result.json",
    "-",
]
if len(sys.argv) > 1:
    command[-1:-1] = ["--model", sys.argv[1]]
subprocess.run(
    command,
    input=json.dumps(job).encode(),
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    check=True,
    timeout=160,
)
raw = Path("result.json").read_text().strip()
if raw.startswith("```"):
    raw = raw.partition("\n")[2].removesuffix("```")
print(json.dumps(json.loads(raw)))
