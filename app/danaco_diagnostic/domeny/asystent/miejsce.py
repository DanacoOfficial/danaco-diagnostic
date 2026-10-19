"""Wiersz polecenia procesu asystenta z miejsca Code CLI (`danaco-code-cli command <projekt>/<miejsce>`).

Program, argumenty, zmienne środowiska i właściwości jednostki pochodzą z konfiguracji złożonej miejsca w `danaco-config`
(profil wzorcowy `asystent-aplikacji` z plikiem miejsca). Program diagnostyczny dokłada tylko to, co zależy od rozmowy: plik instrukcji
z okna ustawień, identyfikator sesji i katalog konfiguracji Claude Code. Instrukcja miejsca w sposobie `zastap` przychodzi jako
`--system-prompt-file`; wtedy instrukcja programu jest do niej dopisywana. Gdy polecenia miejsca nie da się pobrać, asystent nie
startuje: nie ma drugiej, zapasowej konfiguracji w programie.
"""

import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...kontekst import SRODOWISKO_POLECEN
from ...oczyszczanie import maskuj_tekst
from ...rdzen.bledy import BladAkcji

CZAS_POLECENIA_S = 20.0
MAKS_POWODU = 300
PREFIKS_BLEDU_CODE_CLI = "danaco-code-cli: "
# Kod błędu konfiguracji miejsca w zdarzeniu błędu asystenta dla strony (`zglos_blad_miejsca`); nie jest kodem statusu HTTP.
KOD_BLEDU_MIEJSCA = "konfiguracja-asystenta"
ZMIENNA_KATALOGU_KONFIGURACJI = "CLAUDE_CONFIG_DIR"
ZMIENNA_PROJEKTU = "CLAUDE_CODE_PROJECT_DIR_NAME"
# Argumenty, które dokłada program; w poleceniu miejsca oznaczałyby drugie źródło instrukcji albo sesji.
ARGUMENTY_PROGRAMU = ("--system-prompt", "--append-system-prompt", "--session-id", "--resume", "--continue")
# Instrukcja miejsca złożona w sposobie `zastap`; program wyjmuje ją z argumentów i podaje sam przed swoją instrukcją.
ARGUMENT_INSTRUKCJI_MIEJSCA = "--system-prompt-file"
# Składanie ustawia RuntimeMaxSec jako limit odpowiedzi z profilu plus ten zapas na zakończenie procesu.
ZAPAS_JEDNOSTKI_S = 30
# Wartość może zawierać spacje (np. CapabilityBoundingSet=CAP_A CAP_B), ale nie nowy wiersz.
WZOR_WLASCIWOSCI = re.compile(r"[A-Z][A-Za-z]{1,63}=[^\n]*")
WZOR_MIEJSCA = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}/[a-z0-9][a-z0-9-]{0,62}\Z")
# Czas w składni systemd (`RuntimeMaxSec=15min`, `1h 30min`, `930`): sama liczba to sekundy, jednostki jak w `systemd.time(7)`. Wartości są w mikrosekundach,
# więc suma jest dokładna (milisekundy jako ułamki sekundy dawałyby błąd zaokrąglenia).
MIKROSEKUND_W_SEKUNDZIE = 1_000_000
JEDNOSTKI_CZASU_US = {
    "us": 1, "usec": 1, "ms": 1_000, "msec": 1_000,
    "s": MIKROSEKUND_W_SEKUNDZIE, "sec": MIKROSEKUND_W_SEKUNDZIE, "second": MIKROSEKUND_W_SEKUNDZIE, "seconds": MIKROSEKUND_W_SEKUNDZIE,
    "m": 60 * MIKROSEKUND_W_SEKUNDZIE, "min": 60 * MIKROSEKUND_W_SEKUNDZIE, "minute": 60 * MIKROSEKUND_W_SEKUNDZIE, "minutes": 60 * MIKROSEKUND_W_SEKUNDZIE,
    "h": 3600 * MIKROSEKUND_W_SEKUNDZIE, "hr": 3600 * MIKROSEKUND_W_SEKUNDZIE, "hour": 3600 * MIKROSEKUND_W_SEKUNDZIE, "hours": 3600 * MIKROSEKUND_W_SEKUNDZIE,
    "d": 86400 * MIKROSEKUND_W_SEKUNDZIE, "day": 86400 * MIKROSEKUND_W_SEKUNDZIE, "days": 86400 * MIKROSEKUND_W_SEKUNDZIE,
    "w": 604800 * MIKROSEKUND_W_SEKUNDZIE, "week": 604800 * MIKROSEKUND_W_SEKUNDZIE, "weeks": 604800 * MIKROSEKUND_W_SEKUNDZIE,
}
# Jeden składnik: liczba, opcjonalne odstępy i jednostka. Składniki są czytane po kolei, każdy znak raz (bez zagnieżdżonych powtórzeń w wyrażeniu),
# więc długi albo zły zapis nie zawiesza sprawdzania. Liczba dłuższa niż 9 cyfr to błąd (limit odpowiedzi w sekundach nie potrzebuje więcej).
WZOR_SKLADNIKA_CZASU = re.compile(r"\s*(\d+)\s*([a-z]*)")
MAKS_CYFR_LICZBY_CZASU = 9
KOMUNIKAT_LIMITU_CZASU = "Limit czasu `RuntimeMaxSec` w pliku miejsca musi być liczbą sekund albo wartością z jednostką (np. `15min`)."


