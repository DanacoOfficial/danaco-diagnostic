# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kontekst jednej próbki stanu i uruchamianie poleceń bez powłoki."""

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .log import dziennik
from .settings import Ustawienia

STREFA_WYSWIETLANIA = "Europe/Warsaw"

SRODOWISKO_POLECEN = {
    "LC_ALL": "C",
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "SYSTEMD_COLORS": "0",
    "SYSTEMD_PAGER": "",
}


class BladZrodla(Exception):
    """Źródło danych nie odpowiada; komunikat jest po polsku i nadaje się do pokazania właścicielowi."""


class BladPolecenia(BladZrodla):
    """Polecenie nie dało się uruchomić albo przekroczyło limit czasu."""


class BladLimituCzasu(BladPolecenia):
    """Polecenie uruchomiono, ale nie skończyło się w czasie (inaczej niż brak programu)."""


def _uruchom(argv: list[str], czas_s: float, strumien_bledow: int) -> tuple[int, str]:
    try:
        wynik = subprocess.run(
            argv, stdout=subprocess.PIPE, stderr=strumien_bledow, timeout=czas_s, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False,
        )
    except FileNotFoundError as blad:
        raise BladPolecenia(f"Polecenie {argv[0]} nie jest zainstalowane na tym serwerze.") from blad
    except subprocess.TimeoutExpired as blad:
        raise BladLimituCzasu(f"Polecenie {argv[0]} nie odpowiedziało w ciągu {czas_s:g} s.") from blad
    except OSError as blad:
        raise BladPolecenia(f"Nie udało się uruchomić polecenia {argv[0]} ({blad.strerror}).") from blad
    return wynik.returncode, wynik.stdout.decode("utf-8", errors="replace")


def polecenie_systemowe(argv: list[str], czas_s: float) -> tuple[int, str]:
    return _uruchom(argv, czas_s, subprocess.DEVNULL)


def polecenie_systemowe_z_bledami(argv: list[str], czas_s: float) -> tuple[int, str]:
    """Jak `polecenie_systemowe`, ale wynik zawiera też komunikaty błędów (np. `sshd -t` pisze je tylko na stderr)."""
    return _uruchom(argv, czas_s, subprocess.STDOUT)


def sesja_uznana_za_aktywna(_: Any) -> bool:
    """Bez informacji o sesjach każdą sesję Claude Code uznajemy za aktywną, czyli krytyczną (zakończenie z ostrzeżeniem)."""
    return True


@dataclass
class Kontekst:
    """Pamięć między próbkami (liczniki do różnic, bufory) zbieracze trzymają w `poprzednia`, którą usługa przekazuje do kolejnych kontekstów."""

    ustawienia: Ustawienia
    poprzednia: dict[str, Any] = field(default_factory=dict)
    teraz: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    proc: Path = Path("/proc")
    sys: Path = Path("/sys")
    korzen: Path = Path("/")
    wykonawca: Callable[[list[str], float], tuple[int, str]] = polecenie_systemowe
    tabela_procesow: list[Any] = field(default_factory=list)
    nazwy_kontenerow: dict[str, str] = field(default_factory=dict)
    pamiec_grup: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    potomne: dict[int, int] = field(default_factory=dict)
    sasiedzi: dict[str, Any] = field(default_factory=dict)
    sekcja_stron: Callable[[], dict[str, Any]] | None = None
    czy_sesja_aktywna: Callable[[Any], bool] = sesja_uznana_za_aktywna
    zapisuje_historie_alarmow: bool = True
    # Wołane po każdym zakończonym poleceniu i po każdej sekcji próbki: usługa wie dzięki temu, że wolne zbieranie nadal postępuje (watchdog systemd
    # restartuje usługę dopiero przy braku postępu, a nie przy próbce wydłużonej przez przeciążony serwer).
    postep: Callable[[], None] = lambda: None
    # Adres, z którego właściciel zlecił bieżącą akcję, i sekret tej akcji (np. nowe hasło konta); sekret nie trafia do dziennika ani do wyświetlenia.
    zrodlo_zadania: str | None = None
    sekret_zadania: str | None = field(default=None, repr=False)
    # Polecenie podpisane do drugiego serwera w trakcie akcji (`Sasiedzi.wyslij_polecenie`): serwer, treść, limit czasu → odpowiedź; brak poza akcjami.
    polecenie_sasiada: Callable[[str, dict[str, Any], float], dict[str, Any]] | None = None
    # Wykonanie innej akcji tego serwera w trakcie akcji (cofnięcie naprawy z kolejki wykonuje akcję cofającą): akcja, cel → wynik; brak poza akcjami.
    wykonaj_akcje: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None

    def pamiec[T](self, klucz: str, fabryka: Callable[[], T]) -> T:
        if klucz not in self.poprzednia:
            self.poprzednia[klucz] = fabryka()
        return self.poprzednia[klucz]

    def uruchom(self, argv: list[str], czas_s: float = 5.0) -> tuple[int, str]:
        try:
            return self.wykonawca(argv, czas_s)
        finally:
            self.postep()

    def teraz_unix(self) -> float:
        return self.teraz.timestamp()


