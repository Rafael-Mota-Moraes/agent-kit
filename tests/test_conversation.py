import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
import unittest
from unittest.mock import patch

from adapters.runtime import capabilities, chat, conversation, goals, insights


QUESTIONS = (
    "O que você consegue fazer agora?",
    "Quais são suas limitações atuais?",
    "O que você aprendeu recentemente?",
    "Quais melhorias foram aplicadas?",
    "Quais são seus objetivos ativos?",
    "Em que você precisa evoluir?",
    "Quais capacidades ainda não foram verificadas?",
    "Você consegue acompanhar seu próprio desenvolvimento?",
)
LESSON = "Aprendi que o filtro âmbar reduz o brilho do painel de ensaio."


def seed(db, env):
    now = int(time())
    title = "Ajustar o painel Prisma"
    gid = goals.create(db, title, env, consent=True)
    with db:
        goals.save_plan(db, gid, title, [dict(title="Reduzir o brilho", acceptance="Limite de 30%",
                        priority=5, refs=[1], deps=[], risk="baixo")])
        for key in ("chat", "codex", "avatar", "microfone", "foto"):
            capabilities.record(db, env, key, "encontrado", now)
        capabilities.record(db, env, "chat", "sucesso", now)
        capabilities.record(db, env, "codex", "sucesso", now)
        for _ in range(3):
            capabilities.record(db, env, "microfone", "falha", now, reason="permissão negada")
        db.execute("""INSERT INTO proposals(id,goal,report,state) VALUES
            (41,'Prisma','Filtro âmbar no painel Prisma.\nSuíte passou em isolamento (17 testes).','Aplicada'),
            (42,'Teste','Contraste de leitura','Pendente')""")
    insights.evaluate(db, env, "resposta", True)


class Conversation(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.data = Path(folder)
        self.enterContext(patch.object(chat, "DATA", self.data))
        self.db = chat.History(self.data / "conversations").db
        self.addCleanup(self.db.close)
        self.env = capabilities.environment(self.data)
        seed(self.db, self.env)
        self.context = {"version": "a"*12, "records": [dict(kind="experience", text=LESSON)]}
        self.enterContext(patch.object(chat, "memory", return_value=self.context))
        self.enterContext(patch.object(chat, "request", return_value={}))
        self.enterContext(patch.object(chat, "codex_path", return_value=("codex", "/bin")))
        self.discover = self.enterContext(patch.object(chat, "discover"))
        self.reply = chat.Reply()
        self.generate = self.enterContext(patch.object(self.reply, "generate", return_value="Resposta"))

    def ask(self, q, turns=()):
        self.generate.reset_mock()
        answer, _ = self.reply.run("chat-ensaio", turns, q, False)
        self.generate.assert_called_once()
        return json.loads(self.generate.call_args.args[2].rsplit("\n", 1)[1])

    def test_eight_questions(self):
        for q, token in zip(QUESTIONS, ("inventário local", "permissão negada", LESSON, "17 testes",
                                       "Reduzir o brilho", "Investigar 3 falhas", "Avatar", "autoavaliação")):
            with self.subTest(question=q):
                payload = self.ask(q)
                self.assertIn(token, str(payload))
                self.assertEqual(payload["estado operacional"]["ativos"], 1)
                self.assertEqual(payload["estado operacional"]["falhas ou parciais em 24h"],
                                 [["Microfone", "falha", "permissão negada"]])
                self.assertEqual(payload["estado operacional"]["aplicadas recentes"], [41])
                self.assertEqual(payload["estado operacional"]["avaliações"], {"resposta": [1, 1]})

    def test_summary_and_followup(self):
        data = self.ask("Bom dia")
        self.assertLess(len(str(data["estado operacional"])), 1000)
        self.assertNotIn("inventário local", data)
        data = self.ask("E quais delas?", [(QUESTIONS[3], "afirmação obsoleta")])
        self.assertNotIn("afirmação obsoleta", str(data))
        self.assertIn("17 testes", str(data))

    def test_redaction_scope_and_diagnostics(self):
        other = goals.create(self.db, "Objetivo em outro computador", "outro", consent=True)
        with self.db:
            self.db.execute("INSERT INTO goal_patches VALUES(42,?,1,'rev')", (other,))
            self.db.execute("UPDATE proposals SET report=?,patch=? WHERE id=41",
                            ("senha" + "=omitida", b"codigo indevido"))
        data = self.ask("Quais as propostas e os objetivos?")
        for forbidden in ("omitida", "codigo indevido", "outro computador", "Contraste de leitura"):
            self.assertNotIn(forbidden, str(data))
        self.generate.reset_mock()
        answer, _ = self.reply.run("chat-ensaio", [], "/diagnostico", False)
        self.generate.assert_not_called()
        self.assertIn("resposta recebida", answer)
        self.assertNotIn("Prisma", answer)
        self.assertNotIn("propostas e os objetivos", answer)
        self.assertNotIn(LESSON, answer)

    def test_modes_do_not_read(self):
        with patch.object(conversation, "snapshot") as read:
            self.reply.run("chat-ensaio", [], QUESTIONS[0], True)
            chat.memory.side_effect = chat.ChatError("isolado")
            with self.assertRaises(chat.ChatError):
                self.reply.run("chat-ensaio", [], QUESTIONS[0], False)
            read.assert_not_called()
            self.discover.assert_not_called()

    def test_missing_database(self):
        data = conversation.snapshot(self.data / "ausente", set(), "")
        self.assertIn("alerta", data["estado operacional"])
        self.assertFalse((self.data / "ausente").exists())

    def test_evidence_before_and_after_in_the_prompt(self):
        with self.db:
            now = int(time())
            for _ in range(5):
                capabilities.record(self.db, self.env, "avatar", "falha", now)
            insights.mark_change(self.db, self.env, 41, "Aplicada")
            for _ in range(5):
                capabilities.record(self.db, self.env, "avatar", "sucesso", now)
        data = self.ask("Houve benefício antes e depois da mudança?")
        self.assertIn("0/5 → 5/5", data["autoavaliação da fila"])
        self.assertIn("sem inferir causalidade", data["autoavaliação da fila"])

    def test_local_read_is_not_a_turn(self):
        for query in ("/estado objetivos", "/estado capacidades", "/estado memória", "/diagnostico"):
            answer, _ = self.reply.run("chat-ensaio", [], query, False)
            self.assertIsInstance(json.loads(answer), dict)
            self.generate.assert_not_called()
            with self.assertRaises(chat.ChatError):
                self.reply.run("chat-ensaio", [], query, True)
        chat.request.assert_not_called()

    def test_new_evidence_wins_over_history(self):
        self.context["records"] = [dict(kind="experience", text="O microfone funcionava ontem")]
        message = self.ask("Quais são suas limitações atuais?", [("Microfone", "acesso completo")])
        self.assertNotIn("funcionava ontem", str(message))
        self.assertNotIn("acesso completo", str(message))
        self.assertIn("permissão negada", str(message))

    def test_drift_detection(self):
        folder = self.data / "chat"
        folder.mkdir()
        for filename in conversation.FILES:
            (folder / filename).write_text(filename)
        before = conversation.fingerprint(folder)
        with patch.object(conversation, "LOADED", before):
            (folder / "chat.py").write_text("versão nova")
            report = conversation.diagnostics(self.data, folder / "chat.py", self.context)
            self.assertTrue(report["reiniciar chat"])
            self.assertTrue(report["reiniciar serviço"])
