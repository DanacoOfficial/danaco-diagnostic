"""Usługa diagnostyczna serwerów Danaco: stan serwera, API HTTP i naprawy z hasłem właściciela."""

from pathlib import Path

WERSJA_KONTRAKTU = 1
NAZWA_USLUGI = "danaco-diagnostyka"


def wersja_programu() -> str:
    """Krótki skrót wersji zapisany przez instalator obok pakietu (plik WERSJA w katalogu app)."""
    try:
        wersja = (Path(__file__).resolve().parent.parent / "WERSJA").read_text(encoding="utf-8").strip()
    except OSError:
        return "nieznana"
    return wersja or "nieznana"
