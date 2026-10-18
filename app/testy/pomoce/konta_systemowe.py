"""Atrapa konta systemowego, którego nie ma na maszynie testów (A10-02): ustawienia próbne wpisują konto `admin`, a kod woła
`pwd.getpwnam(...)`, więc bez konta w `/etc/passwd` dziesiątki testów kończyły się `KeyError`.

`udawaj_brakujace_konto(nazwa, dom)` podstawia `pwd.getpwnam` i `grp.getgrnam` tak, że dla `nazwa` zwracają wpis z UID i GID
bieżącego procesu i domem `dom` (pliki tworzone „dla konta” należą więc do konta testów i dają się posprzątać), a dla pozostałych
nazw działają jak dotąd. Konto istniejące w systemie nie jest zasłaniane. `pwd.getpwuid` zostaje bez zmian: UID procesu nadal
odpowiada prawdziwemu kontu testów."""

import contextlib
import grp
import os
import pwd
import tempfile
from pathlib import Path
from unittest import mock

KONTO_PROBNE = "admin"
POWLOKA_PROBNA = "/bin/bash"


def konto_istnieje(nazwa: str) -> bool:
    try:
        pwd.getpwnam(nazwa)
    except KeyError:
        return False
    return True


def udawaj_brakujace_konto(nazwa: str = KONTO_PROBNE, dom: Path | None = None) -> contextlib.ExitStack:
    """Łatki aktywne do `close()` stosu (albo wyjścia z `with`); gdy konto istnieje, stos jest pusty. Katalog `dom` powstaje, jeśli go podano."""
    stos = contextlib.ExitStack()
    if konto_istnieje(nazwa):
        return stos
    if dom is None:
        dom = Path(tempfile.gettempdir()) / f"dom-{nazwa}"
    else:
        dom.mkdir(parents=True, exist_ok=True)
    uid, gid = os.geteuid(), os.getegid()
    wpis = pwd.struct_passwd((nazwa, "x", uid, gid, nazwa, str(dom), POWLOKA_PROBNA))
    grupa = grp.struct_group((nazwa, "x", gid, []))
    prawdziwe_getpwnam, prawdziwe_getgrnam = pwd.getpwnam, grp.getgrnam

    def getpwnam(szukana: str) -> pwd.struct_passwd:
        return wpis if szukana == nazwa else prawdziwe_getpwnam(szukana)

    def getgrnam(szukana: str) -> grp.struct_group:
        return grupa if szukana == nazwa else prawdziwe_getgrnam(szukana)

    stos.enter_context(mock.patch.object(pwd, "getpwnam", side_effect=getpwnam))
    stos.enter_context(mock.patch.object(grp, "getgrnam", side_effect=getgrnam))
    return stos
