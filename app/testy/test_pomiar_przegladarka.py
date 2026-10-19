"""Skrypt pomiaru czasu na stronie w prawdziwej przeglądarce: scenariusze Playwright (wolne, więc tylko na życzenie)."""

import tempfile
import unittest
from pathlib import Path

from .pomoce import przegladarka

SKRYPT_POMIARU = przegladarka.KATALOG_APLIKACJI / "pomiar" / "o.js"
SCENARIUSZE = przegladarka.KATALOG_TESTOW / "pomiar" / "scenariusze.cjs"


class TestPomiaruWPrzegladarce(unittest.TestCase):
    def test_scenariusze_w_chromium(self) -> None:
        wezel, srodowisko = przegladarka.wymagaj_przegladarki(self)
        with tempfile.TemporaryDirectory() as tmp:
            kod, wyjscie = przegladarka.uruchom_proces_scenariuszy([wezel, str(SCENARIUSZE), str(SKRYPT_POMIARU)], srodowisko, Path(tmp))
        if kod == przegladarka.KOD_BRAK_PRZEGLADARKI:
            przegladarka.pomin_bez_chromium(self)
        self.assertEqual(kod, 0, wyjscie)
