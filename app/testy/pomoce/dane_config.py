"""Dane próbne widoków Danaco Config i repozytorium konfiguracji w kształcie odpowiedzi usługi, liczone prawdziwym kodem zaplecza na próbnych
repozytoriach git, magazynach Code CLI i dziennikach uruchomień (mock `danaco-code-cli` jak w testach zaplecza).

Odpowiedzi trafiają do plików JSON czytanych przez serwer próbny API przeglądarkowych scenariuszy i zrzutów ekranu. Skróty rewizji, czasy zatwierdzeń,
identyfikatory propozycji i ścieżki katalogu testu są po zebraniu zamieniane na stałe wartości, więc te same dane dają te same zrzuty."""

import copy
import dataclasses
import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import akcje, config_akcje, config_historia, config_hooki_zainstalowane, config_hooks, config_katalog, config_kod, config_raport, config_wersje, config_zapis, eksplorator
from danaco_diagnostic.config_uruchomienia import RejestrUruchomien
from danaco_diagnostic.domeny.konfiguracja_code_cli.miejsca import nowe_miejsce
from danaco_diagnostic.domeny.konfiguracja_code_cli.zasoby import instrukcje, mcp as edytor_mcp, podagenci, polityka, potok, zakres, zmienne_danaco
from danaco_diagnostic.eksplorator import BladPliku
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from testy.pomoce.konfiguracja_code_cli import (
    KONTO_AGENTA, KONTO_ASYSTENTA, KONTO_WLASCICIELA, MIEJSCE_ASYSTENT, git, uruchomienie_z_polecenia, zbuduj_repozytorium, zloz_stan, zapisz_json,
)
from testy.pomoce.repozytorium_probne import KATALOG, PLIK_SUDOERS, PrzypadekZRepozytorium
from testy.test_config_zapis import Serwer

DOBA = 86400.0
SERWER_ZAPISU = "danaco-nexus"
DRUGI_SERWER = "danaco-server"
IDENTYFIKATOR = "diagnostic/asystent"
MIEJSCE_KANCELARII = "e-kancelaria/asystent-klienta"
MIEJSCE_OBSLUGI = "nexus/obsluga-zapytan"
PODGLAD_GLOWNY = {"miejsce": IDENTYFIKATOR, "pola": {"model": "claude-sonnet-5-5", "uprawnienia.tryb": "plan"}, "tresc": {"styl": "Krótko i rzeczowo."}}
PODGLAD_DROBNY = {"miejsce": IDENTYFIKATOR, "pola": {"pamiec.dni": 31}, "tresc": {}}
PLIK_DOKUMENTACJI = f"{KATALOG}/docs/zasady-serwera.md"
PLIK_USTAWIEN = f"{KATALOG}/rules/zwykly.conf"
PLIK_NA_ZYWO = f"{KATALOG}/rules/zywy.conf"
PLIK_KRYTYCZNY = PLIK_SUDOERS  # nazwę pliku (konto właściciela) ustawia pomoc testów w jednym miejscu
PLIK_JSON = f"{KATALOG}/rules/dane.json"
PLIK_NIEZATWIERDZONY = "README.md"
PLIK_NOWY = f"{KATALOG}/rules/nowy.conf"
DOPISEK = "w=4\n"
STATUSY_BLEDOW = {
    "walidacja-nieudana": 422, "nie-ma": 404, "plik-binarny": 409, "sciezka-chroniona": 403, "za-duzy": 413, "plik-zmieniony": 409, "dowiazanie": 409,
    "konfiguracja-niedostepna": 503, "rewizja-nieznana": 404, "brak-zmian": 400,
}


def _iso(teraz: float, wstecz: float) -> str:
    return datetime.fromtimestamp(teraz - wstecz, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stan_automatu(teraz: float, przetestowana: bool) -> dict[str, Any]:
    """Stan automatu wersji w formacie 1 z dotychczasowymi kluczami etapu (`przedsionek`, czytane obok nowego `staging`); z wersją przetestowaną w staging
    i niewdrożoną na produkcję albo bez aktualizacji."""
    wersja = "2.1.299" if przetestowana else "2.1.296"
    stan: dict[str, Any] = {
        "format": 1, "serwer": SERWER_ZAPISU, "zapisano": _iso(teraz, 3600), "dostepna": {"wersja": wersja, "sprawdzono": _iso(teraz, 3600)},
        "przedsionek": {"wersja": wersja, "od": _iso(teraz, 30 * 3600 if przetestowana else 7200)}, "produkcja": {"wersja": "2.1.296", "od": _iso(teraz, 7 * DOBA)},
        "poprzednia_produkcja": {"wersja": "2.1.289", "od": _iso(teraz, 20 * DOBA)}, "wymagana_kontrola_produkcji": None, "wycofane": {},
        "automat": {"czas": _iso(teraz, 3600), "wynik": "przetestowano" if przetestowana else "aktualne", "przyczyny": []},
        "testy": {"przedsionek": {
            "etap": "przedsionek", "wersja": wersja, "czas": _iso(teraz, 31 * 3600 if przetestowana else 7100), "czas_trwania_s": 4.8, "wynik": "zaliczony", "przyczyny": [],
            "pozycje": [
                {"grupa": "code-cli", "nazwa": "wersja programu", "wynik": "ok", "opis": wersja},
                {"grupa": "model", "nazwa": "claude-haiku-5-5", "wynik": "uwaga", "opis": "jest tylko w katalogu opcji"},
            ],
        }},
        "ocena": {"kod": "brak-aktualizacji", "tekst": "brak nowszej wersji", "mozna_wdrozyc": False, "alarm": False, "wersja": None, "produkcja_najwczesniej": None},
    }
    if przetestowana:
        stan["ocena"] = {
            "kod": "przetestowana-mozna-wdrozyc", "tekst": "Wersja 2.1.299 przeszła test staging i czeka na przypięcie", "mozna_wdrozyc": True, "alarm": False,
            "wersja": wersja, "produkcja_najwczesniej": _iso(teraz, 30 * 3600),
        }
    return stan


def _miejsca_i_tresc() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, str]]]:
    glowne = copy.deepcopy(MIEJSCE_ASYSTENT)
    glowne["tresc"] = {"zrodlo": "repozytorium"}
    kancelaria = {**copy.deepcopy(glowne), "nazwa": "Asystent klienta e-kancelarii", "serwery": [DRUGI_SERWER], "konto": KONTO_AGENTA, "model": "claude-haiku-5-5", "wysilek": "low"}
    obsluga = {**copy.deepcopy(glowne), "nazwa": "Obsługa zapytań Nexusa", "serwery": [SERWER_ZAPISU], "mcp": [], "wysilek": "high", "konta": ["konto-2", "konto-1"]}
    miejsca = {IDENTYFIKATOR: glowne, MIEJSCE_KANCELARII: kancelaria, MIEJSCE_OBSLUGI: obsluga}
    tresc = {identyfikator: {"instrukcja": "Pracuj po polsku i odpowiadaj rzeczowo.", "zasady": "Nie ujawniaj sekretów i danych klientów."} for identyfikator in miejsca}
    return miejsca, tresc


