"""Prepara a voz neural brasileira em uma pasta exclusiva do Agent Kit."""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "agent-kit"
RELEASE = "https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium/resolve/6788f423a3b8af669f19b7155b5070df3d35c00e"
FILES = {
    ".onnx": "4b0c1da4abe96fdecbf3c581d4f14d6411fdc0600838b824453680387b36a5e4",
    ".onnx.json": "092da5f6762e5533e3eea407ed5e8c5e21a589f5a11f2bcc4ef1455ffd1981d0",
}


def main():
    target = DATA / "voice/helena"
    if target.exists():
        print(f"Pasta existente preservada em {target}")
        return
    if not shutil.which("uv") or not shutil.which("paplay"):
        raise SystemExit("A preparação requer uv e a reprodução requer paplay.")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "helena"
        stage.mkdir(mode=0o700)
        for suffix, expected in FILES.items():
            dest = stage / ("helena" + suffix)
            with urlopen(RELEASE + "/pt_BR-helena-medium" + suffix, timeout=90) as src:
                with dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
            if sha256(dest.read_bytes()).hexdigest() != expected:
                raise SystemExit(f"Integridade inválida em {dest.name}.")
        subprocess.run([
            "uv", "pip", "install", "--only-binary", ":all:", "--no-config",
            "--python", "/usr/bin/python3", "--target", stage / "lib", "piper-tts==1.9.2",
        ], check=True)
        stage.rename(target)
    print(f"Voz Helena pronta em {target}. Reabra o chat se estiver em execução.")


if __name__ == "__main__":
    main()
