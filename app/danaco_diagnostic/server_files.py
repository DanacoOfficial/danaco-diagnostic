# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Eksplorator plików po stronie serwera naprawczego: zleca operacje (moduł eksplorator) na tym albo innym serwerze.

Ten serwer: `systemd-run --pipe` uruchamia `danaco-diagnostic pliki <operacja> -` poza sandboxem usługi (ProtectSystem=full
zablokowałby zapis w /etc i /usr). Inne serwery: osobne połączenie SSH (konto `ssh_konto`) i `sudo -n danaco-diagnostic
pliki …`; trwałe połączenie odczytu stanu nie jest używane, bo usługa zamyka je, gdy działa tunel, także w trakcie
operacji na pliku. Operacje tylko do odczytu po zerwanym połączeniu (kod 255) są ponawiane raz. Pobieranie idzie przez jednorazowy token (link otwierany w przeglądarce),
wysyłanie i pobieranie strumieniem, bez trzymania całego pliku w pamięci.
"""

import contextlib
import json
import secrets
import shlex
import subprocess
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO, Any

from . import backup_restore
from .context import SRODOWISKO_POLECEN
from .neighbors import Sasiedzi, ssh_do
from .settings import Ustawienia
from .authentication import BladAkcji

NAKLADKA = "/usr/local/sbin/danaco-diagnostic"
URUCHOM_POZA_SANDBOX = ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec")
ARGUMENT_PARAMETROW = "-"
LIMIT_OPERACJI_S = 120
LIMIT_TEKSTU_S = 60
WAZNOSC_TOKENU_S = 60
MAKS_TOKENOW = 20
MAKS_WYSYLANIE_B = 4 * 1000 ** 3  # tyle samo przepuszcza Caddy (request_body max_size 4GB)
KOD_ODMOWY = 2
OPERACJE_DO_ODCZYTU = frozenset({"lista", "tekst", "szukaj", "katalog-terminala", "kosz-lista", "kosz-rozmiar", "uprawnienia-odczyt", "uprawnienia-podglad",
                                 "wlasciwosci-odczyt", "wlasciwosci-rozmiar", "wlasciwosci-suma", "punkt-stan", "punkt-przywroc-podglad", "punkt-porownaj",
                                 *sorted(backup_restore.READ_OPERATIONS),
                                 "konfig-stan", "konfig-pliki", "konfig-plik", "konfig-historia", "konfig-zmiana", "konfig-roznica", "konfig-sprawdz",
                                 "edytor-stan", "edytor-przygotuj", "wspolne-szukaj", "edytor-duzy-stan", "edytor-duzy-czytaj", "edytor-duzy-szukaj", "edytor-duzy-wiersz"})
MAKS_BLAD_B = 4096
ZNACZNIK_NIEZNANEJ_OPERACJI = b"invalid choice"
# Operacje długie i przerywane przez usługę po czasie: zabicie klienta `systemd-run` nie zatrzymuje jednostki, więc na tym serwerze
# jednostka dostaje `RuntimeMaxSec` równe limitowi usługi i systemd kończy ją sam. Na innych serwerach operacja przerywa się po
# własnym terminie (krótszym od limitu usługi), bo połączenie SSH zamknięte przez usługę nie kończy programu na drugim końcu.
OPERACJE_Z_LIMITEM_JEDNOSTKI = frozenset({"przenies", "kopiuj", "spakuj", "wlasciwosci-rozmiar", "wlasciwosci-suma", "punkt-montuj", "punkt-przywroc",
                                          "kopie-szukaj", "kopie-przywroc", "konfig-zapisz", "konfig-usun", "konfig-cofnij", "konfig-wdroz", "konfig-testy", "edytor-zapisz",
                                          "edytor-duzy-szukaj", "edytor-duzy-wiersz", "edytor-duzy-przygotuj", "edytor-duzy-zapisz"})


@dataclass
class Pobranie:
    serwer: str
    sciezka: str
    zrodlo: str
    wygasa: float
    podglad: bool = False
    operacja: str = "pobierz"
    parametry: dict[str, Any] | None = None


def odmowa_modulu(kod_wyjscia: int, bledy: bytes, serwer: str) -> BladAkcji:
    """Odmowa modułu eksplorator (kod 2, JSON na stderr) albo brak łączności z serwerem."""
    if kod_wyjscia == KOD_ODMOWY:
        try:
            dane = json.loads(bledy[:MAKS_BLAD_B])
            return BladAkcji(str(dane["kod"]), str(dane["komunikat"]))
        except (ValueError, KeyError, TypeError):
            pass
        # Starsza wersja programu nie zna nowej operacji: argparse odpowiada kodem 2 i tekstem „invalid choice”, nie JSON-em.
        if ZNACZNIK_NIEZNANEJ_OPERACJI in bledy[:MAKS_BLAD_B]:
            return BladAkcji("program-przestarzaly", f"Na serwerze {serwer} jest starsza wersja programu, która nie zna tej operacji.")
    if kod_wyjscia == 255:
        return BladAkcji("serwer-niedostepny", f"Brak połączenia SSH z serwerem {serwer}.")
    return BladAkcji("blad-wykonania", f"Operacja na serwerze {serwer} nie powiodła się.")


def zamknij_wyjscia(proces: subprocess.Popen[bytes]) -> None:
    """Usługa działa tygodniami: potoki zakończonego procesu zamyka od razu, nie czekając na odśmiecanie."""
    for potok in (proces.stdout, proces.stderr):
        if potok is not None:
            with contextlib.suppress(OSError):
                potok.close()


class PlikiSerwerow:
    # Polecenie programu na serwerze, które wykonuje operacje, i operacje bezpieczne do ponowienia po zerwaniu połączenia.
    grupa = "pliki"
    operacje_do_odczytu = OPERACJE_DO_ODCZYTU

    def __init__(self, ustawienia: Callable[[], Ustawienia], sasiedzi: Sasiedzi, zegar: Callable[[], float] = time.monotonic,
                 uruchom: Callable[..., subprocess.Popen] = subprocess.Popen) -> None:
        self._ustawienia = ustawienia
        self._sasiedzi = sasiedzi
        self._zegar = zegar
        self._uruchom = uruchom
        self._blokada = threading.Lock()
        self._pobrania: OrderedDict[str, Pobranie] = OrderedDict()
        # Program wykonujący operacje na tym serwerze; staging podstawia tu testowaną wersję zamiast zainstalowanej.
        self.program_lokalny: list[str] = [NAKLADKA]
        self.program_zdalny: list[str] = [NAKLADKA]

    def polecenie(self, serwer: str, operacja: str, limit_s: float | None = None) -> list[str]:
        """Wiersz polecenia bez danych: parametry operacji (hasła, treść plików) idą na standardowe wejście, bo argumenty
        trafiają do dziennika sudo i systemd oraz są widoczne na liście procesów. `limit_s` dla operacji z
        `OPERACJE_Z_LIMITEM_JEDNOSTKI` ogranicza życie jednostki na tym serwerze."""
        ustawienia = self._ustawienia()
        argumenty = [self.grupa, operacja, ARGUMENT_PARAMETROW]
        if serwer == ustawienia.serwer:
            limit = [f"--property=RuntimeMaxSec={max(1, int(limit_s))}"] if limit_s is not None and operacja in OPERACJE_Z_LIMITEM_JEDNOSTKI else []
            return [*URUCHOM_POZA_SANDBOX, f"--description=danaco-diagnostic-{self.grupa}", *limit, *self.program_lokalny, *argumenty]
        sasiad = ustawienia.sasiad(serwer)
        if sasiad is None or not sasiad.ssh:
            raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście.")
        return ssh_do(sasiad, "sudo -n " + shlex.join([*self.program_zdalny, *argumenty]))

    def _proces(self, serwer: str, operacja: str, parametry: dict[str, Any], limit_s: float | None = None) -> subprocess.Popen:
        """Uruchamia operację i wysyła jej parametry jako pierwszy wiersz wejścia; dalsze bajty wejścia to dane operacji."""
        proces = self._uruchom(self.polecenie(serwer, operacja, limit_s), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=SRODOWISKO_POLECEN)
        assert proces.stdin is not None
        try:
            # Czysty ASCII (\uXXXX): parametr ze znakiem zastępczym (np. „\udcff” z żądania) nie przerwie zapisu wyjątkiem kodowania,
            # który zostawiłby uruchomiony proces bez czytelnika jego wyjścia.
            proces.stdin.write(json.dumps(parametry).encode("ascii") + b"\n")
        except (BrokenPipeError, OSError):
            pass  # program zakończył się od razu; jego odmowa jest w kodzie wyjścia i na stderr
        return proces

    def json(self, serwer: str, operacja: str, parametry: dict[str, Any], wejscie: bytes | None = None,
             czas_s: float = LIMIT_OPERACJI_S) -> dict[str, Any]:
        try:
            return self._json(serwer, operacja, parametry, wejscie, czas_s)
        except BladAkcji as blad:
            if blad.kod != "serwer-niedostepny" or operacja not in self.operacje_do_odczytu:
                raise
        return self._json(serwer, operacja, parametry, wejscie, czas_s)

    def _json(self, serwer: str, operacja: str, parametry: dict[str, Any], wejscie: bytes | None, czas_s: float) -> dict[str, Any]:
        proces = self._proces(serwer, operacja, parametry, czas_s)
        try:
            wyjscie, bledy = proces.communicate(wejscie or b"", timeout=czas_s)
        except subprocess.TimeoutExpired as blad:
            proces.kill()
            proces.communicate()
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} nie odpowiedział na czas.") from blad
        if proces.returncode != 0:
            raise odmowa_modulu(proces.returncode, bledy, serwer)
        try:
            dane = json.loads(wyjscie)
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.") from blad
        if not isinstance(dane, dict):
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.")
        return dane

    # --- pobieranie ----------------------------------------------------------------------------

    def token_pobrania(self, serwer: str, sciezka: str, zrodlo: str, podglad: bool = False, operacja: str = "pobierz",
                       parametry: dict[str, Any] | None = None) -> str:
        token = secrets.token_urlsafe(24)
        with self._blokada:
            teraz = self._zegar()
            for stary in [t for t, p in self._pobrania.items() if p.wygasa <= teraz]:
                del self._pobrania[stary]
            while len(self._pobrania) >= MAKS_TOKENOW:
                self._pobrania.popitem(last=False)
            self._pobrania[token] = Pobranie(serwer, sciezka, zrodlo, teraz + WAZNOSC_TOKENU_S, podglad, operacja, parametry)
        return token

    def odbierz_pobranie(self, token: str, zrodlo: str) -> Pobranie:
        with self._blokada:
            pobranie = self._pobrania.pop(token, None)
        if pobranie is None or pobranie.wygasa <= self._zegar() or pobranie.zrodlo != zrodlo:
            raise BladAkcji("token-niewazny", "Link do pobrania wygasł. Kliknij „Pobierz” jeszcze raz.")
        return pobranie

    def otworz_pobranie(self, pobranie: Pobranie) -> tuple[subprocess.Popen, dict[str, Any]]:
        """Proces wypisujący plik i jego nagłówek (nazwa, rozmiar); dane czyta się dalej z `proces.stdout`."""
        parametry = pobranie.parametry or {"sciezka": pobranie.sciezka, **({"podglad": True} if pobranie.podglad else {})}
        proces = self._proces(pobranie.serwer, pobranie.operacja, parametry)
        assert proces.stdin is not None and proces.stdout is not None and proces.stderr is not None
        with contextlib.suppress(OSError):
            proces.stdin.close()
        naglowek = proces.stdout.readline(MAKS_BLAD_B)
        try:
            dane = json.loads(naglowek)
            if isinstance(dane, dict) and isinstance(dane.get("rozmiar"), int) and isinstance(dane.get("nazwa"), str):
                return proces, dane
        except ValueError:
            pass
        bledy = proces.stderr.read(MAKS_BLAD_B)
        try:
            proces.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proces.kill()
            proces.wait()
        zamknij_wyjscia(proces)
        raise odmowa_modulu(proces.returncode, bledy, pobranie.serwer)

    # --- wysyłanie -----------------------------------------------------------------------------

    def wyslij(self, serwer: str, katalog: str, nazwa: str, rozmiar: int, nadpisz: bool, zrodlo: IO[bytes],
               czas_s: float) -> dict[str, Any]:
        """Przekazuje `rozmiar` bajtów ze `zrodlo` (treść żądania HTTP) do operacji `wyslij` na serwerze."""
        if rozmiar < 0 or rozmiar > MAKS_WYSYLANIE_B:
            raise BladAkcji("za-duzy", "Plik jest za duży (limit 4 GB).")
        return self.strumien(serwer, "wyslij", {"katalog": katalog, "nazwa": nazwa, "rozmiar": rozmiar, "nadpisz": nadpisz}, rozmiar, zrodlo, czas_s)

    def strumien(self, serwer: str, operacja: str, parametry: dict[str, Any], rozmiar: int, zrodlo: IO[bytes], czas_s: float) -> dict[str, Any]:
        """Przekazuje `rozmiar` bajtów ze `zrodlo` jako dane operacji (po wierszu parametrów) i zwraca jej wynik JSON; w pamięci jest najwyżej jeden blok
        po 1 MiB. Operacje z `OPERACJE_Z_LIMITEM_JEDNOSTKI` dostają limit życia jednostki równy `czas_s`."""
        proces = self._proces(serwer, operacja, parametry, czas_s)
        assert proces.stdin is not None and proces.stdout is not None and proces.stderr is not None
        bledy: list[bytes] = []
        czytnik = threading.Thread(target=lambda: bledy.append(proces.stderr.read()), daemon=True)  # type: ignore[union-attr]
        czytnik.start()
        pozostalo = rozmiar
        przerwane = False
        try:
            while pozostalo > 0:
                kawalek = zrodlo.read(min(1024 * 1024, pozostalo))
                if not kawalek:
                    break
                proces.stdin.write(kawalek)
                pozostalo -= len(kawalek)
        except BrokenPipeError:
            pass  # program na serwerze odmówił (np. plik istnieje) — powód jest w jego odpowiedzi
        except (OSError, ValueError):
            przerwane = True  # przeglądarka przestała wysyłać (koniec czasu gniazda albo zerwane połączenie)
        finally:
            with contextlib.suppress(OSError):
                proces.stdin.close()
        if przerwane:
            proces.kill()
            proces.wait()
            czytnik.join(5)
            zamknij_wyjscia(proces)
            raise BladAkcji("przerwane", "Przesyłanie zostało przerwane.")
        wyniki: list[bytes] = []
        czytnik_wyniku = threading.Thread(target=lambda: wyniki.append(proces.stdout.read()), daemon=True)  # type: ignore[union-attr]
        czytnik_wyniku.start()
        czytnik_wyniku.join(czas_s)
        if czytnik_wyniku.is_alive():
            proces.kill()
            proces.wait()
            czytnik_wyniku.join(5)
            czytnik.join(5)
            zamknij_wyjscia(proces)
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} nie odpowiedział na czas.")
        proces.wait()
        czytnik.join(5)
        zamknij_wyjscia(proces)
        wyjscie = b"".join(wyniki)
        if proces.returncode != 0:
            raise odmowa_modulu(proces.returncode, b"".join(bledy), serwer)
        if pozostalo > 0:
            raise BladAkcji("przerwane", "Przesyłanie zostało przerwane.")
        try:
            return json.loads(wyjscie)
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} zwrócił niepoprawną odpowiedź.") from blad
