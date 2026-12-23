"""Opções das pesquisas solicitadas via Codex CLI."""

import shutil
import subprocess


def options(binary):
    # Detecte as opções antes da chamada. Repetir um prompt após erro pode cobrar duas vezes.
    legacy = ["-c", 'web_search="live"']
    if not shutil.which(binary):
        return legacy
    try:
        probe = subprocess.run(
            [binary, "--no-daemon", "exec", "--help"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, check=True,
        )
        flags = set(probe.stdout.decode(errors="replace").split())
    except (OSError, subprocess.SubprocessError):
        return legacy
    args = ["--web-search", "live"] if "--web-search" in flags else legacy
    if "--effort" in flags:
        args.extend(["--effort", "medium"])
    if "--no-read-memories" in flags:
        args.append("--no-read-memories")
    if "--reasoning-summary" in flags:
        args.extend(["--reasoning-summary", "none"])
    return args
