"""Samoczynna aktualizacja strony w prawdziwej przeglądarce: przeładowanie po nowym wydaniu, czynności bez przerwania, powrót na pierwszy plan, service worker i powiadomienia."""

from pathlib import Path
from typing import Any

from danaco_diagnostic.strona import wygeneruj

from .pomoce import przegladarka
from .pomoce.stan_probny import porzadek_probny


class TestAktualizacjiWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "aktualizacja.cjs"

    def przygotuj_katalog(self, katalog: Path, port: int) -> dict[str, Any]:
        """Obok stanu: porządek procesów oraz dwie strony z różnymi wersjami wydania (`zywa-a.html`, `zywa-b.html`)."""
        stan = super().przygotuj_katalog(katalog, port)
        przegladarka.zapisz_json(katalog / "porzadek.json", porzadek_probny(self.teraz))
        for plik, wydanie in (("zywa-a.html", "wydanie-a"), ("zywa-b.html", "wydanie-b")):
            (katalog / plik).write_text(wygeneruj(stan, przegladarka.SZABLON, wydanie), encoding="utf-8")
        return stan
