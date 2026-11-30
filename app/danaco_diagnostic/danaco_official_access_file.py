# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Plik pochodny dla pomocnika połączenia z komputerem właściciela (`danaco-diagnostic danaco-official-access`, ProxyCommand w ssh_config).

Pomocnik uruchamiają konta bez roota, a `settings.json` jest `root:root 0600` (poświadczenia, ścieżki sekretów, sekcje poczty, drukarki
i asystenta). Zamiast rozluźniać prawa tego pliku albo uruchamiać pomocnika przez `sudo`, usługa zapisuje przy starcie jawny, niewrażliwy
plik `/danaco-nexus/danaco-services/danaco-diagnostic/config/danaco-official-access.json` (0644) z trzema polami potrzebnymi do połączenia:

* `serwer` — nazwa serwera (wiersze `pc-access.tsv` i model dostępów są per serwer),
* `wyjscie` — katalog programu; z niego wynika katalog danych (`<wyjscie>/data`),
* `danaco_config.korzen` — klon danaco-config z modelem dostępów (`diagnostic/access.json`) i rejestrem `pc-access.tsv`.

Plik ma kształt podzbioru `settings.json`, więc czyta go też `ustawienia.wczytaj` (wcześniejsze wydania pomocnika działają na nim bez zmian).
Pomocnik czyta go przez `wczytaj`: z pliku bierze wyłącznie te trzy pola (inne klucze, np. w starej pełnej kopii ustawień, są pomijane
przed jakąkolwiek interpretacją), a sam plik musi być zwykłym plikiem roota (albo konta usługi), niezapisywalnym dla grupy i innych, w katalogu
o tych samych cechach. Konto bez roota nie podmieni więc pliku wskazującego własne `pc-access.tsv`.
"""

import json
import os
import pwd
import socket
import stat
import subprocess
import tempfile
from pathlib import Path

from .service_account import KONTO_USLUGI
from .settings import BladUstawien, Ustawienia, z_slownika

SCIEZKA_DOSTEPU_KOMPUTERA = Path("/") / socket.gethostname().split(".")[0] / "danaco-services/danaco-diagnostic/config/danaco-official-access.json"
NAZWA_DAWNEGO_PLIKU = "dostep-komputera.json"
MAKS_ROZMIAR_B = 4096
TRYB_PLIKU = 0o644
POLA_NAJWYZSZEGO_POZIOMU = ("serwer", "wyjscie")
POLA_DANACO_CONFIG = ("korzen",)


def dane_pliku(u: Ustawienia) -> dict[str, object]:
    """Jedyne pola, które trafiają do pliku pochodnego (bez ścieżek sekretów i sekcji poczty, drukarki, asystenta)."""
    return {"serwer": u.serwer, "wyjscie": str(u.wyjscie), "danaco_config": {"korzen": str(u.danaco_config.korzen)}}


def tresc(u: Ustawienia) -> str:
    return json.dumps(dane_pliku(u), indent=2, ensure_ascii=False) + "\n"


def _czytaj_istniejacy(sciezka: Path) -> tuple[str, int] | None:
    try:
        deskryptor = os.open(sciezka, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    with os.fdopen(deskryptor, "rb") as plik:
        tryb = stat.S_IMODE(os.fstat(plik.fileno()).st_mode)
        return plik.read(MAKS_ROZMIAR_B + 1).decode("utf-8", errors="replace"), tryb


def zapisz(u: Ustawienia, sciezka: Path = SCIEZKA_DOSTEPU_KOMPUTERA) -> bool:
    """Zapisuje plik pochodny atomowo (plik tymczasowy w tym samym katalogu, prawa 0644); zwraca, czy treść albo prawa się zmieniły.

    Brak katalogu docelowego (serwer bez /danaco-nexus/danaco-services/danaco-diagnostic/config) to `FileNotFoundError`, którego wołający nie traktuje jak awarii usługi.
    Właścicielem pliku zostaje root, gdy proces ma do tego prawo (CAP_CHOWN); inaczej konto procesu — `wczytaj` akceptuje oba przypadki."""
    nowa = tresc(u)
    if _czytaj_istniejacy(sciezka) == (nowa, TRYB_PLIKU):
        return False
    deskryptor, tymczasowy = tempfile.mkstemp(prefix=".danaco-official-access.", suffix=".nowy", dir=sciezka.parent)
    try:
        with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
            os.fchmod(plik.fileno(), TRYB_PLIKU)
            try:
                os.fchown(plik.fileno(), 0, 0)
            except PermissionError:
                pass
            plik.write(nowa)
            plik.flush()
            os.fsync(plik.fileno())
        os.replace(tymczasowy, sciezka)
    except BaseException:
        try:
            os.unlink(tymczasowy)
        except FileNotFoundError:
            pass
        raise
    return True


def usun_dawny(sciezka: Path, rm_kosz: Path | None) -> bool:
    """Usuwa dawny plik pochodny `dostep-komputera.json` z katalogu pliku `sciezka` (do kosza nakładką `rm` serwera, bez kopii). Dawnego pliku
    nie rusza, gdy nowy jeszcze nie istnieje albo nie ma nakładki; wynik: czy dawny plik został usunięty. Błąd nakładki to `OSError`."""
    dawny = sciezka.parent / NAZWA_DAWNEGO_PLIKU
    if rm_kosz is None or not sciezka.is_file() or not (dawny.is_file() or dawny.is_symlink()):
        return False
    wynik = subprocess.run([str(rm_kosz), "--", str(dawny)], capture_output=True, timeout=30, check=False, stdin=subprocess.DEVNULL)
    if wynik.returncode != 0:
        raise OSError(f"nakładka rm nie usunęła {dawny}: {wynik.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return not (dawny.is_file() or dawny.is_symlink())


def _zaufani_wlasciciele() -> frozenset[int]:
    wlasciciele = {0}
    try:
        wlasciciele.add(pwd.getpwnam(KONTO_USLUGI).pw_uid)
    except KeyError:
        pass
    return frozenset(wlasciciele)


def _sprawdz_prawa(nazwa: str, stan: os.stat_result, wlasciciele: frozenset[int], katalog: bool) -> None:
    if stan.st_uid not in wlasciciele:
        raise BladUstawien(f"Ustawienia: {nazwa} nie należy do roota ani do konta usługi, więc pomocnik mu nie ufa.")
    if stan.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise BladUstawien(f"Ustawienia: {nazwa} jest zapisywalny dla grupy lub innych, więc pomocnik mu nie ufa.")
    if katalog and not stat.S_ISDIR(stan.st_mode):
        raise BladUstawien(f"Ustawienia: {nazwa} nie jest katalogiem.")


def wczytaj(sciezka: Path | str = SCIEZKA_DOSTEPU_KOMPUTERA, zaufani_wlasciciele: frozenset[int] | set[int] | None = None) -> Ustawienia:
    """Ustawienia z samymi polami potrzebnymi do połączenia z komputerem (pozostałe pola mają wartości domyślne i nie są czytane z pliku).

    `zaufani_wlasciciele` (domyślnie root i konto usługi) zmieniają tylko testy; w programie obowiązuje wartość domyślna."""
    sciezka = Path(sciezka)
    wlasciciele = frozenset(zaufani_wlasciciele) if zaufani_wlasciciele is not None else _zaufani_wlasciciele()
    try:
        _sprawdz_prawa(f"katalog {sciezka.parent}", os.stat(sciezka.parent), wlasciciele, katalog=True)
        deskryptor = os.open(sciezka, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as blad:
        raise BladUstawien(f"Ustawienia: nie można odczytać pliku {sciezka} ({blad.strerror}).") from blad
    with os.fdopen(deskryptor, "rb") as plik:
        stan = os.fstat(plik.fileno())
        if not stat.S_ISREG(stan.st_mode):
            raise BladUstawien(f"Ustawienia: {sciezka} nie jest zwykłym plikiem.")
        _sprawdz_prawa(f"plik {sciezka}", stan, wlasciciele, katalog=False)
        surowe = plik.read(MAKS_ROZMIAR_B + 1)
    if len(surowe) > MAKS_ROZMIAR_B:
        raise BladUstawien(f"Ustawienia: plik {sciezka} jest za duży ({MAKS_ROZMIAR_B} B to najwięcej).")
    try:
        dane = json.loads(surowe.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as blad:
        raise BladUstawien(f"Ustawienia: plik {sciezka} nie jest poprawnym JSON w UTF-8.") from blad
    if not isinstance(dane, dict):
        raise BladUstawien("Ustawienia: plik musi zawierać obiekt JSON.")
    konfiguracja = dane.get("danaco_config")
    if not isinstance(konfiguracja, dict):
        raise BladUstawien("Ustawienia: pole „danaco_config” musi być obiektem z polem „korzen”.")
    # Rzutowanie na dozwolone pola: reszta pliku (np. pełna stara kopia ustawień) nie jest nigdzie interpretowana.
    z_pliku = {pole: dane[pole] for pole in POLA_NAJWYZSZEGO_POZIOMU if pole in dane}
    z_pliku["danaco_config"] = {pole: konfiguracja[pole] for pole in POLA_DANACO_CONFIG if pole in konfiguracja}
    if len(z_pliku) != len(POLA_NAJWYZSZEGO_POZIOMU) + 1 or len(z_pliku["danaco_config"]) != len(POLA_DANACO_CONFIG):
        raise BladUstawien("Ustawienia: plik musi mieć pola „serwer”, „wyjscie” i „danaco_config.korzen”.")
    return z_slownika(z_pliku)
