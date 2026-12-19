"""Worktrees sem branch, verificação de escopo e integração explícita."""

import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

from profiles import output, require


def git(root, *args):
    return output(["git", *args], cwd=root).strip()


def changes(root):
    paths = output(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"], cwd=root
    )
    return {part[3:] for part in paths.split("\0") if part}


def isolate(job, root, folder):
    require(
        not changes(root),
        "Há mudanças locais. Use uma base limpa ou divida o trabalho sem worktree.",
    )
    require(
        Path(git(root, "rev-parse", "--show-toplevel")) == root,
        "Inicie o isolamento na raiz do repositório.",
    )
    job["base"] = git(root, "rev-parse", "HEAD")
    require(not folder.is_relative_to(root), "O worktree deve ficar fora do projeto.")
    git(root, "worktree", "add", "--detach", str(folder), job["base"])
    job["cwd"] = str(folder)


def check_tree(job):
    tree = Path(job["cwd"])
    require(
        job.get("base")
        and tree.is_dir()
        and (tree / ".git").is_file()
        and git(tree, "rev-parse", "HEAD") == job["base"],
        "Worktree ausente ou HEAD alterado.",
    )
    require(changes(tree) <= set(job["files"]), "Mudanças fora do escopo. Inspecione o worktree.")
    return tree


def patch(job):
    tree = check_tree(job)
    require(changes(tree), "Worktree sem alterações.")
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=tmp + "/index")

        def temporary(*args):
            return subprocess.run(
                ["git", *args], cwd=tree, env=env, check=True, capture_output=True
            ).stdout

        temporary("read-tree", job["base"])
        temporary("add", "--", *sorted(changes(tree)))
        return temporary(
            "diff", "--cached", "--binary", "--no-ext-diff", "--no-textconv", job["base"]
        )


def integrate(job, root, diff):
    require(
        not changes(root).intersection(job["files"]), "O destino já tem alterações nesses arquivos."
    )
    for flags in [["--check"], []]:
        subprocess.run(
            ["git", "apply", *flags, "-"], cwd=root, input=diff, check=True, capture_output=True
        )


def prepare_cleanup(job, tree, root):
    require(
        not git(tree, "ls-files", "--others", "--ignored", "--exclude-standard"),
        "Há arquivos ignorados neste worktree. Preserve-os e confira manualmente.",
    )
    if changes(tree):
        diff = patch(job)
        require(
            job.get("integrated") == hashlib.sha256(diff).hexdigest(),
            "O worktree tem conteúdo ainda não integrado. Preserve-o.",
        )
        require(
            not git(tree, "diff", "--cached", "--name-only"), "Há alterações preparadas em Git."
        )
        subprocess.run(
            ["git", "apply", "--reverse", "--check", "-"],
            cwd=root,
            input=diff,
            check=True,
            capture_output=True,
        )
        # Remover só o patch já integrado desta cópia temporária.
        subprocess.run(
            ["git", "apply", "--reverse", "-"],
            cwd=tree,
            input=diff,
            check=True,
            capture_output=True,
        )
    require(not changes(tree), "Worktree ainda contém alterações.")
