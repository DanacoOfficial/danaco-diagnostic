"""Atrapa kont systemowych, których nie ma na maszynie testów (A10-02): ustawienia i dane próbne wpisują konta Danaco, a kod woła
`pwd.getpwnam(...)` i `grp.getgrnam(...)`, więc bez kont w `/etc/passwd` dziesiątki testów kończyły się `KeyError`.

Konta użytkowników Danaco używane w testach są trzy (`danaco-diagnostic` to nazwa programu i usługi, nie użytkownika):
- `danaco-official` — konto właściciela: instalacja, wydania, terminal, SSH właściciela, klucze logowania;
- `danaco-diagnostic-agent` — asystent panelu (`asystent.uzytkownik` w ustawieniach próbnych, `User=` jednostki miejsca Code CLI);
- `danaco-agent` — sesje agentów Claude Code (procesy `claude`, katalogi sesji).

`udawaj_brakujace_konta()` podstawia `pwd.getpwnam` i `grp.getgrnam` tak, że dla kont, których nie ma w systemie, zwracają wpis
z UID i GID bieżącego procesu i domem w podanym katalogu (pliki tworzone „dla konta” należą więc do konta testów i dają się
posprzątać), a dla pozostałych nazw działają jak dotąd. Konto istniejące w systemie nie jest zasłaniane. `pwd.getpwuid` zostaje
bez zmian: UID procesu nadal odpowiada prawdziwemu kontu testów."""

import contextlib
import grp
import os
import pwd
import tempfile
from collections.abc import Iterable
from pathlib import Path
from unittest import mock

KONTO_WLASCICIELA = "danaco-official"
KONTO_ASYSTENTA = "danaco-diagnostic-agent"
KONTO_AGENTA = "danaco-agent"
KONTA_PROBNE = (KONTO_WLASCICIELA, KONTO_ASYSTENTA, KONTO_AGENTA)
# Konto próbne asystenta: wpisują je `podstawa.ustawienia_probne` i `podstawa.polecenie_miejsca_probne`.
KONTO_PROBNE = KONTO_ASYSTENTA
POWLOKA_PROBNA = "/bin/bash"


def konto_istnieje(nazwa: str) -> bool:
    try:
        pwd.getpwnam(nazwa)
    except KeyError:
        return False
    return True


def _domyslny_dom(nazwa: str) -> Path:
    return Path(tempfile.gettempdir()) / f"dom-{nazwa}"


def _udawaj(domy: dict[str, Path]) -> contextlib.ExitStack:
    """Wpisy `pwd` i `grp` dla kont z `domy` (nazwa → katalog domowy); łatki działają do `close()` zwróconego stosu."""
    stos = contextlib.ExitStack()
    if not domy:
        return stos
    uid, gid = os.geteuid(), os.getegid()
    konta = {nazwa: pwd.struct_passwd((nazwa, "x", uid, gid, nazwa, str(dom), POWLOKA_PROBNA)) for nazwa, dom in domy.items()}
    grupy = {nazwa: grp.struct_group((nazwa, "x", gid, [])) for nazwa in domy}
    prawdziwe_getpwnam, prawdziwe_getgrnam = pwd.getpwnam, grp.getgrnam

    def getpwnam(szukana: str) -> pwd.struct_passwd:
        return konta[szukana] if szukana in konta else prawdziwe_getpwnam(szukana)

    def getgrnam(szukana: str) -> grp.struct_group:
        return grupy[szukana] if szukana in grupy else prawdziwe_getgrnam(szukana)

    stos.enter_context(mock.patch.object(pwd, "getpwnam", new=getpwnam))
    stos.enter_context(mock.patch.object(grp, "getgrnam", new=getgrnam))
    return stos


def udawaj_brakujace_konta(nazwy: Iterable[str] = KONTA_PROBNE, korzen_domow: Path | None = None) -> contextlib.ExitStack:
    """Udaje konta z `nazwy`, których nie ma w systemie; gdy wszystkie istnieją, stos jest pusty.

    Dom konta to `korzen_domow/<nazwa>` (katalog powstaje) albo, bez `korzen_domow`, `<katalog tymczasowy>/dom-<nazwa>` (bez tworzenia)."""
    domy: dict[str, Path] = {}
    for nazwa in nazwy:
        if nazwa not in domy and not konto_istnieje(nazwa):
            domy[nazwa] = korzen_domow / nazwa if korzen_domow is not None else _domyslny_dom(nazwa)
    if korzen_domow is not None:
        for dom in domy.values():
            dom.mkdir(parents=True, exist_ok=True)
    return _udawaj(domy)


def udawaj_brakujace_konto(nazwa: str = KONTO_PROBNE, dom: Path | None = None) -> contextlib.ExitStack:
    """Jedno konto z katalogiem domowym `dom` (powstaje, jeśli go podano); gdy konto istnieje, stos jest pusty."""
    if konto_istnieje(nazwa):
        return contextlib.ExitStack()
    if dom is not None:
        dom.mkdir(parents=True, exist_ok=True)
    return _udawaj({nazwa: dom if dom is not None else _domyslny_dom(nazwa)})
