"""Sąsiedzi (pozostałe serwery Danaco): pobieranie ich stanu (HTTP przez WireGuard, a zapasowo SSH) i przekazywanie im podpisanych poleceń.

Publiczne (importują je inne moduły): `Sasiedzi`, `StanSasiada` (stan jednego sąsiada; w fali 3 przechodzi do zbieraczy stanu), `ssh_do` i `ssh_jako`
(polecenie SSH do sąsiada), `jako_konto` (początek polecenia zmieniającego konto), `dziala_jako_root` (przełącznik root/sudo, który testy podstawiają
pod dawną nazwą `_dziala_jako_root`) oraz `POLECENIE_STANU_SSH`. Reszta ma nazwy z podkreśleniem. Polecenia programu wykonywane na sąsiedzie
(pliki, poczta, zadania, odwiedziny) to osobny wykonawca: `zdalne.py`.
"""

import http.client
import json
import os
import pwd
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from ...dziennik import dziennik
from ...kontekst import SRODOWISKO_POLECEN, iso
from ...ustawienia import Sasiad, Ustawienia
from ...uwierzytelnianie import BladAkcji, Uwierzytelnianie

_LIMIT_STANU_HTTP_S = 5.0
_LIMIT_STANU_SSH_S = 10.0
_LIMIT_POLACZENIA_S = 2.0
_LIMIT_ZESTAWIENIA_POLACZENIA_SSH_S = 6.0
_MAKS_ODPOWIEDZ_B = 8 * 1024 * 1024
# Umowa między serwerami Danaco dla drogi SSH: każdy serwer zapisuje stan w `/run/danaco-diagnostic/stan.json` (domyślne `katalog_stanu`
# ustawień) i ma program pod `/usr/local/sbin/danaco-diagnostic` (nakładka instalatora). Sąsiad z innym `katalog_stanu` nie zostanie odpytany
# przez SSH (odczyt zwraca brak stanu) — droga HTTP przez sieć prywatną nie zależy od tych ścieżek.
POLECENIE_STANU_SSH = "cat /run/danaco-diagnostic/stan.json"
_POLECENIE_AKCJI_SSH = "sudo -n /usr/local/sbin/danaco-diagnostic wykonaj-podpisane"
_OPCJE_SSH = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=5")
_OPCJE_POLACZENIA_TRWALEGO = ("-o", "ControlMaster=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2")
# Adres gniazda Unix mieści 107 bajtów, a ssh zakłada gniazdo najpierw pod nazwą z 17-znakowym przyrostkiem.
_MAKS_DLUGOSC_SCIEZKI_GNIAZDA_B = 107 - 17


def _opcja_gniazda(gniazdo: Path) -> str:
    return 'ControlPath="' + str(gniazdo).replace("%", "%%") + '"'


def _dziala_jako_root() -> bool:
    # Przełącznik root/usługa bez roota podstawiany przez testy (`mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root")`; test, który tego
    # potrzebuje, włącza łatkę w `setUp` przez `srodowisko.udawaj_root()` z `testy/pomoce/srodowisko.py`); publiczna nazwa niżej go wywołuje,
    # więc podstawienie działa też dla modułów używających nazwy publicznej.
    return os.geteuid() == 0


def dziala_jako_root() -> bool:
    """Czy proces działa jako root: wtedy zmiana konta idzie przez `setpriv`, inaczej (konto usługi bez CAP_SETUID) przez `sudo -n -u`."""
    return _dziala_jako_root()


def jako_konto(konto: str) -> list[str]:
    """Początek polecenia zmieniającego tożsamość na `konto`: setpriv dla roota, `sudo -n -u` dla usługi bez CAP_SETUID.

    Usługa panelu działa na koncie bez CAP_SETUID/CAP_SETGID (zmiana konta wyłącznie przez sudo), więc setpriv kończyłby się
    błędem „setresuid failed” (kod 127), który wyglądałby jak brak programu na serwerze."""
    if _dziala_jako_root():
        return ["setpriv", "--reuid", konto, "--regid", konto, "--init-groups"]
    return ["sudo", "-n", "-u", konto]