def sekundy_z_czasu_systemd(wartosc: str) -> int | None:
    """Liczba pełnych sekund z czasu w składni systemd; `None`, gdy zapis jest nieznany (także `infinity`, które dla limitu odpowiedzi nie ma sensu).
    Sama liczba to sekundy; przy kilku składnikach każdy musi mieć jednostkę (`1h 30min`, `1h30min`)."""
    skladniki: list[tuple[str, str]] = []
    pozycja = 0
    while (dopasowanie := WZOR_SKLADNIKA_CZASU.match(wartosc, pozycja)) is not None:
        skladniki.append((dopasowanie.group(1), dopasowanie.group(2)))
        pozycja = dopasowanie.end()
    if not skladniki or wartosc[pozycja:].strip():
        return None
    if len(skladniki) == 1 and not skladniki[0][1]:
        skladniki = [(skladniki[0][0], "s")]
    mikrosekundy = 0
    for liczba, jednostka in skladniki:
        if len(liczba) > MAKS_CYFR_LICZBY_CZASU or jednostka not in JEDNOSTKI_CZASU_US:
            return None
        mikrosekundy += int(liczba) * JEDNOSTKI_CZASU_US[jednostka]
    return mikrosekundy // MIKROSEKUND_W_SEKUNDZIE


class BladMiejsca(BladAkcji):
    """Konfiguracja miejsca jest niedostępna albo niepoprawna; `komunikat` jest dla użytkownika, `szczegol` dla dziennika.

    Kod to `KOD_BLEDU_MIEJSCA`, taki jak w zdarzeniu błędu asystenta (`zglos_blad_miejsca`); asystent przekazuje go stronie w treści zdarzenia,
    a nie jako status HTTP."""

    def __init__(self, komunikat: str, szczegol: str) -> None:
        super().__init__(KOD_BLEDU_MIEJSCA, komunikat, szczegol=szczegol)
        self.szczegol = szczegol


