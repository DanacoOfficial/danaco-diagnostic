# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dodawanie i usuwanie serwerów ze strony: sprawdzenie dostępu SSH, instalacja zdalna, dopisanie do ustawień.

Działa tylko na serwerze, który wydaje polecenia (serwer naprawczy). Instalacja idzie instalatorem z katalogu programu
(`--tylko-zdalnie --zdalnie <nazwa>=<konto>@<adres>`), a nowy serwer trafia do żywych ustawień i do działającej usługi
bez ponownego uruchomienia. Usunięcie serwera odinstalowuje z niego program (usługa, pliki systemowe, katalog programu
do kosza) i zdejmuje go z listy; na życzenie można zdjąć go tylko z listy.
"""

import json
import pwd
import re
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .log import dziennik
from .context import SRODOWISKO_POLECEN
from .files import zapisz_atomowo
from .neighbors import POLECENIE_STANU_SSH, ssh_do, ssh_jako
from .settings import NAZWA_SERWERA, Ustawienia, z_slownika
from .authentication import BladAkcji

ADRES = re.compile(r"^(?:(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|[0-9A-Fa-f:]{2,39})$")
KONTO = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
LIMIT_SPRAWDZENIA_S = 30
LIMIT_INSTALACJI_S = 600
LIMIT_PIERWSZEGO_STANU_S = 60
PRZERWA_PROB_STANU_S = 3
MAKS_DLUGOSC_KOMUNIKATU = 300
# Nowy serwer jest jeszcze nieznany: jego klucz hosta trafia do known_hosts przy pierwszym połączeniu.
OPCJE_NOWEGO_HOSTA = ("-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=10")
# Kody wyjścia: 3 brak sudo bez hasła, 4 brak systemd, 5 brak Pythona 3.10+.
POLECENIE_SPRAWDZENIA = (
    "sudo -n true 2>/dev/null || exit 3; command -v systemctl >/dev/null || exit 4; "
    "python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || exit 5"
)
BLEDY_SPRAWDZENIA = {
    255: ("ssh-brak-dostepu", "Nie można zalogować się przez SSH. Dopisz klucz poniżej na nowym serwerze i spróbuj ponownie."),
    3: ("brak-sudo", "Konto na nowym serwerze nie ma uprawnień sudo bez hasła."),
    4: ("brak-systemd", "Nowy serwer nie ma systemd, więc usługa diagnostyki nie może na nim działać."),
    5: ("brak-pythona", "Na nowym serwerze brakuje Pythona 3.10 lub nowszego."),
}
ETAPY = ("dostep", "instalacja", "polaczenie", "gotowe")
# Instalator leży w katalogu programu z pola `wyjscie` ustawień serwera: w /etc/danaco/secrets/danaco-diagnostic,
# a na serwerze bez katalogu sekretów w /etc/danaco/danaco-diagnostic (to samo miejsce wybiera instalator). Plik nazywa się `settings.json`;
# dawna nazwa `ustawienia.json` jest tylko ostatnią deską ratunku dla serwera dodanego przed zmianą nazwy, którego instalator jej jeszcze nie przemianował.
POLECENIE_ODINSTALOWANIA = (
    "sudo -n sh -c 'for u in /etc/danaco/secrets/danaco-diagnostic/settings.json /etc/danaco/danaco-diagnostic/settings.json "
    "/etc/danaco/secrets/danaco-diagnostic/ustawienia.json /etc/danaco/danaco-diagnostic/ustawienia.json; do [ -e \"$u\" ] && break; done; "
    "w=$(/usr/bin/python3 -I -c \"import json,sys; print(json.load(open(sys.argv[1]))[\\\"wyjscie\\\"])\" \"$u\") || exit 1; "
    "exec \"$w/app/danaco-diagnostic-install\" --odinstaluj --z-katalogiem'"
)

Wykonaj = Callable[[list[str], float], tuple[int, str]]


def _wykonaj(polecenie: list[str], czas_s: float) -> tuple[int, str]:
    try:
        wynik = subprocess.run(polecenie, capture_output=True, timeout=czas_s, env=SRODOWISKO_POLECEN,
                               stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        return 124, "Przekroczony czas oczekiwania."
    except OSError as blad:
        return 127, blad.strerror or str(blad)
    return wynik.returncode, (wynik.stdout + wynik.stderr).decode("utf-8", "replace")


def _ostatni_blad(wyjscie: str) -> str:
    linie = [linia.strip() for linia in wyjscie.splitlines() if linia.strip()]
    bledy = [linia.removeprefix("BŁĄD:").strip() for linia in linie if linia.startswith("BŁĄD:")]
    tekst = bledy[-1] if bledy else (linie[-1] if linie else "Instalator zakończył pracę z błędem.")
    return tekst[:MAKS_DLUGOSC_KOMUNIKATU]


class DodawanieSerwerow:
    def __init__(
        self, ustawienia: Callable[[], Ustawienia], zmien_ustawienia: Callable[[Ustawienia], None], plik_ustawien: Path,
        instalator: Path, konto_ssh: str | Callable[[], str | None] | None = None, wykonaj: Wykonaj = _wykonaj, czekaj: Callable[[float], None] = time.sleep,
    ) -> None:
        """`konto_ssh` to konto tego serwera, którym panel łączy się z nowym serwerem (tekst albo funkcja czytająca je z ustawień); bez konta
        dodawanie i odinstalowanie serwerów ze strony jest wyłączone (konto nie ma wartości domyślnej w kodzie)."""
        self._ustawienia = ustawienia
        self._zmien_ustawienia = zmien_ustawienia
        self.plik_ustawien = plik_ustawien
        self.instalator = instalator
        self._konto_ssh = konto_ssh
        self._wykonaj = wykonaj
        self._czekaj = czekaj
        self._blokada = threading.Lock()
        self._zapis = threading.Lock()
        self._stan: dict[str, Any] | None = None
        self._watek: threading.Thread | None = None

    # --- API ---------------------------------------------------------------------------------------

    def stan(self) -> dict[str, Any] | None:
        with self._blokada:
            return None if self._stan is None else dict(self._stan)

    @property
    def konto_ssh(self) -> str:
        konto = self._konto_ssh() if callable(self._konto_ssh) else self._konto_ssh
        if not konto:
            raise BladAkcji("dodawanie-wylaczone", "Dodawanie i usuwanie serwerów ze strony jest wyłączone: w ustawieniach nie ma konta połączeń nowych serwerów "
                                                   "(konto_dodawania_serwerow). Serwer dodaje się wtedy ręcznie.")
        return konto

    def rozpocznij(self, tresc: Any, zrodlo: str) -> dict[str, Any]:
        self.konto_ssh  # noqa: B018 — odmowa przed czymkolwiek, gdy dodawanie jest wyłączone
        nazwa, adres, konto = self._sprawdz_dane(tresc)
        with self._blokada:
            if self._stan is not None and self._stan["wynik"] == "trwa":
                raise BladAkcji("dodawanie-trwa", f"Trwa dodawanie serwera {self._stan['nazwa']}. Poczekaj na koniec.")
            self._stan = {"nazwa": nazwa, "adres": adres, "konto": konto, "etap": "dostep", "wynik": "trwa",
                          "kod": None, "komunikat": None, "klucz_publiczny": None}
            stan = dict(self._stan)
        self._watek = threading.Thread(target=self._przebieg, args=(nazwa, f"{konto}@{adres}", zrodlo),
                                       name="dodawanie-serwera", daemon=True)
        self._watek.start()
        return stan

    def usun(self, tresc: Any, zrodlo: str) -> None:
        self.konto_ssh  # noqa: B018 — odinstalowanie idzie tym samym kontem co dodawanie
        """Odinstalowuje program z serwera i zdejmuje go z listy; `"tylko_lista": true` pomija odinstalowanie
        (np. gdy serwer już nie istnieje albo nie odpowiada)."""
        nazwa = tresc.get("nazwa") if isinstance(tresc, dict) else None
        tylko_lista = isinstance(tresc, dict) and tresc.get("tylko_lista") is True
        ustawienia = self._ustawienia()
        sasiad = ustawienia.sasiad(nazwa) if isinstance(nazwa, str) else None
        if sasiad is None:
            raise BladAkcji("serwer-nieznany", "Tego serwera nie ma na liście.")
        if not tylko_lista:
            if not sasiad.ssh:
                raise BladAkcji("odinstalowanie-nieudane", f"Serwer {nazwa} nie ma dostępu SSH, więc programu nie można z niego usunąć.")
            kod, wyjscie = self._wykonaj(ssh_do(sasiad, POLECENIE_ODINSTALOWANIA), LIMIT_INSTALACJI_S)
            if kod != 0:
                komunikat = "Brak połączenia SSH z serwerem." if kod == 255 else _ostatni_blad(wyjscie)
                dziennik.akcja("ostrzezenie", akcja="usuniecie-serwera", serwer=nazwa, zrodlo=zrodlo, wynik="blad", zdarzenie="wykonanie",
                               komunikat=komunikat)
                raise BladAkcji("odinstalowanie-nieudane", f"Nie udało się usunąć programu z {nazwa}: {komunikat}")
        self._zmien_liste(lambda sasiedzi: [s for s in sasiedzi if s.get("serwer") != nazwa])
        opis = f"Serwer {nazwa} usunięty z listy." if tylko_lista else f"Program usunięty z serwera {nazwa}, serwer zdjęty z listy."
        dziennik.akcja("info", akcja="usuniecie-serwera", serwer=nazwa, zrodlo=zrodlo, wynik="ok", zdarzenie="wykonanie", komunikat=opis)

    def ustaw_wylaczony(self, tresc: Any, zrodlo: str) -> None:
        """Oznacza serwer jako wyłączony (bez odpytywania i alarmów) albo przywraca jego kontrolę."""
        nazwa = tresc.get("nazwa") if isinstance(tresc, dict) else None
        wylaczony = tresc.get("wylaczony") if isinstance(tresc, dict) else None
        ustawienia = self._ustawienia()
        if not isinstance(nazwa, str) or ustawienia.sasiad(nazwa) is None:
            raise BladAkcji("serwer-nieznany", "Tego serwera nie ma na liście.")
        if not isinstance(wylaczony, bool):
            raise BladAkcji("dane-niepoprawne", "Niepoprawne dane.")

        def zmiana(sasiedzi: list[dict[str, Any]]) -> list[dict[str, Any]]:
            for s in sasiedzi:
                if s.get("serwer") == nazwa:
                    if wylaczony:
                        s["wylaczony"] = True
                    else:
                        s.pop("wylaczony", None)
            return sasiedzi
        self._zmien_liste(zmiana)
        dziennik.akcja("info", akcja="wylaczenie-serwera" if wylaczony else "wlaczenie-serwera", serwer=nazwa, zrodlo=zrodlo,
                       wynik="ok", zdarzenie="wykonanie")

    # --- przebieg ----------------------------------------------------------------------------------

    def _sprawdz_dane(self, tresc: Any) -> tuple[str, str, str]:
        if not isinstance(tresc, dict):
            raise BladAkcji("dane-niepoprawne", "Niepoprawne dane serwera.")
        nazwa = str(tresc.get("nazwa") or "").strip().lower()
        adres = str(tresc.get("adres") or "").strip()
        konto = str(tresc.get("konto") or "danaco-official").strip()
        ustawienia = self._ustawienia()
        if not ustawienia.serwer_wydaje_polecenia:
            raise BladAkcji("zrodlo-niedozwolone", f"Serwery dodaje się na serwerze {ustawienia.serwer_akcji}.")
        if not NAZWA_SERWERA.match(nazwa):
            raise BladAkcji("nazwa-niepoprawna", "Nazwa może zawierać tylko małe litery, cyfry i myślniki (np. danaco-backup).")
        if nazwa == ustawienia.serwer or ustawienia.sasiad(nazwa) is not None:
            raise BladAkcji("nazwa-zajeta", f"Serwer {nazwa} już jest na liście.")
        if not ADRES.match(adres):
            raise BladAkcji("adres-niepoprawny", "Podaj adres IP albo nazwę serwera (np. 51.68.10.20).")
        if not KONTO.match(konto):
            raise BladAkcji("konto-niepoprawne", "Niepoprawna nazwa konta SSH.")
        return nazwa, adres, konto

    def _ustaw(self, **pola: Any) -> None:
        with self._blokada:
            if self._stan is not None:
                self._stan.update(pola)

    def _przebieg(self, nazwa: str, cel: str, zrodlo: str) -> None:
        try:
            wynik = self._dodaj(nazwa, cel)
        except Exception as blad:  # noqa: BLE001 — wynik ma trafić na stronę, a nie zostać w wątku
            dziennik.blad_zrodla("dodawanie-serwera", blad)
            wynik = ("blad-wewnetrzny", "Dodawanie przerwał błąd usługi. Szczegóły są w dzienniku usługi.")
        if wynik is None:
            self._ustaw(etap="gotowe", wynik="ok", komunikat=f"Serwer {nazwa} dodany.")
            dziennik.akcja("info", akcja="dodanie-serwera", serwer=nazwa, cel={"adres": cel}, zrodlo=zrodlo, wynik="ok",
                           zdarzenie="wykonanie", komunikat=f"Serwer {nazwa} dodany.")
            return
        kod, komunikat = wynik
        self._ustaw(wynik="blad", kod=kod, komunikat=komunikat)
        dziennik.akcja("ostrzezenie", akcja="dodanie-serwera", serwer=nazwa, cel={"adres": cel}, zrodlo=zrodlo,
                       wynik="blad", kod=kod, zdarzenie="wykonanie", komunikat=komunikat)

    def _dodaj(self, nazwa: str, cel: str) -> tuple[str, str] | None:
        kod, _ = self._wykonaj(ssh_jako(self.konto_ssh, cel, POLECENIE_SPRAWDZENIA, opcje=OPCJE_NOWEGO_HOSTA), LIMIT_SPRAWDZENIA_S)
        if kod != 0:
            blad = BLEDY_SPRAWDZENIA.get(kod, ("sprawdzenie-nieudane", "Nie udało się sprawdzić nowego serwera."))
            if blad[0] == "ssh-brak-dostepu":
                self._ustaw(klucz_publiczny=self._klucz_publiczny(cel))
            return blad
        self._ustaw(etap="instalacja")
        kod, wyjscie = self._wykonaj([str(self.instalator), "--tylko-zdalnie", "--zdalnie", f"{nazwa}={cel}"], LIMIT_INSTALACJI_S)
        if kod != 0:
            return "instalacja-nieudana", _ostatni_blad(wyjscie)
        self._ustaw(etap="polaczenie")
        if not self._czekaj_na_stan(nazwa, cel):
            return "brak-stanu", f"Program działa na {nazwa}, ale nie odesłał stanu w ciągu minuty."
        self._zmien_liste(lambda sasiedzi: [*sasiedzi, {"serwer": nazwa, "adresy": [], "ssh": cel, "ssh_konto": self.konto_ssh}])
        return None

    def _czekaj_na_stan(self, nazwa: str, cel: str) -> bool:
        koniec = time.monotonic() + LIMIT_PIERWSZEGO_STANU_S
        while True:
            kod, wyjscie = self._wykonaj(ssh_jako(self.konto_ssh, cel, POLECENIE_STANU_SSH), LIMIT_SPRAWDZENIA_S)
            if kod == 0:
                try:
                    dane = json.loads(wyjscie)
                except ValueError:
                    dane = None
                if isinstance(dane, dict) and dane.get("serwer") == nazwa:
                    return True
            if time.monotonic() >= koniec:
                return False
            self._czekaj(PRZERWA_PROB_STANU_S)

    def _klucz_publiczny(self, cel: str) -> str | None:
        """Klucz, którym konto SSH tego serwera loguje się na `cel` (pierwszy istniejący plik .pub z `ssh -G`)."""
        kod, wyjscie = self._wykonaj(ssh_jako(self.konto_ssh, "-G", cel), LIMIT_SPRAWDZENIA_S)
        if kod != 0:
            return None
        try:
            dom = Path(pwd.getpwnam(self.konto_ssh).pw_dir)
        except KeyError:
            return None
        for linia in wyjscie.splitlines():
            klucz, _, wartosc = linia.partition(" ")
            if klucz != "identityfile":
                continue
            prywatny = Path(wartosc.strip().replace("~", str(dom), 1))
            try:
                return prywatny.with_name(prywatny.name + ".pub").read_text(encoding="ascii").strip()
            except (OSError, UnicodeDecodeError):
                pass
            if prywatny.is_file():
                # Klucz bez pliku .pub: część publiczną wylicza ssh-keygen (klucz z hasłem zostaje pominięty).
                kod, publiczny = self._wykonaj(["ssh-keygen", "-y", "-P", "", "-f", str(prywatny)], LIMIT_SPRAWDZENIA_S)
                if kod == 0 and publiczny.startswith(("ssh-", "ecdsa-")):
                    return publiczny.strip()
        return None

    def _zmien_liste(self, zmiana: Callable[[list[dict[str, Any]]], list[dict[str, Any]]]) -> None:
        """Zmienia listę sąsiadów w żywym pliku ustawień i przekazuje nowe ustawienia działającej usłudze."""
        with self._zapis:
            plik = self.plik_ustawien.resolve()
            dane = json.loads(plik.read_text(encoding="utf-8"))
            dane["sasiedzi"] = zmiana(list(dane.get("sasiedzi") or []))
            nowe = z_slownika(dane)  # błędne ustawienia nie trafią do pliku
            zapisz_atomowo(plik, json.dumps(dane, indent=2, ensure_ascii=False) + "\n", plik.stat().st_mode & 0o777)
            self._zmien_ustawienia(nowe)
