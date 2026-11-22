# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import http.client
import json
import re
import shutil
import os
import random
import signal
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import log as modul_dziennika
from danaco_diagnostic import repair_queue
from danaco_diagnostic.push_notifications import KluczeVapid
from danaco_diagnostic.service import Usluga

from .base import (
    HASLO_PROBNE,
    LIMIT_AWARYJNY_S,
    PrzypadekZKatalogiem,
    ustawienia_probne,
    zapisz_klucz,
    zapisz_modul_hasla,
)

SZABLON = Path(__file__).parent / "data" / "sample-template.html"
PLIKI_APLIKACJI = Path(__file__).resolve().parents[1] / "template" / "app"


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
        (katalog / "wyjscie" / "app" / "template").mkdir(parents=True)
        shutil.copy(SZABLON, katalog / "wyjscie" / "app" / "template" / "index.html")
        u = ustawienia_probne(
            katalog, port=port, adresy_strony=[f"http://127.0.0.1:{port}"], co_ile_s={"probka": 1, "strona": 1, "sasiedzi": 1, "kosz": 900},
            klucz_serwerow=str(self.katalog / "klucz"), **ustawienia,
        )
        usluga = Usluga(u)
        self.uslugi.append(usluga)
        return usluga

    def pobierz(self, port: int, sciezka: str) -> tuple[int, dict[str, str], bytes]:
        polaczenie = http.client.HTTPConnection("127.0.0.1", port, timeout=LIMIT_AWARYJNY_S)
        try:
            polaczenie.request("GET", sciezka)
            odpowiedz = polaczenie.getresponse()
            return odpowiedz.status, {k.lower(): v for k, v in odpowiedz.getheaders()}, odpowiedz.read()
        finally:
            polaczenie.close()

    def czekaj(self, warunek, opis: str, limit_s: float = LIMIT_AWARYJNY_S):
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
        shutil.copytree(PLIKI_APLIKACJI, usluga.ustawienia.katalog_aplikacji / "template" / "app")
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
        with usluga._blokada:
            usluga._ostatnia_probka = time.monotonic() - 300
        self.assertGreater(usluga.wiek_bez_postepu(), 290)
        usluga._zglos_postep()
        self.assertLess(usluga.wiek_bez_postepu(), 60)  # wiek liczony od zgłoszenia, a nie od starej próbki sprzed 300 s

    def test_zakonczone_polecenia_i_sekcje_zglaszaja_postep(self) -> None:
        from danaco_diagnostic import state as modul_stanu
        from danaco_diagnostic.context import Kontekst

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
        (usluga.ustawienia.katalog_aplikacji / "template" / "index.html").write_text("<p>bez miejsca na stan</p>", encoding="utf-8")
        usluga.start()
        self.assertEqual(self.pobierz(port, "/api/stan")[0], 200)
        self.assertEqual(self.pobierz(port, "/")[0], 503)
        self.czekaj(lambda: any("zrodlo=strona" in t for _, t in self.wpisy), "wpis o błędzie strony w dzienniku")
        self.assertFalse((usluga.ustawienia.wyjscie / "index.html").exists())

    def test_limit_zatrzymania_jednostki_miesci_odmontowanie_punktu_kopii(self) -> None:
        """Zatrzymanie usługi kończy wątki (do 5 s) i odmontowuje punkt kopii (do 30 s); `TimeoutStopSec` jednostki nie może być krótszy,
        bo systemd zabiłby usługę w trakcie odmontowania."""
        from danaco_diagnostic import service as modul_uslugi

        szablon = (Path(__file__).resolve().parents[1] / "systemd" / "danaco-diagnostic.service.template").read_text(encoding="utf-8")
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
        watki = list(usluga._watki)
        self.assertEqual({w.name.rsplit(":", 1)[0] for w in watki}, {"http-127.0.0.1", "zbieranie", "sasiedzi", "punkty-kopii", "zlecenia-nadzor", "zgodnosc-konfiguracji", "weryfikacja-napraw", "strony-sprawdzanie", "strona"})
        usluga.zatrzymaj()
        self.assertEqual([w.name for w in watki if w.is_alive()], [])

    def test_zatrzymanie_zamyka_trwale_polaczenia_z_sasiadem(self) -> None:
        usluga = self.nowa("a", wolny_port(), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://127.0.0.1:9"], "ssh": "danaco-server", "ssh_konto": "admin"}])
        with mock.patch("danaco_diagnostic.neighbors.PolaczenieSsh.zamknij") as zamknij:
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
        from danaco_diagnostic.page_probes import Wynik
        caddy = self.katalog / "Caddyfile"
        caddy.write_text("a.test {\n\treverse_proxy 127.0.0.1:3000\n}\n", encoding="utf-8")
        strony = {"wlaczone": True, "adresy_wlasne": ["203.0.113.10"], "pliki_caddy": [str(caddy)], "ponowienia": 0, "potwierdzenia": 1}
        usluga = self.nowa("a", wolny_port(), strony=strony)
        usluga.monitor_stron._sonda = lambda cel, resolwer, ust, ehlo: Wynik(blad="odmowa")
        usluga.monitor_stron._resolwer = (usluga.ustawienia.strony.resolwery, mock.Mock(rozwiaz=lambda nazwa, typ: []))
        usluga.monitor_stron.cykl()
        usluga._probka()
        lokalny = usluga._lokalny
        self.assertTrue(lokalny["strony"]["dostepne"])
        self.assertEqual([c["id"] for c in lokalny["strony"]["cele"]], ["https:a.test"])
        alarm = next(a for a in lokalny["alarmy"] if a["obszar"] == "strony")
        self.assertEqual((alarm["poziom"], alarm["cel"], alarm["id"]), ("krytyczny", "https:a.test", "strony:https:a.test:krytyczny"))

    def test_bez_ustawien_stron_sekcja_mowi_ze_sprawdzanie_jest_wylaczone(self) -> None:
        usluga = self.nowa("a", wolny_port())
        usluga._probka()
        self.assertFalse(usluga._lokalny["strony"]["dostepne"])
        self.assertIn("wyłączone", usluga._lokalny["strony"]["powod"])
        self.assertFalse([a for a in usluga._lokalny["alarmy"] if a["obszar"] == "strony"])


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
        polaczenie = http.client.HTTPConnection("127.0.0.1", self.port_b, timeout=LIMIT_AWARYJNY_S)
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


class TestZatrzymaniaSygnalem(PrzypadekZKatalogiem):
    """Prawdziwy proces usługi: SIGTERM i SIGINT w różnych chwilach muszą kończyć go szybko i bez zawieszenia."""

    def uruchom(self, port: int) -> subprocess.Popen:
        katalog = self.katalog / "wyjscie"
        (katalog / "app" / "template").mkdir(parents=True)
        shutil.copy(SZABLON, katalog / "app" / "template" / "index.html")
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
            "from danaco_diagnostic.log import dziennik; import runpy; "
            "dziennik.ustaw_odbiorce(lambda poziom, tekst: None); runpy.run_module('danaco_diagnostic', run_name='__main__')"
        )
        return subprocess.Popen(
            [sys.executable, "-s", "-c", bez_dziennika_systemowego, "--ustawienia", str(plik), "serve"],
            env=srodowisko, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def czekaj_na_zdrowie(self, port: int) -> None:
        koniec = time.monotonic() + LIMIT_AWARYJNY_S
        while time.monotonic() < koniec:
            try:
                polaczenie = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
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
        time.sleep(opoznienie_s)
        proces.send_signal(sygnal)
        # Test sprawdza, że proces kończy się sam i z kodem 0 (bez zawieszenia); limit awaryjny (poniżej TimeoutStopSec jednostki)
        # przerywa tylko zawieszenie, bo przy 16 grupach testów naraz zatrzymanie trwało dłużej niż dawne 10 s.
        self.assertEqual(proces.wait(timeout=LIMIT_AWARYJNY_S), 0, "usługa nie zakończyła się po sygnale w limicie awaryjnym")

    def test_sigterm_po_starcie_w_losowych_chwilach(self) -> None:
        for numer in range(6):
            with self.subTest(proba=numer):
                self.tearDown()
                self.setUp()
                self.sprawdz_zakonczenie(signal.SIGTERM, random.uniform(0.0, 2.5))

    def test_sigint(self) -> None:
        self.sprawdz_zakonczenie(signal.SIGINT, 0.5)

    def test_sygnal_tuz_po_otwarciu_portu_przed_pierwsza_probka(self) -> None:
        self.sprawdz_zakonczenie(signal.SIGTERM, 0.0)


class TestOdswiezeniaKoszaSasiada(PodstawaUslugi):
    """Polecenie `odswiez-stan-kosza` idzie tylko od serwera akcji do serwera, który je przyjmuje; odwrotny kierunek kończył się
    odmową w dzienniku serwera akcji (468 wpisów `polecenie-podpisane` z `zrodlo-niedozwolone` w październiku 2026)."""

    def usluga_z_sasiadem(self, serwer: str, sasiad: str, adres: str) -> Usluga:
        usluga = self.nowa("a", wolny_port(), serwer=serwer, serwer_akcji="danaco-server", sasiedzi=[{"serwer": sasiad, "adresy": [adres], "ssh": sasiad, "ssh_konto": "admin"}])
        usluga.sasiedzi.wyslij_polecenie = mock.Mock(return_value={"ok": True})
        usluga._po_zmianie = mock.Mock()
        return usluga

    def test_serwer_bez_akcji_nie_wysyla_polecenia_do_serwera_akcji(self) -> None:
        usluga = self.usluga_z_sasiadem("danaco-nexus", "danaco-server", "http://10.77.0.1:9180")
        usluga.po_zmianie_kosza("danaco-server")
        usluga.sasiedzi.wyslij_polecenie.assert_not_called()
        usluga._po_zmianie.assert_called_once_with("danaco-server")

    def test_serwer_akcji_wysyla_polecenie_do_drugiego_serwera(self) -> None:
        usluga = self.usluga_z_sasiadem("danaco-server", "danaco-nexus", "http://10.77.0.2:9180")
        usluga.po_zmianie_kosza("danaco-nexus")
        usluga.sasiedzi.wyslij_polecenie.assert_called_once()
        self.assertEqual(usluga.sasiedzi.wyslij_polecenie.call_args.args[:2], ("danaco-nexus", {"akcja": "odswiez-stan-kosza", "cel": {}, "tryb": "wykonaj", "zrodlo_wlasciciela": None}))
        usluga._po_zmianie.assert_called_once_with("danaco-nexus")
class TestKolejkiNaprawWUsludze(PodstawaUslugi):
    """Krok kolejki napraw w pętli stanu: sekcja `repair_queue`, przygotowawcy tylko do odczytu i odporność próbki stanu na błąd kolejki."""

    def propozycja(self):
        from .test_repair_queue import propozycja
        return propozycja()

    def test_kolejka_wylaczona_daje_sekcje_enabled_false_i_niczego_nie_przygotowuje(self) -> None:
        usluga = self.nowa("a", wolny_port())
        wolane: list[int] = []
        usluga.przygotowanie_napraw = repair_queue.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: wolane.append(1) or [self.propozycja()]})
        usluga._probka()
        sekcja = usluga._lokalny["repair_queue"]
        self.assertEqual((sekcja["enabled"], sekcja["ready"], sekcja["running"], sekcja["recent"], wolane), (False, [], [], [], []))
        self.assertEqual(json.loads(usluga.stan_lokalny_json())["repair_queue"]["enabled"], False)

    def test_wlaczona_kolejka_przygotowuje_pozycje_bez_wykonania_i_pokazuje_ja_w_stanie(self) -> None:
        usluga = self.nowa("b", wolny_port(), repair_queue={"enabled": True, "condition_min_age_s": 0})
        usluga.przygotowanie_napraw = repair_queue.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [self.propozycja()]})
        with mock.patch("danaco_diagnostic.actions.Akcje.wykonaj_lokalnie", side_effect=AssertionError("kolejka wykonała naprawę")):
            usluga._probka()
        sekcja = usluga._lokalny["repair_queue"]
        self.assertEqual((sekcja["enabled"], len(sekcja["ready"]), sekcja["counts"]["ready"]), (True, 1, 1))
        self.assertEqual((sekcja["ready"][0]["state"], sekcja["ready"][0]["action"]), ("ready", "uruchom-usluge"))
        zapisane = json.loads((usluga.ustawienia.katalog_stanu / "stan.json").read_text(encoding="utf-8"))
        self.assertEqual(zapisane["repair_queue"]["ready"][0]["id"], sekcja["ready"][0]["id"])
        usluga._probka()
        self.assertEqual(len(usluga._lokalny["repair_queue"]["ready"]), 1)

    def test_alarm_powiazany_z_pozycja_dostaje_pole_naprawa(self) -> None:
        usluga = self.nowa("c", wolny_port(), repair_queue={"enabled": True, "condition_min_age_s": 0})
        usluga.przygotowanie_napraw = repair_queue.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [self.propozycja()]})
        stan = {"alarmy": [{"id": "usluga:danaco-x.service:ostrzezenie", "poziom": "ostrzezenie"}]}
        k = mock.Mock(ustawienia=usluga.ustawienia)
        k.teraz_unix.return_value = time.time()
        usluga._przygotuj_naprawy(k, stan)
        self.assertEqual(stan["alarmy"][0]["naprawa"]["state"], "ready")
        self.assertEqual(stan["alarmy"][0]["naprawa"]["name"], "Uruchom usługę")

    def test_blad_kolejki_nie_psuje_probki_stanu(self) -> None:
        usluga = self.nowa("d", wolny_port(), repair_queue={"enabled": True})
        # Odczyt jednostek systemd (`services.odczytaj_jednostki` → `units.odczytaj_bloki` → `context.uruchom`) uruchamiałby realny `systemctl`, który
        # w sandboksie testów wisi; test sprawdza kolejkę napraw, więc jednostki są puste.
        with mock.patch.object(repair_queue, "sekcja_stanu", side_effect=RuntimeError("zepsuty plik")), \
                mock.patch("danaco_diagnostic.units.odczytaj_bloki", return_value=[]) as jednostki:
            usluga._probka()
        jednostki.assert_called()
        sekcja = usluga._lokalny["repair_queue"]
        self.assertEqual(sekcja["dostepne"], False)
        self.assertIn("kolejki napraw", sekcja["powod"])
        self.assertIn("procesor", usluga._lokalny)

    def test_pozycje_kolejki_obu_serwerow_dla_historii(self) -> None:
        usluga = self.nowa("e", wolny_port(), repair_queue={"enabled": True, "condition_min_age_s": 0})
        usluga.przygotowanie_napraw = repair_queue.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [self.propozycja()]})
        usluga._probka()
        pozycje = usluga.pozycje_kolejki()
        (identyfikator,) = [p["id"] for p in usluga._lokalny["repair_queue"]["ready"]]
        self.assertEqual(set(pozycje), {identyfikator})
        self.assertEqual(pozycje[identyfikator]["state"], "ready")


if __name__ == "__main__":
    unittest.main()
