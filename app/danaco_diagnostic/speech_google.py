# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Mowa przez Google Cloud jak w Nexusie: synteza (Text-to-Speech, głosy Chirp 3 HD) i rozpoznawanie (Speech-to-Text).

Uwierzytelnianie kluczem API projektu Google Cloud z pliku (czytanym przy każdym żądaniu, więc zmiana klucza w Nexusie działa od razu).
Klucz musi mieć włączone interfejsy Cloud Text-to-Speech API i Cloud Speech-to-Text API. Nagrania z przeglądarki (WebM/Opus, MP4/AAC)
są przed wysłaniem zamieniane przez ffmpeg na 16 kHz mono PCM: lokalnie albo, gdy serwer nie ma ffmpeg, na sąsiednim serwerze przez SSH
(nagranie idzie standardowym wejściem, a polecenie zdalne jest stałe i nie zawiera danych użytkownika). Tylko biblioteka standardowa.
"""

import base64
import json
import shlex
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .context import SRODOWISKO_POLECEN
from .neighbors import Sasiad, ssh_do

ADRES_TTS = "https://texttospeech.googleapis.com/v1"
ADRES_STT = "https://speech.googleapis.com/v1/speech:recognize"
JEZYK = "pl-PL"
# Najbardziej naturalne głosy najpierw; starsze rodziny tylko, gdy Chirp 3 HD jest niedostępny.
RODZINY_GLOSOW = ("Chirp3-HD", "Chirp-HD", "Neural2", "Wavenet")
PRZEDROSTEK_GLOSU = "google:"
WAZNOSC_LISTY_GLOSOW_S = 6 * 3600
LIMIT_ZAPYTANIA_S = 20.0
LIMIT_FFMPEG_S = 60.0
MIN_NAGRANIE_S = 0.2
BAJTY_NA_SEKUNDE_PCM = 32000
KOD_BLEDU_SSH = 255
KOD_BRAKU_POLECENIA = 127
PLEC = {"FEMALE": "kobieta", "MALE": "mężczyzna"}
MAKS_FRAZ = 100
WZMOCNIENIE_FRAZ = 15


class BladGoogle(RuntimeError):
    """Błąd usługi mowy Google (klucz, uprawnienia, limit, sieć) albo nagrania, którego nie da się odczytać."""


@dataclass(frozen=True)
class FfmpegZdalny:
    """Sąsiedni serwer z programem ffmpeg: nazwa w ustawieniach, konto i alias SSH."""

    serwer: str
    konto: str
    ssh: str
    # Plik ssh_config połączeń panelu z sąsiadem (`Sasiad.ssh_konfiguracja`): z nim ssh idzie na koncie usługi z `-F`, bez zmiany konta.
    konfiguracja: str | None = None


def polecenie_ffmpeg_zdalne(ffmpeg: str) -> str:
    """Stałe polecenie ffmpeg na sąsiedzie: nagranie ze standardowego wejścia, 16 kHz mono PCM na standardowe wyjście."""
    return shlex.join([ffmpeg, "-nostdin", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"])


def _etykieta_glosu(glos: dict[str, Any]) -> str:
    return f"{glos['name'].rsplit('-', 1)[-1]} ({PLEC.get(glos.get('ssmlGender', ''), 'głos')})"


def _komunikat_bledu(tresc: bytes) -> str:
    try:
        return str(json.loads(tresc).get("error", {}).get("message", ""))[:300]
    except (ValueError, AttributeError):
        return tresc[:200].decode("utf-8", errors="replace")


class KlientGoogle:
    def __init__(self, klucz: Path, ffmpeg: str = "ffmpeg", otworz: Callable[..., Any] = urllib.request.urlopen,
                 uruchom: Callable[..., subprocess.CompletedProcess] = subprocess.run, zegar: Callable[[], float] = time.monotonic,
                 ffmpeg_zdalny: FfmpegZdalny | None = None) -> None:
        self._klucz = klucz
        self._ffmpeg = ffmpeg
        self._zdalny = ffmpeg_zdalny
        self._otworz = otworz
        self._uruchom = uruchom
        self._zegar = zegar
        self._glosy: list[dict[str, str]] = []
        self._glosy_od = 0.0
        self._blokada = threading.Lock()

    def _klucz_api(self) -> str:
        try:
            klucz = self._klucz.read_text(encoding="utf-8").strip()
        except OSError:
            klucz = ""
        if not klucz:
            raise BladGoogle("Brak klucza Google Cloud.")
        return klucz

    def dostepny(self) -> bool:
        try:
            return bool(self._klucz.read_text(encoding="utf-8").strip())
        except OSError:
            return False

    def _zadanie(self, adres: str, tresc: dict[str, Any] | None = None) -> dict[str, Any]:
        naglowki = {"x-goog-api-key": self._klucz_api()}
        if tresc is not None:
            naglowki["Content-Type"] = "application/json"
        zadanie = urllib.request.Request(adres, data=json.dumps(tresc).encode("utf-8") if tresc is not None else None, headers=naglowki, method="POST" if tresc is not None else "GET")
        try:
            with self._otworz(zadanie, timeout=LIMIT_ZAPYTANIA_S) as odpowiedz:
                return json.loads(odpowiedz.read())
        except urllib.error.HTTPError as blad:
            raise BladGoogle(f"Google Cloud HTTP {blad.code}: {_komunikat_bledu(blad.read())}") from blad
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as blad:
            raise BladGoogle(f"Brak połączenia z Google Cloud: {type(blad).__name__}") from blad

    def glosy(self) -> list[dict[str, str]]:
        """Polskie głosy najlepszej dostępnej rodziny, kobiece najpierw; z pamięcią podręczną (przy błędzie zostaje poprzednia lista)."""
        with self._blokada:
            if self._glosy and self._zegar() - self._glosy_od < WAZNOSC_LISTY_GLOSOW_S:
                return self._glosy
            try:
                lista = self._zadanie(f"{ADRES_TTS}/voices?{urllib.parse.urlencode({'languageCode': JEZYK})}").get("voices", [])
            except BladGoogle:
                return self._glosy
            wybrane: list[dict[str, Any]] = []
            for rodzina in RODZINY_GLOSOW:
                wybrane = [g for g in lista if f"-{rodzina}-" in g.get("name", "")]
                if wybrane:
                    break
            self._glosy = [{"id": PRZEDROSTEK_GLOSU + g["name"], "nazwa": _etykieta_glosu(g)} for g in sorted(wybrane, key=lambda g: (g.get("ssmlGender") != "FEMALE", g["name"]))]
            self._glosy_od = self._zegar()
            return self._glosy

    def syntezuj(self, tekst: str, glos: str, tempo: float = 1.0) -> bytes:
        """Synteza do MP3 głosem `google:<nazwa>`."""
        dane = self._zadanie(f"{ADRES_TTS}/text:synthesize", {
            "input": {"text": tekst}, "voice": {"languageCode": JEZYK, "name": glos.removeprefix(PRZEDROSTEK_GLOSU)},
            "audioConfig": {"audioEncoding": "MP3", "speakingRate": max(0.5, min(tempo, 2.0))},
        })
        try:
            return base64.b64decode(dane["audioContent"])
        except (KeyError, ValueError) as blad:
            raise BladGoogle("Google Cloud nie zwrócił dźwięku.") from blad

    def _pcm_16k_zdalnie(self, nagranie: bytes, zdalny: FfmpegZdalny) -> bytes:
        polecenie = ssh_do(Sasiad(zdalny.serwer, (), zdalny.ssh, zdalny.konto, ssh_konfiguracja=zdalny.konfiguracja), polecenie_ffmpeg_zdalne(self._ffmpeg))
        try:
            wynik = self._uruchom(polecenie, input=nagranie, capture_output=True, timeout=LIMIT_FFMPEG_S, check=False, env=SRODOWISKO_POLECEN)
        except subprocess.TimeoutExpired as blad:
            raise BladGoogle(f"Serwer {zdalny.serwer} nie odpowiedział na czas przy zamianie nagrania.") from blad
        except OSError as blad:
            raise BladGoogle(f"Nie udało się połączyć z serwerem {zdalny.serwer} przez SSH: {type(blad).__name__}") from blad
        if wynik.returncode == KOD_BLEDU_SSH:
            raise BladGoogle(f"Brak połączenia SSH z serwerem {zdalny.serwer}; nagranie nie zostało zamienione.")
        if wynik.returncode == KOD_BRAKU_POLECENIA:
            raise BladGoogle(f"Na serwerze {zdalny.serwer} nie ma programu {self._ffmpeg}.")
        if wynik.returncode != 0:
            raise BladGoogle("Nie udało się odczytać nagrania.")
        return wynik.stdout

    def _pcm_16k(self, nagranie: bytes) -> bytes:
        if self._zdalny is not None:
            return self._pcm_16k_zdalnie(nagranie, self._zdalny)
        with tempfile.NamedTemporaryFile(prefix="asystent-nagranie-") as plik:
            plik.write(nagranie)
            plik.flush()
            try:
                wynik = self._uruchom([self._ffmpeg, "-loglevel", "error", "-i", plik.name, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                                      capture_output=True, timeout=LIMIT_FFMPEG_S, check=False, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.TimeoutExpired) as blad:
                raise BladGoogle(f"Nie udało się uruchomić ffmpeg: {type(blad).__name__}") from blad
        if wynik.returncode != 0:
            raise BladGoogle("Nie udało się odczytać nagrania.")
        return wynik.stdout

    def rozpoznaj(self, nagranie: bytes, jezyk: str = "pl", frazy: tuple[str, ...] = ()) -> tuple[str, float]:
        """Rozpoznanie krótkiej wypowiedzi (do minuty): tekst z interpunkcją i czas nagrania w sekundach.

        `frazy` (np. nazwy serwerów) podpowiadają rozpoznawaniu słowa spoza słownika: bez nich „danaco-nexus” wychodzi jako „dana Connect”."""
        pcm = self._pcm_16k(nagranie)
        czas = len(pcm) / BAJTY_NA_SEKUNDE_PCM
        if czas < MIN_NAGRANIE_S:
            return "", czas
        konfiguracja: dict[str, Any] = {"encoding": "LINEAR16", "sampleRateHertz": 16000, "languageCode": JEZYK if jezyk in ("pl", "auto") else jezyk, "model": "default",
                                        "enableAutomaticPunctuation": True}
        if frazy:
            konfiguracja["speechContexts"] = [{"phrases": list(frazy)[:MAKS_FRAZ], "boost": WZMOCNIENIE_FRAZ}]
        dane = self._zadanie(ADRES_STT, {"config": konfiguracja, "audio": {"content": base64.b64encode(pcm).decode("ascii")}})
        tekst = " ".join(w["alternatives"][0].get("transcript", "").strip() for w in dane.get("results", []) if w.get("alternatives")).strip()
        return tekst, czas