class _Sprzet:
    """Dwa próbne serwery z tym samym rejestrem miejsc, uruchomieniami i stanem automatu wersji."""

    def __init__(self, katalog: Path, teraz: float) -> None:
        self.teraz = teraz
        self.miejsca, self.tresc = _miejsca_i_tresc()
        sasiad = [{"serwer": DRUGI_SERWER, "adresy": ["http://10.77.0.1:8960"], "ssh": DRUGI_SERWER, "ssh_konto": KONTO_WLASCICIELA}]
        katalog_a, katalog_b = katalog / "nexus", katalog / "server"
        for k in (katalog_a, katalog_b):
            k.mkdir(parents=True)
        self.a = Serwer(katalog_a, SERWER_ZAPISU, repozytorium=zbuduj_repozytorium(katalog_a, self.miejsca, self.tresc), sasiedzi=sasiad)
        self.b = Serwer(katalog_b, DRUGI_SERWER, repozytorium=zbuduj_repozytorium(katalog_b, self.miejsca, self.tresc), publikacja=False)
        self.zdalne = katalog / "zdalne.git"
        subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(self.zdalne)], check=True)
        git(self.a.korzen, "remote", "add", "origin", str(self.zdalne))
        git(self.a.korzen, "push", "--quiet", "origin", "main")
        self.licznik = 0
        self.zlozone: dict[tuple[str, str], Path] = {}
        for s in (self.a, self.b):
            for identyfikator, pola in self.miejsca.items():
                if s.u.serwer in pola["serwery"]:
                    projekt, nazwa = identyfikator.split("/")
                    self.zlozone[(s.u.serwer, identyfikator)] = zloz_stan(s.magazyn, projekt, nazwa, pola)
        self.dzienniki = {s.u.serwer: RejestrUruchomien(lambda s=s: s.u.katalog_danych_config, lambda: 30, zegar=lambda: teraz) for s in (self.a, self.b)}

    def uruchom(self, serwer: Serwer, identyfikator: str | None, wstecz: float, **nadpisania: Any) -> dict[str, Any]:
        self.licznik += 1
        start = self.teraz - wstecz
        if identyfikator is None:
            domyslne: dict[str, Any] = {"exe": "/usr/local/bin/claude", "argv": ["claude", "-p"], "zmienne": {"CLAUDE_CONFIG_DIR": "/srv/aplikacje/konfiguracja"}, "cgroup": "/system.slice/e-kancelaria.service"}
            zloz = self.zlozone[(self.a.u.serwer, IDENTYFIKATOR)] if (self.a.u.serwer, IDENTYFIKATOR) in self.zlozone else next(iter(self.zlozone.values()))
            rekord = uruchomienie_z_polecenia(zloz, serwer.magazyn, serwer=serwer.u.serwer, pid=7000 + self.licznik, start=start, **{**domyslne, **nadpisania})
        else:
            rekord = uruchomienie_z_polecenia(self.zlozone[(serwer.u.serwer, identyfikator)], serwer.magazyn, serwer=serwer.u.serwer, pid=6000 + self.licznik, start=start, **nadpisania)
        rekord["wykryto"] = start
        self.dzienniki[serwer.u.serwer].dodaj(rekord, "zdarzenie")
        return rekord

    def uruchomienia(self) -> None:
        zywe = self.uruchom(self.a, IDENTYFIKATOR, 5 * DOBA)
        self.uruchom(self.a, IDENTYFIKATOR, 2 * DOBA)
        self.uruchom(self.a, IDENTYFIKATOR, 3 * 3600)
        self.uruchom(self.a, IDENTYFIKATOR, 20 * 60)
        self.uruchom(self.a, MIEJSCE_OBSLUGI, 90 * 60)
        self.uruchom(self.a, MIEJSCE_OBSLUGI, 10 * 60)
        self.uruchom(self.a, None, 900)
        self.uruchom(self.a, None, 300)
        self.uruchom(self.b, MIEJSCE_KANCELARII, 3600)
        self.uruchom(self.b, MIEJSCE_KANCELARII, 1800, argv=["claude", "-p", "--model", "claude-sonnet-5-5"])
        self.uruchom(self.b, None, 100, konto=KONTO_AGENTA)
        config_raport.zapisz_statystyki(self.a.u, {
            "tryb": "zdarzenia+skan", "powod": None, "od": self.teraz - 6 * DOBA, "zdarzenia_exec": 48210, "rozpoznane": 311, "bez_odczytu": 3, "nieodczytane_zdarzenia": 3,
            "przepelnienia_bufora": 0, "odrzucone_przez_limit": 0, "krotkie_procesy_pewne": True, "zywe": [zywe["klucz"]],
        }, self.teraz - 10)
        config_raport.zapisz_statystyki(self.b.u, {
            "tryb": "skan", "powod": "brak uprawnień do konektora procesów jądra", "od": self.teraz - 2 * DOBA, "zdarzenia_exec": 0, "rozpoznane": 42, "bez_odczytu": 0,
            "nieodczytane_zdarzenia": 0, "przepelnienia_bufora": 0, "odrzucone_przez_limit": 0, "krotkie_procesy_pewne": False,
        }, self.teraz - 10)

    def kod_projektow(self, katalog: Path) -> None:
        projekty = katalog / "projekty"
        (projekty / "e-kancelaria").mkdir(parents=True)
        (projekty / "e-kancelaria" / "asystent.py").write_text(
            'import subprocess\nSYSTEM_PROMPT = """Jesteś asystentem kancelarii."""\nsubprocess.run(["claude", "-p", "--model", "claude-sonnet-5-5"])\n', encoding="utf-8")
        (projekty / "raporty").mkdir(parents=True)
        (projekty / "raporty" / "generuj.py").write_text("import anthropic\nklient = anthropic.Anthropic()\n", encoding="utf-8")
        for s in (self.a, self.b):
            ustawienia = dataclasses.replace(s.u, danaco_config=dataclasses.replace(s.u.danaco_config, katalogi_kodu=(projekty,)))
            config_kod.SkanerKodu(lambda u=ustawienia: u, lambda: [], zegar=lambda: self.teraz).skanuj()

    def raport(self) -> dict[str, Any]:
        wynik = config_raport.polacz({
            SERWER_ZAPISU: config_raport.raport_serwera(self.a.u, self.teraz, z_git=True), DRUGI_SERWER: config_raport.raport_serwera(self.b.u, self.teraz, z_git=True),
        }, {})
        wynik.update(wygenerowano=_iso(self.teraz, 0), serwer_zapisu=SERWER_ZAPISU, konta_claude=[
            {"nazwa": "konto-1", "odpoczywa_do": None, "limit": None},
            {"nazwa": "konto-2", "odpoczywa_do": _iso(self.teraz, -2 * 3600), "limit": "limit 5 godzin"},
        ])
        return wynik


