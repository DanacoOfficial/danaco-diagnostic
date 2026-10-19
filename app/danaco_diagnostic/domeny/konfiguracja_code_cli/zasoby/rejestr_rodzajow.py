"""Rejestr rodzajów zasobów, których zmianę buduje moduł spoza konfiguracji Code CLI (dziś rodzaj `dostepy`).

Potok zapisu (`potok`) buduje zmiany rodzajów obsługiwanych w tej domenie (instrukcje, narzędzia, polityka serwera, podagenci, zmienne Danaco, nowe
miejsce, limity, reguły hooków, konta modelu) własnymi edytorami. Rodzaj obsługiwany przez moduł innej domeny, który sam korzysta z potoku, rejestruje się
tu przy składaniu usługi: `zarejestruj("dostepy", modul)`, a potok pyta `modul_rodzaju`. Dzięki temu potok nie importuje modułu, który importuje potok
(dawny cykl `config_zasoby` ↔ `dostepy_akcje`). Moduł rejestrowany ma funkcję `zbuduj_zmiane(k, u, zadanie)`, która zwraca `zakres.Zmiana`.
"""

from types import ModuleType
from typing import Any

_MODULY: dict[str, ModuleType] = {}


def zarejestruj(rodzaj: str, modul: ModuleType) -> None:
    """Rejestruje moduł budujący zmiany rodzaju `rodzaj`; kolejna rejestracja tego rodzaju zastępuje poprzednią."""
    if not callable(getattr(modul, "zbuduj_zmiane", None)):
        raise TypeError(f"Moduł rodzaju „{rodzaj}” musi mieć funkcję zbuduj_zmiane(k, u, zadanie).")
    _MODULY[rodzaj] = modul


def wyrejestruj(rodzaj: str) -> None:
    """Usuwa rejestrację rodzaju (nic nie robi, gdy rodzaju nie zarejestrowano); używane przy składaniu usługi próbnej w testach."""
    _MODULY.pop(rodzaj, None)


def modul_rodzaju(rodzaj: Any) -> ModuleType | None:
    """Moduł zarejestrowany dla rodzaju albo `None` (także dla wartości, która nie jest tekstem, bo rodzaj pochodzi z żądania)."""
    return _MODULY.get(rodzaj) if isinstance(rodzaj, str) else None
