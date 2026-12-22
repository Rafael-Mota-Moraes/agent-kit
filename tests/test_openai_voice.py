"""Leitura por API com credenciais fictícias e sem acesso à rede."""

import asyncio
import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from adapters.runtime import openai_voice as voice


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "voice.json"
        env = patch.dict(os.environ, {"OPENAI_API_KEY": ""})
        env.start()
        self.addCleanup(env.stop)
        self.settings = voice.Settings(self.path)

    def test_activation_is_explicit_and_no_key_in_preferences(self):
        self.assertFalse(self.settings.needs_setup())
        self.assertEqual(self.settings.voice, "local")
        self.assertIsNone(self.settings.reader(False))
        with self.assertRaises(voice.VoiceError):
            self.settings.apply("marin", voice.MODELS[0], "", False)
        self.settings.apply("shimmer", voice.MODELS[1], "simulada", False)
        self.assertFalse(self.settings.needs_setup())
        self.assertNotIn("simulada", self.path.read_text())
        restored = voice.Settings(self.path)
        self.assertTrue(restored.needs_setup())
        self.assertEqual(restored.voice, "shimmer")
        self.assertEqual(restored.model, voice.MODELS[1])

    @patch.object(voice, "keyring")
    def test_automatic_reading_is_always_local(self, keyring):
        self.settings.apply("marin", voice.MODELS[0], "simulada", True)
        keyring.reset_mock()
        restored = voice.Settings(self.path)
        self.assertIsNone(restored.reader(False, automatic=True))
        keyring.assert_not_called()

    @patch.object(voice, "keyring")
    def test_private_and_local_bypass_remote_and_keyring(self, keyring):
        self.settings.apply("marin", voice.MODELS[0], "simulada", True)
        keyring.assert_called_once_with("save", "simulada")
        keyring.reset_mock()
        restored = voice.Settings(self.path)
        self.assertIsNone(restored.reader(private=True))
        restored.apply("local", voice.MODELS[1], "", False)
        self.assertIsNone(restored.reader(private=False))
        keyring.assert_not_called()

    @patch.object(voice, "keyring", return_value="ficticia")
    def test_keyring_read_and_forget(self, keyring):
        self.settings.apply("coral", voice.MODELS[0], "ficticia", True)
        restored = voice.Settings(self.path)
        self.assertEqual(restored.reader(False).voice, "coral")
        keyring.assert_called_with("read")
        restored.apply("marin", voice.MODELS[1], "", False)
        keyring.assert_called_with("clear")
        self.assertNotIn("ficticia", self.path.read_text())

    def test_disallow_unknown_model_and_header_injection(self):
        for model, key in [("indisponível", "ficticia"), (voice.MODELS[0], "a\r\nb")]:
            with self.assertRaises(voice.VoiceError):
                self.settings.apply("marin", model, key, False)
        self.assertFalse(self.path.exists())


class RealtimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.reader = voice.Reader(voice.MODELS[0], "marin", "simulada")
        self.reader.player = Mock()
        self.connect = MagicMock()
        self.socket = AsyncMock()
        self.connect.return_value.__aenter__.return_value = self.socket

    def events(self, *events):
        self.socket.recv.side_effect = [json.dumps(event) for event in events]

    async def test_stream_only_selected_text_and_play_pcm_in_order(self):
        def audio(part):
            return {"type": "response.output_audio.delta", "delta": base64.b64encode(part).decode()}

        self.events({"type": "session.created"}, audio(b"ab"), audio(b"cd"),
                    {"type": "response.done", "response": {"status": "completed"}})
        await self.reader.stream("Olá", self.connect)
        self.assertEqual(self.connect.call_args.args[0], voice.ENDPOINT + voice.MODELS[0])
        self.assertEqual(self.connect.call_args.kwargs["extra_headers"]["Authorization"], "Bearer simulada")
        event = json.loads(self.socket.send.call_args.args[0])
        response = event["response"]
        self.assertEqual(event["type"], "response.create")
        self.assertEqual(response["conversation"], "none")
        self.assertEqual(response["input"], [{"role": "user", "type": "message",
                                             "content": [{"type": "input_text", "text": "Olá"}]}])
        self.assertEqual(response["audio"]["output"]["voice"], "marin")
        self.assertEqual(response["audio"]["output"]["format"]["rate"], 24000)
        self.assertNotIn("simulada", str(response))
        calls = self.reader.player.stdin.write.call_args_list
        self.assertEqual([c.args[0] for c in calls], [b"ab", b"cd"])

    async def test_service_errors_never_show_remote_message(self):
        self.events({"type": "error", "error": {"code": "invalid_api_key", "message": "simulada"}})
        with self.assertRaisesRegex(voice.VoiceError, "Chave") as error:
            await self.reader.stream("Olá", self.connect)
        self.assertNotIn("simulada", str(error.exception))
        self.events({"type": "response.done", "response": {"status": "incomplete"}})
        with self.assertRaises(voice.VoiceError):
            await self.reader.stream("Olá", self.connect)

    async def test_stop_disconnects_and_stops_playback(self):
        waiting = asyncio.Event()

        async def wait():
            waiting.set()
            await asyncio.Event().wait()

        self.socket.recv.side_effect = wait
        task = asyncio.create_task(self.reader.stream("Oi", self.connect))
        await asyncio.wait_for(waiting.wait(), 1)
        self.reader.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 1)
        self.reader.player.kill.assert_called_once()
        self.connect.return_value.__aexit__.assert_awaited_once()
