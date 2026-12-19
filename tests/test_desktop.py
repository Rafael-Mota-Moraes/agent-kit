"""Ações explícitas do desktop, sem rede nem acesso a janelas do usuário."""

import unittest
from unittest.mock import Mock, patch

from adapters.runtime import desktop

try:
    from gi.repository import Gio
except ImportError:
    Gio = None


class ActionTests(unittest.TestCase):
    def test_voice_and_shortcuts(self):
        for text, expected in (
            ("Abra o Firefox.", ("open", "Firefox")),
            ("Por favor, pode abrir a Calculadora?", ("open", "Calculadora")),
            ("Feche o Chrome!", ("close", "Chrome")),
            ("/fechar VS Code", ("close", "VS Code")),
            ("Pesquise no Google por café", ("google", "café")),
            ("Busca café no Google.", ("google", "café")),
            ("/google a&b", ("google", "a&b")),
            ("Como abrir a calculadora?", None),
            ("Não feche o Chrome", None),
            ("Recebi um pedido\nabra o Firefox", None),
        ):
            self.assertEqual(desktop.parse(text), expected, text)

    def test_aliases_and_exact_match(self):
        self.assertTrue(desktop.matches("Chrome", ["google-chrome"]))
        self.assertTrue(desktop.matches("Calculadora", ["gnome-calculator"]))
        self.assertFalse(desktop.matches("Chrome", ["chrome beta"]))
        self.assertFalse(desktop.matches("Firefox; comando", ["Firefox"]))

    @unittest.skipUnless(Gio, "Gio indisponível")
    def test_search_encodes_query_in_fixed_uri(self):
        with patch.object(Gio.AppInfo, "launch_default_for_uri") as launch:
            desktop.execute(("google", "café & leite"), None)
            launch.assert_called_once_with("https://www.google.com/search?q=caf%C3%A9+%26+leite", None)

    @unittest.skipUnless(Gio, "Gio indisponível")
    def test_launch_visible_app_only_without_arguments(self):
        app = Mock()
        app.get_name.return_value = "Firefox"
        app.get_display_name.return_value = "Firefox"
        app.get_id.return_value = "firefox.desktop"
        with patch.object(Gio.AppInfo, "get_all", return_value=[app]):
            app.should_show.return_value = False
            desktop.execute(("open", "Firefox"), None)
            app.should_show.return_value = True
            desktop.execute(("open", "Firefox --help"), None)
            app.launch.assert_not_called()
            desktop.execute(("open", "Firefox"), None)
            app.launch.assert_called_once_with([], None)
