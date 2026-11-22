# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kopia próbna całego repozytorium konfiguracji do sprawdzania zmian spoza katalogu jednego miejsca (instrukcje, bloki, polityka serwera, nowe miejsce).

Kopia to katalog tymczasowy z dowiązaniami do wszystkich katalogów najwyższego poziomu `danaco-config`; ścieżki zmieniane przez kandydata są w niej
prawdziwymi plikami (dowiązania na drodze do pliku zamieniają się w katalogi z dowiązaniami do zawartości), więc `danaco-code-cli --repository <kopia>/
danaco-code-cli-config zloz <miejsce> --no-trial` widzi te same sąsiednie repozytoria co zastosowanie (`danaco-system-prompt-config`, serwery MCP,
`danaco-server-config`) i składa konfigurację do osobnego magazynu próbnego. Nic nie zmienia ani w repozytorium, ani w konfiguracji złożonej serwera.
"""

import contextlib
import os
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config_overlay as config_nakladka, code_cli_stages as etapy_code_cli
from .config_git import uruchom_polaczone
from .context import BladZrodla, Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

RWNOLEGLE_PROBY = 4
KATALOG_GIT = ".git"


def zapisz_w_kopii(kopia: Path, korzen: Path, sciezka: str, tresc: str | None) -> None:
    """Zapis pliku w kopii próbnej (`tresc` równe `None` usuwa plik z kopii). Dowiązanie na drodze do pliku zastępuje katalog z dowiązaniami do jego
    zawartości, a dowiązany plik — nowy zwykły plik, więc zapis nigdy nie trafia do prawdziwego repozytorium."""
    czesci = Path(sciezka).parts
    if not czesci or Path(sciezka).is_absolute() or ".." in czesci:
        raise BladAkcji("cel-niedozwolony", f"Ścieżka {sciezka} wychodzi poza repozytorium konfiguracji.")
    biezacy, zrodlo = kopia, korzen
    for czlon in czesci[:-1]:
        biezacy, zrodlo = biezacy / czlon, zrodlo / czlon
        if biezacy.is_symlink():
            docelowy = Path(os.path.realpath(zrodlo))
            biezacy.unlink()
            biezacy.mkdir()
            if docelowy.is_dir():
                for wpis in docelowy.iterdir():
                    (biezacy / wpis.name).symlink_to(wpis)
        else:
            biezacy.mkdir(exist_ok=True)
    plik = biezacy / czesci[-1]
    if plik.is_symlink() or (tresc is None and plik.exists()):
        plik.unlink()
    if tresc is None:
        return
    deskryptor = os.open(plik, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
        cel.write(tresc)


@contextlib.contextmanager
def kopia_repozytorium(u: Ustawienia, pliki: dict[str, str | None]) -> Iterator[tuple[Path, Path]]:
    """Kopia próbna repozytorium z podmienionymi plikami (ścieżki względem korzenia `danaco-config`) i katalog na magazyny próbne miejsc."""
    korzen = u.danaco_config.korzen
    tymczasowy = u.katalog_danych_config / "tmp"
    tymczasowy.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix="nakladka.", dir=tymczasowy) as katalog:
        glowny = Path(katalog)
        os.chmod(glowny, 0o700)
        kopia = glowny / "konfiguracja"
        kopia.mkdir()
        for wpis in korzen.iterdir():
            if wpis.name != KATALOG_GIT:
                (kopia / wpis.name).symlink_to(wpis)
        for sciezka, tresc in pliki.items():
            zapisz_w_kopii(kopia, korzen, sciezka, tresc)
        (glowny / "magazyny").mkdir()
        yield kopia, glowny / "magazyny"


def _magazyn(u: Ustawienia, katalog: Path, nazwa: str) -> Path:
    magazyn = katalog / nazwa
    (magazyn / "bin").mkdir(parents=True, exist_ok=True)
    for nazwa_programu, zrodlo in etapy_code_cli.dowiazania_programow(u.danaco_config.magazyn):
        if not (magazyn / "bin" / nazwa_programu).exists():
            (magazyn / "bin" / nazwa_programu).symlink_to(os.readlink(zrodlo))
    return magazyn


def zloz_miejsce(k: Kontekst, u: Ustawienia, kopia: Path, katalog_magazynow: Path, identyfikator: str) -> dict[str, str]:
    """Składa miejsce z kopii próbnej programem Code CLI (bez próby uruchomienia) i zwraca złożone pliki (tekst) albo zgłasza `BladAkcji` z powodem."""
    projekt, miejsce = identyfikator.split("/")
    magazyn = _magazyn(u, katalog_magazynow, f"{projekt}-{miejsce}")
    argv = [str(u.danaco_config.program), "--server", u.serwer, "--repository", str(kopia / "danaco-code-cli-config"), "--store", str(magazyn),
            "render", identyfikator, "--no-trial"]
    try:
        kod, wyjscie = uruchom_polaczone(k, argv, config_nakladka.LIMIT_SKLADANIA_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się złożyć miejsca {identyfikator}: {blad}") from blad
    if kod != 0:
        powod = " ".join(w.strip().removeprefix("danaco-code-cli: ") for w in wyjscie.splitlines() if w.strip())[:600]
        raise BladAkcji("cel-niedozwolony", f"Miejsce {identyfikator} po tej zmianie nie przechodzi kontroli składania: {powod or 'program zakończył się błędem'}")
    zlozone = config_nakladka.katalog_zlozony_w(magazyn, projekt, miejsce)
    podstawienia = {str(magazyn): str(u.danaco_config.magazyn), str(kopia): str(u.danaco_config.korzen)}
    wynik: dict[str, str] = {}
    for nazwa in config_nakladka.PLIKI_ZLOZONE:
        plik = zlozone / nazwa
        if plik.is_file() and plik.stat().st_size <= config_nakladka.MAKS_ROZMIAR_PLIKU_ZLOZONEGO_B:
            tekst = plik.read_text(encoding="utf-8")
            for stare, nowe in podstawienia.items():
                tekst = tekst.replace(stare, nowe)
            wynik[nazwa] = tekst
    if not wynik:
        raise BladAkcji("blad-wykonania", f"Program nie złożył żadnego pliku konfiguracji miejsca {identyfikator}.")
    return wynik


def proba_miejsc(k: Kontekst, u: Ustawienia, pliki: dict[str, str | None], miejsca: list[str]) -> dict[str, dict[str, str]]:
    """Składa wszystkie podane miejsca z kandydatem (po kilka naraz) i zwraca złożone pliki każdego; pierwsza odmowa przerywa próbę.
    Pusta lista miejsc daje pusty wynik bez tworzenia kopii."""
    if not miejsca:
        return {}
    with kopia_repozytorium(u, pliki) as (kopia, magazyny):
        with ThreadPoolExecutor(max_workers=min(RWNOLEGLE_PROBY, len(miejsca))) as pula:
            przyszle = {m: pula.submit(zloz_miejsce, k, u, kopia, magazyny, m) for m in miejsca}
            wynik: dict[str, dict[str, str]] = {}
            pierwszy: BladAkcji | None = None
            for miejsce, przyszla in przyszle.items():
                try:
                    wynik[miejsce] = przyszla.result()
                except BladAkcji as blad:
                    pierwszy = pierwszy or blad
            if pierwszy is not None:
                raise pierwszy
    return wynik
