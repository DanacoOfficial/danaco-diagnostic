import contextlib
import dataclasses
import gc
import http.client
import json
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
import weakref
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import dziennik as modul_dziennika
from danaco_diagnostic.powiadomienia_push import KluczeVapid
from danaco_diagnostic.domeny.dostepy import akcje as dostepy_akcje
from danaco_diagnostic.domeny.konfiguracja_code_cli.zasoby import rejestr_rodzajow
from danaco_diagnostic.usluga import LIMIT_ODSWIEZENIA_KOSZA_S, LIMIT_PIERWSZEJ_PROBKI_S, Usluga, kompozycja, probka, watchdog
from danaco_diagnostic.usluga.ustawienia_zywe import UstawieniaZywe

from .podstawa import (
    HASLO_PROBNE,
    PrzypadekZKatalogiem,
    ustawienia_probne,
    zapisz_klucz,
    zapisz_modul_hasla,
)

SZABLON = Path(__file__).parent / "dane" / "szablon-probny.html"
PLIKI_APLIKACJI = Path(__file__).resolve().parents[1] / "szablon" / "aplikacja"


def wolny_port() -> int:
    with socket.socket() as gniazdo:
        gniazdo.bind(("127.0.0.1", 0))
        return gniazdo.getsockname()[1]


