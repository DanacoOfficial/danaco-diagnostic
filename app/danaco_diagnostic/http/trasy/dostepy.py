"""Trasa ekranu „Dostępy” (`/api/dostepy`): model dostępów (pola wyboru, konsole, automaty, konta techniczne) i stan kluczy, bez kluczy prywatnych."""

from ...domeny.dostepy import akcje as akcje_dostepow
from ..rejestr_tras import Sesja, trasa
from ..zadanie import Odpowiedz, Zadanie, odpowiedz_json


@trasa("GET", "/api/dostepy", sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA)
def _dostepy_odczyt(z: Zadanie) -> Odpowiedz:
    """Ekran „Dostępy”: pola wyboru modelu dostępów, konsole, automaty, konta techniczne i stan kluczy (bez kluczy prywatnych)."""
    return odpowiedz_json({"ok": True, **akcje_dostepow.odczyt(z.usluga.ustawienia)})
