"""Szczegóły zadania zaplanowanego: ostatnie przebiegi z dziennika systemd i wiersze dziennika ostatniego przebiegu.

Przebiegi składa się z wpisów menedżera systemd o jednostce (pola `MESSAGE_ID`, `INVOCATION_ID`, `JOB_RESULT`, `UNIT_RESULT`),
a nie z treści komunikatów, więc nie zależą od języka dziennika. Wiersze dziennika przechodzą przez maskowanie sekretów.
Na tym serwerze odczyt idzie w procesie usługi, na pozostałych — przez SSH poleceniem `danaco-diagnostic zadania-szczegoly`
(ten sam kod, wynik JSON).
"""

import json
import re
import shlex
import subprocess
from collections.abc import Callable
from typing import Any

from ... import jednostki, zadania
from ...kontekst import SRODOWISKO_POLECEN, BladZrodla, Kontekst, iso
from ...oczyszczanie import oczysc_tekst
from ...sasiedzi import ssh_do
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

MAKS_PRZEBIEGOW = 10
MAKS_WPISOW_MENEDZERA = 300
MAKS_WIERSZY_DZIENNIKA = 80
MAKS_DLUGOSC_WIERSZA = 400
LIMIT_ODCZYTU_S = 30.0
LIMIT_ZDALNY_S = 60.0
KOD_ODMOWY = 2
MAKS_BLAD_B = 4096
NAKLADKA = "/usr/local/sbin/danaco-diagnostic"
WZOR_WYWOLANIA = re.compile(r"^[0-9a-f]{32}$")

# Identyfikatory komunikatów menedżera systemd (`MESSAGE_ID`, stałe SD_MESSAGE_* z sd-messages.h) o jednostce:
POCZATEK = "7d4958e842da4a758f6c1cdc7b36dcc5"  # UNIT_STARTING: „Starting …”
KONIEC_ZADANIA = "39f53479d3a045ac8e11786248231fbf"  # UNIT_STARTED: „Started/Finished …” (`JOB_RESULT`)
NIEUDANY_START = "be02cf6855d2428ba40df7e9d022f03d"  # UNIT_FAILED: „Failed to start …”
SUKCES_JEDNOSTKI = "7ad2d189f7e94e70a38c781354912448"  # UNIT_SUCCESS: „… Succeeded”
WYJSCIE_PROCESU = "98e322203f7a4ed290d09fe03c09fe15"  # UNIT_PROCESS_EXIT: proces zakończył się (`EXIT_CODE`, `EXIT_STATUS`)
WYNIK_JEDNOSTKI = "d9b373ed55a64feb8242e02dbe79a49c"  # UNIT_FAILURE_RESULT: „… Failed with result …” (`UNIT_RESULT`)
KOD_PROCESU = WYJSCIE_PROCESU  # alias do fali 3 (dawna nazwa identyfikatora wyjścia procesu)
IDENTYFIKATORY_KONCA = (KONIEC_ZADANIA, NIEUDANY_START, SUKCES_JEDNOSTKI, WYNIK_JEDNOSTKI, WYJSCIE_PROCESU)


def _tekst_wpisu(wpis: dict[str, Any]) -> str:
    wiadomosc = wpis.get("MESSAGE", "")
    if isinstance(wiadomosc, list):
        return bytes(b for b in wiadomosc if isinstance(b, int) and 0 <= b < 256).decode("utf-8", errors="replace")
    return str(wiadomosc)


def _czas_wpisu(wpis: dict[str, Any]) -> float | None:
    tekst = wpis.get("__REALTIME_TIMESTAMP")
    return int(tekst) / 1e6 if isinstance(tekst, str) and tekst.isdigit() else None


def _wpisy_json(tekst: str) -> list[dict[str, Any]]:
    wpisy = []
    for wiersz in tekst.splitlines():
        try:
            wpis = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(wpis, dict):
            wpisy.append(wpis)
    return wpisy