class PodstawaUslugi(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy: list[tuple[int, str]] = []
        zalozenie = mock.patch.object(modul_dziennika.dziennik, "_wyslij", lambda poziom, tekst: self.wpisy.append((poziom, tekst)))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.addCleanup(modul_dziennika.dziennik.ustaw_katalog_akcji, None)
        self.uslugi: list[Usluga] = []
        self.addCleanup(self.zatrzymaj_wszystkie)

    def zatrzymaj_wszystkie(self) -> None:
        for usluga in self.uslugi:
            usluga.zatrzymaj()

    def nowa(self, nazwa: str, port: int, **ustawienia) -> Usluga:
        katalog = self.katalog / nazwa
        (katalog / "wyjscie" / "app" / "szablon").mkdir(parents=True)
        shutil.copy(SZABLON, katalog / "wyjscie" / "app" / "szablon" / "index.html")
        u = ustawienia_probne(
            katalog, port=port, adresy_strony=[f"http://127.0.0.1:{port}"], co_ile_s={"probka": 1, "strona": 1, "sasiedzi": 1, "kosz": 900},
            klucz_serwerow=str(self.katalog / "klucz"), **ustawienia,
        )
        usluga = Usluga(u)
        self.uslugi.append(usluga)
        return usluga

    def pobierz(self, port: int, sciezka: str) -> tuple[int, dict[str, str], bytes]:
        polaczenie = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            polaczenie.request("GET", sciezka)
            odpowiedz = polaczenie.getresponse()
            return odpowiedz.status, {k.lower(): v for k, v in odpowiedz.getheaders()}, odpowiedz.read()
        finally:
            polaczenie.close()

    def czekaj(self, warunek, opis: str, limit_s: float = 15.0):
        koniec = time.monotonic() + limit_s
        while time.monotonic() < koniec:
            wynik = warunek()
            if wynik:
                return wynik
            time.sleep(0.1)
        raise AssertionError(f"Nie doczekano się: {opis}")


class TestUslugi(PodstawaUslugi):
    def test_stan_strona_i_pliki_stanu(self) -> None:
        port = wolny_port()
        usluga = self.nowa("a", port)
        usluga.start()
        status, naglowki, tresc = self.pobierz(port, "/api/stan")
        self.assertEqual(status, 200)
        zbiorczy = json.loads(tresc)
        lokalny = zbiorczy["serwery"]["danaco-nexus"]
        self.assertEqual((zbiorczy["wersja_kontraktu"], zbiorczy["kolejnosc"], zbiorczy["akcje_mozliwe"]), (1, ["danaco-nexus"], False))
        self.assertTrue({"procesor", "pamiec", "dyski", "uslugi", "kontenery", "procesy", "maszyny", "siec", "sesje", "kosz", "alarmy", "trend"} <= set(lokalny))
        self.assertGreater(lokalny["procesy"]["liczba"], 10)
        status, _, tresc = self.pobierz(port, "/api/stan/lokalny")
        self.assertEqual(json.loads(tresc)["serwer"], "danaco-nexus")
        strona = self.czekaj(lambda: (usluga.ustawienia.wyjscie / "index.html").exists() and (usluga.ustawienia.wyjscie / "index.html").read_text(encoding="utf-8"), "pierwszy index.html")
        osadzony = re.search(r'<script id="stan-poczatkowy" type="application/json">(.*?)</script>', strona, re.DOTALL).group(1)
        self.assertEqual(json.loads(osadzony)["zrodlo"], "danaco-nexus")
        self.assertNotIn("<script", osadzony)
        stan_json = json.loads((usluga.ustawienia.katalog_stanu / "stan.json").read_text(encoding="utf-8"))
        self.assertEqual(stan_json["serwer"], "danaco-nexus")
        self.assertTrue((usluga.ustawienia.katalog_stanu / "trend.json").exists())
        status, naglowki, tresc = self.pobierz(port, "/")
        self.assertEqual((status, naglowki["content-type"]), (200, "text/html; charset=utf-8"))
        self.assertIn("Szablon próbny", tresc.decode())

    def test_aplikacja_i_klucz_powiadomien_na_serwerze_naprawczym(self) -> None:
        port = wolny_port()
        usluga = self.nowa("a", port)
        shutil.copytree(PLIKI_APLIKACJI, usluga.ustawienia.katalog_aplikacji / "szablon" / "aplikacja")
        usluga.start()
        klucz = usluga.ustawienia.profil.parent / "vapid.key"
        self.assertEqual(klucz.stat().st_mode & 0o777, 0o600)
        for sciezka in ("/manifest.webmanifest", "/service-worker.js", "/ikony/ikona-192.png"):
            self.assertEqual(self.pobierz(port, sciezka)[0], 200, sciezka)
        status, _, tresc = self.pobierz(port, "/api/profil/powiadomienia")
        self.assertEqual((status, json.loads(tresc)["kod"]), (401, "sesja-wygasla"))
        publiczny = usluga.push.klucze.publiczny
        usluga.zatrzymaj()
        self.assertEqual(KluczeVapid(klucz).publiczny, publiczny)
        self.assertTrue(usluga.push.dostepne)

    def test_serwer_bez_poczty_nie_tworzy_klucza_powiadomien(self) -> None:
        usluga = self.nowa("b", wolny_port(), serwer="danaco-server", serwer_akcji="danaco-nexus")
        usluga.start()
        self.assertFalse((usluga.ustawienia.profil.parent / "vapid.key").exists())
        self.assertFalse(usluga.push.dostepne)

    def test_stan_jest_odswiezany_cyklicznie(self) -> None:
        port = wolny_port()
        usluga = self.nowa("a", port)
        usluga.start()
        pierwszy = json.loads(self.pobierz(port, "/api/stan/lokalny")[2])["zebrano"]
        self.czekaj(lambda: json.loads(self.pobierz(port, "/api/stan/lokalny")[2])["zebrano"] != pierwszy, "kolejna próbka stanu")

    def test_wolne_zbieranie_z_postepem_nie_zatrzymuje_watchdoga(self) -> None:
        """Przeciążony serwer wydłuża próbkę ponad dwie minuty, ale każde zakończone polecenie to postęp: wiek dla watchdoga liczy się od niego."""
        usluga = self.nowa("a", wolny_port())
        teraz = time.monotonic()
        with mock.patch.object(probka, "time", SimpleNamespace(monotonic=lambda: teraz + 300)):
            self.assertGreater(usluga.wiek_bez_postepu(), 290)
            usluga.probkowanie.zglos_postep()
            self.assertLess(usluga.wiek_bez_postepu(), 5)

    def test_swieza_usluga_liczy_wiek_bez_postepu_od_utworzenia_nie_od_rozruchu_systemu(self) -> None:
        """Przed pierwszą próbką watchdog ma dostawać zgłoszenia: wiek bez postępu nowej usługi jest bliski zera, a nie równy czasowi od rozruchu (A01-04)."""
        from danaco_diagnostic import usluga as modul_uslugi

        usluga = self.nowa("a", wolny_port())
        self.assertLess(usluga.wiek_bez_postepu(), 1.0)
        self.assertLess(usluga.wiek_bez_postepu(), modul_uslugi.MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S)
        self.assertEqual(modul_uslugi.MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S, modul_uslugi.MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S, "alias dawnej nazwy do fali 3")

    def test_po_zmianie_nie_czeka_na_probke_tylko_budzi_petle_zbierania(self) -> None:
        """Odpowiedź na akcję wraca od razu: `_po_zmianie` budzi pętlę zbierania, a ta zbiera nową próbkę zaraz potem, nie po pełnym odstępie (A01-35)."""
        usluga = self.nowa("a", wolny_port())
        usluga.ustawienia = dataclasses.replace(usluga.ustawienia, co_ile_s={**usluga.ustawienia.co_ile_s, "probka": 600})
        probki: list[float] = []
        usluga.probkowanie.probka = lambda: probki.append(time.monotonic())
        watek = threading.Thread(target=usluga.petle["zbieranie"].wykonaj, name="zbieranie-test", daemon=True)
        watek.start()
        self.addCleanup(watek.join, 5)
        self.addCleanup(usluga.probkowanie.probka_teraz.set)
        self.addCleanup(usluga._zatrzymaj.set)
        self.czekaj(lambda: len(probki) == 1, "pierwsza próbka pętli", 5)
        poczatek = time.monotonic()
        usluga.probkowanie.po_zmianie("danaco-nexus")
        self.assertLess(time.monotonic() - poczatek, 0.1, "wywołanie po akcji nie czeka na zebranie próbki")
        self.czekaj(lambda: len(probki) == 2, "próbka wymuszona akcją", 1.0)
        self.assertLess(probki[1] - poczatek, 1.0)
        usluga._zatrzymaj.set()
        usluga.probkowanie.probka_teraz.set()
        watek.join(2)
        self.assertFalse(watek.is_alive(), "zatrzymanie budzi pętlę czekającą na zdarzenie próbki")

    def test_okres_petli_jest_czytany_z_zywych_ustawien(self) -> None:
        """Zmiana ustawień ze strony (np. dodanie serwera) działa na pętle bez ponownego uruchomienia usługi."""
        usluga = self.nowa("a", wolny_port())
        z_ustawien = ("zbieranie", "sasiedzi", "strona")
        self.assertEqual({nazwa: usluga.petle[nazwa].okres_s() for nazwa in z_ustawien}, {"zbieranie": 1, "sasiedzi": 1, "strona": 1})
        usluga.zmien_ustawienia(dataclasses.replace(usluga.ustawienia, co_ile_s={**usluga.ustawienia.co_ile_s, "probka": 7, "sasiedzi": 8, "strona": 9}))
        self.assertEqual({nazwa: usluga.petle[nazwa].okres_s() for nazwa in z_ustawien}, {"zbieranie": 7, "sasiedzi": 8, "strona": 9})

    def test_blad_odpytywania_sasiadow_trafia_do_dziennika_i_nie_zatrzymuje_petli(self) -> None:
        """Dawna pętla sąsiadów nie łapała błędów: pierwszy wyjątek kończył wątek po cichu, a stan sąsiadów przestawał się odświeżać."""
        wywolania = iter([OSError("brak sieci"), *[None] * 100])
        obroty: queue.Queue[object] = queue.Queue()

        def odswiez(*_) -> None:
            wynik = next(wywolania)
            obroty.put(wynik)
            if wynik is not None:
                raise wynik

        with mock.patch("danaco_diagnostic.sasiedzi.Sasiedzi.odswiez_wszystkich", odswiez):
            usluga = self.nowa("a", wolny_port())
        petla = usluga.petle["sasiedzi"]
        petla.uruchom()
        self.addCleanup(petla.zatrzymaj, 5)
        self.assertIsInstance(obroty.get(timeout=5), OSError)
        self.assertIsNone(obroty.get(timeout=5), "po błędzie pętla robi następny obrót")
        self.assertTrue(any("zrodlo=sasiedzi" in tekst for _, tekst in self.wpisy), self.wpisy)

    def test_zakonczone_polecenia_i_sekcje_zglaszaja_postep(self) -> None:
        from danaco_diagnostic import stan as modul_stanu
        from danaco_diagnostic.kontekst import Kontekst

        zgloszenia: list[str] = []
        k = Kontekst(ustawienia_probne(self.katalog), wykonawca=lambda argv, czas_s: (0, ""), postep=lambda: zgloszenia.append("p"))
        k.uruchom(["true"])
        self.assertEqual(len(zgloszenia), 1)

        def blad(argv: list[str], czas_s: float) -> tuple[int, str]:
            raise OSError("brak")

        k.wykonawca = blad
        with self.assertRaises(OSError):
            k.uruchom(["true"])
        self.assertEqual(len(zgloszenia), 2, "postęp także po poleceniu, które się nie udało")
        self.assertEqual(modul_stanu._po(k, 5), 5)
        self.assertEqual(len(zgloszenia), 3)

    def test_uszkodzony_szablon_nie_wylacza_api(self) -> None:
        port = wolny_port()
        usluga = self.nowa("a", port)
        (usluga.ustawienia.katalog_aplikacji / "szablon" / "index.html").write_text("<p>bez miejsca na stan</p>", encoding="utf-8")
        usluga.start()
        self.assertEqual(self.pobierz(port, "/api/stan")[0], 200)
        self.assertEqual(self.pobierz(port, "/")[0], 503)
        self.czekaj(lambda: any("zrodlo=strona" in t for _, t in self.wpisy), "wpis o błędzie strony w dzienniku")
        self.assertFalse((usluga.ustawienia.wyjscie / "index.html").exists())

    def test_limit_zatrzymania_jednostki_miesci_odmontowanie_punktu_kopii(self) -> None:
        """Zatrzymanie usługi kończy wątki (do 5 s) i odmontowuje punkt kopii (do 30 s); `TimeoutStopSec` jednostki nie może być krótszy,
        bo systemd zabiłby usługę w trakcie odmontowania."""
        from danaco_diagnostic import usluga as modul_uslugi

        szablon = (Path(__file__).resolve().parents[1] / "systemd" / "danaco-diagnostic.service.szablon").read_text(encoding="utf-8")
        limit = int(re.search(r"^TimeoutStopSec=(\d+)$", szablon, re.MULTILINE).group(1))
        self.assertGreaterEqual(limit, modul_uslugi.LIMIT_KONCZENIA_WATKOW_S + modul_uslugi.LIMIT_ODMONTOWANIA_PRZY_ZATRZYMANIU_S + 10)

    def test_zatrzymanie_zamyka_port(self) -> None:
        port = wolny_port()
        usluga = self.nowa("a", port)
        usluga.start()
        usluga.zatrzymaj()
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1)

    def test_po_zatrzymaniu_watki_nie_pracuja(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga.start()
        watki = usluga.watki.wszystkie()
        self.assertEqual({w.name.rsplit(":", 1)[0] for w in watki}, {"http-127.0.0.1", "zbieranie", "sasiedzi", "punkty-kopii", "zlecenia-nadzor", "strony-sprawdzanie", "sprzatanie-prob", "strona"})
        usluga.zatrzymaj()
        self.assertEqual([w.name for w in watki if w.is_alive()], [])

    def test_zatrzymanie_zamyka_trwale_polaczenia_z_sasiadem(self) -> None:
        usluga = self.nowa("a", wolny_port(), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://127.0.0.1:9"], "ssh": "danaco-server", "ssh_konto": "danaco-official"}])
        with mock.patch("danaco_diagnostic.sasiedzi.PolaczenieSsh.zamknij") as zamknij:
            usluga.zatrzymaj()
        zamknij.assert_called_once_with()

    def test_akcje_wlaczone_gdy_haslo_ustawione(self) -> None:
        modul = zapisz_modul_hasla(self.katalog)
        zapisz_klucz(self.katalog)
        port = wolny_port()
        usluga = self.nowa("a", port, haslo_modul=str(modul))
        usluga.start()
        zbiorczy = json.loads(self.pobierz(port, "/api/stan")[2])
        self.assertEqual((zbiorczy["akcje_mozliwe"], zbiorczy["akcje_powod"]), (True, None))

    def test_sekcja_stron_i_jej_alarmy_trafiaja_do_stanu_serwera(self) -> None:
        from danaco_diagnostic.strony_sondy import Wynik
        caddy = self.katalog / "Caddyfile"
        caddy.write_text("a.test {\n\treverse_proxy 127.0.0.1:3000\n}\n", encoding="utf-8")
        strony = {"wlaczone": True, "adresy_wlasne": ["203.0.113.10"], "pliki_caddy": [str(caddy)], "ponowienia": 0, "potwierdzenia": 1}
        usluga = self.nowa("a", wolny_port(), strony=strony)
        usluga.monitor_stron._sonda = lambda cel, resolwer, ust, ehlo: Wynik(blad="odmowa")
        usluga.monitor_stron._resolwer = (usluga.ustawienia.strony.resolwery, mock.Mock(rozwiaz=lambda nazwa, typ: []))
        usluga.monitor_stron.cykl()
        usluga.probkowanie.probka()
        lokalny = usluga.probkowanie.lokalny
        self.assertTrue(lokalny["strony"]["dostepne"])
        self.assertEqual([c["id"] for c in lokalny["strony"]["cele"]], ["https:a.test"])
        alarm = next(a for a in lokalny["alarmy"] if a["obszar"] == "strony")
        self.assertEqual((alarm["poziom"], alarm["cel"], alarm["id"]), ("krytyczny", "https:a.test", "strony:https:a.test:krytyczny"))

    def test_bez_ustawien_stron_sekcja_mowi_ze_sprawdzanie_jest_wylaczone(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga.probkowanie.probka()
        lokalny = usluga.probkowanie.lokalny
        self.assertFalse(lokalny["strony"]["dostepne"])
        self.assertIn("wyłączone", lokalny["strony"]["powod"])
        self.assertFalse([a for a in lokalny["alarmy"] if a["obszar"] == "strony"])


class TestKompozycjiUslugi(PodstawaUslugi):
    """Kompozycja (`usluga/kompozycja.py`) i fasada: wstrzyknięcia do `Kontekst`, rejestracja rodzaju zasobu, sprzątanie prób hooków w wątku okresowym,
    jawne kroki startu i zatrzymania."""

    KROKI_STARTU = [
        "dziennik", "licznik postępu", "powiadomienia i terminale", "serwery HTTP", "zbieranie", "sąsiedzi", "punkty kopii", "nadzór zleceń",
        "sprawdzanie stron", "sprzątanie prób", "odwiedziny", "Danaco Config", "pierwsza próbka", "strona",
    ]
    KROKI_ZATRZYMANIA = [
        "sygnał zatrzymania", "próbkowanie", "terminale", "asystent", "odwiedziny", "Danaco Config", "serwery HTTP", "sesje logowania",
        "połączenia z sąsiadami", "wątki", "punkt kopii",
    ]

    def test_rodzaj_zasobu_dostepy_jest_rejestrowany_przy_skladaniu_uslugi(self) -> None:
        rejestr_rodzajow.wyrejestruj("dostepy")
        self.assertIsNone(rejestr_rodzajow.modul_rodzaju("dostepy"))
        self.nowa("a", wolny_port())
        self.assertIs(rejestr_rodzajow.modul_rodzaju("dostepy"), dostepy_akcje)

    def test_kontekst_probki_dostaje_sekcje_domen_od_kompozycji(self) -> None:
        usluga = self.nowa("a", wolny_port())
        w = usluga.wspolpracownicy
        zgloszenia: list[str] = []
        with mock.patch.object(kompozycja.raport_konfiguracji, "sekcja_stanu", return_value={"dostepne": True}) as sekcja:
            k = w.kontekst_probki(usluga.ustawienia, usluga.poprzednia, lambda: zgloszenia.append("postep"))
            self.assertEqual(k.sekcja_konfiguracji_code_cli(), {"dostepne": True})
        self.assertIs(sekcja.call_args.args[0].ustawienia, usluga.ustawienia, "dostawca sekcji dostaje ten sam kontekst, w którym zbiera się próbka")
        self.assertEqual(k.sekcja_stron, w.monitor_stron.sekcja)
        self.assertIs(k.poprzednia, usluga.poprzednia)
        k.postep()
        self.assertEqual(zgloszenia, ["postep"])

    def test_kontekst_probki_nie_tworzy_cyklu_zwalnianego_dopiero_przez_odsmiecanie(self) -> None:
        """Kontekst z listą procesów powstaje co próbkę: ma zniknąć z końcem próbki, a nie przy najbliższym pełnym przebiegu odśmiecania."""
        usluga = self.nowa("a", wolny_port())
        gc.disable()
        self.addCleanup(gc.enable)
        k = usluga.wspolpracownicy.kontekst_probki(usluga.ustawienia, usluga.poprzednia, lambda: None)
        odwolanie = weakref.ref(k)
        del k
        self.assertIsNone(odwolanie())

    def test_probka_zawiera_sekcje_konfiguracji_code_cli_wstrzyknieta_przez_kompozycje(self) -> None:
        usluga = self.nowa("a", wolny_port())
        wstrzykniete = {"dostepne": True, "zrodlo": "kompozycja"}
        with mock.patch.object(kompozycja.raport_konfiguracji, "sekcja_stanu", return_value=wstrzykniete):
            usluga.probkowanie.probka()
        self.assertEqual(usluga.probkowanie.lokalny["danaco_config"], wstrzykniete)

    def test_sprzatanie_prob_hookow_usuwa_pliki_starsze_niz_doba(self) -> None:
        usluga = self.nowa("a", wolny_port())
        katalog = usluga.ustawienia.katalog_danych_config / "hooki-proba"
        katalog.mkdir(parents=True)
        stary, swiezy = katalog / "stary.json", katalog / "swiezy.json"
        for plik in (stary, swiezy):
            plik.write_text("{}", encoding="utf-8")
        dwie_doby_temu = time.time() - 2 * 86400
        os.utime(stary, (dwie_doby_temu, dwie_doby_temu))
        self.assertEqual(kompozycja.sprzatnij_proby_hookow(usluga.ustawienia_zywe), 1)
        self.assertEqual((stary.exists(), swiezy.exists()), (False, True))

    def test_watek_okresowy_usuwa_stare_proby_hookow_po_starcie_uslugi(self) -> None:
        """Dawniej nikt nie wołał sprzątania: pliki prób reguł z zapisów rozmów rosły w katalogu danych bez końca."""
        usluga = self.nowa("a", wolny_port())
        katalog = usluga.ustawienia.katalog_danych_config / "hooki-proba"
        katalog.mkdir(parents=True)
        stary = katalog / "stary.json"
        stary.write_text("{}", encoding="utf-8")
        dwie_doby_temu = time.time() - 2 * 86400
        os.utime(stary, (dwie_doby_temu, dwie_doby_temu))
        usluga.start()
        self.czekaj(lambda: not stary.exists(), "usunięcie starej próby przez wątek sprzątania")
        self.assertIn("sprzatanie-prob", {w.name for w in usluga.watki.wszystkie()})

    def test_start_wraca_po_pierwszej_probce_a_nie_po_limicie_oczekiwania(self) -> None:
        usluga = self.nowa("a", wolny_port())
        poczatek = time.monotonic()
        usluga.start()
        self.assertLess(time.monotonic() - poczatek, LIMIT_PIERWSZEJ_PROBKI_S - 5)
        self.assertIsNotNone(usluga.probkowanie.lokalny, "po starcie jest już pierwsza próbka")

    def test_kroki_startu_i_zatrzymania_sa_jawne_i_w_ustalonej_kolejnosci(self) -> None:
        usluga = self.nowa("a", wolny_port())
        self.assertEqual([nazwa for nazwa, _ in usluga._kroki_startu()], self.KROKI_STARTU)
        self.assertEqual([nazwa for nazwa, _ in usluga._kroki_zatrzymania()], self.KROKI_ZATRZYMANIA)

    def test_start_i_zatrzymanie_wykonuja_kroki_po_kolei(self) -> None:
        usluga = self.nowa("a", wolny_port())
        kolejnosc: list[str] = []
        kroki = [(nazwa, partial(kolejnosc.append, nazwa)) for nazwa in ("pierwszy", "drugi", "trzeci")]
        with mock.patch.object(usluga, "_kroki_startu", return_value=kroki):
            usluga.start()
        with mock.patch.object(usluga, "_kroki_zatrzymania", return_value=kroki[::-1]):
            usluga.zatrzymaj()
        self.assertEqual(kolejnosc, ["pierwszy", "drugi", "trzeci", "trzeci", "drugi", "pierwszy"])

    def test_zatrzymanie_uslugi_ktora_nie_wystartowala_i_zatrzymanie_dwukrotne_sa_bezpieczne(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga.zatrzymaj()
        usluga.start()
        usluga.zatrzymaj()
        usluga.zatrzymaj()

    def test_fasada_wystawia_wspolpracownikow_pod_dawnymi_nazwami(self) -> None:
        usluga = self.nowa("a", wolny_port())
        w = usluga.wspolpracownicy
        self.assertEqual(
            [usluga.uwierzytelnianie, usluga.sasiedzi, usluga.akcje, usluga.logowanie, usluga.strona, usluga.pliki, usluga.odwiedziny, usluga.asystent,
             usluga.podglady_uprawnien, usluga.terminale, usluga.zarzadzanie_poczta, usluga.zadania_serwerow, usluga.odczyty, usluga.wyniki_maszyn, usluga.config,
             usluga.aplikacja, usluga.push, usluga.powiadomienia_alarmow, usluga.dodawanie, usluga.monitor_stron, usluga.trend],
            [w.uwierzytelnianie, w.sasiedzi, w.akcje, w.logowanie, w.strona, w.pliki, w.odwiedziny, w.asystent, w.podglady_uprawnien, w.terminale,
             w.poczta_serwerow, w.zadania_serwerow, w.odczyty, w.wyniki_maszyn, w.konfiguracja_code_cli, w.aplikacja, w.push, w.powiadomienia_alarmow,
             w.dodawanie, w.monitor_stron, w.trend],
        )

    def test_fasada_ma_wszystko_czego_warstwa_http_wymaga_od_uslugi(self) -> None:
        """Protokół usługi dla tras HTTP (dziś w `serwer`, po rozbiciu serwera w `http.zadanie`) wylicza atrybuty i metody; rozbicie usługi niczego z nich nie gubi."""
        from danaco_diagnostic import serwer

        protokol = getattr(serwer, "UslugaDlaHttp", None) or getattr(serwer, "Usluga", None)
        if protokol is None:
            self.skipTest("Protokół usługi dla HTTP przeniósł się poza `serwer`.")
        usluga = self.nowa("a", wolny_port())
        for nazwa in protokol.__annotations__:
            with self.subTest(atrybut=nazwa):
                self.assertTrue(hasattr(usluga, nazwa))
        for nazwa in ("akcje_dostepne", "stan_lokalny_json", "stan_zbiorczy_json", "strona_html", "po_zmianie_kosza"):
            with self.subTest(metoda=nazwa):
                self.assertTrue(callable(getattr(usluga, nazwa)))

    def test_akcja_na_tym_serwerze_budzi_petle_zbierania_a_asystent_czyta_stan_z_probkowania(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga.probkowanie.probka_teraz.clear()
        usluga.akcje.po_zmianie(usluga.ustawienia.serwer)
        self.assertTrue(usluga.probkowanie.probka_teraz.is_set())
        self.assertEqual(usluga.asystent._stan_json, usluga.probkowanie.stan_zbiorczy_json)


class TestProbkowania(PodstawaUslugi):
    """`Probkowanie` (`usluga/probka.py`): pamięć podręczna odpowiedzi, odświeżenie po zmianie, oczekiwanie na pierwszą próbkę."""

    def test_przed_pierwsza_probka_nie_ma_stanu_a_po_niej_odpowiedz_idzie_z_pamieci_podrecznej_do_nastepnej_probki(self) -> None:
        usluga = self.nowa("a", wolny_port())
        self.assertEqual((usluga.stan_lokalny_json(), usluga.stan_zbiorczy_json(), usluga.strona_html()), (None, None, None))
        self.assertFalse(usluga.probkowanie.pierwsza_probka.is_set())
        usluga.probkowanie.probka()
        self.assertTrue(usluga.probkowanie.pierwsza_probka.is_set())
        pierwszy = usluga.stan_zbiorczy_json()
        self.assertEqual(json.loads(pierwszy)["serwery"]["danaco-nexus"]["serwer"], "danaco-nexus")
        self.assertIs(usluga.stan_zbiorczy_json(), pierwszy, "w ciągu sekundy ta sama odpowiedź z pamięci podręcznej")
        usluga.probkowanie.probka()
        self.assertIsNot(usluga.stan_zbiorczy_json(), pierwszy, "nowa próbka unieważnia pamięć podręczną")

    def test_zatrzymanie_konczy_oczekiwanie_na_pierwsza_probke(self) -> None:
        usluga = self.nowa("a", wolny_port())
        self.assertFalse(usluga.probkowanie.pierwsza_probka.is_set())
        usluga.probkowanie.zglos_zatrzymanie()
        self.assertTrue(usluga.probkowanie.pierwsza_probka.wait(0), "start nie czeka na zatrzymaną usługę")

    def test_zmiana_kosza_na_tym_serwerze_odswieza_kosz_a_blad_idzie_do_dziennika(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga.akcje.odswiez_kosz = mock.Mock()
        usluga.po_zmianie_kosza("danaco-nexus", False)
        usluga.akcje.odswiez_kosz.assert_called_once_with(False)
        usluga.akcje.odswiez_kosz.side_effect = OSError("kosz zajęty")
        usluga.po_zmianie_kosza("danaco-nexus")
        self.assertTrue(any("zrodlo=odswiezenie-kosza" in tekst for _, tekst in self.wpisy), self.wpisy)

    def test_zmiana_kosza_na_sasiedzie_wysyla_polecenie_i_odswieza_jego_stan(self) -> None:
        usluga = self.nowa("a", wolny_port(), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://127.0.0.1:9"]}])
        usluga.sasiedzi.wyslij_polecenie = mock.Mock(return_value={})
        usluga.sasiedzi.odswiez = mock.Mock()
        usluga.po_zmianie_kosza("danaco-server")
        serwer, tresc, limit = usluga.sasiedzi.wyslij_polecenie.call_args.args
        self.assertEqual((serwer, tresc["akcja"], limit), ("danaco-server", "odswiez-stan-kosza", LIMIT_ODSWIEZENIA_KOSZA_S))
        self.assertEqual(usluga.sasiedzi.odswiez.call_args.args[0].serwer, "danaco-server")

    def test_zmiana_na_nieznanym_serwerze_nic_nie_robi(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga.sasiedzi.wyslij_polecenie = mock.Mock()
        usluga.po_zmianie_kosza("nieznany-serwer")
        usluga.probkowanie.po_zmianie("nieznany-serwer")
        usluga.sasiedzi.wyslij_polecenie.assert_not_called()
        self.assertFalse(usluga.probkowanie.probka_teraz.is_set())

    def test_zmiana_na_sasiedzie_uniewaznia_pamiec_podreczna_odpowiedzi(self) -> None:
        usluga = self.nowa("a", wolny_port(), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://127.0.0.1:9"]}])
        usluga.probkowanie.probka()
        pierwszy = usluga.stan_zbiorczy_json()
        usluga.sasiedzi.odswiez = mock.Mock()
        usluga.probkowanie.po_zmianie("danaco-server")
        self.assertIsNot(usluga.stan_zbiorczy_json(), pierwszy)

    def test_probkowanie_bez_wspolpracownikow_zglasza_blad_kompozycji(self) -> None:
        pusta = probka.Probkowanie(UstawieniaZywe(ustawienia_probne(self.katalog)), {})
        with self.assertRaisesRegex(RuntimeError, "podlacz"):
            pusta.probka()


class TestDwochSerwerow(PodstawaUslugi):
    """Dwie usługi na localhost jako danaco-nexus i danaco-server: odpytywanie stanu i polecenia podpisane po HTTP."""

    def setUp(self) -> None:
        super().setUp()
        zapisz_klucz(self.katalog)
        modul = zapisz_modul_hasla(self.katalog)
        self.port_a, self.port_b = wolny_port(), wolny_port()
        self.a = self.nowa(
            "a", self.port_a, haslo_modul=str(modul),
            sasiedzi=[{"serwer": "danaco-server", "adresy": [f"http://127.0.0.1:{self.port_b}"]}],
        )
        self.b = self.nowa(
            "b", self.port_b, serwer="danaco-server", serwer_akcji="danaco-nexus",
            sasiedzi=[{"serwer": "danaco-nexus", "adresy": [f"http://127.0.0.1:{self.port_a}"]}],
        )
        for usluga, nazwa in ((self.a, "drop_a"), (self.b, "drop_b")):
            usluga.akcje.sciezka_zrzutu_pamieci = str(self.katalog / nazwa)
        self.b.start()
        self.a.start()

    def zbiorczy_z_drugim_serwerem(self):
        stan = json.loads(self.pobierz(self.port_a, "/api/stan")[2])
        return stan if stan["serwery"].get("danaco-server", {}).get("osiagalny") is not False else None

    def test_serwer_naprawczy_widzi_drugi_serwer(self) -> None:
        stan = self.czekaj(lambda: self.a.sasiedzi.stan("danaco-server").osiagalny and self.a.sasiedzi.stan("danaco-server"), "odpytanie danaco-server")
        self.assertEqual((stan.droga, stan.powod), ("wireguard", None))
        self.assertIsNotNone(stan.opoznienie_ms)
        zbiorczy = self.czekaj(self.zbiorczy_z_drugim_serwerem, "danaco-server w stanie zbiorczym")
        self.assertEqual(zbiorczy["kolejnosc"], ["danaco-nexus", "danaco-server"])
        self.assertEqual(zbiorczy["serwery"]["danaco-server"]["serwer"], "danaco-server")
        _, _, tresc = self.pobierz(self.port_b, "/api/stan")
        self.assertFalse(json.loads(tresc)["akcje_mozliwe"])
        self.assertIn("danaco-nexus", json.loads(tresc)["akcje_powod"])

    def test_siec_pokazuje_droge_do_drugiego_serwera(self) -> None:
        self.czekaj(lambda: self.a.sasiedzi.stan("danaco-server").osiagalny, "odpytanie danaco-server")
        wpis = self.czekaj(lambda: next((s for s in json.loads(self.pobierz(self.port_a, "/api/stan/lokalny")[2])["siec"]["sasiedzi"] if s["osiagalny"]), None), "sąsiad w sekcji sieci")
        self.assertEqual((wpis["serwer"], wpis["droga"]), ("danaco-server", "wireguard"))

    def test_akcja_na_drugim_serwerze_z_haslem_po_http(self) -> None:
        przygotowanie = self.a.akcje.przygotuj({"serwer": "danaco-server", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}, "127.0.0.1")
        self.assertIn("serwerze danaco-server", przygotowanie["opis"])
        wynik = self.a.akcje.wykonaj({"token": przygotowanie["token"], "haslo": HASLO_PROBNE}, "127.0.0.1")
        self.assertIn("Pamięć podręczna została zwolniona", wynik["komunikat"])
        self.assertEqual((self.katalog / "drop_b").read_text(encoding="ascii"), "3\n")
        self.assertFalse((self.katalog / "drop_a").exists())

    def test_drugi_serwer_nie_zna_hasla_ani_nie_przyjmuje_akcji_od_strony(self) -> None:
        polaczenie = http.client.HTTPConnection("127.0.0.1", self.port_b, timeout=10)
        polaczenie.request("POST", "/api/akcje/przygotuj", body=json.dumps({"serwer": "danaco-server", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}), headers={"Content-Type": "application/json"})
        odpowiedz = polaczenie.getresponse()
        dane = json.loads(odpowiedz.read())
        polaczenie.close()
        self.assertEqual((odpowiedz.status, dane["kod"]), (503, "akcje-niedostepne"))

    def test_odrzucenie_celu_przez_drugi_serwer(self) -> None:
        with self.assertRaises(Exception) as kontekst:
            self.a.akcje.przygotuj({"serwer": "danaco-server", "akcja": "zakoncz-proces", "cel": {"pid": 3_999_999, "start": "1"}}, "127.0.0.1")
        self.assertEqual(kontekst.exception.kod, "proces-zakonczony")

    def test_niedostepny_drugi_serwer(self) -> None:
        self.b.zatrzymaj()
        with self.assertRaises(Exception) as kontekst:
            self.a.akcje.przygotuj({"serwer": "danaco-server", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}, "127.0.0.1")
        self.assertEqual(kontekst.exception.kod, "serwer-niedostepny")
        self.a.sasiedzi.odswiez_wszystkich()
        stan = self.a.sasiedzi.stan("danaco-server")
        self.assertFalse(stan.osiagalny)
        self.assertIn("Brak połączenia z serwerem danaco-server", stan.powod)


class TestWatchdoga(PrzypadekZKatalogiem):
    """Powiadomienia systemd i pętla główna procesu (`usluga/watchdog.py`): watchdog dostaje meldunek tylko, dopóki zbieranie robi postęp."""

    def gniazdo_powiadomien(self, adres: str | bytes) -> socket.socket:
        gniazdo = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        gniazdo.bind(adres)
        gniazdo.settimeout(5)
        self.addCleanup(gniazdo.close)
        return gniazdo

    def test_powiadomienie_trafia_na_gniazdo_z_notify_socket(self) -> None:
        sciezka = self.katalog / "powiadomienia.sock"
        gniazdo = self.gniazdo_powiadomien(str(sciezka))
        with mock.patch.dict(os.environ, {"NOTIFY_SOCKET": str(sciezka)}):
            watchdog.powiadom_systemd("WATCHDOG=1")
        self.assertEqual(gniazdo.recv(100), b"WATCHDOG=1")

    def test_gniazdo_abstrakcyjne_zaczyna_sie_od_znaku_na_w_zmiennej(self) -> None:
        nazwa = f"danaco-diagnostic-test-{os.getpid()}-{time.monotonic_ns()}"
        gniazdo = self.gniazdo_powiadomien(f"\0{nazwa}")
        with mock.patch.dict(os.environ, {"NOTIFY_SOCKET": f"@{nazwa}"}):
            watchdog.powiadom_systemd("READY=1\nSTATUS=Nasłuch: 127.0.0.1:9180")
        self.assertEqual(gniazdo.recv(200).decode("utf-8"), "READY=1\nSTATUS=Nasłuch: 127.0.0.1:9180")

    def test_bez_zmiennej_notify_socket_nic_sie_nie_dzieje(self) -> None:
        srodowisko = {k: v for k, v in os.environ.items() if k != "NOTIFY_SOCKET"}
        with mock.patch.dict(os.environ, srodowisko, clear=True), mock.patch.object(watchdog, "dziennik") as dziennik:
            watchdog.powiadom_systemd("WATCHDOG=1")
        dziennik.blad_zrodla.assert_not_called()

    def test_blad_wysylki_trafia_do_dziennika_a_nie_do_wolajacego(self) -> None:
        with mock.patch.dict(os.environ, {"NOTIFY_SOCKET": str(self.katalog / "nie-ma.sock")}), mock.patch.object(watchdog, "dziennik") as dziennik:
            watchdog.powiadom_systemd("WATCHDOG=1")
        self.assertEqual(dziennik.blad_zrodla.call_args.args[0], "systemd-powiadomienie")

    def nasluch_bez_instalacji(self) -> watchdog.NasluchSygnalow:
        """Prawdziwe gniazda nasłuchu, ale bez zmiany obsługi sygnałów procesu testów: bajt zapisany do `zapis` zastępuje SIGTERM."""
        nasluch = watchdog.NasluchSygnalow()
        self.addCleanup(nasluch.odczyt.close)
        self.addCleanup(nasluch.zapis.close)
        return nasluch

    def test_petla_glowna_melduje_sie_dopoki_zbieranie_robi_postep_i_konczy_po_sygnale(self) -> None:
        nasluch = self.nasluch_bez_instalacji()
        wieki = iter([5.0, 119.9, 120.0, 400.0])
        odczyty = [0]

        def wiek() -> float:
            odczyty[0] += 1
            if odczyty[0] == 4:
                nasluch.zapis.send(b"\x0f")  # SIGTERM po czwartym odczycie: pętla ma wyjść przed następnym obrotem
            return next(wieki)

        with mock.patch.object(watchdog, "powiadom_systemd") as powiadom, mock.patch.object(watchdog, "dziennik") as dziennik:
            watchdog.czekaj_do_konca(nasluch, wiek, przerwa_s=0.01, maks_brak_postepu_s=120)
        self.assertEqual(powiadom.call_args_list, [mock.call("WATCHDOG=1"), mock.call("WATCHDOG=1")], "meldunki tylko poniżej progu braku postępu")
        self.assertEqual(dziennik.blad.call_count, 2, "przy braku postępu zamiast meldunku wpis o błędzie")
        self.assertIn("120 s", dziennik.blad.call_args_list[0].args[0])
        self.assertIn("400 s", dziennik.blad.call_args_list[1].args[0])

    def test_sygnal_przed_pierwszym_obrotem_konczy_petle_bez_meldunku(self) -> None:
        nasluch = self.nasluch_bez_instalacji()
        nasluch.zapis.send(b"\x0f")
        wiek = mock.Mock(return_value=0.0)
        with mock.patch.object(watchdog, "powiadom_systemd") as powiadom:
            watchdog.czekaj_do_konca(nasluch, wiek, przerwa_s=5)
        wiek.assert_not_called()
        powiadom.assert_not_called()

    def test_cisza_na_gniezdzie_nie_konczy_nasluchu_a_zamkniete_gniazdo_zapisu_tak(self) -> None:
        """Gniazdo zapisu musi żyć tak długo jak nasłuch: zamknięte daje koniec strumienia i pętla wyszłaby bez żadnego sygnału (błąd z pierwszej wersji)."""
        nasluch = self.nasluch_bez_instalacji()
        self.assertFalse(nasluch.czekaj(0.01))
        nasluch.zapis.close()
        self.assertTrue(nasluch.czekaj(0.01))


class TestZatrzymaniaSygnalem(PrzypadekZKatalogiem):
    """Prawdziwy proces usługi: SIGTERM i SIGINT w różnych chwilach muszą kończyć go szybko i bez zawieszenia."""

    def uruchom(self, port: int) -> subprocess.Popen:
        katalog = self.katalog / "wyjscie"
        (katalog / "app" / "szablon").mkdir(parents=True)
        shutil.copy(SZABLON, katalog / "app" / "szablon" / "index.html")
        ustawienia = ustawienia_probne(self.katalog, port=port, adresy_strony=[f"http://127.0.0.1:{port}"], co_ile_s={"probka": 1, "strona": 1, "sasiedzi": 1, "kosz": 900})
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps({
            "serwer": "danaco-nexus", "wyjscie": str(ustawienia.wyjscie), "port": port, "nasluch": ["127.0.0.1"], "serwer_akcji": "danaco-nexus",
            "adresy_strony": [f"http://127.0.0.1:{port}"], "kosz": str(self.katalog / "kosz"), "sesje": str(self.katalog / "sesje"),
            "klucz_serwerow": str(self.katalog / "klucz"), "katalog_stanu": str(self.katalog / "stan"), "siec": {"monitoring_json": None},
            "co_ile_s": {"probka": 1, "strona": 1, "sasiedzi": 1, "kosz": 900},
        }), encoding="utf-8")
        aplikacja = Path(__file__).resolve().parent.parent
        srodowisko = {**os.environ, "PYTHONPATH": str(aplikacja), "PYTHONDONTWRITEBYTECODE": "1"}
        bez_dziennika_systemowego = (
            "from danaco_diagnostic.dziennik import dziennik; import runpy; "
            "dziennik.ustaw_odbiorce(lambda poziom, tekst: None); runpy.run_module('danaco_diagnostic', run_name='__main__')"
        )
        return subprocess.Popen(
            [sys.executable, "-s", "-c", bez_dziennika_systemowego, "--ustawienia", str(plik), "usluga"],
            env=srodowisko, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def czekaj_na_zdrowie(self, port: int) -> None:
        koniec = time.monotonic() + 20
        while time.monotonic() < koniec:
            try:
                polaczenie = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                polaczenie.request("GET", "/api/zdrowie")
                if polaczenie.getresponse().status == 200:
                    return
            except OSError:
                time.sleep(0.1)
        raise AssertionError("usługa nie odpowiada")

    def sprawdz_zakonczenie(self, sygnal: int, opoznienie_s: float) -> None:
        port = wolny_port()
        proces = self.uruchom(port)
        self.addCleanup(lambda: proces.poll() is None and proces.kill())
        self.czekaj_na_zdrowie(port)
        if opoznienie_s:
            # Usługa ma pracować przez całe opóźnienie (wcześniejszy koniec to błąd), więc czekanie jest na warunek, nie zegarem.
            with contextlib.suppress(subprocess.TimeoutExpired):
                proces.wait(timeout=opoznienie_s)
            self.assertIsNone(proces.poll(), "usługa zakończyła się sama przed sygnałem")
        proces.send_signal(sygnal)
        self.assertEqual(proces.wait(timeout=10), 0)

    # Stałe chwile zamiast losowych: tuż po otwarciu portu, w trakcie pierwszej próbki, po pierwszej próbce i po pierwszym zapisie strony.
    CHWILE_SYGNALU_S = (0.0, 0.3, 1.0, 2.5)

    def test_sigterm_po_starcie_w_roznych_chwilach(self) -> None:
        for opoznienie_s in self.CHWILE_SYGNALU_S:
            with self.subTest(opoznienie_s=opoznienie_s):
                self.tearDown()
                self.setUp()
                self.sprawdz_zakonczenie(signal.SIGTERM, opoznienie_s)

    def test_sigint(self) -> None:
        self.sprawdz_zakonczenie(signal.SIGINT, 0.5)

    def test_sygnal_tuz_po_otwarciu_portu_przed_pierwsza_probka(self) -> None:
        self.sprawdz_zakonczenie(signal.SIGTERM, 0.0)


if __name__ == "__main__":
    unittest.main()
