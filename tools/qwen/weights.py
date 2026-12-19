"""Download retomável dos pesos GGUF usados pela CLI."""

import concurrent.futures
import fcntl
import hashlib
import http.client
import os
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path


MODEL_FILE = Path(__file__).resolve().parent / "models/Qwen3.6-35B-A3B-UD-Q3_K_M.gguf"
SIZE = 16_600_710_112
SHA256 = "1b715841683f960bd9a49f008181bd910ee169b78d4cf465b6fde7f4d929ff99"
REVISION = "a483e9e6cbd595906af30beda3187c2663a1118c"
URL = f"https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/{REVISION}/{MODEL_FILE.name}"
CHUNKS = MODEL_FILE.with_suffix(".chunks")
PREFIX = MODEL_FILE.with_suffix(".gguf.part")
BLOCK_SIZE = 64 * 1024**2


def file_size(path):
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def progress():
    if MODEL_FILE.exists():
        return f"GGUF local · {MODEL_FILE.stat().st_size / 1e9:.2f} GB"
    saved = file_size(PREFIX) + sum(file_size(p) for p in CHUNKS.glob("[0-9]*"))
    return f"Download · {saved / 1e9:.2f} / {SIZE / 1e9:.2f} GB ({saved / SIZE:.1%})"


def fetch_block(start, stop):
    end = min(start + BLOCK_SIZE, SIZE)
    path = CHUNKS / str(start)
    for attempt in range(8):
        pos = start + file_size(path)
        if pos == end or stop.is_set():
            return
        if pos > end:
            raise RuntimeError(f"Bloco maior que o esperado em {path}.")
        request = urllib.request.Request(URL, headers={"Range": f"bytes={pos}-{end - 1}"})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                if response.headers.get("Content-Range") != f"bytes {pos}-{end - 1}/{SIZE}":
                    raise OSError("O servidor não retornou o intervalo solicitado.")
                with path.open("ab") as output:
                    while not stop.is_set() and (data := response.read(512 * 1024)):
                        output.write(data)
            if file_size(path) == end - start or stop.is_set():
                return
            raise OSError("Transferência interrompida.")
        except (OSError, http.client.HTTPException):
            if attempt == 7:
                raise
            stop.wait(min(2**attempt, 10))


def download():
    MODEL_FILE.parent.mkdir(exist_ok=True)
    with (MODEL_FILE.parent / ".download.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Já existe um download em andamento. Consulte ./qwen status.")
        if MODEL_FILE.exists():
            print(progress())
            return
        CHUNKS.mkdir(exist_ok=True)
        offsets = range(file_size(PREFIX), SIZE, BLOCK_SIZE)
        stop = threading.Event()
        print(progress(), flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=14) as pool:
            tasks = {pool.submit(fetch_block, start, stop) for start in offsets}
            try:
                while tasks:
                    done, tasks = concurrent.futures.wait(
                        tasks, timeout=2 if sys.stdout.isatty() else 30,
                        return_when=concurrent.futures.FIRST_EXCEPTION,
                    )
                    for task in done:
                        task.result()
                    print(progress(), end="\r" if sys.stdout.isatty() and tasks else "\n", flush=True)
            finally:
                stop.set()
                for task in tasks:
                    task.cancel()

        print("Verificando SHA-256…", flush=True)
        staging = MODEL_FILE.with_suffix(".assembling")
        digest = hashlib.sha256()
        sources = ([PREFIX] if PREFIX.exists() else []) + [CHUNKS / str(i) for i in offsets]
        try:
            with staging.open("wb") as output:
                for source in sources:
                    with source.open("rb") as block:
                        while data := block.read(2**20):
                            digest.update(data)
                            output.write(data)
            if staging.stat().st_size != SIZE or digest.hexdigest() != SHA256:
                raise RuntimeError("O SHA-256 dos pesos diverge do publicado no Hugging Face.")
            os.replace(staging, MODEL_FILE)
        finally:
            staging.unlink(missing_ok=True)
        shutil.rmtree(CHUNKS)
        PREFIX.unlink(missing_ok=True)
        print(f"Pesos verificados em {MODEL_FILE}", flush=True)