def _opis_przebiegu(wpisy: list[dict[str, Any]]) -> str | None:
    """Przyczyna błędu z wpisów systemd: wynik jednostki oraz kod wyjścia albo sygnał procesu."""
    wynik = next((w.get("UNIT_RESULT") for w in wpisy if w.get("MESSAGE_ID") == WYNIK_JEDNOSTKI), None)
    proces = next((w for w in wpisy if w.get("MESSAGE_ID") == WYJSCIE_PROCESU), None)
    kod = sygnal = None
    if proces is not None and str(proces.get("EXIT_STATUS", "")).isdigit():
        if proces.get("EXIT_CODE") == "exited":
            kod = int(proces["EXIT_STATUS"])
        elif proces.get("EXIT_CODE") in ("killed", "dumped"):
            sygnal = int(proces["EXIT_STATUS"])
    if wynik is None and kod is None and sygnal is None:
        return None
    return zadania.opis_bledu(wynik, kod, sygnal)


def _znaczniki(wpisy: list[dict[str, Any]], identyfikatory: tuple[str, ...]) -> list[float]:
    return [c for w in wpisy if w.get("MESSAGE_ID") in identyfikatory and (c := _czas_wpisu(w)) is not None]


def _poczatek_przebiegu(wpisy: list[dict[str, Any]]) -> tuple[float | None, bool]:
    """Początek przebiegu i to, czy wpis „zadanie uruchomione” (`KONIEC_ZADANIA`) jest tylko początkiem.

    Usługa jednorazowa ma wpis „Starting” na początku i „Finished” na końcu. Usługa długa (`Type=simple`, także z `systemd-run`)
    nie ma wpisu „Starting”, a jedyny wpis o zadaniu (`Started`, `JOB_RESULT=done`) oznacza jej uruchomienie.
    """
    poczatki = _znaczniki(wpisy, (POCZATEK,))
    if poczatki:
        return min(poczatki), False
    # Wpis „Finished” usługi jednorazowej przychodzi już po wpisie o wyjściu procesu, więc to dopiero wpis wcześniejszy niż wyjście
    # jest początkiem; sam „Finished” bez początku to ogon przebiegu obciętego limitem odczytu.
    inne_konce = _znaczniki(wpisy, tuple(i for i in IDENTYFIKATORY_KONCA if i != KONIEC_ZADANIA))
    uruchomienia = [
        c for w in wpisy if w.get("MESSAGE_ID") == KONIEC_ZADANIA and w.get("JOB_RESULT") == "done"
        and (c := _czas_wpisu(w)) is not None and (not inne_konce or c <= min(inne_konce))
    ]
    if uruchomienia:
        return min(uruchomienia), True
    return None, False


def _przebieg(identyfikator: str, wpisy: list[dict[str, Any]], najnowszy_trwa: bool) -> dict[str, Any]:
    start, koniec_to_start = _poczatek_przebiegu(wpisy)
    if start is None:
        czasy = [c for w in wpisy if (c := _czas_wpisu(w)) is not None]
        start = min(czasy) if czasy else None
    konce = _znaczniki(wpisy, tuple(i for i in IDENTYFIKATORY_KONCA if not (koniec_to_start and i == KONIEC_ZADANIA)))
    nieudany = any(
        w.get("MESSAGE_ID") in (NIEUDANY_START, WYNIK_JEDNOSTKI) or (w.get("MESSAGE_ID") == KONIEC_ZADANIA and w.get("JOB_RESULT") not in (None, "done"))
        for w in wpisy
    )
    powiodl_sie = any(w.get("MESSAGE_ID") == SUKCES_JEDNOSTKI for w in wpisy) or (
        not koniec_to_start and any(w.get("MESSAGE_ID") == KONIEC_ZADANIA and w.get("JOB_RESULT") == "done" for w in wpisy)
    )
    koniec = max(konce) if konce else None
    if nieudany:
        wynik = "blad"
    elif powiodl_sie:
        wynik = "sukces"
    elif najnowszy_trwa and not konce:
        wynik = "trwa"
    else:
        wynik = "nieznany"
    return {
        "id": identyfikator, "poczatek": iso(start), "koniec": iso(koniec) if wynik != "trwa" else None,
        "czas_trwania_s": round(koniec - start, 3) if start is not None and koniec is not None and koniec >= start and wynik != "trwa" else None,
        "wynik": wynik, "opis": _opis_przebiegu(wpisy) if wynik == "blad" else None,
    }