def ssh_do(sasiad: Sasiad, *polecenie: str, gniazdo: Path | None = None, opcje: tuple[str, ...] = (), alias: str | None = None) -> list[str]:
    """Polecenie ssh do sąsiada: z `ssh_konfiguracja` na koncie usługi z `-F` (konto i klucz z pliku, który utrzymuje ekran Dostępy); bez pliku
    `ssh_konfiguracja`: ssh na koncie `ssh_konto` z jego `~/.ssh/config`."""
    cel = alias or str(sasiad.ssh)
    if sasiad.ssh_konfiguracja:
        przez_gniazdo = ("-o", "ControlMaster=no", "-o", _opcja_gniazda(gniazdo)) if gniazdo is not None else ()
        return ["ssh", "-F", sasiad.ssh_konfiguracja, *_OPCJE_SSH, *opcje, *przez_gniazdo, cel, *polecenie]
    return ssh_jako(sasiad.ssh_konto, cel, *polecenie, gniazdo=gniazdo, opcje=opcje)


def ssh_jako(konto: str, alias: str, *polecenie: str, gniazdo: Path | None = None, opcje: tuple[str, ...] = ()) -> list[str]:
    """Polecenie ssh uruchamiane jako `konto` przez setpriv zamiast runuser.

    setpriv zmienia tożsamość procesu bez otwierania sesji PAM, więc zapasowa droga SSH nie zostawia w dzienniku
    wpisu pam_unix przy każdym odpytaniu sąsiada (runuser otwierał taką sesję co 15 s, dopóki nie działa WireGuard).
    Klient ssh i tak odczytuje konfigurację i klucze z katalogu domowego konta (z bazy użytkowników, nie ze zmiennej
    HOME), więc działa z minimalnym środowiskiem usługi. Z `gniazdo` polecenie idzie kanałem trwałego połączenia
    (`_PolaczenieSsh`), a gdy ono nie działa — osobnym połączeniem.
    """
    przez_gniazdo = ("-o", "ControlMaster=no", "-o", _opcja_gniazda(gniazdo)) if gniazdo is not None else ()
    return [*jako_konto(konto), "ssh", *_OPCJE_SSH, *opcje, *przez_gniazdo, alias, *polecenie]


