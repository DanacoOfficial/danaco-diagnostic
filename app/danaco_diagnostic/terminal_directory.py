# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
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
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from . import acl_posix, explorer as eksplorator, copying as kopiowanie
from .explorer import BladPliku, ZasadyKosza
from .trash_entries import Korzen, znajdz_korzenie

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


def _wykonanie_wedlug_acl(st: os.stat_result, acl: acl_posix.Acl, uid: int, grupy: set[int]) -> bool:
    """Algorytm sprawdzania POSIX ACL dla prawa wykonania: właściciel, nazwane konto (z maską), grupy (z maską), pozostali."""
    maska = acl.maska if acl.maska is not None else 7
    if st.st_uid == uid:
        return bool(acl.wlasciciel & 1)
    if uid in acl.konta:
        return bool(acl.konta[uid] & maska & 1)
    pasujace = ([acl.grupa] if st.st_gid in grupy else []) + [prawa for gid, prawa in acl.grupy.items() if gid in grupy]
    if pasujace:
        return any(prawa & maska & 1 for prawa in pasujace)
    return bool(acl.inni & 1)


def _wejdzie_wedlug_praw(sciezka: str, konto: pwd.struct_passwd) -> bool:
    """Prawo wykonania konta na każdym katalogu od korzenia do `sciezka`: bity właściciela, grupy i pozostałych albo lista POSIX ACL
    (ten sam algorytm co jądro; root zawsze)."""
    if konto.pw_uid == 0:
        return True
    grupy = set(os.getgrouplist(konto.pw_name, konto.pw_gid))
    czesci = Path(sciezka).parts
    for i in range(1, len(czesci) + 1):
        biezacy = str(Path(*czesci[:i]))
        try:
            deskryptor = os.open(biezacy, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError:
            return False
        try:
            st = os.fstat(deskryptor)
            try:
                acl = acl_posix.czytaj(deskryptor, "system.posix_acl_access")
            except (acl_posix.AclNieobslugiwane, acl_posix.AclUszkodzone, OSError):
                acl = None
        finally:
            os.close(deskryptor)
        if acl is not None:
            if not _wykonanie_wedlug_acl(st, acl, konto.pw_uid, grupy):
                return False
            continue
        if st.st_uid == konto.pw_uid:
            bit = stat.S_IXUSR
        elif st.st_gid in grupy:
            bit = stat.S_IXGRP
        else:
            bit = stat.S_IXOTH
        if not st.st_mode & bit:
            return False
    return True


def konto_wejdzie(sciezka: str, konto: pwd.struct_passwd) -> bool:
    """Czy konto może wejść do katalogu (prawo wykonania na nim i na każdym katalogu po drodze, z grupami konta).

    Jako root: próba `chdir` w procesie potomnym, który przyjmuje tożsamość konta. Usługa na koncie bez roota (`danaco-diagnostic-service`,
    od 14.10) nie zmieni tożsamości, więc ocenia prawa wykonania na każdym katalogu ścieżki według właściciela, grupy i bitów; katalogu
    z listą POSIX ACL ocenia według niej. Własne konto — `os.access`."""
    if os.geteuid() != 0:
        if konto.pw_uid == os.geteuid():
            return os.access(sciezka, os.X_OK)
        return _wejdzie_wedlug_praw(sciezka, konto)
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
