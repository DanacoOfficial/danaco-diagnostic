# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Fail2ban: odczyt więzień z zablokowanymi adresami i zdjęcie blokady jednego adresu.

Odczyt idzie przez `fail2ban-client status`; brak programu albo niedziałająca usługa to zwykły stan serwera (widok pokazuje powód),
a nie błąd. Zdjęcie blokady przechodzi przez `poza_sandbox`, tak jak inne zmiany zarządzania serwerem.
"""

import ipaddress
import re
from typing import Any

from . import outside_sandbox as poza_sandbox
from .context import BladZrodla, Kontekst, iso
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

ZDEJMIJ_BLOKADE = "zdejmij-blokade-fail2ban"
AKCJE = (ZDEJMIJ_BLOKADE,)
LIMIT_POLECENIA_S = 20.0
MAKS_WIEZIEN = 50
WZOR_WIEZIENIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
POWOD_BRAKU_PROGRAMU = "Fail2ban nie jest zainstalowany na tym serwerze."
POWOD_BRAKU_USLUGI = "Usługa Fail2ban nie działa, więc nie ma listy blokad."


def _pole(tekst: str, nazwa: str) -> str | None:
    dopasowanie = re.search(rf"^[|` -]*{re.escape(nazwa)}:\s*(.*?)\s*$", tekst, re.M)
    return dopasowanie.group(1) if dopasowanie else None


def _liczba(tekst: str, nazwa: str) -> int | None:
    wartosc = _pole(tekst, nazwa)
    return int(wartosc) if wartosc is not None and wartosc.isdigit() else None


def rozbierz_liste_wiezien(tekst: str) -> list[str]:
    lista = _pole(tekst, "Jail list")
    return [n for n in re.split(r"[,\s]+", lista or "") if WZOR_WIEZIENIA.fullmatch(n)][:MAKS_WIEZIEN]


def rozbierz_wiezienie(nazwa: str, tekst: str) -> dict[str, Any]:
    """Adresy zablokowane w więzieniu i liczniki z `fail2ban-client status <więzienie>`; niepoprawne adresy są pomijane."""
    zablokowane = []
    for kandydat in (_pole(tekst, "Banned IP list") or "").split():
        try:
            zablokowane.append(str(ipaddress.ip_address(kandydat)))
        except ValueError:
            continue
    return {
        "nazwa": nazwa, "zablokowane": zablokowane, "teraz_zablokowanych": _liczba(tekst, "Currently banned"), "lacznie_zablokowanych": _liczba(tekst, "Total banned"),
        "teraz_nieudanych": _liczba(tekst, "Currently failed"), "lacznie_nieudanych": _liczba(tekst, "Total failed"),
    }


def _niedostepny(powod: str) -> dict[str, Any]:
    return {"dostepny": False, "powod": powod, "wiezienia": []}


def odczytaj(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    """Więzienia Fail2ban z zablokowanymi adresami; gdy programu albo usługi nie ma, `dostepny` jest fałszem i podany jest powód."""
    try:
        kod, tekst = k.uruchom(["fail2ban-client", "status"], LIMIT_POLECENIA_S)
    except BladZrodla:
        return _niedostepny(POWOD_BRAKU_PROGRAMU)
    if kod != 0:
        return _niedostepny(POWOD_BRAKU_USLUGI)
    wiezienia = []
    for nazwa in rozbierz_liste_wiezien(tekst):
        try:
            kod_wiezienia, opis = k.uruchom(["fail2ban-client", "status", nazwa], LIMIT_POLECENIA_S)
        except BladZrodla:
            return _niedostepny(POWOD_BRAKU_USLUGI)
        if kod_wiezienia == 0:
            wiezienia.append(rozbierz_wiezienie(nazwa, opis))
    return {"dostepny": True, "powod": None, "wiezienia": wiezienia, "pobrano": iso(k.teraz_unix())}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"wiezienie", "adres"}:
        raise BladAkcji("zle-zadanie", "Blokadę trzeba wskazać więzieniem (wiezienie) i adresem (adres).")
    wiezienie, adres = cel["wiezienie"], cel["adres"]
    if not isinstance(wiezienie, str) or not WZOR_WIEZIENIA.fullmatch(wiezienie):
        raise BladAkcji("zle-zadanie", "Nazwa więzienia jest niepoprawna.")
    try:
        poprawny = str(ipaddress.ip_address(adres)) if isinstance(adres, str) else None
    except ValueError:
        poprawny = None
    if poprawny is None:
        raise BladAkcji("zle-zadanie", "Adres musi być pojedynczym adresem IP.")
    return {"wiezienie": wiezienie, "adres": poprawny}


def _sprawdz_blokade(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    stan = odczytaj(k)
    if not stan["dostepny"]:
        raise BladAkcji("cel-niedozwolony", stan["powod"])
    wiezienie = next((w for w in stan["wiezienia"] if w["nazwa"] == cel["wiezienie"]), None)
    if wiezienie is None or cel["adres"] not in wiezienie["zablokowane"]:
        raise BladAkcji("cel-zmienil-sie", f"Adres {cel['adres']} nie jest już zablokowany w więzieniu {cel['wiezienie']}. Odśwież stronę.")
    return wiezienie


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    _sprawdz_blokade(k, cel)
    return OpisAkcji(
        f"Zdjąć blokadę Fail2ban z adresu {cel['adres']} (więzienie {cel['wiezienie']}) na serwerze {ustawienia.serwer}?",
        ["Adres będzie mógł znowu próbować logowania. Jeśli nadal zachowuje się podejrzanie, Fail2ban zablokuje go ponownie po kolejnych nieudanych próbach."],
        "srednie", "adres, który wcześniej wyglądał na atakującego, odzyska dostęp.", "tak", "Adres można zablokować w zaporze na tej stronie albo poczekać, aż Fail2ban zablokuje go sam.",
        [("Adres", cel["adres"]), ("Więzienie", cel["wiezienie"])],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    _sprawdz_blokade(k, cel)
    kod, tekst = poza_sandbox.uruchom(k, ["fail2ban-client", "set", cel["wiezienie"], "unbanip", cel["adres"]], LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Nie udało się zdjąć blokady. System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}")
    stan = odczytaj(k)
    wiezienie = next((w for w in stan["wiezienia"] if w["nazwa"] == cel["wiezienie"]), None)
    if wiezienie is not None and cel["adres"] in wiezienie["zablokowane"]:
        raise BladAkcji("blad-wykonania", "Fail2ban przyjął polecenie, ale adres nadal jest na liście blokad.")
    return {"komunikat": f"Blokada Fail2ban z adresu {cel['adres']} została zdjęta.", "szczegoly": {"adres": cel["adres"], "wiezienie": cel["wiezienie"]}}