def _opis(opis: Any) -> dict[str, Any]:
    return akcje._opis_przygotowania(*opis)


def _wynik_akcji(wynik: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(wynik))


def dane_danaco_config(katalog: Path, teraz: float) -> dict[str, Any]:
    """Odpowiedzi tras `/api/danaco-config/*` i akcji zakładki Danaco Config z prawdziwego kodu na próbnych serwerach."""
    # Katalog testu leży w drzewie z zapisem dla grupy, więc kontrola zaufanych ścieżek repozytorium jest w próbie spełniona z założenia.
    with mock.patch.object(eksplorator, "nazwy_zmienia_tylko_zaufany", return_value=True):
        return _dane_danaco_config(katalog, teraz)


def _dane_danaco_config(katalog: Path, teraz: float) -> dict[str, Any]:
    sprzet = _Sprzet(katalog, teraz)
    a, b = sprzet.a, sprzet.b
    zapisz_json(a.magazyn / "stan-automatu.json", stan_automatu(teraz, True))
    zapisz_json(b.magazyn / "stan-automatu.json", stan_automatu(teraz, False))
    sprzet.uruchomienia()
    sprzet.kod_projektow(katalog)
    raport = sprzet.raport()
    for miejsce, pola, tresc, autor in ((MIEJSCE_OBSLUGI, {"pamiec.dni": 45}, {}, "wlasciciel"), (IDENTYFIKATOR, {}, {"styl": "Krótko, bez ozdobników."}, "agent")):
        propozycja = config_zapis.przygotuj_propozycje(a.k, a.u, {"miejsce": miejsce, "pola": pola, "tresc": tresc, "autor": autor})
        config_zapis.zapisz(a.k, a.u, {"miejsce": miejsce, "propozycja": propozycja["propozycja"]})
    katalog_opcji = config_katalog.zbuduj(a.u)
    katalog_opcji["opcje"]["konta_systemowe"] = [{"wartosc": KONTO_WLASCICIELA}, {"wartosc": KONTO_ASYSTENTA}, {"wartosc": KONTO_AGENTA}, {"wartosc": "danaco-nexus"}]
    katalog_opcji["opcje"]["dziedziny_programow"] = [{"wartosc": "kod", "opis": "Programowanie i budowa aplikacji."}, {"wartosc": "diagnostyka", "opis": "Diagnoza stanu serwerów."}]
    miejsca = {identyfikator: config_zapis.szczegoly_miejsca(a.u, identyfikator) for identyfikator in sprzet.miejsca}
    historia = config_historia.historia(a.u, {"limit": 30})
    zmiany = {z["commit"]: config_historia.zmiana(a.u, z["commit"]) for z in historia["zmiany"] if z["miejsca"]}
    podglady = []
    for zadanie in (PODGLAD_GLOWNY, PODGLAD_DROBNY):
        odpowiedz = config_zapis.przygotuj_propozycje(a.k, a.u, dict(zadanie))
        podglady.append({"zadanie": zadanie, "odpowiedz": odpowiedz})
    pierwszy = next(z for z in historia["zmiany"] if z["autor"] == "wlasciciel")
    przygotowania = {
        "zapisz-konfiguracje-miejsca": _opis(config_akcje.przygotuj(a.k, a.u, "zapisz-konfiguracje-miejsca", {"miejsce": IDENTYFIKATOR, "propozycja": podglady[0]["odpowiedz"]["propozycja"]})),
        "cofnij-zmiane-konfiguracji": _opis(config_akcje.przygotuj(a.k, a.u, "cofnij-zmiane-konfiguracji", {"commit": pierwszy["pelny"]})),
        "opublikuj-konfiguracje": _opis(config_akcje.przygotuj(a.k, a.u, "opublikuj-konfiguracje", {})),
        "wdroz-konfiguracje-miejsca": _opis(config_akcje.przygotuj(b.k, b.u, "wdroz-konfiguracje-miejsca", {"miejsce": IDENTYFIKATOR})),
        "wroc-wersje-code-cli": _opis(config_wersje.przygotuj(b.k, b.u, "wroc-wersje-code-cli", {"etap": "produkcja"})),
        "przypnij-wersje-code-cli": _opis(config_wersje.przygotuj(a.k, a.u, "przypnij-wersje-code-cli", {"wersja": "2.1.299"})),
    }
    wyniki = {
        "zapisz-konfiguracje-miejsca": _wynik_akcji(config_akcje.wykonaj(a.k, a.u, "zapisz-konfiguracje-miejsca", {"miejsce": IDENTYFIKATOR, "propozycja": podglady[0]["odpowiedz"]["propozycja"]})),
        "cofnij-zmiane-konfiguracji": _wynik_akcji(config_akcje.wykonaj(a.k, a.u, "cofnij-zmiane-konfiguracji", {"commit": pierwszy["pelny"]})),
        "opublikuj-konfiguracje": _wynik_akcji(config_akcje.wykonaj(a.k, a.u, "opublikuj-konfiguracje", {})),
        "wdroz-konfiguracje-miejsca": {"komunikat": f"Pobrano konfigurację i złożono miejsce {IDENTYFIKATOR} na serwerze {DRUGI_SERWER}.", "szczegoly": {"skladanie": f"{IDENTYFIKATOR}: zastosowane"}},
        "wroc-wersje-code-cli": _wynik_akcji(config_wersje.wykonaj(b.k, b.u, "wroc-wersje-code-cli", {"etap": "produkcja"})),
        "przypnij-wersje-code-cli": _wynik_akcji(config_wersje.wykonaj(a.k, a.u, "przypnij-wersje-code-cli", {"wersja": "2.1.299"})),
    }
    # Zasoby spoza katalogu miejsca dokładają pliki i zatwierdzenie do repozytorium serwera zapisu, więc zbiera się je na końcu, po odczytach miejsc.
    zasoby = zbierz_zasoby(a, katalog / "katalog-programow")
    return normalizuj({
        "stale": {"identyfikator": IDENTYFIKATOR, "kancelaria": MIEJSCE_KANCELARII, "obsluga": MIEJSCE_OBSLUGI, "serwer_zapisu": SERWER_ZAPISU, "drugi_serwer": DRUGI_SERWER, "pierwszy_commit": pierwszy["pelny"]},
        "raport": raport, "katalog": katalog_opcji, "miejsca": miejsca, "historia": historia, "zmiany": zmiany, "podglady": podglady, "przygotowania": przygotowania, "wyniki": wyniki,
        "zasoby": zasoby,
    }, teraz, [str(katalog)])


