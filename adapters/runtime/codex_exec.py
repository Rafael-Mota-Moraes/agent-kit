"""Política comum das chamadas efêmeras do chat e da fila."""

import shutil
import subprocess


def options(binary, *, effort, research=False, cwd=None, env=None):
    # Detecte as opções antes da chamada. Repetir um prompt após erro pode cobrar duas vezes.
    web = "live" if research else "disabled"
    legacy = ["-c", f'web_search="{web}"']
    if not shutil.which(binary, path=env.get("PATH") if env is not None else None):
        return legacy
    try:
        probe = subprocess.run(
            [binary, "--no-daemon", "exec", "--help"], cwd=cwd, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=True,
        )
        flags = set(probe.stdout.decode(errors="replace").split())
    except (OSError, subprocess.SubprocessError):
        return legacy
    args = ["--web-search", web] if "--web-search" in flags else legacy
    if "--effort" in flags:
        args.extend(["--effort", effort])
    if "--verbosity" in flags and effort == "low":
        args.extend(["--verbosity", "low"])
    if "--no-read-memories" in flags:
        args.append("--no-read-memories")
    if "--reasoning-summary" in flags:
        args.extend(["--reasoning-summary", "none"])
    return args
