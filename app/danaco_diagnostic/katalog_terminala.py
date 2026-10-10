"""Sprawdzenie katalogu startowego terminala (operacja eksploratora `katalog-terminala`, tylko odczyt).

Działa jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root, na serwerze, na którym ma się otworzyć terminal).
Katalog musi istnieć i być katalogiem (dowiązania są rozwijane, wynikiem jest ścieżka rzeczywista), nie może leżeć w koszu —
sprawdzane także po obiekcie, więc alias kosza (montowanie wiązane, dowiązanie) nie omija tej odmowy — a konto terminala musi
móc do niego wejść (próba `chdir` w procesie potomnym z tożsamością tego konta). Terminal startuje w zwróconej ścieżce rzeczywistej.
"""

import contextlib
import os
import pwd
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from . import eksplorator, kopiowanie
from .eksplorator import BladPliku, ZasadyKosza
from .kosz_wpisy import Korzen, znajdz_korzenie

OPERACJA = "katalog-terminala"
WZOR_KONTA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
WZOR_ZNAKOW_STERUJACYCH = re.compile(r"[\x00-\x1f\x7f]")
KOMUNIKAT_KOSZA = "Terminala nie otwiera się w koszu, bo kosz jest tylko do odczytu. Przywróć wpis albo otwórz terminal w innym katalogu."


def bez_znakow_sterujacych(sciezka: str) -> str:
    """Ścieżka ze znakiem sterującym (np. nowym wierszem) nie trafia do wiersza polecenia powłoki ani do ustawień jednostki systemd."""
    if WZOR_ZNAKOW_STERUJACYCH.search(sciezka):
        raise BladPliku("sciezka-niepoprawna", "Ścieżka katalogu zawiera znaki sterujące, więc terminal nie może w niej wystartować.")
    return sciezka


def _konto(tekst: Any) -> pwd.struct_passwd:
    if not isinstance(tekst, str) or not WZOR_KONTA.match(tekst):
        raise BladPliku("dane-niepoprawne", "Niepoprawna nazwa konta terminala.")
    try:
        return pwd.getpwnam(tekst)
    except KeyError as blad:
        raise BladPliku("konto-nieznane", f"Na serwerze nie ma konta {tekst}.") from blad


def konto_wejdzie(sciezka: str, konto: pwd.struct_passwd) -> bool:
    """Czy konto może wejść do katalogu (prawo wykonania na nim i na każdym katalogu po drodze, z grupami konta).

    Jako root: próba `chdir` w procesie potomnym, który przyjmuje tożsamość konta. Bez roota (tylko w testach) sprawdzany jest
    wyłącznie dostęp własnego konta; o cudzym koncie program bez roota nie wie nic pewnego, więc go nie blokuje."""
    if os.geteuid() != 0:
        return konto.pw_uid != os.geteuid() or os.access(sciezka, os.X_OK)
    pid = os.fork()
    if pid == 0:
        kod = 1
        with contextlib.suppress(BaseException):
            os.initgroups(konto.pw_name, konto.pw_gid)
            os.setgid(konto.pw_gid)
            os.setuid(konto.pw_uid)
            os.chdir(sciezka)
            kod = 0
        os._exit(kod)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status) == 0


def sprawdz(parametry: dict[str, Any], korzenie: list[Korzen]) -> dict[str, Any]:
    podana = bez_znakow_sterujacych(eksplorator.sciezka(parametry.get("sciezka")))
    konto = _konto(parametry.get("konto"))
    with contextlib.ExitStack() as stos:
        katalog = eksplorator.otworz_katalog(stos, podana)
        rzeczywista = bez_znakow_sterujacych(katalog.rzeczywista)
        if not konto_wejdzie(rzeczywista, konto):
            raise BladPliku("brak-dostepu", f"Konto {konto.pw_name} nie ma dostępu do katalogu {rzeczywista}. Otwórz terminal w katalogu domowym i przejdź tam przez sudo.")
        try:
            kopiowanie.poza_koszem(podana, korzenie)
            kopiowanie.poza_koszem(katalog.rzeczywista, korzenie)
            kopiowanie.poza_koszem_na_deskryptorze(katalog, None, korzenie)
        except BladPliku as blad:
            if blad.kod != "kosz-tylko-odczyt":
                raise
            raise BladPliku(blad.kod, KOMUNIKAT_KOSZA) from blad
    return {"sciezka": rzeczywista}


def wykonawca(dalej: Callable[..., dict[str, Any] | None], glowny_kosz: Path | None) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji `katalog-terminala`; pozostałe operacje eksploratora idą do `dalej`."""

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if operacja != OPERACJA:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if not isinstance(parametry, dict):
            raise BladPliku("dane-niepoprawne", "Niepoprawne parametry.")
        return sprawdz(parametry, znajdz_korzenie(glowny_kosz))

    return wykonaj
