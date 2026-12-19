"""Gravação iniciada pelo usuário e transcrição offline em um processo descartável."""

from array import array
import math
import os
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import subprocess
import sys
from threading import Event
from time import monotonic

RATE = 16000
LIMIT = 90
MODEL = "ggml-small-q5_1.bin"


class MicrophoneError(Exception):
    """Aviso sem áudio, transcrição nem detalhes dos dispositivos."""


def default_input():
    source = subprocess.check_output(
        ["pactl", "get-default-source"], stderr=subprocess.DEVNULL, timeout=3, text=True,
    ).strip()
    if not source or source.endswith(".monitor") or source.startswith("@"):
        raise MicrophoneError("Selecione um microfone como entrada nas configurações de som.")
    return source


class Recording:
    def __init__(self, directory):
        self.directory = directory
        self.finish = Event()
        self.cancelled = Event()
        self.process = None
        self.level = 0
        self.started = None
        self.send = False

    def stop(self, send=False):
        if not self.finish.is_set():
            self.send = send
            self.finish.set()

    def cancel(self):
        self.cancelled.set()
        self.stop()
        if proc := self.process:
            proc.kill()

    def capture(self):
        source = default_input()
        if self.finish.is_set():
            return b""
        args = [
            "parec", "--device=" + source, "--raw", "--format=s16le", "--rate=16000",
            "--channels=1", "--latency-msec=50", "--client-name=Agent Kit",
        ]
        audio = bytearray()
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            self.process = proc
            try:
                self.started = monotonic()
                with DefaultSelector() as ready:
                    ready.register(proc.stdout, EVENT_READ)
                    while not self.finish.is_set():
                        if monotonic() - self.started >= LIMIT or len(audio) >= LIMIT * RATE * 2:
                            self.stop()
                            break
                        if not ready.select(.05):
                            continue
                        block = os.read(proc.stdout.fileno(), 3200)
                        if not block:
                            raise MicrophoneError("O microfone foi desconectado ou está indisponível.")
                        audio.extend(block)
                        samples = array("h", block[:len(block) // 2 * 2])
                        rms = math.sqrt(sum(s*s for s in samples) / max(1, len(samples)))
                        self.level = min(1, rms / 3200)
            finally:
                proc.kill()
                self.process = None
        return audio

    def run(self, on_transcribe):
        if not (self.directory / MODEL).is_file() or not (self.directory / "lib").is_dir():
            raise MicrophoneError("Prepare o reconhecimento de voz com python3 tools/whisper.py.")
        try:
            pcm = self.capture()
        except (OSError, subprocess.SubprocessError):
            raise MicrophoneError("Confira o microfone e os utilitários de áudio do sistema.") from None
        if self.cancelled.is_set():
            return ""
        if len(pcm) < RATE:
            raise MicrophoneError("Gravação muito curta. Tente falar por mais tempo.")
        on_transcribe()
        try:
            with subprocess.Popen(
                ["/usr/bin/python3", "-IB", Path(__file__).resolve(), "--transcribe"],
                cwd=self.directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env={"OPENBLAS_NUM_THREADS": "1", "PATH": os.defpath},
            ) as proc:
                self.process = proc
                try:
                    if self.cancelled.is_set():
                        proc.kill()
                        return ""
                    output, _ = proc.communicate(pcm, timeout=90)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
                finally:
                    self.process = None
        except (OSError, subprocess.SubprocessError):
            raise MicrophoneError("Falha ao executar o reconhecimento local.") from None
        if self.cancelled.is_set():
            return ""
        if proc.returncode:
            raise MicrophoneError("Não foi possível transcrever com o Whisper local.")
        text = output.decode("utf-8", errors="replace").strip()
        if not text:
            raise MicrophoneError("Não detectei fala. Confira o volume do microfone e tente de novo.")
        return text


def transcribe():
    # O processo recebe apenas PCM pela entrada padrão. Não cria arquivos de áudio.
    folder = Path.cwd()
    model = folder / MODEL
    if not model.is_file():
        raise SystemExit(1)
    sys.path.insert(0, str(folder / "lib"))
    import numpy as np
    from pywhispercpp.model import Model

    raw = sys.stdin.buffer.read(RATE * 2 * LIMIT)
    pcm = np.frombuffer(raw[:len(raw) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
    if not pcm.size or np.max(np.abs(pcm)) < 0.005:
        return
    # Um pouco de silêncio protege a primeira e a última sílaba de frases curtas.
    pcm = np.pad(pcm, (RATE // 5, RATE // 2))
    engine = Model(str(model), language="pt", print_progress=False, print_realtime=False,
                   no_context=True, n_threads=min(os.cpu_count() or 2, 6), translate=False)
    words = " ".join(part.text.strip() for part in engine.transcribe(pcm))
    sys.stdout.buffer.write(words.encode("utf-8"))


if __name__ == "__main__" and sys.argv[1:] == ["--transcribe"]:
    transcribe()
