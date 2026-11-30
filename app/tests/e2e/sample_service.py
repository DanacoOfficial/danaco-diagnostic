# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Usługa diagnostyki do testu od początku do końca: prawdziwy kod, prawdziwe serwery, osobny port i katalog roboczy.

Uruchamiana jako root (operacje na plikach idą przez systemd-run i SSH tak jak w usłudze produkcyjnej; wykonuje je
testowana wersja — na tym serwerze z katalogu wersji, na pozostałych z kopii wysłanej przez run.sh), ale nie dotyka
plików usługi produkcyjnej: strona, stan, dziennik akcji, profil i ustawienia leżą w katalogu roboczym testu. Hasło
właściciela jest próbne (moduł hasła w katalogu roboczym), a wiadomości e-mail zamiast na serwer poczty trafiają do
`<katalog>/poczta/` jako pliki .eml (z wersją tekstową obok, .txt). Uruchomienie: `python3 tests/e2e/sample_service.py <katalog-roboczy> <port>`.
"""

import json
import os
import pwd
import secrets
import sys
import time
from email.message import EmailMessage
from pathlib import Path

KATALOG_APLIKACJI = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KATALOG_APLIKACJI))

from danaco_diagnostic.log import dziennik  # noqa: E402
from danaco_diagnostic.settings import SCIEZKA_USTAWIEN, wczytaj  # noqa: E402
from danaco_diagnostic.service import Usluga  # noqa: E402
from tests.base import zapisz_modul_hasla  # noqa: E402

USTAWIENIA_PRODUKCYJNE = SCIEZKA_USTAWIEN


def ustawienia_wersji() -> dict:
    """Ustawienia produkcji uzupełnione o pola, które zna dopiero testowana wersja (z jej pliku startowego serwera),
    tak samo jak zrobi to instalator przy wydaniu."""
    dane = json.loads(USTAWIENIA_PRODUKCYJNE.read_text(encoding="utf-8"))
    # Wartości startowe: obok app/ w wersji wydania, w app/diagnostic-config/ w programie zainstalowanym.
    szablony = KATALOG_APLIKACJI.parent / "diagnostic-config"
    if not szablony.is_dir():
        szablony = KATALOG_APLIKACJI / "diagnostic-config"
    szablon = szablony / f"settings-{dane['serwer']}.json"
    if szablon.is_file():
        startowe = json.loads(szablon.read_text(encoding="utf-8"))
        for klucz, wartosc in startowe.items():
            # Dziennik akcji produkcji wpisuje instalator; z pliku startowego nie trafia do kopii testowej (jej zapis tworzyłby katalog produkcji).
            if klucz != "katalog_logow":
                dane.setdefault(klucz, wartosc)
        # Tak jak instalator: nowe pola wewnątrz sekcji asystenta (np. `asystent.mowa.mowa_serwer`) trafiają do istniejących sekcji.
        asystent, asystent_startowy = dane.get("asystent"), startowe.get("asystent")
        if isinstance(asystent, dict) and isinstance(asystent_startowy, dict):
            for klucz, wartosc in asystent_startowy.items():
                asystent.setdefault(klucz, wartosc)
            mowa, mowa_startowa = asystent.get("mowa"), asystent_startowy.get("mowa")
            if isinstance(mowa, dict) and isinstance(mowa_startowa, dict):
                for klucz, wartosc in mowa_startowa.items():
                    mowa.setdefault(klucz, wartosc)
    return dane


def wlasciciel(katalog: Path) -> tuple[int, int]:
    st = katalog.stat()
    return st.st_uid, st.st_gid


def sasiedzi_przez_konto_testu(sasiedzi: list, konto: str) -> list:
    """Sąsiedzi, na których `run.sh` położył kopię testowanej wersji (aktywni, z `ssh`), łączą się kontem testu.

    Produkcyjne konto wejścia panelu (`danaco-diagnostic-remote`, od 16.10.2026) ma na drugim serwerze polecenie wymuszone
    `danaco-remote-command` i sudo tylko dla nakładki `/usr/local/sbin/danaco-diagnostic`, więc testowanej kopii z katalogu
    `DANACO_E2E_ZDALNY` nie wykona (odmowa „polecenie spoza listy konta”). Kopię instaluje tam `run.sh` z konta testu
    (właściciel katalogu roboczego, z sudo), więc to samo konto ją uruchamia: zamiast `ssh_konfiguracja` (klucz konta technicznego)
    `ssh_jako` z jego własną konfiguracją ssh i aliasem z pola `ssh`."""
    wynik = []
    for wpis in sasiedzi:
        if isinstance(wpis, dict) and wpis.get("ssh") and not wpis.get("wylaczony"):
            wpis = {**{k: v for k, v in wpis.items() if k != "ssh_konfiguracja"}, "ssh_konto": konto}
        wynik.append(wpis)
    return wynik


def ustawienia_odwiedzin_probnych(katalog: Path) -> dict:
    """Odwiedziny w teście: mały dziennik próbny zamiast dzienników produkcji, bez pobierania baz lokalizacji i bez Google."""
    dziennik = katalog / "logi" / "probny" / "produkcja" / "caddy" / "probna.access.log"
    dziennik.parent.mkdir(parents=True, exist_ok=True)
    caddyfile = katalog / "Caddyfile"
    caddyfile.write_text("probna.example.invalid {\n}\n", encoding="utf-8")
    teraz = time.time()
    wpisy = []
    for numer, (opoznienie, ip, uri, odsylacz) in enumerate([
        (3600, "203.0.113.10", "/", "https://www.google.com/"), (3540, "203.0.113.10", "/cennik", ""), (1800, "203.0.113.11", "/", ""), (600, "203.0.113.12", "/kontakt", "https://duckduckgo.com/"),
    ]):
        wpisy.append({
            "ts": teraz - opoznienie, "request": {"client_ip": ip, "remote_ip": ip, "host": "probna.example.invalid", "method": "GET", "uri": uri,
                                                  "headers": {"User-Agent": ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"], "Accept-Language": ["pl-PL"],
                                                              # Nagłówki nawigacji prawdziwej przeglądarki: bez nich wizyta jest automatem bez zasobów strony.
                                                              "Sec-Fetch-Dest": ["document"], "Sec-Fetch-Mode": ["navigate"], **({"Referer": [odsylacz]} if odsylacz else {})}},
            "status": 200, "size": 100 + numer, "resp_headers": {"Content-Type": ["text/html; charset=utf-8"]},
        })
        # Arkusz stylów pobrany przez stronę: mocny dowód przeglądarki, bez którego wizyta jest liczona jako niepewna.
        wpisy.append({
            "ts": teraz - opoznienie + 1, "request": {"client_ip": ip, "remote_ip": ip, "host": "probna.example.invalid", "method": "GET", "uri": "/styl.css",
                                                      "headers": {"User-Agent": ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"], "Accept-Language": ["pl-PL"],
                                                                  "Sec-Fetch-Dest": ["style"], "Sec-Fetch-Mode": ["no-cors"], "Referer": ["https://probna.example.invalid" + uri]}},
            "status": 200, "size": 2000, "resp_headers": {"Content-Type": ["text/css; charset=utf-8"]},
        })
    dziennik.write_text("".join(json.dumps(w) + "\n" for w in wpisy), encoding="utf-8")
    return {"wlaczone": True, "katalogi_dziennikow": [str(katalog / "logi")], "konfiguracje_caddy": [str(caddyfile)], "witryny": ["probna.example.invalid"],
            "geolokalizacja": False, "search_console": None, "co_ile_s": 10}


def ustawienia_asystenta_probnego(asystent: dict, katalog: Path) -> dict:
    """Rozmowy próbne leżą w katalogu testu, a proces asystenta uruchamia testowany kod (jak `pliki.program_lokalny`), nie program zainstalowany
    na produkcji. Program Code CLI i jego wersję wyznacza miejsce z ustawień (`asystent.miejsce`, domyślnie `diagnostic/asystent`)."""
    return {**asystent, "katalog_roboczy": str(katalog / "asystent"),
            "program": ["/usr/bin/env", f"PYTHONPATH={KATALOG_APLIKACJI}", "PYTHONDONTWRITEBYTECODE=1", "/usr/bin/python3", "-s", "-m", "danaco_diagnostic"]}


def przygotuj(katalog: Path, port: int) -> Path:
    """Ustawienia testu: kopia ustawień tego serwera z własnym portem, katalogami i hasłem próbnym."""
    for podkatalog in ("wyjscie", "stan", "poczta"):
        (katalog / podkatalog).mkdir(parents=True, exist_ok=True)
    aplikacja = katalog / "wyjscie" / "app"
    if not aplikacja.exists():
        aplikacja.symlink_to(KATALOG_APLIKACJI)
    haslo = secrets.token_urlsafe(12)
    modul = zapisz_modul_hasla(katalog, haslo)
    deskryptor = os.open(katalog / "haslo-probne", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as plik:
        plik.write(haslo)
    # Hasło próbne i wiadomości czyta scenariusz uruchomiony z konta, do którego należy katalog roboczy.
    for sciezka in (katalog / "haslo-probne", katalog / "poczta"):
        os.chown(sciezka, *wlasciciel(katalog))
    dane = ustawienia_wersji()
    if isinstance(dane.get("asystent"), dict):
        dane["asystent"] = ustawienia_asystenta_probnego(dane["asystent"], katalog)
    dane["odwiedziny"] = ustawienia_odwiedzin_probnych(katalog)
    konto_testu = pwd.getpwuid(wlasciciel(katalog)[0]).pw_name
    if os.environ.get("DANACO_E2E_ZDALNY") and isinstance(dane.get("sasiedzi"), list):
        dane["sasiedzi"] = sasiedzi_przez_konto_testu(dane["sasiedzi"], konto_testu)
    # Dodawanie serwera ze strony łączy się z nowym serwerem kontem `konto_dodawania_serwerow` (bez wartości domyślnej w kodzie; na serwerze
    # bez tego pola produkcja ma dodawanie wyłączone). Próba sprawdza przebieg z prawdziwym ssh, więc bez konta w produkcji używa konta testu.
    if not dane.get("konto_dodawania_serwerow"):
        dane["konto_dodawania_serwerow"] = konto_testu
    dane.update({
        # Usługa próbna sama przyjmuje hasło i wydaje polecenia, także gdy serwer testu (np. danaco-nexus) w produkcji tylko odczytuje stan, a naprawy robi drugi serwer.
        "serwer_akcji": dane["serwer"],
        # Dziennik akcji próby zostaje w jej katalogu: produkcyjny (katalog_logow) nie dostaje wpisów z testu.
        "wyjscie": str(katalog / "wyjscie"), "katalog_logow": None, "port": port, "nasluch": ["127.0.0.1"], "adresy_strony": [f"http://127.0.0.1:{port}"],
        "port_caddy": None, "gniazdo_caddy": None, "adres_publiczny": None, "haslo_modul": str(modul), "katalog_stanu": str(katalog / "stan"),
        "profil": str(katalog / "wlasciciel.json"), "email_wlasciciela": "wlasciciel@example.invalid",
        "poczta": {"serwer": "poczta.example.invalid", "port": 587, "nadawca": "noreply@example.invalid", "plik_hasla": str(katalog / "brak")},
    })
    plik_ustawien = katalog / "settings.json"
    plik_ustawien.write_text(json.dumps(dane, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return plik_ustawien


def plik_ustawien_lokalnych(katalog: Path) -> Path:
    """Ustawienia tego serwera dla operacji na plikach: produkcyjne uzupełnione o pola testowanej wersji."""
    plik = katalog / "ustawienia-plikow.json"
    dane = ustawienia_wersji()
    # Operacje na plikach zapisują własne dzienniki (np. cofanie uprawnień) w katalogu dzienników z ustawień: w próbie ma on leżeć w katalogu próbnym,
    # nie w katalogu dzienników produkcji.
    dane["katalog_logow"] = str(katalog / "logi-operacji")
    plik.write_text(json.dumps(dane, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return plik


def main() -> int:
    katalog, port = Path(sys.argv[1]).resolve(), int(sys.argv[2])
    plik_ustawien = przygotuj(katalog, port)
    # Pakiet `testy` wycisza dziennik (importuje go moduł hasła); usługa próbna ma pokazywać błędy w dzienniku swojej jednostki, nie pod identyfikatorem produkcji.
    dziennik.ustaw_odbiorce(lambda poziom, tekst: print(f"[{poziom}] {tekst}", file=sys.stderr, flush=True))
    usluga = Usluga(wczytaj(plik_ustawien), plik_ustawien)
    zablokuj_polecenia_do_serwera_akcji_produkcji(usluga.sasiedzi, ustawienia_wersji()["serwer_akcji"])
    licznik = iter(range(1, 1_000_000))

    def zapisz_wiadomosc(wiadomosc: EmailMessage) -> None:
        numer = next(licznik)
        (katalog / "poczta" / f"{numer:04d}.eml").write_bytes(bytes(wiadomosc))
        tekst = katalog / "poczta" / f"{numer:04d}.txt"
        tekst.write_text(wiadomosc.get_body(("plain",)).get_content(), encoding="utf-8")
        os.chown(tekst, *wlasciciel(katalog))
    usluga.logowanie.poczta._wyslij_smtp = zapisz_wiadomosc
    # Operacje na plikach wykonuje testowana wersja programu, nie zainstalowana na produkcji: na tym serwerze z katalogu
    # wersji, na pozostałych z kopii, którą run.sh wysyła do DANACO_E2E_ZDALNY (razem z ustawieniami uzupełnionymi
    # o nowe pola).
    usluga.pliki.program_lokalny = ["/usr/bin/env", f"PYTHONPATH={KATALOG_APLIKACJI}", "PYTHONDONTWRITEBYTECODE=1",
                                    "/usr/bin/python3", "-s", "-m", "danaco_diagnostic", "--ustawienia", str(plik_ustawien_lokalnych(katalog))]
    # Zlecenia poczty (serwer pocztowy na tym serwerze) idą tym samym kodem testowanej wersji, nie produkcyjną nakładką.
    usluga.zarzadzanie_poczta.program_lokalny = list(usluga.pliki.program_lokalny)
    zdalny = os.environ.get("DANACO_E2E_ZDALNY")
    if zdalny:
        usluga.pliki.program_zdalny = ["/usr/bin/env", f"PYTHONPATH={zdalny}/app", "PYTHONDONTWRITEBYTECODE=1",
                                       "/usr/bin/python3", "-s", "-m", "danaco_diagnostic", "--ustawienia", f"{zdalny}/settings.json"]
        # Odwiedziny, poczta, zadania i odczyty zarządzania na drugim serwerze też wykonuje testowany kod, a nie produkcyjna nakładka.
        for obiekt in (usluga.odwiedziny, usluga.zarzadzanie_poczta, usluga.zadania_serwerow, usluga.odczyty):
            obiekt.program_zdalny = list(usluga.pliki.program_zdalny)
    zapisz_konto_probne(katalog, usluga.uwierzytelnianie.wydaj_konto_probne())
    return usluga.uruchom()


def zablokuj_polecenia_do_serwera_akcji_produkcji(sasiedzi, serwer_akcji_produkcji: str) -> None:
    """Usługa próbna uznaje siebie za serwer akcji (`przygotuj`), ale jej sąsiad o adresie produkcyjnym jest prawdziwym serwerem akcji: produkcyjna
    usługa takiego serwera odmawia każdego polecenia podpisanego i wpisuje odmowę do swojego dziennika. Polecenia z próby nie opuszczają więc
    próby; operacje na plikach drugiego serwera idą kopią testowanej wersji przez SSH, a nie poleceniami podpisanymi."""
    przyjmuje = sasiedzi.przyjmuje_polecenia
    sasiedzi.przyjmuje_polecenia = lambda serwer: serwer != serwer_akcji_produkcji and przyjmuje(serwer)


def zapisz_konto_probne(katalog: Path, klucz: str) -> None:
    """Konto próbne panelu: klucz sesji roli „dowody” (tylko odczyt, 24 h, tylko ta usługa próbna) w pliku 0600 konta
    testu `<katalog>/konto-probne`. Klucz nie trafia do dziennika ani na wyjście; scenariusz wstawia go do `sessionStorage` strony."""
    plik = katalog / "konto-probne"
    deskryptor = os.open(plik, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as cel:
        cel.write(klucz)
    os.chown(plik, *wlasciciel(katalog))


if __name__ == "__main__":
    sys.exit(main())
