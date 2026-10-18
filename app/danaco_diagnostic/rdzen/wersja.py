"""Wersja kontraktu, nazwa usługi i skrót wersji programu z pliku `app/WERSJA` (zapisuje go instalator obok pakietu).

Pakiet `danaco_diagnostic` reeksportuje te nazwy w swoim `__init__.py`, bo instalator i narzędzie wydań czytają je stamtąd."""

from pathlib import Path

WERSJA_KONTRAKTU = 1
NAZWA_USLUGI = "danaco-diagnostic"
NAZWA_PLIKU_WERSJI = "WERSJA"


def plik_wersji() -> Path:
    """`app/WERSJA`: dwa katalogi nad tym podpakietem (`rdzen/` leży w pakiecie, pakiet w `app/`)."""
    return Path(__file__).resolve().parents[2] / NAZWA_PLIKU_WERSJI


def wersja_programu() -> str:
    """Krótki skrót wersji zapisany przez instalator obok pakietu; „nieznana”, gdy pliku nie ma."""
    try:
        wersja = plik_wersji().read_text(encoding="utf-8").strip()
    except OSError:
        return "nieznana"
    return wersja or "nieznana"
