"""Prepara o reconhecimento de voz local, sem abrir o microfone."""

from hashlib import file_digest
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "agent-kit"
MODEL = "ggml-small-q5_1.bin"
URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/"
DIGEST = "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb"


def main():
    target = DATA / "voice/whisper"
    if target.exists():
        print(f"Pasta existente preservada em {target}")
        return
    if not all(shutil.which(name) for name in ("uv", "parec", "pactl")):
        raise SystemExit("A preparação requer uv e a gravação requer parec e pactl.")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "whisper"
        stage.mkdir(mode=0o700)
        with urlopen(URL + MODEL, timeout=120) as src, (stage / MODEL).open("wb") as dest:
            shutil.copyfileobj(src, dest)
        with (stage / MODEL).open("rb") as model:
            if file_digest(model, "sha256").hexdigest() != DIGEST:
                raise SystemExit("Falha na verificação do modelo Whisper.")
        subprocess.run([
            "uv", "pip", "install", "--only-binary", ":all:", "--no-config",
            "--python", "/usr/bin/python3", "--target", stage / "lib", "pywhispercpp==1.5.1",
        ], check=True)
        stage.rename(target)
    print(f"Reconhecimento local preparado em {target}.")


if __name__ == "__main__":
    main()
