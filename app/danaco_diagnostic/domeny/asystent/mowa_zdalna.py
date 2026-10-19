"""Zapasowa mowa lokalna asystenta (rozpoznawanie faster-whisper i synteza Piper) wykonywana na sąsiednim serwerze przez SSH.

Serwer bez katalogu programów Danaco (danaco-server) nie ma ani interpretera z modelem Whisper, ani Pipera: programy i modele są
tylko na danaco-nexus. Przy ustawionym `asystent.mowa.mowa_serwer` te same programy uruchamia tam konto sąsiada (polecenie SSH buduje wykonawca zdalny,
`serwery/zdalne.py`, tak samo jak dla operacji na plikach), a polecenie zdalne jest stałe: budują je wyłącznie ścieżki z ustawień i liczby, nigdy
treść pytania ani nagrania. Nagranie i tekst idą standardowym wejściem, wynik wraca standardowym wyjściem (jeden wiersz JSON z rozpoznawania,
WAV z syntezy). `timeout` kończy zdalny proces po limicie, także gdy połączenie SSH zerwało się wcześniej.

Treść skryptu rozpoznawania (`mowa_rozpoznawanie.py`, niecałe 3 KB) jedzie w samym poleceniu (`python -I -c`), a nie jest uruchamiana z kopii programu
na sąsiedzie: wersja skryptu zawsze zgadza się z wersją usługi na serwerze naprawczym, a sąsiad nie musi mieć wdrożonej tej samej wersji programu. Skutek
uboczny to widoczność tej treści (bez danych użytkownika) na liście procesów sąsiada.
"""

import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ...ustawienia import Mowa, Sasiad, Ustawienia
from ..serwery import zdalne

# Kody wyjścia `ssh` i `timeout`, po których poznaje się błąd połączenia, brak programu i przekroczony czas (jedyna definicja; używa ich też `mowa_google`);
# kod `ssh` ma jedno źródło w wykonawcy zdalnym, wspólnym z operacjami na plikach i pocztą.
KOD_BLEDU_SSH = zdalne.KOD_BLEDU_SSH
KOD_BRAKU_POLECENIA = 127
KOD_PRZEKROCZENIA_CZASU = 124
ZABICIE_PO_S = 5
LIMIT_SPRAWDZENIA_S = 15.0


@dataclass(frozen=True)
class SasiadMowy:
    """Sąsiedni serwer, na którym przez SSH działają programy mowy albo ffmpeg: nazwa w ustawieniach, konto i alias SSH oraz plik ssh_config
    połączeń strony (`Sasiad.ssh_konfiguracja`): z nim ssh idzie na koncie usługi z `-F`, bez zmiany konta."""

    serwer: str
    konto: str
    ssh: str
    konfiguracja: str | None = None

    def jako_sasiad(self) -> Sasiad:
        """Ten sam sąsiad w postaci, jaką zna wykonawca zdalny (`zdalne.polecenie_ssh`)."""
        return Sasiad(self.serwer, (), self.ssh, self.konto, ssh_konfiguracja=self.konfiguracja)


def mowa_zdalna(ustawienia: Ustawienia) -> SasiadMowy | None:
    """Serwer z `asystent.mowa.mowa_serwer`, gdy ma na liście sąsiadów klucz `ssh`; bez ustawienia mowa działa lokalnie."""
    nazwa = ustawienia.asystent.mowa.mowa_serwer
    sasiad = ustawienia.sasiad(nazwa) if nazwa else None
    return SasiadMowy(sasiad.serwer, sasiad.ssh_konto, sasiad.ssh, sasiad.ssh_konfiguracja) if sasiad is not None and sasiad.ssh and not sasiad.wylaczony else None


def _z_limitem(m: Mowa, *polecenie: str) -> str:
    return shlex.join(["timeout", "-k", str(ZABICIE_PO_S), str(m.limit_czasu_s), *polecenie])


def polecenie_rozpoznawania(m: Mowa, zrodlo: str) -> str:
    """Skrypt rozpoznawania (`mowa_rozpoznawanie.py`, jego treść jedzie w poleceniu) w środowisku Pythona z modelem na sąsiedzie."""
    return _z_limitem(m, str(m.python_rozpoznawania), "-I", "-c", zrodlo)


def polecenie_piper(m: Mowa, tempo: float) -> list[str]:
    """Piper czytający tekst ze standardowego wejścia do WAV na standardowym wyjściu (lokalnie w jednostce i na sąsiedzie to samo polecenie);
    Piper wydłuża fonemy o `--length_scale`, więc tempo 1,25 to skala 0,8."""
    return [str(m.piper), "-q", "-m", str(m.glos), "--sentence_silence", "0.15", "--length_scale", f"{1 / tempo:.3f}", "-f", "-"]


def polecenie_syntezy(m: Mowa, tempo: float) -> str:
    return _z_limitem(m, *polecenie_piper(m, tempo))


def polecenie_ssh(zdalny: SasiadMowy, polecenie: str) -> list[str]:
    return zdalne.polecenie_ssh(zdalny.jako_sasiad(), polecenie)


def opis_bledu(zdalny: SasiadMowy, kod: int) -> str | None:
    """Powód niepowodzenia zdalnego polecenia z kodu wyjścia SSH, gdy nie jest to błąd samego programu mowy."""
    if kod == KOD_BLEDU_SSH:
        return f"brak połączenia SSH z serwerem {zdalny.serwer}"
    if kod == KOD_BRAKU_POLECENIA:
        return f"na serwerze {zdalny.serwer} nie ma programu mowy albo środowiska Pythona"
    if kod == KOD_PRZEKROCZENIA_CZASU:
        return f"program mowy na serwerze {zdalny.serwer} przekroczył limit czasu"
    return None


def brakujace_pliki(zdalny: SasiadMowy, sciezki: list[Path]) -> list[Path] | None:
    """Które z `sciezki` nie istnieją na sąsiedzie (jedno krótkie połączenie SSH ze stałym poleceniem); None, gdy nie udało się sprawdzić."""
    skrypt = "for p in " + " ".join(shlex.quote(str(s)) for s in sciezki) + '; do [ -e "$p" ] || echo "$p"; done'
    try:
        wynik = zdalne.uruchom_polecenie(polecenie_ssh(zdalny, skrypt), None, LIMIT_SPRAWDZENIA_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if wynik.kod != 0:
        return None
    brak = set(wynik.stdout.decode("utf-8", errors="replace").split("\n"))
    return [s for s in sciezki if str(s) in brak]
