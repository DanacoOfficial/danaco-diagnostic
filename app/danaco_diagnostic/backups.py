# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kopie zapasowe Veeam (agent kopii OVH): zadania z harmonogramem, ostatnie sesje kopii i czas ostatniej udanej kopii.

`veeamconfig` odpowiada kilka sekund, więc dane odświeża osobny wątek co `CO_ILE_S`, a próbka bierze ostatni wynik.
Czasy w wyjściu veeamconfig są czasem lokalnym serwera („2026-10-06 22:00”). Przy nieudanej sesji wynik zawiera
ostatni wiersz błędu z jej dziennika (np. „Snapshot overflow”). Wynik zawiera też restore points (`backup list`
i `point list`, tylko odczyt), z których strona montuje podgląd w module punkty_kopii. veeamconfig łączy się z gniazdem
/var/tmp/veeam/socket, którego usługa nie widzi (PrivateTmp), więc polecenia idą przez `systemd-run --pipe`.
Moduł tylko czyta: nie uruchamia kopii i niczego nie zmienia w agencie. Starsze sesje i dziennik wybranej sesji strona pobiera
na żądanie (`odczytaj_sesje`, `odczytaj_dziennik_sesji`), żeby nie powiększać stanu serwera.
"""

import re
import shutil
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from . import schedule as harmonogram
from .log import dziennik
from .context import SRODOWISKO_POLECEN, BladZrodla, Kontekst, iso
from .cleanup import oczysc_tekst
from .authentication import BladAkcji

CO_ILE_S = 600
LIMIT_POLECENIA_S = 30.0
MAKS_SESJI = 10
DOMYSLNA_LICZBA_SESJI = 25
MAKS_LICZBA_SESJI = 100
MAKS_PRZESUNIECIE_SESJI = 100000
MAKS_WIERSZY_DZIENNIKA = 300
MAKS_DLUGOSC_WIERSZA_DZIENNIKA = 600
POZIOMY_PROBLEMOW = ("error", "warning")
# Agent Veeam zapisuje ostrzeżenia jako „[warn]”; strona zna jedną nazwę poziomu.
NAZWY_POZIOMOW = {"warn": "warning"}
PROGRAM = "veeamconfig"
ODSTEP_KOLUMN = re.compile(r"\s{2,}")
WIERSZ_BLEDU = re.compile(r"\[error\]\s+(.*)$")
WIERSZ_DZIENNIKA = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (\S+) \[(\w+)\]\s*(.*)$")
RETENCJA_DNI = re.compile(r"Max days:\s*(\d+)")
IDENTYFIKATOR = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
# Kolumna „Job name” punktów i kopii ma postać „nazwa zadania - nazwa komputera”.
ROZDZIELACZ_ZADANIA = " - "
# Wiersze dziennika sesji, które tylko podsumowują błąd i nie mówią, co się stało.
BLEDY_OGOLNE = ("Failed to perform backup", "Processing finished with errors")

Wykonawca = Callable[[list[str], float], tuple[int, str]]
POZA_SANDBOX = ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec", "-E", "LC_ALL=C")


class StanKopii:
    def __init__(self) -> None:
        self.blokada = threading.Lock()
        self.wynik: dict[str, Any] | None = None
        self.zmierzono = 0.0
        self.watek: threading.Thread | None = None


def _tabela(tekst: str) -> list[dict[str, str]]:
    """Tabela veeamconfig: wiersz nagłówka i wiersze danych z kolumnami rozdzielonymi co najmniej dwiema spacjami."""
    wiersze = [w for w in tekst.splitlines() if w.strip() and not w.startswith("Total amount")]
    if not wiersze:
        return []
    naglowek = ODSTEP_KOLUMN.split(wiersze[0].strip())
    return [_wiersz(naglowek, ODSTEP_KOLUMN.split(w.strip())) for w in wiersze[1:]]


def _wiersz(naglowek: list[str], wartosci: list[str]) -> dict[str, str]:
    """Brakujące kolumny są puste, a nadmiarowe (podwójna spacja w treści, np. w błędzie) wracają do ostatniej kolumny."""
    if len(wartosci) > len(naglowek):
        wartosci = wartosci[: len(naglowek) - 1] + ["  ".join(wartosci[len(naglowek) - 1:])]
    return dict(zip(naglowek, wartosci + [""] * (len(naglowek) - len(wartosci)), strict=True))


def _czas(tekst: str | None) -> str | None:
    if not tekst:
        return None
    try:
        return iso(datetime.strptime(tekst.strip(), "%Y-%m-%d %H:%M").timestamp())
    except ValueError:
        return None


def _harmonogram(tekst: str) -> tuple[str | None, bool | None]:
    """„Every day / At: 22:00 / Run automatically: enabled” → („codziennie o 22:00”, True)."""
    godzina = re.search(r"At:\s*(\d{1,2}:\d{2})", tekst)
    dni = "codziennie" if re.search(r"Every day", tekst) else ("w wybrane dni" if re.search(r"Days?:", tekst) else None)
    automatycznie = re.search(r"Run automatically:\s*(\w+)", tekst)
    opis = " o ".join(x for x in (dni, godzina.group(1) if godzina else None) if x) or None
    if dni == "codziennie" and godzina:
        # Godzina z agenta jest czasem serwera (UTC), a sesje i alarmy strona pokazuje po polsku: bez przeliczenia „o 22:00” nie zgadzało się z sesją „dziś 00:00”.
        opis = harmonogram.opisz_kalendarz(f"*-*-* {int(godzina.group(1).split(':')[0]):02d}:{godzina.group(1).split(':')[1]}:00", harmonogram.strefa_serwera_z_plikow(), datetime.now(timezone.utc))
    return opis, (automatycznie.group(1).lower() == "enabled") if automatycznie else None


def _sesje(tekst: str) -> list[dict[str, Any]]:
    """Sesje z tabeli `session list`, od najnowszej; `blad` uzupełnia dopiero odczyt dziennika."""
    sesje = []
    for wiersz in _tabela(tekst):
        stan = (wiersz.get("State") or "").strip()
        sesje.append({
            "id": wiersz.get("ID"), "zadanie": wiersz.get("Job name"), "rodzaj": wiersz.get("Type"), "stan": stan.lower() or None,
            "rozpoczeto": _czas(wiersz.get("Started at")), "zakonczono": _czas(wiersz.get("Finished at")), "blad": None,
        })
    sesje.sort(key=lambda s: s["rozpoczeto"] or "", reverse=True)
    return sesje


def _blad_sesji(wykonaj: Wykonawca, identyfikator: str) -> str | None:
    kod, tekst = wykonaj(["veeamconfig", "session", "log", "--id", identyfikator], LIMIT_POLECENIA_S)
    if kod != 0:
        return None
    bledy = [m.group(1).strip() for w in tekst.splitlines() if (m := WIERSZ_BLEDU.search(w))]
    konkretne = [b for b in bledy if not b.startswith(BLEDY_OGOLNE)]
    return (konkretne or bledy or [None])[-1]


def identyfikator(tekst: str | None) -> str | None:
    """ID z nawiasami klamrowymi („{f90b2d6b-…}”) jako sam identyfikator; cokolwiek innego to brak."""
    dopasowanie = IDENTYFIKATOR.search(tekst or "")
    return dopasowanie.group(0).lower() if dopasowanie else None


def _retencja_dni(wykonaj: Wykonawca, nazwa: str) -> int | None:
    kod, tekst = wykonaj(["veeamconfig", "job", "info", "--name", nazwa], LIMIT_POLECENIA_S)
    dopasowanie = RETENCJA_DNI.search(tekst) if kod == 0 else None
    return int(dopasowanie.group(1)) if dopasowanie else None


def punkty_przywracania(wykonaj: Wykonawca) -> list[dict[str, Any]] | None:
    """Restore points wszystkich kopii, od najnowszego; `None`, gdy nie udało się odczytać listy kopii."""
    kod, tekst = wykonaj(["veeamconfig", "backup", "list"], LIMIT_POLECENIA_S)
    if kod != 0:
        return None
    punkty: list[dict[str, Any]] = []
    for kopia in _tabela(tekst):
        id_kopii = identyfikator(kopia.get("Backup ID"))
        if id_kopii is None:
            continue
        kod, lista = wykonaj(["veeamconfig", "point", "list", "--backupId", id_kopii], LIMIT_POLECENIA_S)
        if kod != 0:
            return None
        for wiersz in _tabela(lista):
            id_punktu = identyfikator(wiersz.get("OIB ID"))
            utworzono = _czas(wiersz.get("Created at"))
            if id_punktu is None or utworzono is None:
                continue
            zadanie = (wiersz.get("Job name") or "").rsplit(ROZDZIELACZ_ZADANIA, 1)[0] or None
            punkty.append({
                "id": id_punktu, "kopia": id_kopii, "zadanie": zadanie, "utworzono": utworzono,
                "rodzaj": (wiersz.get("Type") or "").strip().lower() or None, "uszkodzony": (wiersz.get("Is corrupt") or "").strip().lower() == "true",
            })
    punkty.sort(key=lambda p: p["utworzono"], reverse=True)
    return punkty


def zmierz(wykonaj_poza_sandboxem: Wykonawca) -> dict[str, Any]:
    def wykonaj(argv: list[str], czas_s: float) -> tuple[int, str]:
        return wykonaj_poza_sandboxem([*POZA_SANDBOX, *argv], czas_s)

    kod, tekst = wykonaj(["veeamconfig", "job", "list"], LIMIT_POLECENIA_S)
    if kod != 0:
        return {"dostepne": False, "powod": "Agent kopii Veeam nie odpowiada (veeamconfig job list)."}
    zadania = []
    for wiersz in _tabela(tekst):
        nazwa = wiersz.get("Name")
        if not nazwa:
            continue
        kod, harmonogram = wykonaj(["veeamconfig", "schedule", "show", "--jobName", nazwa], LIMIT_POLECENIA_S)
        opis, automatycznie = _harmonogram(harmonogram) if kod == 0 else (None, None)
        zadania.append({"nazwa": nazwa, "harmonogram": opis, "automatycznie": automatycznie, "retencja_dni": _retencja_dni(wykonaj, nazwa)})
    kod, tekst = wykonaj(["veeamconfig", "session", "list"], LIMIT_POLECENIA_S)
    sesje = _sesje(tekst) if kod == 0 else []
    # Ostatnia udana kopia liczona ze wszystkich sesji kopii (typ Backup), zanim lista zostanie przycięta do pokazania.
    udane = [s for s in sesje if s["stan"] in ("success", "warning") and s["zakonczono"] and (s["rodzaj"] or "").lower() == "backup"]
    sesje = sesje[:MAKS_SESJI]
    for sesja in sesje:
        if sesja["stan"] == "failed" and sesja["id"]:
            sesja["blad"] = _blad_sesji(wykonaj, sesja["id"])
            break  # błąd czytany tylko dla najnowszej nieudanej sesji
    punkty = punkty_przywracania(wykonaj)
    return {
        "dostepne": True, "zadania": zadania, "sesje": sesje,
        "ostatnia_udana": udane[0]["zakonczono"] if udane else None,
        "punkty": punkty or [], "punkty_odczytane": punkty is not None,
    }


def liczba_z_parametru(parametry: dict[str, Any], nazwa: str, domyslna: int, minimum: int, maksimum: int) -> int:
    """Liczba całkowita z parametrów odczytu; poza zakresem albo inny typ to odmowa."""
    wartosc = parametry.get(nazwa, domyslna)
    if isinstance(wartosc, bool) or not isinstance(wartosc, int) or not minimum <= wartosc <= maksimum:
        raise BladAkcji("zle-zadanie", f"Parametr {nazwa} musi być liczbą całkowitą od {minimum} do {maksimum}.")
    return wartosc


def _wykonawca_odczytu(k: Kontekst) -> Wykonawca:
    if shutil.which(PROGRAM, path=SRODOWISKO_POLECEN["PATH"]) is None:
        raise BladZrodla("Na tym serwerze nie ma agenta kopii Veeam.")

    def wykonaj(argv: list[str], czas_s: float) -> tuple[int, str]:
        return k.wykonawca([*POZA_SANDBOX, *argv], czas_s)

    return wykonaj


def _lista_sesji(wykonaj: Wykonawca) -> list[dict[str, Any]]:
    kod, tekst = wykonaj(["veeamconfig", "session", "list"], LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladZrodla("Agent kopii Veeam nie podał listy sesji.")
    return _sesje(tekst)


def odczytaj_sesje(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Sesje kopii od najnowszej, jedna strona: `przesuniecie` (ile pominąć) i `ilosc`. Tylko odczyt."""
    p = parametry or {}
    przesuniecie = liczba_z_parametru(p, "przesuniecie", 0, 0, MAKS_PRZESUNIECIE_SESJI)
    ilosc = liczba_z_parametru(p, "ilosc", DOMYSLNA_LICZBA_SESJI, 1, MAKS_LICZBA_SESJI)
    sesje = _lista_sesji(_wykonawca_odczytu(k))
    return {"sesje": sesje[przesuniecie:przesuniecie + ilosc], "razem": len(sesje), "przesuniecie": przesuniecie, "ilosc": ilosc, "pobrano": iso(time.time())}


