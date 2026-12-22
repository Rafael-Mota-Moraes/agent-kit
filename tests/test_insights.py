from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from adapters.runtime import capabilities, chat, goals, insights


class Insights(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = chat.History(Path(tmp.name) / "conversations").db
        self.addCleanup(self.db.close)
        self.env = capabilities.environment(Path(tmp.name))

    def test_versioned_history_is_not_an_authorization(self):
        remember = Mock(return_value={"id": "b"*24, "state": "autorizado"})
        for mode in ("private", "isolated"):
            insights.publish(self.db, self.env, remember, mode=mode)
        remember.assert_not_called()
        insights.publish(self.db, self.env, remember, mode="normal")
        insights.publish(self.db, self.env, remember, mode="normal")
        remember.assert_called_once()
        with self.db:
            capabilities.record(self.db, self.env, "foto", "falha", int(chat.time()))
        insights.publish(self.db, self.env, remember, mode="normal")
        self.assertEqual(remember.call_args_list[1].kwargs["replaces"], "b"*24)
        self.assertEqual(remember.call_args_list[2].kwargs["kind"], "experience")
        self.assertEqual(self.db.execute("SELECT count(*) FROM goals").fetchone()[0], 0)

    def test_ranking_and_cooldown(self):
        with self.db:
            for _ in range(3):
                capabilities.record(self.db, self.env, "chat", "falha", int(chat.time()))
        self.assertIn("3 falhas", insights.suggestion(self.db, self.env))
        self.assertFalse(insights.suggestion(self.db, self.env))
        self.assertFalse(insights.suggestion(self.db, "outra"))
        self.assertIn("prioridade", insights.overview(self.db, self.env))

    def test_metrics_and_goal_experience(self):
        gid = goals.create(self.db, "Melhorar a leitura", self.env, consent=True)
        goals.control(self.db, gid, "pausar", self.env)
        insights.evaluate(self.db, self.env, "resposta", False)
        insights.evaluate(self.db, self.env, "resposta", True)
        insights.evaluate(self.db, self.env, "benefício", True)
        self.assertIn("1/2", insights.metrics(self.db, self.env))
        self.assertIn("1/1", insights.metrics(self.db, self.env))
        self.assertIn("Pausado", str(list(insights.summaries(self.db, self.env))))

    def test_feedback_replaces_prior_judgment_for_same_response(self):
        insights.evaluate(self.db, self.env, "resposta", False, "teste/1")
        insights.evaluate(self.db, self.env, "resposta", True, "teste/1")
        self.assertEqual(self.db.execute("SELECT count(*),sum(outcome) FROM evaluations").fetchone(), (1, 1))

    def test_comparison_observes_boundaries_reversal_and_volume(self):
        now = int(chat.time())
        with self.db:
            for i in range(6):
                capabilities.record(self.db, self.env, "chat", "sucesso", now)
            insights.mark_change(self.db, self.env, 9, "Aplicada")
            for i in range(4):
                capabilities.record(self.db, self.env, "chat", "falha", now)
            self.assertFalse(list(insights.comparisons(self.db, self.env)))
            capabilities.record(self.db, self.env, "chat", "falha", now)
            insights.mark_change(self.db, self.env, 9, "Revertida")
            for i in range(5):
                capabilities.record(self.db, self.env, "chat", "sucesso", now)
        rows = list(insights.comparisons(self.db, self.env))
        self.assertEqual([r[1] for r in rows], [100, -100])
        self.assertIn("possível regressão", insights.metrics(self.db, self.env))
        self.assertFalse(list(insights.comparisons(self.db, "outro")))

    def test_action_pattern_does_not_record_content(self):
        with self.db:
            for key in ("microfone", "foto")*3:
                capabilities.record(self.db, self.env, key, "sucesso", int(chat.time()))
        self.assertIn("3 pares", str(insights.opportunities(self.db, self.env)))
        self.assertFalse(list(insights.patterns(self.db, "outro")))

    def test_contradiction_and_resolution_have_separate_evidence(self):
        with self.db:
            capabilities.record(self.db, self.env, "chat", "sucesso", int(chat.time()))
            capabilities.record(self.db, self.env, "chat", "falha", int(chat.time()))
        remember = Mock(return_value={"id": "a"*24})
        insights.publish(self.db, self.env, remember, mode="normal")
        self.assertIn("divergentes do estado atual · chat", str(remember.call_args_list))
        with self.db:
            capabilities.record(self.db, self.env, "chat", "sucesso", int(chat.time()))
        self.assertIn("nenhuma divergência atual", str(list(insights.summaries(self.db, self.env))))

    def test_lost_acknowledgment_does_not_duplicate_memory(self):
        remote = []

        def interrupt(**fields):
            remote.append(dict(fields, id="c"*24))
            raise OSError("interrupção depois de gravar")

        with self.assertRaises(OSError):
            insights.publish(self.db, self.env, interrupt, mode="normal")
        save = Mock()
        insights.publish(self.db, self.env, save, mode="normal", search=lambda marker: remote)
        save.assert_not_called()
        self.assertEqual(self.db.execute("SELECT record FROM projections").fetchone(), ("c"*24,))
        self.assertFalse(self.db.execute("SELECT * FROM pending_projection").fetchall())