# ---------------------------------------------------------------- repozytorium konfiguracji


class _Repozytorium(PrzypadekZRepozytorium):
    def runTest(self) -> None:
        raise NotImplementedError


DOKUMENT_POCZATKOWY = "# Zasady serwera\n\nSerwer ma jedno konto administracyjne.\nZmiany konfiguracji przechodzą przez repozytorium.\nKopie zapasowe robi automat.\n"


def _blad(wyjatek: BladPliku) -> dict[str, Any]:
    return {"blad": {"kod": wyjatek.kod, "komunikat": wyjatek.komunikat, "status": STATUSY_BLEDOW.get(wyjatek.kod, 400)}}


def _wykonaj(r: _Repozytorium, operacja: str, parametry: dict[str, Any] | None = None, tresc: str = "") -> dict[str, Any]:
    try:
        return r.wykonaj(operacja, parametry, tresc)
    except BladPliku as wyjatek:
        return _blad(wyjatek)


def dane_konfiguracji(katalog_roboczy: Path | None, teraz: float) -> dict[str, Any]:
    """Odpowiedzi tras `/api/konfiguracja/*` z prawdziwego repozytorium git z katalogami narzędzi: odczyty (stan, pliki, historia, różnice) i wyniki zmian."""
    r = _Repozytorium()
    r.setUp()
    try:
        return _zbierz_konfiguracje(r, teraz)
    finally:
        r.doCleanups()


def _zbierz_konfiguracje(r: _Repozytorium, teraz: float) -> dict[str, Any]:
    r.zapisz_plik(PLIK_DOKUMENTACJI, DOKUMENT_POCZATKOWY)
    r.git("add", "-A")
    r.git("commit", "-q", "-m", "Dodanie zasad serwera")
    r.zapisz_plik(PLIK_DOKUMENTACJI, DOKUMENT_POCZATKOWY.replace("jedno konto administracyjne", "dwa konta administracyjne") + "Hasła trzymamy w menedżerze sekretów.\n")
    r.git("commit", "-q", "-am", "Konta administracyjne i sekrety")
    r.git("mv", f"{KATALOG}/rules/dane.json", f"{KATALOG}/rules/dane-serwera.json")
    r.git("commit", "-q", "-m", "Zmiana nazwy pliku z danymi")
    r.zapisz_plik(PLIK_JSON.replace("dane.json", "dane-serwera.json"), '{"a": 2}\n')
    r.git("commit", "-q", "-am", "Zmiana wartości w danych")
    r.zapisz_plik(PLIK_DOKUMENTACJI, DOKUMENT_POCZATKOWY.replace("jedno konto administracyjne", "dwa konta administracyjne") + "Hasła trzymamy w menedżerze sekretów.\nDostęp SSH tylko kluczem.\n")
    r.zapisz_plik(PLIK_NIEZATWIERDZONY, "opis\nDrugi wiersz opisu.\n")
    r.zapisz_plik(PLIK_NOWY, "n=1\n")
    stan = r.wykonaj("stan")
    historia_repo = r.wykonaj("historia", {"limit": 30, "pomin": 0})
    pliki = r.wykonaj("pliki", {"rewizja": "robocza"})
    sciezki = [PLIK_DOKUMENTACJI, PLIK_USTAWIEN, PLIK_NA_ZYWO, PLIK_KRYTYCZNY, PLIK_JSON.replace("dane.json", "dane-serwera.json"), PLIK_NIEZATWIERDZONY, f"{KATALOG}/systemd/x.service"]
    pliki_tresc = {s: {"robocza": _wykonaj(r, "plik", {"sciezka": s})} for s in sciezki}
    historie = {"": historia_repo, **{s: _wykonaj(r, "historia", {"sciezka": s, "limit": 30, "pomin": 0}) for s in sciezki}}
    wszystkie_rewizje = {w["rewizja"] for h in historie.values() for w in h.get("wpisy", [])}
    zmiany = {rewizja: r.wykonaj("zmiana", {"rewizja": rewizja}) for rewizja in sorted(wszystkie_rewizje)}
    roznice: dict[str, Any] = {}
    for s in sciezki:
        for kontekst in (3, None):
            parametry = {"sciezka": s, "od": "HEAD", "do": "robocza", **({"kontekst": kontekst} if kontekst is not None else {})}
            roznice[f"{s}|HEAD|robocza|{kontekst}"] = _wykonaj(r, "roznica", parametry)
        for wpis in historie[s].get("wpisy", []):
            rodzic = (wpis["rodzice"] or [None])[0]
            if rodzic:
                for kontekst in (3, None):
                    parametry = {"sciezka": s, "od": rodzic, "do": wpis["rewizja"], **({"kontekst": kontekst} if kontekst is not None else {})}
                    if wpis.get("poprzednia_sciezka") and wpis["poprzednia_sciezka"] != s:
                        parametry["od_sciezka"] = wpis["poprzednia_sciezka"]
                    roznice[f"{s}|{rodzic}|{wpis['rewizja']}|{kontekst}"] = _wykonaj(r, "roznica", parametry)
            pliki_tresc[s][wpis["rewizja"]] = _wykonaj(r, "plik", {"sciezka": wpis.get("sciezka") or s, "rewizja": wpis["rewizja"]})
    sprawdzenia = {
        PLIK_USTAWIEN: _wykonaj(r, "sprawdz", {"sciezka": PLIK_USTAWIEN}, r.odczytaj(PLIK_USTAWIEN) + DOPISEK),
        PLIK_KRYTYCZNY: _wykonaj(r, "sprawdz", {"sciezka": PLIK_KRYTYCZNY}, r.odczytaj(PLIK_KRYTYCZNY) + "# komentarz\n"),
        PLIK_NA_ZYWO: _wykonaj(r, "sprawdz", {"sciezka": PLIK_NA_ZYWO}, r.odczytaj(PLIK_NA_ZYWO) + DOPISEK),
        PLIK_JSON.replace("dane.json", "dane-serwera.json"): _wykonaj(r, "sprawdz", {"sciezka": PLIK_JSON.replace("dane.json", "dane-serwera.json")}, '{"a": '),
    }
    zapisy = _zapisy(r)
    wdrozenia = {"sprawdz": _wykonaj(r, "wdroz", {"katalog": KATALOG, "tryb": "sprawdz"}), "wdroz": _wykonaj(r, "wdroz", {"katalog": KATALOG, "tryb": "wdroz"})}
    testy = _wykonaj(r, "testy", {"katalog": KATALOG})
    return normalizuj({
        "stale": {"dokumentacja": PLIK_DOKUMENTACJI, "ustawienia": PLIK_USTAWIEN, "na_zywo": PLIK_NA_ZYWO, "krytyczny": PLIK_KRYTYCZNY, "json": PLIK_JSON.replace("dane.json", "dane-serwera.json"),
                  "niezatwierdzony": PLIK_NIEZATWIERDZONY, "dopisek": DOPISEK, "katalog": KATALOG},
        "stan": stan, "pliki": pliki, "pliki_tresc": pliki_tresc, "historie": historie, "zmiany": zmiany, "roznice": roznice, "sprawdzenia": sprawdzenia, "zapisy": zapisy,
        "wdrozenia": wdrozenia, "testy": testy,
    }, teraz, [str(r.katalog)])