@dataclass(frozen=True)
class PolecenieMiejsca:
    miejsce: str
    program: str
    argumenty: tuple[str, ...]
    zmienne: tuple[tuple[str, str], ...]
    jednostka: tuple[str, ...]
    instrukcja: str | None = None

    def argument(self, nazwa: str) -> str | None:
        """Wartość flagi z argumentów (`--model x` daje `x`); `None`, gdy flagi nie ma."""
        if nazwa not in self.argumenty:
            return None
        indeks = self.argumenty.index(nazwa) + 1
        return self.argumenty[indeks] if indeks < len(self.argumenty) else None

    def wlasciwosc(self, nazwa: str) -> str | None:
        for wpis in self.jednostka:
            klucz, _, wartosc = wpis.partition("=")
            if klucz == nazwa:
                return wartosc
        return None

    @property
    def model(self) -> str | None:
        return self.argument("--model")

    @property
    def wysilek(self) -> str | None:
        return self.argument("--effort")

    @property
    def maks_krokow(self) -> int | None:
        wartosc = self.argument("--max-turns")
        return int(wartosc) if wartosc and wartosc.isdigit() else None

    @property
    def konto(self) -> str | None:
        return self.wlasciwosc("User")

    @property
    def limit_czasu_s(self) -> int | None:
        """Limit odpowiedzi pilnowany przez usługę: `RuntimeMaxSec` jednostki (także z jednostką czasu, np. `15min`) bez zapasu, który dodaje składanie."""
        wartosc = self.wlasciwosc("RuntimeMaxSec")
        sekundy = sekundy_z_czasu_systemd(wartosc) if wartosc else None
        return max(sekundy - ZAPAS_JEDNOSTKI_S, 0) if sekundy is not None else None

    @property
    def ustawienia(self) -> Path | None:
        wartosc = self.argument("--settings")
        return Path(wartosc) if wartosc else None

    @property
    def nazwa_projektu(self) -> str | None:
        return dict(self.zmienne).get(ZMIENNA_PROJEKTU)

    def zmienne_uruchomienia(self, katalog_konfiguracji: Path) -> dict[str, str]:
        """Zmienne procesu z wypełnionym katalogiem konfiguracji (w poleceniu miejsca to pole `<…>`, które ustawia uruchomienie)."""
        wynik = dict(self.zmienne)
        wynik[ZMIENNA_KATALOGU_KONFIGURACJI] = str(katalog_konfiguracji)
        return wynik


def _blad_danych(miejsce: str, opis: str) -> BladMiejsca:
    return BladMiejsca(f"Konfiguracja Code CLI asystenta (miejsce {miejsce}) jest niepoprawna: {opis}.", f"polecenie miejsca {miejsce}: {opis}")


def z_danych(dane: Any, miejsce: str) -> PolecenieMiejsca:
    """Sprawdza wynik `danaco-code-cli command` i zwraca go jako `PolecenieMiejsca`."""
    if not isinstance(dane, dict):
        raise _blad_danych(miejsce, "wynik nie jest obiektem JSON")
    program, argumenty, zmienne, jednostka = dane.get("program"), dane.get("argumenty"), dane.get("zmienne"), dane.get("jednostka")
    if not isinstance(program, str) or not os.path.isabs(program):
        raise _blad_danych(miejsce, "brak bezwzględnej ścieżki programu")
    if not isinstance(argumenty, list) or not all(isinstance(a, str) for a in argumenty):
        raise _blad_danych(miejsce, "argumenty nie są listą tekstów")
    if not isinstance(zmienne, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in zmienne.items()):
        raise _blad_danych(miejsce, "zmienne nie są słownikiem tekstów")
    if not isinstance(jednostka, list) or not all(isinstance(w, str) and WZOR_WLASCIWOSCI.fullmatch(w) for w in jednostka):
        raise _blad_danych(miejsce, "właściwości jednostki nie mają postaci Nazwa=wartość")
    sporne = sorted(set(argumenty) & set(ARGUMENTY_PROGRAMU))
    if sporne:
        raise _blad_danych(miejsce, f"argumenty {', '.join(sporne)} ustawia program diagnostyczny (instrukcją programu zarządza okno ustawień)")
    argumenty, instrukcja = _wyjmij_instrukcje(argumenty, miejsce)
    nieustawione = sorted(k for k, v in zmienne.items() if v.startswith("<") and k != ZMIENNA_KATALOGU_KONFIGURACJI)
    if nieustawione:
        raise _blad_danych(miejsce, f"zmienne bez wartości, których program nie ustawia: {', '.join(nieustawione)}")
    wynik = PolecenieMiejsca(miejsce, program, tuple(argumenty), tuple(sorted(zmienne.items())), tuple(jednostka), instrukcja)
    if not wynik.konto:
        raise _blad_danych(miejsce, "jednostka nie wskazuje konta (User=)")
    limit = wynik.wlasciwosc("RuntimeMaxSec")
    if limit is not None and sekundy_z_czasu_systemd(limit) is None:
        # Nieznany zapis dawał po cichu `None`: usługa pilnowała domyślnych 900 s, a jednostka miała inny limit, bez ostrzeżenia.
        raise BladMiejsca(KOMUNIKAT_LIMITU_CZASU, f"polecenie miejsca {miejsce}: RuntimeMaxSec={limit}")
    if not os.access(program, os.X_OK):
        raise BladMiejsca(f"Program Claude Code miejsca {miejsce} ({program}) nie istnieje albo nie jest wykonywalny.", f"polecenie miejsca {miejsce}: brak programu {program}")
    return wynik


