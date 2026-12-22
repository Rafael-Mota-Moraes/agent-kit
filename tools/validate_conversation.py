"""Ensaio opcional com serviço descartável. O CLI real requer autorização específica."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_conversation import LESSON, QUESTIONS, seed
from adapters.runtime import chat, capabilities, improvements


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm", action="store_true", help="Usar assinatura para as perguntas selecionadas")
    parser.add_argument("numbers", type=int, nargs="*", help="Perguntas de 1 a 8")
    args = parser.parse_args()
    numbers = args.numbers or range(1, 9)
    if len(numbers) > 8 or not all(1 <= n <= 8 for n in numbers):
        parser.error("Selecione até oito perguntas de 1 a 8.")
    meter = chat.DATA
    with ExitStack() as stack:
        home = Path(stack.enter_context(TemporaryDirectory()))
        data = home / ".local/share/agent-kit"
        service = home / "agent-kit"
        subprocess.run(["go", "build", "-o", service, "./cmd/agent-kit"], cwd=ROOT, check=True)
        env = dict(HOME=str(home), PATH="/usr/bin:/bin")
        proc = stack.enter_context(subprocess.Popen([service, "serve"], cwd=home, env=env))
        stack.callback(proc.terminate)
        for _ in range(150):
            if (data / "runtime/kit.sock").is_socket():
                break
            sleep(.02)
        else:
            raise RuntimeError("Serviço temporário indisponível")
        launcher = home / "request"
        launcher.write_text('#!/bin/sh\ncd "$(dirname "$0")" || exit 1\n'
                            'exec /usr/bin/env -i HOME="$PWD" PATH=/usr/bin:/bin ./agent-kit request\n')
        launcher.chmod(0o700)
        stack.enter_context(patch.object(chat, "KIT", launcher))
        stack.enter_context(patch.object(chat, "DATA", data))
        stack.enter_context(patch.object(chat, "discover", lambda db: None))
        stack.enter_context(patch.object(capabilities, "environment", return_value="chat-ensaio"))
        db = chat.History(data / "conversations").db
        stack.callback(db.close)
        seed(db, "chat-ensaio")
        session = "chat-ensaio"
        chat.request(session, event="start")
        chat.request(session, "remember", kind="experience", text=LESSON)
        calls = 0
        job = chat.Reply()
        generate = job.generate

        def controlled(binary, path, message, *, schema):
            nonlocal calls
            body = json.loads(message.rsplit("\n", 1)[-1])
            if body["histórico"] or body["estado operacional"]["ambiente"] != "chat-ensaio":
                raise RuntimeError("Ensaio sem isolamento")
            if any(m["texto"] != LESSON for m in body["memórias"]):
                raise RuntimeError("Memória inesperada")
            if not args.confirm:
                return json.dumps(dict(answer="Simulação " + str(list(body)), implementable=False))
            for attempt in range(10):
                try:
                    with improvements.manager(meter, chat.worker_env(path)):
                        if calls >= len(numbers):
                            raise RuntimeError("Limite de chamadas")
                        calls += 1
                        print("Consulta real", calls, flush=True)
                        return generate(binary, path, message, schema=schema)
                except improvements.Error as exc:
                    if "ocupad" not in str(exc) or attempt == 9:
                        raise
                    sleep(20)

        job.generate = controlled
        if not args.confirm:
            stack.enter_context(patch.object(chat, "codex_path", return_value=("simulado", "/bin")))
        for number in numbers:
            q = QUESTIONS[number-1]
            print(number, q, flush=True)
            answer, warning = job.run(session, [], q, False)
            if warning:
                raise RuntimeError(warning)
            print(answer, flush=True)
        print("Chamadas reais", calls)


if __name__ == "__main__":
    main()