def _zapisy(r: _Repozytorium) -> dict[str, Any]:
    """Wyniki zapisu i cofnięcia z prawdziwego kodu; zapisy zmieniają repozytorium, więc robi się je po zebraniu odczytów."""
    wynik: dict[str, Any] = {}
    wersja = r.wykonaj("plik", {"sciezka": PLIK_USTAWIEN})["zmieniono_ns"]
    wynik["zapisano"] = _wykonaj(r, "zapisz", {"sciezka": PLIK_USTAWIEN, "komunikat": "Dopisanie zmiennej w", "zmieniono_ns": wersja, "testy": True, "wdroz": True}, r.odczytaj(PLIK_USTAWIEN) + DOPISEK)
    wersja_krytycznego = r.wykonaj("plik", {"sciezka": PLIK_KRYTYCZNY})["zmieniono_ns"]
    tresc_krytyczna = r.odczytaj(PLIK_KRYTYCZNY) + "# komentarz\n"
    wynik["wymaga_potwierdzenia"] = _wykonaj(r, "zapisz", {"sciezka": PLIK_KRYTYCZNY, "komunikat": "Komentarz w sudoers", "zmieniono_ns": wersja_krytycznego}, tresc_krytyczna)
    wynik["zapisano_po_potwierdzeniu"] = _wykonaj(r, "zapisz", {"sciezka": PLIK_KRYTYCZNY, "komunikat": "Komentarz w sudoers", "zmieniono_ns": wersja_krytycznego, "potwierdzam": PLIK_KRYTYCZNY}, tresc_krytyczna)
    plik_niepowodzenia = r.korzen / KATALOG / "tests" / "niech-sie-nie-uda"
    plik_niepowodzenia.write_text("", encoding="utf-8")
    wersja_json = r.wykonaj("plik", {"sciezka": PLIK_JSON.replace("dane.json", "dane-serwera.json")})["zmieniono_ns"]
    wynik["testy_nieudane"] = _wykonaj(r, "zapisz", {"sciezka": PLIK_JSON.replace("dane.json", "dane-serwera.json"), "komunikat": "Zmiana danych", "zmieniono_ns": wersja_json, "testy": True}, '{"a": 3}\n')
    plik_niepowodzenia.unlink()
    wynik["walidacja_nieudana"] = _wykonaj(r, "zapisz", {"sciezka": PLIK_JSON.replace("dane.json", "dane-serwera.json"), "komunikat": "Zła składnia", "zmieniono_ns": wersja_json}, '{"a": ')
    wynik["cofnieto"] = _wykonaj(r, "cofnij", {"rewizja": wynik["zapisano_po_potwierdzeniu"]["rewizja"], "potwierdzam": wynik["zapisano_po_potwierdzeniu"]["rewizja"]})
    return wynik


# ---------------------------------------------------------------- zastąpienie wartości zmiennych stałymi

WZOR_SKROTU_40 = re.compile(r"\b[0-9a-f]{40}\b")
WZOR_IDENTYFIKATORA_32 = re.compile(r"\b[0-9a-f]{32}\b")
WZOR_BAZY_PLIKOW_24 = re.compile(r"\b[0-9a-f]{24}\b")
WZOR_INDEKSU_LATY = re.compile(r"(?<=\\n)index ([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})")
WZOR_SUMY_64 = re.compile(r"\b[0-9a-f]{64}\b")
WZOR_SKROTU_7 = re.compile(r"(?<=[ \"(])(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7}(?=[ \",).:])")
WZOR_CZASU_URUCHOMIENIA = re.compile(r"\"czas_s\": [0-9]+\.[0-9]+")
WZOR_WERSJI_PLIKU = re.compile(r"\b\d{9,}-\d+-\d+-\d+\b")


def _staly_skrot(numer: int) -> str:
    return hashlib.sha1(f"rewizja-{numer}".encode()).hexdigest()


