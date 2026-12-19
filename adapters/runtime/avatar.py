"""Perfil privado da janela e movimento derivado apenas do áudio de saída."""

from array import array
from base64 import b64decode, b64encode
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import tempfile
from threading import Thread
from time import monotonic

MIN_SIZE, MAX_SIZE = 120, 420


@dataclass
class Profile:
    enabled: bool = False
    size: int = 224
    position: tuple | None = None
    automatic: bool = False
    idle: bytes = b""
    talking: bytes = b""

    @classmethod
    def load(cls, path):
        if not path.exists():
            return cls()
        if path.is_symlink() or path.parent.is_symlink() or path.stat().st_size > 12 << 20:
            raise ValueError
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict):
            raise ValueError
        size, pos = data.get("size"), data.get("position")
        if type(size) is not int or not MIN_SIZE <= size <= MAX_SIZE:
            raise ValueError
        if pos is not None and not (isinstance(pos, list) and len(pos) == 2
                                    and all(type(n) is int and abs(n) < 100000 for n in pos)):
            raise ValueError
        return cls(data.get("enabled") is True, size, tuple(pos) if pos else None,
                   data.get("automatic") is True,
                   b64decode(data.get("idle", ""), validate=True),
                   b64decode(data.get("talking", ""), validate=True))

    def save(self, path):
        # Uma troca atômica para os dois quadros e preferências. Sem caminhos de origem.
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if path.parent.is_symlink() or path.parent.stat().st_mode & 0o077:
            raise OSError("A pasta do avatar deve ser privada.")
        data = dict(enabled=self.enabled, size=self.size, position=self.position,
                    automatic=self.automatic, idle=b64encode(self.idle).decode(),
                    talking=b64encode(self.talking).decode())
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as tmp:
            try:
                json.dump(data, tmp)
                tmp.close()
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)

    def place(self, area):
        left, top = area.x, area.y
        right = max(left, left + area.width - self.size)
        bottom = max(top, top + area.height - self.size)
        x, y = self.position or (right - 24, bottom - 24)
        return max(left, min(x, right)), max(top, min(y, bottom))


class Meter:
    """Conserva só a intensidade de blocos curtos de PCM mono de 16 bits."""

    def __init__(self):
        self.levels = deque(maxlen=80)
        self.until = 0
        self.level = 0
        self.fallback = False

    def current(self):
        now = monotonic()
        if self.fallback:
            return 0.5 + 0.45 * math.sin(now * 28)
        while self.levels and self.levels[0][0] <= now:
            _, self.level = self.levels.popleft()
        return self.level if now <= self.until else 0

    def write(self, output, pcm, rate):
        block = 2 * (rate // 25)
        for offset in range(0, len(pcm), block):
            part = pcm[offset:offset + block]
            output.write(part)
            samples = array("h", part[:len(part) // 2 * 2])[::6]
            power = sum(v * v for v in samples) / max(1, len(samples))
            level = min(1, max(0, (math.sqrt(power) - 240) / 3200))
            start = max(monotonic(), self.until)
            self.levels.append((start, level))
            self.until = start + len(part) / (2 * rate)

    @contextmanager
    def bridge(self, output):
        # Drena o Piper em paralelo à escrita do texto, inclusive em respostas longas.
        read, write = os.pipe()
        errors = []

        def pump():
            with os.fdopen(read, "rb") as source:
                try:
                    while pcm := source.read(1764):
                        self.write(output, pcm, 22050)
                except OSError as error:
                    errors.append(error)

        worker = Thread(target=pump)
        worker.start()
        try:
            with os.fdopen(write, "wb") as sink:
                yield sink
        finally:
            worker.join()
            output.close()
        if errors:
            raise errors[0]