class _PolaczenieSsh:
    """Trwałe połączenie SSH z sąsiadem (`ssh -N` z gniazdem sterującym), którego kanałami idą kolejne polecenia.

    Każde osobne połączenie SSH zostawia w dzienniku sąsiada kilka wpisów (sshd, pam_unix, systemd-logind),
    a bez WireGuard sąsiad jest odpytywany przez SSH co 15 s. Jedno trwałe połączenie daje jeden taki zestaw wpisów
    na cały czas swojego trwania. Proces połączenia jest dzieckiem usługi, więc na liście procesów jest jej procesem
    pomocniczym (krytycznym dla serwera, ale możliwym do zakończenia ze strony).
    """

    def __init__(self, sasiad: Sasiad, katalog: Path) -> None:
        self.sasiad = sasiad
        self.katalog = katalog
        self.gniazdo = katalog / sasiad.serwer
        self._proces: subprocess.Popen[bytes] | None = None
        self._zamkniete = False
        self._blokada = threading.Lock()

    def gniazdo_gotowe(self) -> Path | None:
        """Gniazdo działającego połączenia (zestawia je, gdy go nie ma); None — polecenie pójdzie osobnym połączeniem.

        Blokada obejmuje tylko sprawdzenie i start procesu; czekanie na gniazdo (do kilku sekund) idzie bez niej, żeby wątek HTTP
        wysyłający w tym czasie polecenie do tego sąsiada nie czekał razem z wątkiem odpytywania (dostaje gniazdo, gdy już jest, inaczej
        idzie osobnym połączeniem)."""
        with self._blokada:
            if self._zamkniete or not self.sasiad.ssh:
                return None
            if len(os.fsencode(self.gniazdo)) > _MAKS_DLUGOSC_SCIEZKI_GNIAZDA_B:
                dziennik.blad_zrodla(
                    f"ssh-polaczenie-{self.sasiad.serwer}",
                    ValueError(f"Ścieżka gniazda {self.gniazdo} jest za długa dla gniazda Unix; polecenia idą osobnymi połączeniami."),
                )
                return None
            if self._proces is not None and self._proces.poll() is None:
                return self.gniazdo if self.gniazdo.is_socket() else None
            proces = self._uruchom()
            if proces is None:
                return None
        koniec = time.monotonic() + _LIMIT_ZESTAWIENIA_POLACZENIA_SSH_S
        while time.monotonic() < koniec and proces.poll() is None:
            if self.gniazdo.is_socket():
                return self.gniazdo
            time.sleep(0.1)
        return None

    def _uruchom(self) -> subprocess.Popen[bytes] | None:
        konto = self.sasiad.ssh_konto
        try:
            self.katalog.mkdir(mode=0o700, parents=True, exist_ok=True)
            if self.sasiad.ssh_konfiguracja:
                # ssh działa na koncie usługi: katalog gniazda zostaje jej (0700), konto `ssh_konto` jest tylko kontem po stronie sąsiada.
                poczatek = ["ssh", "-F", self.sasiad.ssh_konfiguracja]
            else:
                uzytkownik = pwd.getpwnam(konto)
                os.chown(self.katalog, uzytkownik.pw_uid, uzytkownik.pw_gid)
                poczatek = [*jako_konto(konto), "ssh"]
            os.chmod(self.katalog, 0o700)
            self.gniazdo.unlink(missing_ok=True)
            self._proces = subprocess.Popen(
                [*poczatek, *_OPCJE_SSH, *_OPCJE_POLACZENIA_TRWALEGO,
                 "-o", _opcja_gniazda(self.gniazdo), "-N", str(self.sasiad.ssh)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=SRODOWISKO_POLECEN,
            )
        except (OSError, KeyError) as blad:
            dziennik.blad_zrodla(f"ssh-polaczenie-{self.sasiad.serwer}", blad)
            return None
        return self._proces

    def _zakoncz_proces(self) -> None:
        proces, self._proces = self._proces, None
        if proces is None or proces.poll() is not None:
            return
        proces.terminate()
        try:
            proces.wait(5)
        except subprocess.TimeoutExpired:
            proces.kill()
            proces.wait()

    def rozlacz(self) -> None:
        """Kończy połączenie (np. gdy znów działa droga HTTP); kolejne `gniazdo_gotowe` zestawi je od nowa."""
        with self._blokada:
            self._zakoncz_proces()

    def zamknij(self) -> None:
        """Kończy połączenie na stałe — przy zatrzymaniu usługi."""
        with self._blokada:
            self._zamkniete = True
            self._zakoncz_proces()


PolaczenieSsh = _PolaczenieSsh  # alias do fali 3: `test_usluga` łata `sasiedzi.PolaczenieSsh.zamknij`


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
    return http.client.HTTPConnection(czesci.hostname or "", czesci.port or 80, timeout=_LIMIT_STANU_HTTP_S)


def _odpowiedz_json(polaczenie: http.client.HTTPConnection) -> tuple[int, Any]:
    odpowiedz = polaczenie.getresponse()
    tresc = odpowiedz.read(_MAKS_ODPOWIEDZ_B + 1)
    if len(tresc) > _MAKS_ODPOWIEDZ_B:
        raise ValueError("odpowiedź jest zbyt duża")
    return odpowiedz.status, json.loads(tresc)


def _port_otwarty(adres: str) -> bool:
    czesci = urlsplit(adres)
    try:
        with socket.create_connection((czesci.hostname, czesci.port or 80), timeout=_LIMIT_POLACZENIA_S):
            return True
    except OSError:
        return False


def _adresy_ze_stanu(stan: dict[str, Any] | None) -> list[str]:
    """Adresy IPv4 interfejsów sąsiada z jego ostatniego stanu (publiczny, vRack, tunel): połączenie SSH od sąsiada przychodzi z tego z nich,
    którym prowadzi trasa, więc nazwę serwera po adresie klienta rozpoznaje się także wtedy, gdy nie jest to adres z ustawień."""
    interfejsy = ((stan or {}).get("siec") or {}).get("interfejsy") if isinstance(stan, dict) else None
    adresy: list[str] = []
    for interfejs in interfejsy if isinstance(interfejsy, list) else []:
        for adres in (interfejs.get("adresy") if isinstance(interfejs, dict) else None) or []:
            if isinstance(adres, str) and adres.partition("/")[0] not in adresy:
                adresy.append(adres.partition("/")[0])
    return adresy


class Sasiedzi:
    def __init__(self, ustawienia: Ustawienia, uwierzytelnianie: Uwierzytelnianie, polaczenia_trwale: bool = False) -> None:
        """`polaczenia_trwale` włącza usługa: zapasowa droga SSH idzie wtedy kanałami jednego trwałego połączenia."""
        self.ustawienia = ustawienia
        self.uwierzytelnianie = uwierzytelnianie
        self._blokada = threading.Lock()
        self._stany = {s.serwer: StanSasiada(s.serwer) for s in ustawienia.sasiedzi}
        self._polaczenia_trwale = polaczenia_trwale
        self._polaczenia = {
            s.serwer: _PolaczenieSsh(s, ustawienia.katalog_stanu / f"ssh-{s.ssh_konto}")
            for s in ustawienia.sasiedzi if polaczenia_trwale and s.ssh and not s.wylaczony
        }

    def _gniazdo(self, sasiad: Sasiad) -> Path | None:
        polaczenie = self._polaczenia.get(sasiad.serwer)
        return None if polaczenie is None else polaczenie.gniazdo_gotowe()

    def zamknij(self) -> None:
        for polaczenie in self._polaczenia.values():
            polaczenie.zamknij()

    def aktualizuj(self, ustawienia: Ustawienia) -> None:
        """Nowa lista sąsiadów bez ponownego uruchomienia usługi (serwer dodany albo usunięty ze strony)."""
        with self._blokada:
            stare = set(self._stany)
            nowe = {s.serwer for s in ustawienia.sasiedzi}
            for serwer in stare - nowe:
                del self._stany[serwer]
            for s in ustawienia.sasiedzi:
                if s.serwer not in stare:
                    self._stany[s.serwer] = StanSasiada(s.serwer)
            # Połączenia trwałe tylko z serwerami na liście, które nie są wyłączone.
            potrzebne = {s.serwer: s for s in ustawienia.sasiedzi if self._polaczenia_trwale and s.ssh and not s.wylaczony}
            for serwer in set(self._polaczenia) - set(potrzebne):
                self._polaczenia.pop(serwer).zamknij()
            for serwer, s in potrzebne.items():
                if serwer not in self._polaczenia:
                    self._polaczenia[serwer] = _PolaczenieSsh(s, ustawienia.katalog_stanu / f"ssh-{s.ssh_konto}")
            self.ustawienia = ustawienia

    def rozlacz(self, serwer: str) -> None:
        """Kończy trwałe połączenie SSH z sąsiadem (naprawa połączeń); kolejne polecenie zestawi je od nowa."""
        polaczenie = self._polaczenia.get(serwer)
        if polaczenie is not None:
            polaczenie.rozlacz()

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
                    "ostatni_kontakt": w.ostatni_kontakt, "powod": w.powod, "adresy": _adresy_ze_stanu(w.stan)}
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

    def szczegoly_stron(self, id_celu: str) -> dict[str, list[dict[str, Any]]]:
        """Szereg czasów odpowiedzi i przerwy celu od sąsiadów, pobierane tylko na żądanie widoku szczegółów (bez drogi SSH)."""
        wynik: dict[str, list[dict[str, Any]]] = {}
        for sasiad in self.ustawienia.sasiedzi:
            if sasiad.wylaczony:
                continue
            for adres in sasiad.adresy:
                polaczenie = _polacz(adres)
                try:
                    polaczenie.request("GET", "/api/strony/szczegoly/lokalne?cel=" + quote(id_celu, safe=""), headers={"Accept": "application/json"})
                    kod, dane = _odpowiedz_json(polaczenie)
                except (OSError, ValueError, http.client.HTTPException):
                    continue
                finally:
                    polaczenie.close()
                if kod == 200 and isinstance(dane, dict) and dane.get("serwer") == sasiad.serwer and isinstance(dane.get("szczegoly"), list):
                    wynik[sasiad.serwer] = dane["szczegoly"]
                    break
        return wynik

    def _stan_przez_ssh(self, sasiad: Sasiad) -> tuple[dict[str, Any], float] | None:
        if not sasiad.ssh:
            return None
        gniazdo = self._gniazdo(sasiad)
        poczatek = time.monotonic()
        try:
            wynik = subprocess.run(
                ssh_do(sasiad, POLECENIE_STANU_SSH, gniazdo=gniazdo),
                capture_output=True, timeout=_LIMIT_STANU_SSH_S, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL, check=False,
            )
            if wynik.returncode != 0 or len(wynik.stdout) > _MAKS_ODPOWIEDZ_B:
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
        elif (polaczenie := self._polaczenia.get(sasiad.serwer)) is not None:
            polaczenie.rozlacz()
        teraz = time.time()
        with self._blokada:
            wpis = self._stany.get(sasiad.serwer)
            if wpis is None:  # serwer usunięty z listy w trakcie odpytania
                return
            if wynik is None:
                wpis.osiagalny, wpis.droga, wpis.opoznienie_ms = False, "brak", None
                wpis.powod = f"Brak połączenia z serwerem {sasiad.serwer} (nie odpowiada ani przez sieć prywatną, ani przez SSH)."
                return
            wpis.stan, wpis.pobrano_unix, wpis.droga, wpis.osiagalny = wynik[0], teraz, droga, True
            wpis.opoznienie_ms, wpis.powod, wpis.ostatni_kontakt = round(wynik[1], 1), None, iso(teraz)

    def odswiez_wszystkich(self) -> None:
        for sasiad in self.ustawienia.sasiedzi:
            if sasiad.wylaczony:
                continue
            try:
                self.odswiez(sasiad)
            except Exception as blad:  # noqa: BLE001 — wątek sąsiadów musi przeżyć błąd jednego odpytania
                dziennik.blad_zrodla(f"sasiad-{sasiad.serwer}", blad)

    # --- polecenia ---------------------------------------------------------------------------------

    def wyslij_polecenie(self, serwer: str, tresc: dict[str, Any], czas_s: float) -> dict[str, Any]:
        """Wysyła podpisane polecenie i zwraca odpowiedź sąsiada (także jego odmowy) jako słownik."""
        sasiad = self.ustawienia.sasiad(serwer)
        if sasiad is None:
            raise BladAkcji("serwer-nieznany", f"Nie znam serwera {serwer}.")
        # Adresat w treści podpisanej: polecenie dla jednego serwera nie może zostać powtórzone na innym z tym samym kluczem serwerów
        # (odbiorca odrzuca `dla` różne od własnej nazwy; polecenie bez pola przyjmuje jeszcze przez jedno wydanie — decyzja D-15).
        tekst, podpis = self.uwierzytelnianie.podpisz({**tresc, "dla": serwer})
        for adres in sasiad.adresy:
            if not _port_otwarty(adres):
                continue
            polaczenie = _polacz(adres)
            polaczenie.timeout = czas_s
            try:
                polaczenie.request(
                    "POST", "/api/wewnetrzne/akcja", body=tekst.encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Danaco-Diagnostic-Podpis": podpis},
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
        gniazdo = self._gniazdo(sasiad)
        try:
            wynik = subprocess.run(
                ssh_do(sasiad, _POLECENIE_AKCJI_SSH, gniazdo=gniazdo, alias=alias),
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
