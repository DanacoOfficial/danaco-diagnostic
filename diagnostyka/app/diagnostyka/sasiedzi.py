"""Drugi serwer: pobieranie jego stanu (HTTP przez WireGuard, a zapasowo SSH) i przekazywanie mu podpisanych poleceń."""

import http.client
import json
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .dziennik import dziennik
from .kontekst import SRODOWISKO_POLECEN, iso
from .ustawienia import Sasiad, Ustawienia
from .uwierzytelnianie import BladAkcji, Uwierzytelnianie

LIMIT_STANU_HTTP_S = 5.0
LIMIT_STANU_SSH_S = 10.0
LIMIT_POLACZENIA_S = 2.0
MAKS_ODPOWIEDZ_B = 8 * 1024 * 1024
POLECENIE_STANU_SSH = "cat /run/danaco-diagnostyka/stan.json"
POLECENIE_AKCJI_SSH = "sudo -n /usr/local/sbin/danaco-diagnostyka wykonaj-podpisane"
OPCJE_SSH = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=5")


def ssh_jako(konto: str, alias: str, *polecenie: str) -> list[str]:
    """Polecenie ssh uruchamiane jako `konto` przez setpriv zamiast runuser.

    setpriv zmienia tożsamość procesu bez otwierania sesji PAM, więc zapasowa droga SSH nie zostawia w dzienniku
    wpisu pam_unix przy każdym odpytaniu sąsiada (runuser otwierał taką sesję co 15 s, dopóki nie działa WireGuard).
    Klient ssh i tak odczytuje konfigurację i klucze z katalogu domowego konta (z bazy użytkowników, nie ze zmiennej
    HOME), więc działa z minimalnym środowiskiem usługi.
    """
    return ["setpriv", "--reuid", konto, "--regid", konto, "--init-groups", "ssh", *OPCJE_SSH, alias, *polecenie]


@dataclass
class StanSasiada:
    serwer: str
    stan: dict[str, Any] | None = None
    pobrano_unix: float | None = None
    droga: str = "brak"
    osiagalny: bool = False
    opoznienie_ms: float | None = None
    powod: str | None = "Pierwsze sprawdzenie jeszcze trwa."
    ostatni_kontakt: str | None = None


def _polacz(adres: str) -> http.client.HTTPConnection:
    czesci = urlsplit(adres)
    return http.client.HTTPConnection(czesci.hostname or "", czesci.port or 80, timeout=LIMIT_STANU_HTTP_S)


def _odpowiedz_json(polaczenie: http.client.HTTPConnection) -> tuple[int, Any]:
    odpowiedz = polaczenie.getresponse()
    tresc = odpowiedz.read(MAKS_ODPOWIEDZ_B + 1)
    if len(tresc) > MAKS_ODPOWIEDZ_B:
        raise ValueError("odpowiedź jest zbyt duża")
    return odpowiedz.status, json.loads(tresc)


def _port_otwarty(adres: str) -> bool:
    czesci = urlsplit(adres)
    try:
        with socket.create_connection((czesci.hostname, czesci.port or 80), timeout=LIMIT_POLACZENIA_S):
            return True
    except OSError:
        return False