def _grupa_ma_poczatek(wpisy: list[dict[str, Any]]) -> bool:
    return _poczatek_przebiegu(wpisy)[0] is not None or any(w.get("MESSAGE_ID") == NIEUDANY_START for w in wpisy)


def przebiegi(wpisy: list[dict[str, Any]], dziala_teraz: bool, maks: int = MAKS_PRZEBIEGOW) -> list[dict[str, Any]]:
    """Najnowsze przebiegi (od najnowszego) z wpisów menedżera systemd posortowanych dowolnie."""
    grupy: dict[str, list[dict[str, Any]]] = {}
    for wpis in wpisy:
        identyfikator = wpis.get("INVOCATION_ID")
        if isinstance(identyfikator, str) and WZOR_WYWOLANIA.fullmatch(identyfikator):
            grupy.setdefault(identyfikator, []).append(wpis)
    # Najstarsza grupa może być obcięta limitem odczytu (bez wpisu o starcie) — taka nie ma początku, więc nie jest przebiegiem.
    pelne = {i: g for i, g in grupy.items() if _grupa_ma_poczatek(g)}
    kolejnosc = sorted(pelne, key=lambda i: min(c for w in pelne[i] if (c := _czas_wpisu(w)) is not None), reverse=True)
    return [_przebieg(identyfikator, pelne[identyfikator], dziala_teraz and numer == 0) for numer, identyfikator in enumerate(kolejnosc[:maks])]


def wiersze_dziennika(wpisy: list[dict[str, Any]]) -> list[dict[str, Any]]:
    wiersze = []
    for wpis in wpisy:
        czas = _czas_wpisu(wpis)
        tekst = oczysc_tekst(_tekst_wpisu(wpis), MAKS_DLUGOSC_WIERSZA)
        if czas is None or not tekst:
            continue
        priorytet = str(wpis.get("PRIORITY", "6"))
        poziom = "blad" if priorytet.isdigit() and int(priorytet) <= 3 else ("uwaga" if priorytet == "4" else "info")
        z_systemd = wpis.get("_PID") == "1"
        wiersze.append({"czas": iso(czas), "tekst": tekst, "poziom": poziom, "zrodlo": "systemd" if z_systemd else "zadanie"})
    return wiersze[-MAKS_WIERSZY_DZIENNIKA:]


def _usluga_timera(k: Kontekst, timer: str) -> tuple[str, bool]:
    """Usługa uruchamiana przez timer i to, czy pracuje teraz; odmowa, gdy to nie jest timer tego serwera."""
    if not zadania.nazwa_timera_poprawna(timer):
        raise BladAkcji("zle-zadanie", "Nazwa zadania jest niepoprawna.")
    timery = jednostki.odczytaj_wlasciwosci(k, [timer], ("Id", "LoadState", "Unit"))
    wpis = timery.get(timer)
    if wpis is None or wpis.get("LoadState") != "loaded" or not zadania.nazwa_uslugi_poprawna(wpis.get("Unit", "")):
        raise BladAkcji("zadanie-nieznane", f"Zadania {timer} nie ma na tym serwerze.")
    usluga = wpis["Unit"]
    stan = jednostki.odczytaj_wlasciwosci(k, [usluga], ("Id", "LoadState", "ActiveState", "SubState")).get(usluga, {})
    aktywny, pod_stan = stan.get("ActiveState", ""), stan.get("SubState", "")
    return usluga, aktywny in zadania.STANY_PRACY or (aktywny == "active" and pod_stan != "exited")


