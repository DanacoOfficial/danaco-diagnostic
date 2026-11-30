# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zapasowa mowa lokalna asystenta (rozpoznawanie faster-whisper i synteza Piper) wykonywana na sąsiednim serwerze przez SSH.

Serwer bez katalogu programów Danaco (danaco-server) nie ma ani interpretera z modelem Whisper, ani Pipera: programy i modele są
tylko na danaco-nexus. Przy ustawionym `asystent.mowa.mowa_serwer` te same programy uruchamia tam `ssh_jako` konta sąsiada, a polecenie zdalne
jest stałe: budują je wyłącznie ścieżki z ustawień i liczby, nigdy treść pytania ani nagrania. Nagranie i tekst idą standardowym wejściem,
wynik wraca standardowym wyjściem (jeden wiersz JSON z rozpoznawania, WAV z syntezy). `timeout` kończy zdalny proces po limicie, także gdy
połączenie SSH zerwało się wcześniej.
"""

import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .context import SRODOWISKO_POLECEN
from .neighbors import Sasiad, ssh_do
from .settings import Mowa, Ustawienia

KOD_BLEDU_SSH = 255
KOD_BRAKU_POLECENIA = 127
KOD_PRZEKROCZENIA_CZASU = 124
ZABICIE_PO_S = 5
LIMIT_SPRAWDZENIA_S = 15.0


@dataclass(frozen=True)
class MowaZdalna:
    """Sąsiedni serwer z programami mowy: nazwa w ustawieniach, konto i alias SSH."""

    serwer: str
    konto: str
    ssh: str
    konfiguracja: str | None = None


def mowa_zdalna(ustawienia: Ustawienia) -> MowaZdalna | None:
    """Serwer z `asystent.mowa.mowa_serwer`, gdy ma na liście sąsiadów klucz `ssh`; bez ustawienia mowa działa lokalnie."""
    nazwa = ustawienia.asystent.mowa.mowa_serwer
    sasiad = ustawienia.sasiad(nazwa) if nazwa else None
    return MowaZdalna(sasiad.serwer, sasiad.ssh_konto, sasiad.ssh, sasiad.ssh_konfiguracja) if sasiad is not None and sasiad.ssh and not sasiad.wylaczony else None


def _z_limitem(m: Mowa, *polecenie: str) -> str:
    return shlex.join(["timeout", "-k", str(ZABICIE_PO_S), str(m.limit_czasu_s), *polecenie])


def polecenie_rozpoznawania(m: Mowa, zrodlo: str) -> str:
    """Skrypt rozpoznawania (`speech_recognition.py`, jego treść jedzie w poleceniu) w środowisku Pythona z modelem na sąsiedzie."""
    return _z_limitem(m, str(m.python_rozpoznawania), "-I", "-c", zrodlo)


def polecenie_syntezy(m: Mowa, tempo: float) -> str:
    """Piper czytający tekst ze standardowego wejścia do WAV na standardowym wyjściu; tempo 1,25 to skala długości 0,8."""
    return _z_limitem(m, str(m.piper), "-q", "-m", str(m.glos), "--sentence_silence", "0.15", "--length_scale", f"{1 / tempo:.3f}", "-f", "-")


def polecenie_ssh(zdalny: MowaZdalna, polecenie: str) -> list[str]:
    return ssh_do(Sasiad(zdalny.serwer, (), zdalny.ssh, zdalny.konto, ssh_konfiguracja=zdalny.konfiguracja), polecenie)


def opis_bledu(zdalny: MowaZdalna, kod: int) -> str | None:
    """Powód niepowodzenia zdalnego polecenia z kodu wyjścia SSH, gdy nie jest to błąd samego programu mowy."""
    if kod == KOD_BLEDU_SSH:
        return f"brak połączenia SSH z serwerem {zdalny.serwer}"
    if kod == KOD_BRAKU_POLECENIA:
        return f"na serwerze {zdalny.serwer} nie ma programu mowy albo środowiska Pythona"
    if kod == KOD_PRZEKROCZENIA_CZASU:
        return f"program mowy na serwerze {zdalny.serwer} przekroczył limit czasu"
    return None


def brakujace_pliki(zdalny: MowaZdalna, sciezki: list[Path]) -> list[Path] | None:
    """Które z `sciezki` nie istnieją na sąsiedzie (jedno krótkie połączenie SSH ze stałym poleceniem); None, gdy nie udało się sprawdzić."""
    skrypt = "for p in " + " ".join(shlex.quote(str(s)) for s in sciezki) + '; do [ -e "$p" ] || echo "$p"; done'
    try:
        wynik = subprocess.run(polecenie_ssh(zdalny, skrypt), capture_output=True, timeout=LIMIT_SPRAWDZENIA_S, env=SRODOWISKO_POLECEN,
                               stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if wynik.returncode != 0:
        return None
    brak = set(wynik.stdout.decode("utf-8", errors="replace").split("\n"))
    return [s for s in sciezki if str(s) in brak]
