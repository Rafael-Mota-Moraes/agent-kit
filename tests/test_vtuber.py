"""Perfil local e animação com imagens e áudio sintéticos."""

from array import array
import io
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from adapters.runtime import avatar

try:
    from adapters.runtime import vtuber
except (ImportError, ValueError):
    vtuber = None


class ProfileTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / ".vtuber/profile.json"

    def test_no_file_until_activation_and_private_roundtrip(self):
        profile = avatar.Profile.load(self.path)
        self.assertFalse(self.path.exists())
        self.assertFalse(profile.enabled or profile.automatic or profile.idle or profile.talking)
        profile = avatar.Profile(True, 200, (-350, 180), True, b"idle", b"talking")
        profile.save(self.path)
        self.assertEqual(avatar.Profile.load(self.path), profile)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(set(json.loads(self.path.read_text())),
                         {"enabled", "automatic", "size", "position", "idle", "talking"})

    def test_invalid_profile_and_interrupted_write(self):
        avatar.Profile().save(self.path)
        with patch.object(avatar.os, "replace", side_effect=OSError):
            with self.assertRaises(OSError):
                avatar.Profile(enabled=True).save(self.path)
        self.assertFalse(avatar.Profile.load(self.path).enabled)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        for content in ({"size": 15}, {"size": 200, "position": ["x", 12]}, {"size": 200, "idle": "!"}):
            self.path.write_text(json.dumps(content))
            with self.assertRaises(ValueError):
                avatar.Profile.load(self.path)

    def test_position_is_clamped_to_available_monitor(self):
        area = SimpleNamespace(x=-1200, y=32, width=1200, height=700)
        profile = avatar.Profile(size=200)
        self.assertEqual(profile.place(area), (-224, 508))
        profile.position = (850, -60)
        self.assertEqual(profile.place(area), (-200, 32))

    @unittest.skipIf(vtuber is None, "GTK ou Cairo indisponível")
    def test_import_png_keeps_pixels_without_source_metadata(self):
        GdkPixbuf = vtuber.GdkPixbuf
        png = self.path.parent.parent / "nome-particular.png"
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 1200, 600)
        pixbuf.fill(0x945ACFFF)
        pixbuf.savev(str(png), "png", ["tEXt::Author"], ["meu-nome"])
        self.assertIn(b"meu-nome", png.read_bytes())
        data = vtuber.import_png(png)
        self.assertNotIn(b"meu-nome", data)
        self.assertNotIn(png.name.encode(), data)
        self.assertEqual(vtuber.decode(data).get_width(), 960)
        self.assertEqual(vtuber.decode(data).get_height(), 480)
        png.write_bytes(b"<svg/>")
        with self.assertRaises(ValueError):
            vtuber.import_png(png)


@unittest.skipIf(vtuber is None, "GTK ou Cairo indisponível")
class FloatingMicTests(unittest.TestCase):
    def setUp(self):
        self.overlay = Mock()
        self.chat = self.overlay.owner.chat
        self.chat.job = None
        self.chat.recording.finish.is_set.return_value = False
        self.chat.text.return_value = ""
        self.chat.is_active.return_value = False

    def test_send_voice_without_opening_chat(self):
        vtuber.Overlay.update_controls(self.overlay)
        self.overlay.send.set_visible.assert_called_with(True)
        self.overlay.discard.set_visible.assert_called_with(True)
        self.overlay.mic.set_visible.assert_called_with(False)
        vtuber.Overlay.send_voice(self.overlay)
        self.chat.submit.assert_called_once_with()
        self.overlay.show_chat.assert_not_called()

    def test_hidden_draft_requires_review(self):
        self.chat.text.return_value = "Rascunho"
        vtuber.Overlay.update_controls(self.overlay)
        self.overlay.send.set_visible.assert_called_with(False)
        self.overlay.review.set_visible.assert_called_with(True)
        vtuber.Overlay.send_voice(self.overlay)
        self.chat.toggle_mic.assert_called_once_with()
        self.overlay.show_chat.assert_called_once_with()
        self.chat.submit.assert_not_called()

    def test_transcription_reply_and_return_to_idle(self):
        self.chat.recording.finish.is_set.return_value = True
        vtuber.Overlay.update_controls(self.overlay)
        self.overlay.spinner.set_visible.assert_called_with(True)
        self.overlay.discard.set_visible.assert_called_with(True)
        self.chat.recording = None
        self.chat.job = object()
        vtuber.Overlay.update_controls(self.overlay)
        self.overlay.mic.set_visible.assert_called_with(False)
        self.overlay.discard.set_visible.assert_called_with(False)
        self.chat.job = None
        vtuber.Overlay.update_controls(self.overlay, unread=True)
        self.overlay.mic.set_visible.assert_called_with(True)
        self.overlay.message.set_visible.assert_called_with(True)
        vtuber.Overlay.send_voice(self.overlay)
        self.chat.submit.assert_not_called()


class MeterTests(unittest.TestCase):
    @patch.object(avatar, "monotonic")
    def test_pcm_is_unchanged_and_mouth_closes_in_silence(self, clock):
        clock.return_value = 1
        meter = avatar.Meter()
        output = io.BytesIO()
        pcm = array("h", [6000] * 960 + [0] * 960).tobytes()
        meter.write(output, pcm, 24000)
        self.assertEqual(output.getvalue(), pcm)
        self.assertEqual(meter.current(), 1)
        clock.return_value = 1.05
        self.assertEqual(meter.current(), 0)

    def test_local_bridge_forwards_every_byte_and_closes_player(self):
        meter = avatar.Meter()
        pcm = array("h", [2400] * 20000).tobytes()
        result = bytearray()
        output = SimpleNamespace(write=result.extend, close=lambda: result.extend(b"end"))
        with meter.bridge(output) as source:
            source.write(pcm)
        self.assertEqual(bytes(result), pcm + b"end")
        self.assertGreater(meter.current(), 0)