class Sasiedzi:
    def __init__(self, ustawienia: Ustawienia, uwierzytelnianie: Uwierzytelnianie) -> None:
        self.ustawienia = ustawienia
        self.uwierzytelnianie = uwierzytelnianie
        self._blokada = threading.Lock()
        self._stany = {s.serwer: StanSasiada(s.serwer) for s in ustawienia.sasiedzi}

    # --- stan ----------------------------------------------------------------------------------

    def stan(self, serwer: str) -> StanSasiada | None:
        with self._blokada:
            wpis = self._stany.get(serwer)
            return None if wpis is None else StanSasiada(**vars(wpis))

    def informacje(self) -> dict[str, dict[str, Any]]:
        """Dane do sekcji sieci: droga, osiągalność, opóźnienie i ostatni kontakt każdego sąsiada."""
        with self._blokada:
            return {
                s: {"droga": w.droga, "osiagalny": w.osiagalny, "opoznienie_ms": w.opoznienie_ms,
                    "ostatni_kontakt": w.ostatni_kontakt, "powod": w.powod}
                for s, w in self._stany.items()
            }

    def _stan_przez_http(self, sasiad: Sasiad) -> tuple[dict[str, Any], float] | None:
        for adres in sasiad.adresy:
            poczatek = time.monotonic()
            polaczenie = _polacz(adres)
            try:
                polaczenie.request("GET", "/api/stan/lokalny", headers={"Accept": "application/json"})
                kod, dane = _odpowiedz_json(polaczenie)
            except (OSError, ValueError, http.client.HTTPException):
                continue
            finally:
                polaczenie.close()
            if kod == 200 and isinstance(dane, dict) and dane.get("serwer") == sasiad.serwer:
                return dane, (time.monotonic() - poczatek) * 1000
        return None

    def _stan_przez_ssh(self, sasiad: Sasiad) -> tuple[dict[str, Any], float] | None:
        if not sasiad.ssh:
            return None
        poczatek = time.monotonic()
        try:
            wynik = subprocess.run(
                ssh_jako(sasiad.ssh_konto, sasiad.ssh, POLECENIE_STANU_SSH),
                capture_output=True, timeout=LIMIT_STANU_SSH_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False,
            )
            if wynik.returncode != 0 or len(wynik.stdout) > MAKS_ODPOWIEDZ_B:
                return None
            dane = json.loads(wynik.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
        if isinstance(dane, dict) and dane.get("serwer") == sasiad.serwer:
            return dane, (time.monotonic() - poczatek) * 1000
        return None

    def odswiez(self, sasiad: Sasiad) -> None:
        wynik = self._stan_przez_http(sasiad)
        droga = "wireguard"
        if wynik is None:
            wynik = self._stan_przez_ssh(sasiad)
            droga = "ssh"
        teraz = time.time()
        with self._blokada:
            wpis = self._stany[sasiad.serwer]
            if wynik is None:
                wpis.osiagalny, wpis.droga, wpis.opoznienie_ms = False, "brak", None
                wpis.powod = f"Brak połączenia z serwerem {sasiad.serwer} (sieć prywatna i SSH nie odpowiadają)."
                return
            wpis.stan, wpis.pobrano_unix, wpis.droga, wpis.osiagalny = wynik[0], teraz, droga, True
            wpis.opoznienie_ms, wpis.powod, wpis.ostatni_kontakt = round(wynik[1], 1), None, iso(teraz)

    def odswiez_wszystkich(self) -> None:
        for sasiad in self.ustawienia.sasiedzi:
            try:
                self.odswiez(sasiad)
            except Exception as blad:  # noqa: BLE001 — wątek sąsiadów musi przeżyć błąd jednego odpytania
                dziennik.blad_zrodla(f"sasiad-{sasiad.serwer}", blad)

    # --- polecenia ---------------------------------------------------------------------------------

    def wyslij_polecenie(self, serwer: str, tresc: dict[str, Any], czas_s: float) -> dict[str, Any]:
        """Wysyła podpisane polecenie i zwraca odpowiedź drugiego serwera (także jego odmowy) jako słownik."""
        sasiad = self.ustawienia.sasiad(serwer)
        if sasiad is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        tekst, podpis = self.uwierzytelnianie.podpisz(tresc)
        for adres in sasiad.adresy:
            if not _port_otwarty(adres):
                continue
            polaczenie = _polacz(adres)
            polaczenie.timeout = czas_s
            try:
                polaczenie.request(
                    "POST", "/api/wewnetrzne/akcja", body=tekst.encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Diagnostyka-Podpis": podpis},
                )
                _, dane = _odpowiedz_json(polaczenie)
            except (OSError, ValueError, http.client.HTTPException) as blad:
                raise BladAkcji(
                    "serwer-niedostepny",
                    f"Serwer {serwer} nie odpowiedział na polecenie — sprawdź jego stan, zanim spróbujesz ponownie.",
                ) from blad
            finally:
                polaczenie.close()
            if isinstance(dane, dict):
                return dane
            raise BladAkcji("blad-wykonania", f"Serwer {serwer} odpowiedział w niezrozumiały sposób.")
        if sasiad.ssh:
            return self._polecenie_przez_ssh(sasiad, sasiad.ssh, tekst, podpis, czas_s)
        raise BladAkcji("serwer-niedostepny", f"Brak połączenia z serwerem {serwer}.")

    def _polecenie_przez_ssh(self, sasiad: Sasiad, alias: str, tekst: str, podpis: str, czas_s: float) -> dict[str, Any]:
        wejscie = json.dumps({"tresc": tekst, "podpis": podpis})
        try:
            wynik = subprocess.run(
                ssh_jako(sasiad.ssh_konto, alias, POLECENIE_AKCJI_SSH),
                input=wejscie.encode("utf-8"), capture_output=True, timeout=czas_s, env=SRODOWISKO_POLECEN, check=False,
            )
        except subprocess.TimeoutExpired as blad:
            raise BladAkcji(
                "serwer-niedostepny",
                f"Serwer {sasiad.serwer} nie odpowiedział na polecenie — sprawdź jego stan, zanim spróbujesz ponownie.",
            ) from blad
        except OSError as blad:
            raise BladAkcji("serwer-niedostepny", f"Nie udało się połączyć z serwerem {sasiad.serwer} przez SSH.") from blad
        try:
            dane = json.loads(wynik.stdout)
        except ValueError as blad:
            raise BladAkcji("serwer-niedostepny", f"Brak połączenia z serwerem {sasiad.serwer} (sieć prywatna i SSH).") from blad
        if not isinstance(dane, dict):
            raise BladAkcji("blad-wykonania", f"Serwer {sasiad.serwer} odpowiedział w niezrozumiały sposób.")
        return dane
