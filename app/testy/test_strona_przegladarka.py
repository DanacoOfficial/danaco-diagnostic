"""Strona w prawdziwej przeglądarce: scenariusze Playwright na serwerze próbnym API (wolne, więc tylko na życzenie)."""

from pathlib import Path
from typing import Any

from danaco_diagnostic.strona import wygeneruj

from .pomoce import przegladarka
from .pomoce.przegladarka import KOD_BRAK_PRZEGLADARKI, LIMIT_SCENARIUSZY_S, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA
from .pomoce.przegladarka import uruchom_proces_scenariuszy as _uruchom_scenariusze
from .pomoce.stan_probny import porzadek_probny, stan_zbiorczy

# Dawny adres wspólnych stałych i funkcji (importują je `zrzuty_ekranu.py` i testy sprzed `pomoce/przegladarka.py`); do W15/W21.
__all__ = ["KOD_BRAK_PRZEGLADARKI", "LIMIT_SCENARIUSZY_S", "MODULY_NODE", "PRZEGLADARKI", "SZABLON", "ZMIENNA_WLACZAJACA", "TestStronyWPrzegladarce", "_uruchom_scenariusze"]


class TestStronyWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "scenariusze.cjs"

    def przygotuj_katalog(self, katalog: Path, port: int) -> dict[str, Any]:
        """Obok stanu: porządek procesów oraz strona `offline.html` ze stanem serwerów, do których nie ma połączenia."""
        stan = super().przygotuj_katalog(katalog, port)
        przegladarka.zapisz_json(katalog / "porzadek.json", porzadek_probny(self.teraz))
        (katalog / "offline.html").write_text(wygeneruj(stan_zbiorczy(["http://127.0.0.1:1"]), SZABLON), encoding="utf-8")
        return stan
