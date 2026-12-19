"""Gravação e transcrição simuladas sem abrir dispositivos nem baixar modelos."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from adapters.runtime import microphone as mic


class MicrophoneTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        (self.folder / "lib").mkdir()
        (self.folder / mic.MODEL).touch()
        self.recording = mic.Recording(self.folder)
        self.notify = Mock()
        patcher = patch.object(subprocess, "Popen")
        self.launch = patcher.start()
        self.addCleanup(patcher.stop)
        self.worker = self.launch.return_value.__enter__.return_value
        self.worker.returncode = 0

    def test_missing_model_does_not_open_microphone(self):
        (self.folder / mic.MODEL).unlink()
        with self.assertRaisesRegex(mic.MicrophoneError, "whisper.py"):
            self.recording.run(self.notify)
        self.launch.assert_not_called()

    def test_rejects_output_monitor_and_unknown_source(self):
        for source in ("saida.monitor", "", "@DEFAULT_SOURCE@"):
            with patch.object(subprocess, "check_output", return_value=source):
                with self.assertRaisesRegex(mic.MicrophoneError, "entrada"):
                    self.recording.run(self.notify)
        self.launch.assert_not_called()

    def test_short_recording_does_not_transcribe(self):
        with patch.object(self.recording, "capture", return_value=bytes(mic.RATE - 1)):
            with self.assertRaisesRegex(mic.MicrophoneError, "curta"):
                self.recording.run(self.notify)
        self.launch.assert_not_called()
        self.notify.assert_not_called()

    def test_transcribes_via_stdin_and_keeps_review_choice(self):
        self.recording.stop()
        self.recording.stop(send=True)
        self.assertFalse(self.recording.send)
        audio = bytes(mic.RATE)
        self.worker.communicate.return_value = (" Olá!\n".encode(), None)
        with patch.object(self.recording, "capture", return_value=audio):
            self.assertEqual(self.recording.run(self.notify), "Olá!")
        self.notify.assert_called_once_with()
        self.worker.communicate.assert_called_once_with(audio, timeout=90)
        options = self.launch.call_args.kwargs
        self.assertEqual(options["stdin"], subprocess.PIPE)
        self.assertEqual(options["cwd"], self.folder)
        self.assertNotIn("OPENAI_API_KEY", options["env"])
        self.assertIsNone(self.recording.process)

    def test_cancel_discards_pending_send_and_stops_worker(self):
        def cancel(*args, **kwargs):
            self.recording.cancel()
            return b"ignorar", None

        self.recording.stop(send=True)
        self.worker.communicate.side_effect = cancel
        with patch.object(self.recording, "capture", return_value=bytes(mic.RATE)):
            self.assertEqual(self.recording.run(self.notify), "")
        self.worker.kill.assert_called_once_with()
        self.assertIsNone(self.recording.process)

    def test_worker_timeout_and_silence(self):
        with patch.object(self.recording, "capture", return_value=bytes(mic.RATE)):
            self.worker.communicate.side_effect = subprocess.TimeoutExpired("worker", 90)
            with self.assertRaisesRegex(mic.MicrophoneError, "reconhecimento local"):
                self.recording.run(self.notify)
            self.worker.kill.assert_called_once_with()
            self.worker.communicate.side_effect = None
            self.worker.communicate.return_value = (b"", None)
            with self.assertRaisesRegex(mic.MicrophoneError, "detectei fala"):
                self.recording.run(self.notify)