def _ustaw_czasy_zatwierdzen(wezel: Any, numery: dict[str, int], teraz: float) -> None:
    """Rekord z rewizją i czasem (zatwierdzenie z gita) dostaje czas wyliczony z numeru rewizji; inne czasy w danych zostają."""
    if isinstance(wezel, dict):
        skrot = next((wezel[k] for k in ("rewizja", "pelny") if isinstance(wezel.get(k), str) and WZOR_SKROTU_40.fullmatch(wezel[k])), None)
        if skrot is not None and isinstance(wezel.get("czas"), str):
            numer = numery.setdefault(skrot, len(numery))
            wezel["czas"] = _iso(teraz, 3600 * 5 * (numer + 1))
        for wartosc in wezel.values():
            _ustaw_czasy_zatwierdzen(wartosc, numery, teraz)
    elif isinstance(wezel, list):
        for wartosc in wezel:
            _ustaw_czasy_zatwierdzen(wartosc, numery, teraz)


def normalizuj(dane: dict[str, Any], teraz: float, katalogi: list[str]) -> dict[str, Any]:
    """Zamienia skróty rewizji, identyfikatory propozycji, znaczniki wersji plików (`baza`), czasy zatwierdzeń, wersje plików i ścieżki katalogu testu na stałe wartości w kolejności pierwszego wystąpienia."""
    _ustaw_czasy_zatwierdzen(dane, {}, teraz)
    tekst = json.dumps(dane, ensure_ascii=False)
    # Wiersze „index <przed>..<po>” łat gita niosą skróty zawartości plików; zamieniane najpierw na liczby kolejne (bez liter, więc dalsze kroki ich nie ruszają), a skróty pustego pliku zostają.
    bloby: dict[str, str] = {}

    def stala_zawartosc(skrot: str) -> str:
        return skrot if set(skrot) == {"0"} else bloby.setdefault(skrot, str(1_000_000 + len(bloby)))

    tekst = WZOR_INDEKSU_LATY.sub(lambda m: f"index {stala_zawartosc(m.group(1))}..{stala_zawartosc(m.group(2))}", tekst)
    for katalog in sorted(katalogi, key=len, reverse=True):
        tekst = tekst.replace(katalog, "/srv/proba")
    kolejnosc: list[str] = []
    for znaleziony in WZOR_SKROTU_40.findall(tekst):
        if znaleziony not in kolejnosc:
            kolejnosc.append(znaleziony)
    for numer, skrot in enumerate(kolejnosc):
        stary, nowy = skrot, _staly_skrot(numer)
        for dlugosc in (40, 12, 8, 7):
            tekst = tekst.replace(stary[:dlugosc], nowy[:dlugosc])
    identyfikatory: list[str] = []
    for znaleziony in WZOR_IDENTYFIKATORA_32.findall(tekst):
        if znaleziony not in identyfikatory:
            identyfikatory.append(znaleziony)
    for numer, wartosc in enumerate(identyfikatory):
        tekst = tekst.replace(wartosc, hashlib.md5(f"propozycja-{numer}".encode()).hexdigest())
    bazy: list[str] = []
    for znaleziony in WZOR_BAZY_PLIKOW_24.findall(tekst):
        if znaleziony not in bazy:
            bazy.append(znaleziony)
    for numer, wartosc in enumerate(bazy):
        tekst = tekst.replace(wartosc, hashlib.sha1(f"baza-plikow-{numer}".encode()).hexdigest()[:24])
    przedrostki_znanych = {_staly_skrot(numer)[:7] for numer in range(len(kolejnosc))}
    for wzor, przedrostek, dlugosc in ((WZOR_SUMY_64, "suma", 64), (WZOR_SKROTU_7, "krotki", 7)):
        widziane: list[str] = []
        for znaleziony in wzor.findall(tekst):
            if znaleziony not in widziane and znaleziony not in przedrostki_znanych:
                widziane.append(znaleziony)
        for numer, wartosc in enumerate(widziane):
            tekst = re.sub(r"(?<![0-9a-f])" + wartosc + r"(?![0-9a-f])", hashlib.sha256(f"{przedrostek}-{numer}".encode()).hexdigest()[:dlugosc], tekst)
    tekst = WZOR_CZASU_URUCHOMIENIA.sub('"czas_s": 0.1', tekst)
    wersje: list[str] = []
    for znaleziony in WZOR_WERSJI_PLIKU.findall(tekst):
        if znaleziony not in wersje:
            wersje.append(znaleziony)
    for numer, wartosc in enumerate(wersje):
        tekst = tekst.replace(wartosc, f"1760000000{numer:03d}-1-1-1")
    return json.loads(tekst)


def zapisz_dane(katalog: Path, teraz: float, tmp: Path) -> None:
    """Zapisuje obie paczki danych jako `danaco-config.json` i `konfiguracja.json` w katalogu przeglądarkowych scenariuszy; `tmp` to osobny katalog roboczy do usunięcia po zbudowaniu."""
    robocze = tmp / "dane-config"
    robocze.mkdir(parents=True)
    try:
        zapisz_json(katalog / "danaco-config.json", dane_danaco_config(robocze, teraz))
        zapisz_json(katalog / "konfiguracja.json", dane_konfiguracji(None, teraz))
    finally:
        shutil.rmtree(robocze, ignore_errors=True)


# ---------------------------------------------------------------- miejsce w nowym układzie (sekcja Code CLI)


def dane_code_cli(katalog: Path, teraz: float) -> dict[str, Any]:
    """Odpowiedzi tras miejsca, podglądu i akcji zapisu dla miejsca w nowym układzie (`danaco-<projekt>-config/<miejsce>/`, dziewięć plików) oraz
    odpowiedź miejsca w dawnym układzie (pozycje Code CLI tylko do odczytu), z prawdziwego kodu zaplecza na próbnych repozytoriach. Zmiany
    pozycji Code CLI nakłada mock `config_zmiany.zastosuj_code_cli` z testów zapisu, więc dane nie zależą od katalogu Code CLI serwera."""
    from danaco_diagnostic import config_zmiany

    from testy.test_config_code_cli_zapis import mock_zastosuj_code_cli

    with mock.patch.object(eksplorator, "nazwy_zmienia_tylko_zaufany", return_value=True), \
            mock.patch.object(config_zmiany, "zastosuj_code_cli", mock_zastosuj_code_cli, create=True):
        return _dane_code_cli(katalog, teraz)