def szczegoly(k: Kontekst, timer: str) -> dict[str, Any]:
    """Historia ostatnich przebiegów i wiersze dziennika ostatniego przebiegu zadania `timer`."""
    try:
        usluga, dziala = _usluga_timera(k, timer)
        kod, tekst = k.uruchom([
            "journalctl", "--no-pager", "-o", "json", "-r", "-n", str(MAKS_WPISOW_MENEDZERA), "_PID=1", f"UNIT={usluga}",
        ], LIMIT_ODCZYTU_S)
        if kod != 0:
            raise BladAkcji("blad-wykonania", "Nie udało się odczytać dziennika systemowego (journalctl).")
        lista = przebiegi(_wpisy_json(tekst), dziala)
        wiersze: list[dict[str, Any]] = []
        if lista:
            numer = lista[0]["id"]
            kod, tekst = k.uruchom([
                "journalctl", "--no-pager", "-o", "json", "-n", str(MAKS_WIERSZY_DZIENNIKA), f"_SYSTEMD_INVOCATION_ID={numer}", "+", f"INVOCATION_ID={numer}",
            ], LIMIT_ODCZYTU_S)
            if kod != 0:
                raise BladAkcji("blad-wykonania", "Nie udało się odczytać dziennika ostatniego przebiegu (journalctl).")
            wiersze = wiersze_dziennika(_wpisy_json(tekst))
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad
    return {
        "zadanie": timer, "usluga": usluga, "przebiegi": lista, "dziennik": wiersze, "dziennik_przebieg": lista[0]["id"] if lista else None,
        "pobrano": iso(k.teraz_unix()),
    }


def odmowa(kod_wyjscia: int, bledy: bytes, serwer: str) -> BladAkcji:
    """Odmowa programu na serwerze (kod 2, JSON na stderr), brak łączności SSH (255) albo inny błąd — jako `BladAkcji` dla strony.
    Używa jej też `odczyty_zarzadzania` (w fali 2 obie trafiają do wspólnego wykonawcy zdalnego)."""
    if kod_wyjscia == KOD_ODMOWY:
        try:
            dane = json.loads(bledy[:MAKS_BLAD_B])
            return BladAkcji(str(dane["kod"]), str(dane["komunikat"]))
        except (ValueError, KeyError, TypeError):
            pass
    if kod_wyjscia == 255:
        return BladAkcji("serwer-niedostepny", f"Brak połączenia SSH z serwerem {serwer}.")
    return BladAkcji("blad-wykonania", f"Odczyt zadania na serwerze {serwer} nie powiódł się.")


_odmowa = odmowa  # alias do fali 3 (dawna nazwa prywatna importowana przez `odczyty_zarzadzania`)


class ZadaniaSerwerow:
    """Odczyt szczegółów zadania na wskazanym serwerze: w procesie usługi na tym, przez SSH na pozostałych."""

    def __init__(self, ustawienia: Callable[[], Ustawienia], uruchom: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run) -> None:
        self._ustawienia = ustawienia
        self._uruchom = uruchom
        self.program_zdalny: list[str] = [NAKLADKA]

    def szczegoly(self, serwer: str, timer: str) -> dict[str, Any]:
        ustawienia = self._ustawienia()
        if serwer == ustawienia.serwer:
            return szczegoly(Kontekst(ustawienia), timer)
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is None or not sasiad.ssh or sasiad.wylaczony:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście albo jest wyłączony.")
        polecenie = ssh_do(sasiad, "sudo -n " + shlex.join([*self.program_zdalny, "zadania-szczegoly", json.dumps({"zadanie": timer})]))
        try:
            wynik = self._uruchom(polecenie, capture_output=True, timeout=LIMIT_ZDALNY_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False)
        except subprocess.TimeoutExpired as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} nie odpowiedział na czas.") from blad
        except OSError as blad:
            raise BladAkcji("serwer-niedostepny", f"Nie udało się połączyć z serwerem {serwer} przez SSH.") from blad
        if wynik.returncode != 0:
            raise odmowa(wynik.returncode, wynik.stderr, serwer)
        try:
            dane = json.loads(wynik.stdout)
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.") from blad
        if not isinstance(dane, dict) or dane.get("zadanie") != timer:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.")
        return dane