def iso(znacznik_unix: float | None) -> str | None:
    if znacznik_unix is None:
        return None
    return datetime.fromtimestamp(znacznik_unix, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def czas_lokalny(znacznik_unix: float | None, wzor: str = "%H:%M") -> str | None:
    """Czas w strefie wyświetlania (Europe/Warsaw); gdy baza stref jest niedostępna — czas UTC z dopiskiem."""
    if znacznik_unix is None:
        return None
    try:
        return f"{datetime.fromtimestamp(znacznik_unix, ZoneInfo(STREFA_WYSWIETLANIA)):{wzor}}"
    except ZoneInfoNotFoundError:
        return f"{datetime.fromtimestamp(znacznik_unix, timezone.utc):{wzor}} UTC"


def unix_z_iso(tekst: str | None) -> float | None:
    """Odwrotność `iso`: sekundy od 1970 z czasu „RRRR-MM-DDTGG:MM:SSZ”; None dla pustej lub niepoprawnej wartości."""
    if not tekst:
        return None
    try:
        return datetime.strptime(tekst, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def liczba_z_nazwa(liczba: int, jeden: str, kilka: str, wiele: str) -> str:
    """Liczba z rzeczownikiem w poprawnej formie: „1 proces”, „3 procesy”, „5 procesów”."""
    if liczba == 1:
        forma = jeden
    elif 2 <= liczba % 10 <= 4 and not 12 <= liczba % 100 <= 14:
        forma = kilka
    else:
        forma = wiele
    return f"{liczba} {forma}"


def czas_trwania(sekundy: float) -> str:
    """Czas po polsku w skrócie, zgodnie ze stroną: „3 dni 4 godz.”, „5 min”, „40 s”."""
    sekundy = int(max(sekundy, 0))
    dni, reszta = divmod(sekundy, 86400)
    godziny, reszta = divmod(reszta, 3600)
    minuty, sekundy = divmod(reszta, 60)
    if dni:
        return f"{dni} {'dzień' if dni == 1 else 'dni'}" + (f" {godziny} godz." if godziny else "")
    if godziny:
        return f"{godziny} godz." + (f" {minuty} min" if minuty else "")
    if minuty:
        return f"{minuty} min"
    return f"{sekundy} s"


def zakoncz_zdanie(tekst: str) -> str:
    """Kropka na końcu zdania; po skrócie „godz.” druga kropka nie jest potrzebna."""
    return tekst if tekst.endswith(".") else tekst + "."


def bajty_tekst(bajty: float) -> str:
    """Rozmiar po polsku: „512 B”, „1,5 GiB” (przecinek dziesiętny)."""
    for jednostka in ("B", "KiB", "MiB", "GiB", "TiB"):
        if bajty < 1024 or jednostka == "TiB":
            return f"{bajty:.0f} B" if jednostka == "B" else f"{bajty:.1f}".replace(".", ",") + f" {jednostka}"
        bajty /= 1024
    return f"{bajty:.1f} TiB"


def zaokraglij(wartosc: float | None, miejsca: int = 1) -> float | None:
    return None if wartosc is None else round(wartosc, miejsca)


def niedostepne(powod: str, z_lista: bool = False) -> dict[str, Any]:
    """Sekcja stanu, której źródło zawiodło (README, „Stan serwera”)."""
    wynik: dict[str, Any] = {"dostepne": False, "powod": powod}
    if z_lista:
        wynik["lista"] = []
    return wynik


def bezpiecznie(zrodlo: str, powod: str, funkcja: Callable[[], Any], z_lista: bool = False) -> Any:
    """Wynik zbieracza albo sekcja `niedostepne`, żeby błąd jednego zbieracza nie przerywał próbki."""
    try:
        return funkcja()
    except BladZrodla as blad:
        dziennik.blad_zrodla(zrodlo, blad)
        return niedostepne(str(blad), z_lista)
    except Exception as blad:  # noqa: BLE001 — każdy inny błąd źródła też kończy się sekcją „niedostępne”
        dziennik.blad_zrodla(zrodlo, blad)
        return niedostepne(powod, z_lista)
