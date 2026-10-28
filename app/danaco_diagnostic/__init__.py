"""Usługa diagnostyczna serwerów Danaco: stan serwera, API HTTP, logowanie, naprawy i pliki."""

from pathlib import Path

WERSJA_KONTRAKTU = 1
NAZWA_USLUGI = "danaco-diagnostic"


def wersja_programu() -> str:
    """Krótki skrót wersji zapisany przez instalator obok pakietu (plik VERSION w katalogu app)."""
    try:
        wersja = (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "nieznana"
    return wersja or "nieznana"
