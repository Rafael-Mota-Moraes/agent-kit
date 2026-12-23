"""Conversas pessoais com dados fictícios, sem consultar uma conta real."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from adapters.runtime import chat


class HistoryTests(unittest.TestCase):
    def test_logs_stay_local_and_follow_their_conversation(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = chat.History(Path(tmp))
            self.addCleanup(history.db.close)
            history.append("a", "oi", "oi")
            history.append("a", "implemente", "feito", log="10:20:01   Testes passaram")
            history.append("b", "olá", "olá", log="senha: fictícia")
            self.assertEqual(history.logs("a"), {1: "10:20:01   Testes passaram"})
            self.assertEqual(history.logs("b"), {})
            self.assertNotIn("Testes passaram", str(history.turns("a")))
            history.remove("a")
            self.assertEqual(history.db.execute("SELECT count(*) FROM improvement_logs").fetchone()[0], 0)

    def test_resume_order_remove_and_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "chat"
            history = chat.History(folder)
            history.append("a", "Minha viagem", "Para onde?")
            history.append("b", "Fotografia", "Vamos lá.")
            history.append("a", "Serra", "Ótimo!")
            history.db.close()
            history = chat.History(folder)
            self.addCleanup(history.db.close)
            self.assertEqual(folder.stat().st_mode & 0o077, 0)
            self.assertEqual((folder / "history.sqlite").stat().st_mode & 0o077, 0)
            self.assertEqual(history.recent(), [("a", "Minha viagem"), ("b", "Fotografia")])
            self.assertEqual(history.turns("a"), [("Minha viagem", "Para onde?"), ("Serra", "Ótimo!")])
            history.remove("a")
            self.assertEqual(history.turns("a"), [])
            self.assertEqual(history.recent(), [("b", "Fotografia")])

    def test_only_recent_complete_pairs_are_sent(self):
        turns = [("x" * chat.LIMIT * 2, "antiga"), ("pergunta", "resposta")]
        text = chat.prompt("uma memória", turns, "próxima", False)
        self.assertIn("uma memória", text)
        self.assertIn('["pergunta", "resposta"]', text)
        self.assertNotIn("antiga", text)
        self.assertIn("próxima", text)

    def test_prompt_reserves_the_current_message_and_json_escaping(self):
        turns = [("antiga", "x" * 30000), ("recente", "y" * 120)]
        question = "z" * chat.LIMIT
        text = chat.prompt("\n" * 2000, turns, question, True)
        self.assertLessEqual(len(text), chat.LIMIT * 2)
        self.assertNotIn("antiga", text)
        self.assertIn("recente", text)
        self.assertIn(question, text)


class ReplyTests(unittest.TestCase):
    def setUp(self):
        probe = patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 0, b"--effort --reasoning-summary --web-search --no-read-memories"))
        probe.start()
        self.addCleanup(probe.stop)
        lookup = patch.object(chat.codex_exec.shutil, "which", return_value="/bin/codex")
        lookup.start()
        self.addCleanup(lookup.stop)

    @patch.object(chat, "codex_path", return_value=("codex", "/bin"))
    @patch.object(chat, "request", side_effect=["", "private", "memória"])
    @patch.object(chat.Reply, "generate", return_value="resposta particular")
    def test_private_only_queries_context_after_confirmation(self, generate, kit, _):
        result = chat.Reply().run("p", [], "normal, esta frase é privada", True)
        self.assertEqual(result, ("resposta particular", ""))
        self.assertIn("memória", generate.call_args.args[-1])
        self.assertEqual([c.kwargs.get("event") for c in kit.call_args_list], ["end", None, "context"])
        self.assertNotIn("frase", str(kit.call_args_list[:2]))
        self.assertNotIn("resposta particular", str(kit.call_args_list))

    @patch.object(chat, "request", side_effect=["", "normal"])
    def test_private_fails_closed(self, kit):
        with self.assertRaises(chat.ChatError):
            chat.memory("p", "privada demais", True)
        self.assertNotIn("privada demais", str(kit.call_args_list))

    @patch.object(chat, "request", side_effect=["", {"Mode": "private"}, "normal"])
    def test_kit_private_command_cannot_be_saved_as_normal(self, _):
        with self.assertRaises(chat.PrivateRequested):
            chat.memory("n", "entrar em modo privado", False)

    @patch.object(subprocess, "Popen")
    def test_ephemeral_worker_uses_stdin_and_only_the_last_message(self, popen):
        proc = popen.return_value
        proc.returncode = 0
        events = [
            {"type": "thread.started"},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "parcial"}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "pronto"}},
            {"type": "turn.completed"},
        ]
        proc.communicate.return_value = ("\n".join(map(json.dumps, events)).encode(), b"")
        self.assertEqual(chat.Reply().generate("codex", "/bin", "privado"), "pronto")
        args = popen.call_args.args[0]
        self.assertNotIn("privado", args)
        self.assertIn("--ephemeral", args)
        self.assertIn("--no-daemon", args)
        self.assertIn('forced_login_method="chatgpt"', args)
        self.assertIn("--ignore-user-config", args)
        self.assertIn("read-only", args)
        self.assertEqual(args[args.index("--effort") + 1], "medium")
        self.assertEqual(args[args.index("--web-search") + 1], "disabled")
        self.assertIn("--no-read-memories", args)
        self.assertIn("hooks", args)
        self.assertFalse(Path(popen.call_args.kwargs["cwd"]).exists())
        self.assertEqual(proc.communicate.call_args.args[0], b"privado")

    @patch.object(subprocess, "Popen")
    def test_workshop_uses_high_effort_and_legacy_cli_keeps_web_disabled(self, popen):
        proc = popen.return_value
        proc.returncode = 0
        proc.communicate.return_value = (
            b'{"type":"item.completed","item":{"type":"agent_message","text":"ok"}}', b"")
        chat.Reply().generate("codex", "/bin", "teste", schema=chat.workshop.SCHEMA)
        args = popen.call_args.args[0]
        self.assertEqual(args[args.index("--effort") + 1], "high")
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("codex", 5)):
            chat.Reply().generate("codex", "/bin", "teste")
        args = popen.call_args.args[0]
        self.assertIn('web_search="disabled"', args)
        self.assertNotIn("--effort", args)
        self.assertEqual(popen.call_count, 2)

    @patch.object(subprocess, "Popen")
    def test_errors_do_not_expose_diagnostics(self, popen):
        proc = popen.return_value
        proc.returncode = 1
        proc.communicate.return_value = (b"", b"401: conteudo pessoal")
        with self.assertRaisesRegex(chat.ChatError, "login") as error:
            chat.Reply().generate("codex", "/bin", "oi")
        self.assertNotIn("pessoal", str(error.exception))

    @patch.object(os, "killpg")
    @patch.object(subprocess, "Popen")
    def test_timeout_stops_entire_process_group(self, popen, kill):
        proc = popen.return_value
        proc.poll.return_value = None
        proc.communicate.side_effect = [subprocess.TimeoutExpired("codex", 180), (b"", b"")]
        with self.assertRaisesRegex(chat.ChatError, "demorou"):
            chat.Reply().generate("codex", "/bin", "oi")
        kill.assert_called_once_with(proc.pid, chat.signal.SIGKILL)


class SpeechTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        voice = patch.object(chat, "HELENA", Path(folder.name))
        voice.start()
        self.addCleanup(voice.stop)
        self.driver = Mock(SSIPError=IOError, SSIPResponseError=ValueError, SpawnError=RuntimeError)
        modules = patch.dict(sys.modules, speechd=self.driver)
        modules.start()
        self.addCleanup(modules.stop)
        self.client = self.driver.SSIPClient.return_value
        self.speech = chat.Speech()

    def test_brazilian_voice_uses_plain_text_and_local_connection(self):
        def complete(text, callback, event_types):
            callback(self.driver.CallbackType.END)

        self.client.speak.side_effect = complete
        message = "Olá! <speak>Texto comum</speak>"
        self.speech.play(message)
        self.driver.SSIPClient.assert_called_once_with("agent-kit-chat", address="unix_socket")
        self.client.set_output_module.assert_called_once_with("espeak-ng")
        self.client.set_language.assert_called_once_with("pt-BR")
        self.client.set_voice.assert_called_once_with("FEMALE1")
        self.client.set_data_mode.assert_called_once_with(self.driver.DataMode.TEXT)
        self.assertEqual(self.client.speak.call_args.args, (message,))
        self.assertTrue(self.speech.finished.is_set())
        self.client.close.assert_called_once()

    def test_cancel_only_current_connection(self):
        self.client.speak.side_effect = lambda *args, **kwargs: self.speech.cancel()
        self.speech.play("Interromper")
        self.client.cancel.assert_called_once_with()
        self.client.close.assert_called_once()

    def test_cancel_before_start(self):
        self.speech.cancel()
        self.speech.play("Descartar")
        self.driver.SSIPClient.assert_not_called()

    def test_timeout_cancels_unresponsive_voice(self):
        with patch.object(self.speech.finished, "wait", return_value=False):
            with self.assertRaisesRegex(chat.ChatError, "demorou"):
                self.speech.play("Teste")
        self.client.cancel.assert_called_once_with()
        self.client.close.assert_called_once()

    def test_safe_error_and_cleanup(self):
        self.client.speak.side_effect = OSError("texto privado")
        with self.assertRaisesRegex(chat.ChatError, "Speech Dispatcher") as error:
            self.speech.play("texto privado")
        self.assertNotIn("privado", str(error.exception))
        self.client.close.assert_called_once()

    def test_missing_optional_dependency(self):
        with patch.dict(sys.modules, speechd=None):
            with self.assertRaisesRegex(chat.ChatError, "python3-speechd"):
                self.speech.play("sem voz")

    @patch.object(subprocess, "Popen")
    def test_local_helena_streams_only_through_pipes(self, popen):
        (chat.HELENA / "helena.onnx").touch()
        player, voice = Mock(), Mock(returncode=0)
        player.wait.return_value = 0
        popen.return_value.__enter__.side_effect = [player, voice]
        text = "Frase privada em português"
        self.speech.play(text)
        self.driver.SSIPClient.assert_not_called()
        play, synth = popen.call_args_list
        self.assertEqual(play.args[0][0], "paplay")
        self.assertIn("--rate=22050", play.args[0])
        self.assertIn("helena.onnx", synth.args[0])
        self.assertIn("--output-raw", synth.args[0])
        self.assertIs(synth.kwargs["stdout"], player.stdin)
        self.assertNotIn(text, str(synth.args[0]))
        voice.communicate.assert_called_once_with(text.encode(), timeout=30)
        player.stdin.close.assert_called_once()
        self.assertTrue(self.speech.finished.is_set())

    @patch.object(subprocess, "Popen")
    def test_helena_cancel_stops_synthesis_and_audio(self, popen):
        (chat.HELENA / "helena.onnx").touch()
        player, voice = Mock(), Mock(returncode=-9)
        popen.return_value.__enter__.side_effect = [player, voice]

        def interrupt(*args, **kwargs):
            self.speech.cancel()
            player.kill.assert_called_once()
            voice.kill.assert_called_once()

        voice.communicate.side_effect = interrupt
        self.speech.play("Parar aqui")
        self.assertFalse(self.speech.processes)


class FeatureTests(unittest.TestCase):
    def setUp(self):
        data = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(chat, "DATA", Path(data)))

    def test_explicit_actions(self):
        for text in ("Gere uma foto do mar", "Cria uma imagem de café", "/foto robô", "Pode gerar uma foto?"):
            self.assertEqual(chat.action(text), "foto")
        self.assertEqual(chat.action("Aprenda que gosto de café."), "aprender")
        self.assertEqual(chat.action("Melhore seu código para reconhecer X."), "melhorar")
        self.assertEqual(chat.action("Você consegue gerar imagens?"), "chat")

    def test_natural_requests_open_improvement_consent(self):
        for text in ("Implementa uma melhoria pra gente acompanhar isso então",
                     "Implemente o Monitor de Aprendizado no painel Melhorias",
                     "Pode implementar uma melhoria no chat?", "Pode implementar?",
                     "Por favor, implementa essa ideia", "Pode implementar isso então?",
                     "Adiciona um gráfico ao painel de melhorias"):
            with self.subTest(text=text):
                self.assertEqual(chat.action(text), "melhorar")
        for text in ("Como implementar uma melhoria?", "Você consegue implementar isso?",
                     "Não implementa isso", "Implemente uma função em Python", "Faz isso em inglês",
                     "Ele pediu para usar /melhorar", "O que dá pra melhorar?"):
            self.assertEqual(chat.action(text), "chat")
        self.assertEqual(chat.action("Corrija a proposta 2"), "propostas")

    def test_improvement_reference_previews_only_the_relevant_turn(self):
        question = "Usa o autoaprimoramento pra implementar isso então"
        self.assertEqual(chat.action(question), "melhorar")
        turns = [("outro assunto", "ok"), ("Quero buscar arquivos", "Sugiro um filtro"),
                 ("Rejeite a proposta 1", "Rejeitada")]
        for text in (question, "Implementa uma melhoria pra gente acompanhar isso então",
                     "Pode implementar isso?", "Pode implementar?"):
            draft = chat.improvement_draft(text, turns)
            self.assertIn("Quero buscar arquivos", draft)
            self.assertIn("Sugiro um filtro", draft)
            self.assertNotIn("outro assunto", draft)
            self.assertNotIn("Rejeite", draft)
            self.assertNotIn("/melhorar", draft)
        for history in ([], [("algo", "senha: fictícia")], [("x" * chat.LIMIT, "ok")]):
            with self.assertRaises(chat.ChatError):
                chat.improvement_draft(question, history)
        self.assertIsNone(chat.improvement_draft("Use o autoaprimoramento para adicionar busca", []))
        self.assertEqual(chat.action("Como funciona o autoaprimoramento?"), "chat")

    def test_prompt_does_not_require_resubmission(self):
        instructions = chat.prompt([], [], "E agora?", False).rsplit("\n", 1)[0]
        self.assertIn("Não peça para usar /melhorar", instructions)
        self.assertIn("Pode implementar isso", instructions)

    def test_legacy_suggestions_do_not_require_specific_action_verbs(self):
        for answer in ("Sugiro criar um Monitor de Aprendizado no painel Melhorias, mostrando...",
                       "Sugiro redesenhar completamente a interface do Agent Kit.",
                       "Minha sugestão é colocar um botão no chat.",
                       "Resumo\n**Minha sugestão:** adicionar um gráfico.",
                       "Proponho um filtro de busca.", "Sugestão de melhoria: alertas diários"):
            self.assertTrue(chat.suggests_improvement(answer), answer)
        for answer in ("Não sugiro criar nada.", "Posso explicar a proposta.",
                       "Você já pediu uma melhoria.", "Proposta #3 aprovada.",
                       "Não posso implementar isso.", "Use o botão + e selecione /melhorar."):
            self.assertFalse(chat.suggests_improvement(answer), answer)

    @patch.object(chat, "memory", return_value=[])
    @patch.object(chat, "request")
    @patch.object(chat, "codex_path", return_value=("codex", "/bin"))
    def test_structured_suggestion_is_metadata_only(self, _, request, memory):
        for answer, flag in (("Uma linha do tempo resolveria.", True),
                             ("Hoje a fila está vazia. Podemos incluir um aviso.", True),
                             ("Se quiser, posso corrigir o contador.", True),
                             ("Sugiro criar um monitor.", False)):
            reply = chat.Reply()
            raw = json.dumps(dict(answer=answer, implementable=flag))
            with patch.object(reply, "generate", return_value=raw) as generate, patch.object(reply, "improve") as improve:
                self.assertEqual(reply.run("s", [], "Ideias?", False)[0], answer)
                generate.assert_called_once()
                self.assertIs(generate.call_args.kwargs["schema"], chat.CHAT_SCHEMA)
                improve.assert_not_called()
            request.assert_called_with("s", event="stop", text=answer)
            self.assertIs(chat.suggests_improvement(answer, reply.attachment), flag)
        with patch.object(reply, "generate", return_value='{"answer":"texto","implementable":"false"}'):
            with self.assertRaises(chat.ChatError):
                reply.run("s", [], "Ideias?", False)

    def test_attachments_survive_reopening_and_follow_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = chat.History(Path(tmp))
            db.append("s", "oi", "oi")
            db.append("s", "foto", "ok", ("png", b"photo"))
            db.append("other", "codigo", "ok", ("patch", b"diff"))
            db.db.close()
            db = chat.History(Path(tmp))
            self.addCleanup(db.db.close)
            self.assertEqual(db.attachments("s"), {1: ("png", b"photo")})
            self.assertEqual(db.turns("s")[-1], ("foto", "ok"))
            db.remove("s")
            self.assertEqual(db.attachments("other"), {0: ("patch", b"diff")})
            self.assertEqual(db.db.execute("SELECT COUNT(*) FROM attachments").fetchone()[0], 1)

    def test_only_session_image_can_be_loaded(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"CODEX_HOME": tmp}):
            root = Path(tmp)
            source = root / "generated_images/test"
            source.mkdir(parents=True)
            data = b"\x89PNG\r\n\x1a\n" + bytes(64)
            (root / "outside.png").write_bytes(data)
            (source / "image.png").symlink_to(root / "outside.png")
            events = [{"type": "thread.started", "thread_id": "test"}]
            self.assertIsNone(chat.photo_result(events, root / "work"))
            (source / "ok.png").write_bytes(data)
            self.assertEqual(chat.photo_result(events, root / "work"), data)
            events[0]["thread_id"] = "../"
            self.assertIsNone(chat.photo_result(events, root / "work"))

    @patch.object(chat, "memory")
    def test_no_private_actions(self, memory):
        for command in ("/foto sol", "/melhorar", "Use o autoaprimoramento para isso", "/aprender algo",
                        "Implementa uma melhoria pra gente acompanhar isso então"):
            with self.assertRaises(chat.ChatError):
                chat.Reply().run("s", [], command, True)
        memory.assert_not_called()

    @patch.object(chat, "memory", return_value="info")
    @patch.object(chat, "request")
    def test_explicit_preference(self, request, _):
        chat.Reply().run("s", [], "Aprenda que prefiro respostas breves", False)
        request.assert_any_call("s", "remember", kind="preference", text="prefiro respostas breves")

    @patch.object(chat, "memory", return_value="memória particular")
    @patch.object(chat, "request")
    @patch.object(chat, "codex_path", return_value=("codex", "/bin"))
    @patch.object(chat.Reply, "generate", return_value="imagem")
    def test_photo_does_not_include_memory_or_history(self, generate, *_):
        chat.Reply().run("s", [("pergunta", "resposta")], "/foto mar", False)
        self.assertTrue(generate.call_args.kwargs["photo"])
        text = generate.call_args.args[-1]
        self.assertNotIn("particular", text)
        self.assertNotIn("pergunta", text)
        self.assertIn("mar", text)