def _wyjmij_instrukcje(argumenty: list[str], miejsce: str) -> tuple[list[str], str | None]:
    """Zdejmuje z argumentów `--system-prompt-file <ścieżka>` miejsca; plik czyta Code CLI na koncie miejsca, nie usługa."""
    if ARGUMENT_INSTRUKCJI_MIEJSCA not in argumenty:
        return argumenty, None
    if argumenty.count(ARGUMENT_INSTRUKCJI_MIEJSCA) > 1:
        raise _blad_danych(miejsce, f"argument {ARGUMENT_INSTRUKCJI_MIEJSCA} występuje więcej niż raz")
    indeks = argumenty.index(ARGUMENT_INSTRUKCJI_MIEJSCA)
    sciezka = argumenty[indeks + 1] if indeks + 1 < len(argumenty) else ""
    if not os.path.isabs(sciezka):
        raise _blad_danych(miejsce, f"argument {ARGUMENT_INSTRUKCJI_MIEJSCA} nie wskazuje bezwzględnej ścieżki pliku instrukcji")
    return argumenty[:indeks] + argumenty[indeks + 2:], sciezka


def _powod(tekst: str) -> str:
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    powod = wiersze[-1] if wiersze else "brak opisu błędu"
    return maskuj_tekst(powod.removeprefix(PREFIKS_BLEDU_CODE_CLI))[:MAKS_POWODU]


def wczytaj(code_cli: Path, miejsce: str, uruchom: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> PolecenieMiejsca:
    """Pobiera wiersz polecenia miejsca; każdy problem kończy się `BladMiejsca` z opisem dla użytkownika i dla dziennika."""
    if not WZOR_MIEJSCA.match(miejsce):
        raise _blad_danych(miejsce, "nazwa miejsca nie ma postaci projekt/miejsce")
    try:
        wynik = uruchom([str(code_cli), "command", miejsce], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                        timeout=CZAS_POLECENIA_S, env={**SRODOWISKO_POLECEN, "LC_ALL": "C.UTF-8"}, check=False)
    except FileNotFoundError as blad:
        raise BladMiejsca(f"Na tym serwerze nie ma polecenia {code_cli}, z którego asystent bierze konfigurację Code CLI.", f"brak polecenia {code_cli}") from blad
    except subprocess.TimeoutExpired as blad:
        raise BladMiejsca(f"Polecenie {code_cli} nie podało konfiguracji asystenta w ciągu {CZAS_POLECENIA_S:g} s.", f"{code_cli} polecenie {miejsce}: przekroczony czas") from blad
    except OSError as blad:
        raise BladMiejsca(f"Nie udało się uruchomić polecenia {code_cli} ({blad.strerror}).", f"{code_cli} polecenie {miejsce}: {blad}") from blad
    if wynik.returncode != 0:
        powod = _powod(wynik.stderr.decode("utf-8", errors="replace"))
        raise BladMiejsca(f"Konfiguracja Code CLI asystenta (miejsce {miejsce}) jest niedostępna na tym serwerze: {powod}",
                          f"{code_cli} polecenie {miejsce}: kod {wynik.returncode}: {powod}")
    try:
        dane = json.loads(wynik.stdout)
    except ValueError as blad:
        raise _blad_danych(miejsce, "wynik nie jest poprawnym JSON") from blad
    return z_danych(dane, miejsce)