def _dane_code_cli(katalog: Path, teraz: float) -> dict[str, Any]:
    from testy.test_config_code_cli_zapis import ID, ZMIANA_TRZECH_PLIKOW, SerwerNowegoUkladu

    (katalog / "nowy").mkdir(parents=True)
    (katalog / "dawny").mkdir(parents=True)
    nowy = SerwerNowegoUkladu(katalog / "nowy", z_dawnym=True)
    dawny = Serwer(katalog / "dawny", SERWER_ZAPISU)
    zadanie = {"miejsce": ID, "pola": dict(ZMIANA_TRZECH_PLIKOW), "autor": "wlasciciel"}
    miejsce_przed = config_zapis.szczegoly_miejsca(nowy.u, ID)
    podglad = config_zapis.przygotuj_propozycje(nowy.k, nowy.u, {**zadanie, "baza": miejsce_przed["wersja"]})
    cel = {"miejsce": ID, "propozycja": podglad["propozycja"]}
    przygotowanie = _opis(config_akcje.przygotuj(nowy.k, nowy.u, config_akcje.ZAPISZ, cel))
    wynik = _wynik_akcji(config_akcje.wykonaj(nowy.k, nowy.u, config_akcje.ZAPISZ, cel))
    return normalizuj({
        "stale": {"identyfikator": ID, "serwer_zapisu": SERWER_ZAPISU},
        "miejsce": miejsce_przed, "podglad": {"zadanie": zadanie, "odpowiedz": podglad}, "przygotowanie": przygotowanie, "wynik": wynik,
        "miejsce_po_zapisie": config_zapis.szczegoly_miejsca(nowy.u, ID), "miejsce_dawne": config_zapis.szczegoly_miejsca(dawny.u, ID),
    }, teraz, [str(katalog)])

# ---------------------------------------------------------------- zasoby spoza katalogu miejsca (karta „Instrukcje i polityka”)

# Odczyty edytorów zasobów (instrukcje i bloki, narzędzia Danaco i programy, polityka serwera, podagenci, zmienne Danaco, szablony nowych miejsc, publikacja, historia zasobów,
# reguły hooków i hooki zainstalowane) w kształcie odpowiedzi usługi, liczone prawdziwym kodem zaplecza na repozytorium serwera zapisu. Serwer próbny API przeglądarkowych
# scenariuszy (`stub-config.cjs`) podaje je pod trasami `/api/danaco-config/*`; nowe scenariusze podkart korzystają z nich w fali 3, do tego czasu zasila je tylko kontrola
# kształtu danych (`test_dane_config.py`).

MIEJSCE_ZASOBOW = "diagnostic/tlumacz"
SERWERY_ZASOBOW = ("danaco-server", "danaco-nexus")
BLOK_WSPOLNY = "zasady-wspolne.md"
POLECENIE_STRAZY = "/usr/local/sbin/danaco-straze-hook"
POLITYKA = {
    "env": {"DANACO_JEZYK": "pl"}, "language": "polski", "claudeMdExcludes": ["**/archiwum/CLAUDE.md"],
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": f"{POLECENIE_STRAZY} narzedzie", "timeout": 15}]}]},
}
PROGRAMY = {"kod": "Programowanie i budowa aplikacji. Narzędzia do kodu.", "diagnostyka": "Diagnoza stanu serwerów. Narzędzia do odczytu stanu."}
ZAPIS_PODAGENTOW = {"rodzaj": "podagenci", "model_domyslny": {"ogolny": "claude-opus-5-5", "weryfikator": "claude-opus-5-5"}, "autor": "wlasciciel"}
PODGLAD_PODAGENTOW = {"rodzaj": "podagenci", "limit_jednoczesnych": 4, "autor": "wlasciciel"}


def _miejsce_zasobow() -> dict[str, dict[str, Any]]:
    """Miejsce w nowym układzie z instrukcją, blokiem wspólnym i narzędziami Danaco do pokazania w edytorach."""
    from testy.test_config_code_cli_zapis import PLIKI_NOWEGO_MIEJSCA

    pliki = copy.deepcopy(PLIKI_NOWEGO_MIEJSCA)
    projekt, nazwa = MIEJSCE_ZASOBOW.split("/")
    pliki["profile.json"]["nazwa"] = "Tłumacz dokumentów"
    pliki["narzedzia.json"] = {"wbudowane": ["Read"], "mcp": ["mcp__danaco-lex__szukaj"], "mcp_tylko_z_miejsca": True, "mcp_aplikacji": ["klient-kancelarii"],
                               "programy": {"wszystkie": False, "dziedziny": ["kod"], "programy": []}}
    pliki["instrukcja.json"] = {"sposob": "zastap", "przez": "flaga", "podstawa": f"{zakres.KATALOG_PROMPT}/{projekt}/{nazwa}/instrukcja.md",
                                "bloki": [f"{instrukcje.KATALOG_BLOKOW}/{BLOK_WSPOLNY}"], "dopisek_wlasciciela": "Odpowiadaj po polsku.", "dla_podagentow": True}
    return pliki


def _json_zasobow(dane: Any) -> str:
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


def _zapisz_zasob(korzen: Path, sciezka: str, tresc: str) -> None:
    plik = korzen / sciezka
    plik.parent.mkdir(parents=True, exist_ok=True)
    plik.write_text(tresc, encoding="utf-8")