def _wiersz_dziennika_sesji(wiersz: str) -> dict[str, Any]:
    dopasowanie = WIERSZ_DZIENNIKA.match(wiersz.strip())
    if dopasowanie is None:
        return {"czas": None, "poziom": None, "tekst": oczysc_tekst(wiersz, MAKS_DLUGOSC_WIERSZA_DZIENNIKA)}
    czas, strefa, poziom, tresc = dopasowanie.groups()
    return {"czas": f"{czas} {strefa}", "poziom": NAZWY_POZIOMOW.get(poziom.lower(), poziom.lower()), "tekst": oczysc_tekst(tresc, MAKS_DLUGOSC_WIERSZA_DZIENNIKA)}


def odczytaj_dziennik_sesji(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Dziennik jednej sesji kopii (`id` z listy sesji). Z `tylko_problemy` zostają błędy i ostrzeżenia; wynik ma ostatnie
    `MAKS_WIERSZY_DZIENNIKA` wierszy. Tylko odczyt."""
    p = parametry or {}
    zadany = identyfikator(p.get("id") if isinstance(p.get("id"), str) else None)
    if zadany is None:
        raise BladAkcji("zle-zadanie", "Sesję trzeba wskazać identyfikatorem (id).")
    if not isinstance(p.get("tylko_problemy", False), bool):
        raise BladAkcji("zle-zadanie", "Parametr tylko_problemy musi być prawdą albo fałszem.")
    wykonaj = _wykonawca_odczytu(k)
    sesja = next((s for s in _lista_sesji(wykonaj) if identyfikator(s["id"]) == zadany), None)
    if sesja is None:
        raise BladAkcji("cel-zmienil-sie", "Tej sesji nie ma już na liście agenta kopii. Odśwież stronę.")
    kod, tekst = wykonaj(["veeamconfig", "session", "log", "--id", str(sesja["id"])], LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladZrodla("Agent kopii Veeam nie podał dziennika tej sesji.")
    wiersze = [_wiersz_dziennika_sesji(w) for w in tekst.splitlines() if w.strip()]
    if p.get("tylko_problemy") is True:
        wiersze = [w for w in wiersze if w["poziom"] in POZIOMY_PROBLEMOW]
    return {"id": zadany, "wiersze": wiersze[-MAKS_WIERSZY_DZIENNIKA:], "razem": len(wiersze), "pobrano": iso(time.time())}


def _odswiez(stan: StanKopii, wykonaj: Wykonawca) -> None:
    try:
        wynik = zmierz(wykonaj)
    except BladZrodla as blad:
        dziennik.blad_zrodla("kopie", blad)
        wynik = {"dostepne": False, "powod": str(blad)}
    with stan.blokada:
        stan.wynik = {**wynik, "zmierzono": iso(time.time())}
        stan.zmierzono = time.monotonic()


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Ostatni wynik; bez agenta Veeam sekcja mówi tylko, że kopii nie ma czym sprawdzić."""
    if shutil.which(PROGRAM, path=SRODOWISKO_POLECEN["PATH"]) is None:
        return {"dostepne": False, "brak_agenta": True, "powod": "Na tym serwerze nie ma agenta kopii Veeam."}
    stan = k.pamiec("kopie", StanKopii)
    with stan.blokada:
        trzeba = stan.wynik is None or time.monotonic() - stan.zmierzono >= CO_ILE_S
        pracuje = stan.watek is not None and stan.watek.is_alive()
        if trzeba and not pracuje:
            stan.watek = threading.Thread(target=_odswiez, args=(stan, k.wykonawca), name="kopie", daemon=True)
            stan.watek.start()
        wynik = dict(stan.wynik) if stan.wynik is not None else None
    return wynik if wynik is not None else {"dostepne": True, "zadania": [], "sesje": [], "ostatnia_udana": None, "punkty": [], "punkty_odczytane": False, "wczytywanie": True, "zmierzono": None}