def przygotuj_pliki_zasobow(korzen: Path, katalog_programow: Path) -> None:
    """Pliki zasobów w repozytorium serwera zapisu (jedno zatwierdzenie) i katalog programów poza repozytorium."""
    from testy.test_config_zasoby import PODAGENCI
    from testy.test_config_zmienne_danaco import REJESTR, ZASADY

    projekt, nazwa = MIEJSCE_ZASOBOW.split("/")
    for plik, dane in _miejsce_zasobow().items():
        _zapisz_zasob(korzen, f"danaco-code-cli-config/danaco-{projekt}-config/{nazwa}/{plik}", _json_zasobow(dane))
    _zapisz_zasob(korzen, instrukcje.PODSTAWA_WSPOLNA, "# Podstawa sesji\n\nPracuj po polsku i rzeczowo.\n")
    _zapisz_zasob(korzen, f"{instrukcje.KATALOG_BLOKOW}/{BLOK_WSPOLNY}", "# Zasady wspólne\n\nNie ujawniaj sekretów ani danych klientów.\n")
    _zapisz_zasob(korzen, f"{zakres.KATALOG_PROMPT}/{projekt}/{nazwa}/instrukcja.md", "# Tłumacz dokumentów\n\nTłumaczysz dokumenty kancelarii.\n")
    _zapisz_zasob(korzen, "danaco-mcp-programs-config/servers.tsv", "danaco-lex\t/usr/local/bin/danaco-lex-mcp\ndanaco-programs\t/usr/local/bin/danaco-programs-mcp\n")
    _zapisz_zasob(korzen, zakres.PLIK_PODAGENTOW, _json_zasobow(PODAGENCI))
    for serwer in SERWERY_ZASOBOW:
        _zapisz_zasob(korzen, polityka.sciezka_polityki(serwer), _json_zasobow(POLITYKA))
    _zapisz_zasob(korzen, polityka.MANIFEST_SERWERA, f"*\topis\t{POLECENIE_STRAZY}\n")
    _zapisz_zasob(korzen, zmienne_danaco.PLIK_ZMIENNYCH, _json_zasobow(REJESTR))
    _zapisz_zasob(korzen, zmienne_danaco.PLIK_ZASAD, _json_zasobow(ZASADY))
    _zapisz_zasob(korzen, f"{nowe_miejsce.KATALOG_SZABLONOW}/asystent-aplikacji/profile.json", _json_zasobow({"nazwa": "Asystent aplikacji", "opis": "Rozmowa użytkownika aplikacji z modelem."}))
    _zapisz_zasob(katalog_programow, "katalog/dzialy.json", _json_zasobow(PROGRAMY))
    _zapisz_zasob(katalog_programow, "katalog/rejestr/kod.json", _json_zasobow({"narzedzia": [{"polecenie": "danaco-lint"}, {"polecenie": "danaco-testy"}]}))
    git(korzen, "add", "-A")
    git(korzen, "commit", "--quiet", "-m", "Zasoby próbne: miejsce w nowym układzie, instrukcje, narzędzia, polityka, podagenci, zmienne, szablon")


def _blad_odczytu(wyjatek: Exception) -> dict[str, Any]:
    return {"blad": {"kod": getattr(wyjatek, "kod", "blad-wykonania"), "komunikat": getattr(wyjatek, "komunikat", str(wyjatek))}}


def _odczyt_zasobu(funkcja: Any, *argumenty: Any) -> dict[str, Any]:
    """Odpowiedź odczytu albo opis błędu usługi (`{"blad": {kod, komunikat}}`), jak zwraca go serwer próbny."""
    try:
        return funkcja(*argumenty)
    except BladAkcji as wyjatek:
        return _blad_odczytu(wyjatek)


def _statystyki_hookow(a: Any) -> dict[str, Any]:
    """Wywołania hooków z 24 godzin tego serwera; brak transkryptów nie blokuje wykazu hooków (jak w usłudze)."""
    try:
        return config_hooki_zainstalowane.statystyki(a.k)
    except Exception as wyjatek:  # noqa: BLE001 - brak statystyk nie może zablokować wykazu hooków
        return {"blad": str(wyjatek)[:300]}


def zbierz_zasoby(a: Any, katalog_programow: Path) -> dict[str, Any]:
    """Odczyty edytorów zasobów z serwera zapisu `a` (obiekt `Serwer` z `.u`, `.k`, `.korzen`): pliki zasobów powstają w jego repozytorium, jedna zmiana
    podagentów przechodzi cały potok (podgląd i zapis), żeby historia zasobów miała wpis z różnicami."""
    przygotuj_pliki_zasobow(a.korzen, katalog_programow)
    zapis = potok.przygotuj_propozycje(a.k, a.u, {**ZAPIS_PODAGENTOW, "baza": podagenci.odczytaj_podagentow(a.u)["baza"]})
    zapisano = potok.zapisz(a.k, a.u, {"zakres": potok.zakres("podagenci", podagenci.IDENTYFIKATOR), "propozycja": zapis["propozycja"]})
    zadanie_podgladu = {**PODGLAD_PODAGENTOW, "baza": podagenci.odczytaj_podagentow(a.u)["baza"]}
    podglad = potok.przygotuj_propozycje(a.k, a.u, dict(zadanie_podgladu))
    historia = potok.historia(a.u, {"limit": 60})
    with mock.patch.object(edytor_mcp, "KATALOG_PROGRAMOW", katalog_programow):
        programy = _odczyt_zasobu(edytor_mcp.odczytaj_programy, a.k)
    bloki = instrukcje.lista_blokow(a.u)
    return {
        "stale": {"miejsce": MIEJSCE_ZASOBOW, "blok": BLOK_WSPOLNY, "serwery": list(SERWERY_ZASOBOW), "commit_podagentow": zapisano["szczegoly"]["commit"]},
        "instrukcja": {MIEJSCE_ZASOBOW: instrukcje.odczytaj_instrukcje(a.u, MIEJSCE_ZASOBOW)},
        "bloki": bloki,
        "blok": {b["nazwa"]: instrukcje.odczytaj_blok(a.u, b["nazwa"]) for b in bloki["bloki"]},
        "mcp": {MIEJSCE_ZASOBOW: edytor_mcp.odczytaj_mcp(a.k, a.u, MIEJSCE_ZASOBOW)},
        "programy": programy,
        "polityka-serwera": {serwer: polityka.odczytaj_polityke(a.u, serwer) for serwer in SERWERY_ZASOBOW},
        "podagenci": podagenci.odczytaj_podagentow(a.u),
        "zmienne-danaco": zmienne_danaco.odczytaj(a.u),
        "szablony": nowe_miejsce.lista_szablonow(a.u),
        "publikacja": {"serwery": {a.u.serwer: potok.stan_publikacji(a.u)}, "niedostepne": {}},
        "historia-zasobow": historia,
        "zmiana-zasobu": {z["pelny"]: potok.zmiana(a.u, z["pelny"]) for z in historia["zmiany"]},
        "hooki": config_hooks.read_hooks(a.u),
        "hooki-zainstalowane": {**config_hooki_zainstalowane.zainstalowane(a.u), "statystyki": {a.u.serwer: _statystyki_hookow(a)}, "serwer": a.u.serwer},
        "podglad-zasobu": [{"zadanie": zadanie_podgladu, "odpowiedz": podglad}],
    }
