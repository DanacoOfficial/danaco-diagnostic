import http.client
import json
import os
import re
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar
from unittest import mock

from danaco_diagnostic.akcje import Akcje
from danaco_diagnostic.aplikacja import PLIKI as PLIKI_APLIKACJI
from danaco_diagnostic.aplikacja import Aplikacja
from danaco_diagnostic.dodawanie_serwerow import DodawanieSerwerow
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.logowanie import Logowanie
from danaco_diagnostic.poczta import Poczta
from danaco_diagnostic.powiadomienia_push import KluczeVapid, PowiadomieniaPush
from danaco_diagnostic.profil import Profil
from danaco_diagnostic.ustawienia import Poczta as UstawieniaPoczty
from danaco_diagnostic.http import limity, trasy
from danaco_diagnostic.http import serwer as http_serwer
from danaco_diagnostic.http.serwer import SerwerHTTP, SerwerHTTPGniazdo
from danaco_diagnostic.http.zadanie import adresy_sasiadow, dozwolone_zrodla
from danaco_diagnostic.strona import wygeneruj
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .podstawa import HASLO_PROBNE, ustawienia_probne
from .test_akcje import FalszywiSasiedzi
from .test_powiadomienia_push import ADRES_FCM, UrzadzenieProbne
from .test_uwierzytelnianie import PodstawaUwierzytelniania

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
STAN_STRONY = {"wersja_kontraktu": 1, "zrodlo": "danaco-nexus", "kolejnosc": ["danaco-nexus"], "adresy_strony": ["http://127.0.0.1:18999"],
               "serwer_akcji": "danaco-nexus", "serwery": {}}


def moduly_http_z_dziennikiem() -> list[ModuleType]:
    """Moduły warstwy HTTP (obsługa, serwery, trasy), które piszą do dziennika własnym odwołaniem `dziennik` (po jednym na moduł)."""
    assert trasy.MODULY  # import pakietu tras ładuje wszystkie moduły tras
    return [m for nazwa, m in sorted(sys.modules.items()) if nazwa.startswith("danaco_diagnostic.http") and hasattr(m, "dziennik")]


class PolaczenieGniazda(http.client.HTTPConnection):
    """Połączenie HTTP z serwerem nasłuchującym na gnieździe uniksowym (tak do usługi wchodzi Caddy)."""

    def __init__(self, sciezka: Path, **nazwane: Any) -> None:
        super().__init__("localhost", **nazwane)
        self.sciezka_gniazda = sciezka

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.sciezka_gniazda))


class FalszywyMonitorStron:
    def szczegoly(self, id_celu: str) -> list[dict[str, Any]]:
        return [{"droga": "lokalnie", "szereg": [80, None], "przerwy": []}] if id_celu == "https:a.test" else []


class FalszywiSasiedziStron:
    def szczegoly_stron(self, id_celu: str) -> dict[str, list[dict[str, Any]]]:
        return {"danaco-server": [{"droga": "zewnatrz", "szereg": [90], "przerwy": []}]} if id_celu == "https:a.test" else {}


class FalszywaUsluga:
    def __init__(self, ustawienia: Any, akcje: Akcje, uw: Uwierzytelnianie) -> None:
        self.ustawienia = ustawienia
        self.akcje = akcje
        self.uw = uw
        self.uwierzytelnianie = uw
        self.lokalny: bytes | None = None
        self.zbiorczy: bytes | None = None
        self.html: bytes | None = None
        self.zmiany_kosza: list[tuple[str, bool]] = []
        self.monitor_stron = FalszywyMonitorStron()
        self.sasiedzi = FalszywiSasiedziStron()

    def akcje_dostepne(self) -> tuple[bool, str | None]:
        return self.uw.dostepnosc()[:2]

    def stan_lokalny_json(self) -> bytes | None:
        return self.lokalny

    def stan_zbiorczy_json(self) -> bytes | None:
        return self.zbiorczy

    def strona_html(self) -> bytes | None:
        return self.html

    def po_zmianie_kosza(self, serwer: str, czekaj: bool = True) -> None:
        """Zmiana kosza każe usłudze zmierzyć kosz i zebrać stan od razu; w teście warstwy HTTP wystarczy zapis wywołania."""
        self.zmiany_kosza.append((serwer, czekaj))


class PodstawaSerwera(PodstawaUwierzytelniania):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy: list[tuple[int, str]] = []
        self.dziennik = dziennik = Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t)))
        # Dziennik próbny zamiast prawdziwego: w warstwie HTTP, w akcjach, w logowaniu i pod dawną ścieżką `serwer.dziennik` (czytają ją testy innych pakietów).
        zalozenia = [mock.patch.object(m, "dziennik", dziennik) for m in moduly_http_z_dziennikiem()]
        zalozenia += [mock.patch(sciezka, dziennik) for sciezka in ("danaco_diagnostic.akcje.dziennik", "danaco_diagnostic.serwer.dziennik", "danaco_diagnostic.logowanie.dziennik")]
        for zalozenie in zalozenia:
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), adresy_strony=["http://127.0.0.1:18999", "http://10.77.0.2:8960"])
        self.uw = Uwierzytelnianie(self.u, self.zegar, self.zegar_unix)
        self.uw.zwloka_po_bledzie_s = 0.0
        self.akcje = Akcje(self.u, self.uw, FalszywiSasiedzi(), sciezka_zrzutu_pamieci=str(self.katalog / "drop_caches"))
        self.usluga = FalszywaUsluga(self.u, self.akcje, self.uw)
        self.wiadomosci: list[Any] = []
        self.usluga.logowanie = self.logowanie_probne(self.u, self.uw)
        self.serwer = SerwerHTTP(("127.0.0.1", 0), self.usluga)
        self.port = self.serwer.server_address[1]
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()
        self.addCleanup(self.zatrzymaj)

    def logowanie_probne(self, u: Any, uw: Uwierzytelnianie) -> Logowanie:
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "poczta.haslo"), wyslij_smtp=self.wiadomosci.append)
        return Logowanie(u, uw, Profil(self.katalog / "wlasciciel.json", "wlasciciel@example.pl"), poczta)

    def zatrzymaj(self) -> None:
        self.serwer.shutdown()
        self.serwer.server_close()

    def zaloguj(self, naglowki: dict[str, str] | None = None) -> str:
        """Pełne logowanie przez API: hasło, kod z przechwyconej wiadomości e-mail, sesja."""
        naglowki = naglowki or {"Origin": "null"}
        status, _, dane = self.json("POST", "/api/sesja/zaloguj", {"haslo": HASLO_PROBNE}, naglowki)
        self.assertEqual((status, dane["krok"]), (200, "drugi"))
        status, _, _ = self.json("POST", "/api/sesja/kod/wyslij", {"logowanie": dane["logowanie"]}, naglowki)
        self.assertEqual(status, 200)
        kod = self.wiadomosci[-1]["Subject"].rsplit(" ", 1)[-1]
        status, _, sesja = self.json("POST", "/api/sesja/kod", {"logowanie": dane["logowanie"], "kod": kod}, naglowki)
        self.assertEqual((status, sesja["bezczynnosc_s"]), (200, 3600))
        return sesja["sesja"]

    def polaczenie(self) -> http.client.HTTPConnection:
        """Połączenie z serwerem próbnym (TCP na pętli zwrotnej); testy przez Caddy podmieniają je na gniazdo uniksowe."""
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)

    def zapytanie(self, metoda: str, sciezka: str, tresc: Any = None, naglowki: dict[str, str] | None = None, surowe: bytes | None = None) -> tuple[int, dict[str, str], bytes]:
        polaczenie = self.polaczenie()
        try:
            wysylane = dict(naglowki or {})
            cialo = surowe
            if tresc is not None:
                cialo = json.dumps(tresc).encode()
                wysylane.setdefault("Content-Type", "application/json")
            polaczenie.request(metoda, sciezka, body=cialo, headers=wysylane)
            odpowiedz = polaczenie.getresponse()
            return odpowiedz.status, {k.lower(): v for k, v in odpowiedz.getheaders()}, odpowiedz.read()
        finally:
            polaczenie.close()

    def json(self, *argumenty, **nazwane) -> tuple[int, dict[str, str], Any]:
        status, naglowki, tresc = self.zapytanie(*argumenty, **nazwane)
        return status, naglowki, json.loads(tresc)


class TestTras(PodstawaSerwera):
    def test_zdrowie_i_naglowki(self) -> None:
        status, naglowki, dane = self.json("GET", "/api/zdrowie")
        self.assertEqual(status, 200)
        self.assertEqual((dane["ok"], dane["serwer"], dane["wersja_kontraktu"], dane["akcje_mozliwe"], dane["akcje_powod"]), (True, "danaco-nexus", 1, True, None))
        self.assertEqual(naglowki["content-type"], "application/json; charset=utf-8")
        self.assertEqual(naglowki["cache-control"], "no-store")
        self.assertEqual(naglowki["x-content-type-options"], "nosniff")
        self.assertEqual(naglowki["referrer-policy"], "no-referrer")
        self.assertEqual(naglowki["cross-origin-resource-policy"], "same-origin")
        self.assertEqual(naglowki["permissions-policy"], "camera=(), geolocation=(), microphone=(self)")

    def test_stan_gotowy_i_niegotowy(self) -> None:
        status, _, dane = self.json("GET", "/api/stan")
        self.assertEqual((status, dane["kod"]), (503, "stan-niegotowy"))
        self.usluga.zbiorczy = b'{"serwery":{}}'
        self.usluga.lokalny = b'{"serwer":"danaco-nexus"}'
        self.assertEqual(self.zapytanie("GET", "/api/stan")[2], b'{"serwery":{}}')
        self.assertEqual(self.zapytanie("GET", "/api/stan/lokalny")[2], b'{"serwer":"danaco-nexus"}')

    def test_szczegoly_stron_wymagaja_sesji_i_lacza_serwer_z_drugim(self) -> None:
        sciezka = "/api/strony/szczegoly?cel=https%3Aa.test"
        status, _, dane = self.json("GET", sciezka, naglowki={"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("GET", sciezka, naglowki={"Origin": "null", "Authorization": "Bearer " + self.zaloguj()})
        self.assertEqual(status, 200)
        self.assertEqual(sorted(dane["szczegoly"]), ["danaco-nexus", "danaco-server"])
        self.assertEqual(dane["szczegoly"]["danaco-nexus"][0]["szereg"], [80, None])

    def test_szczegoly_stron_odrzucaja_brak_albo_zbyt_dlugi_identyfikator(self) -> None:
        self.assertEqual(self.json("GET", "/api/strony/szczegoly")[0], 400)
        self.assertEqual(self.json("GET", "/api/strony/szczegoly?cel=" + "a" * 301)[0], 400)

    def test_szczegoly_lokalne_tylko_dla_drugiego_serwera(self) -> None:
        status, _, dane = self.json("GET", "/api/strony/szczegoly/lokalne?cel=https%3Aa.test")
        self.assertEqual((status, dane["serwer"], dane["szczegoly"][0]["droga"]), (200, "danaco-nexus", "lokalnie"))
        status, _, dane = self.json("GET", "/api/strony/szczegoly/lokalne?cel=https%3Aa.test", naglowki={"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_strona(self) -> None:
        self.assertEqual(self.zapytanie("GET", "/")[0], 503)
        self.usluga.html = "<!doctype html><p>zażółć</p>".encode()
        status, naglowki, tresc = self.zapytanie("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(naglowki["content-type"], "text/html; charset=utf-8")
        self.assertEqual(naglowki["content-security-policy"], "frame-ancestors 'none'")
        self.assertEqual(tresc.decode(), "<!doctype html><p>zażółć</p>")
        self.assertNotIn("access-control-allow-origin", naglowki)

    def test_wygenerowana_strona_ma_te_sama_polityke_tresci_w_naglowku_i_w_meta(self) -> None:
        self.usluga.html = wygeneruj(STAN_STRONY, KATALOG_APLIKACJI / "szablon" / "index.html").encode("utf-8")
        status, naglowki, tresc = self.zapytanie("GET", "/")
        self.assertEqual(status, 200)
        meta = re.search(r'id="polityka-tresci" content="([^"]*)"', tresc.decode("utf-8")).group(1)
        self.assertIn("script-src 'sha256-", meta)
        self.assertEqual(naglowki["content-security-policy"], meta + "; frame-ancestors 'none'")
        self.assertNotIn("unsafe-inline", naglowki["content-security-policy"])

    def test_nieznana_trasa_i_zla_metoda(self) -> None:
        status, _, dane = self.json("GET", "/nic")
        self.assertEqual((status, dane["kod"], dane["ok"]), (404, "nie-ma", False))
        status, _, dane = self.json("GET", "/api/akcje/przygotuj")
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))
        status, _, dane = self.json("POST", "/api/stan", {})
        self.assertEqual(status, 405)

    def test_dziennik_akcji(self) -> None:
        status, _, dane = self.json("GET", "/api/akcje/dziennik")
        self.assertEqual((status, dane["ok"], dane["wpisy"]), (200, True, []))

    def test_historia_napraw_z_filtrami_i_seria_kosza(self) -> None:
        dziennik = self.dziennik
        dziennik.ustaw_katalog_akcji(self.katalog / "logs")
        self.addCleanup(dziennik.ustaw_katalog_akcji, None)
        dziennik.akcja("info", akcja="restart-uslugi", serwer="danaco-server", cel={"jednostka": "a.service"}, zrodlo="10.77.0.10", wynik="ok", zdarzenie="wykonanie")
        dziennik.akcja("info", akcja="restart-uslugi", serwer="danaco-nexus", cel={"jednostka": "a.service"}, zrodlo="10.77.0.10", wynik="ok", zdarzenie="przygotuj")
        for nr in range(3):
            dziennik.akcja("info", akcja="kosz-usun", serwer="danaco-nexus", cel={"wpis": f"/kosz/{nr}", "do": None, "zrodlo": f"/x/{nr}"}, zrodlo="10.77.0.10",
                           wynik="ok", zdarzenie="wykonanie")
        status, _, dane = self.json("GET", "/api/akcje/dziennik?serwer=danaco-nexus&limit=10")
        self.assertEqual(status, 200)
        self.assertEqual([(w["akcja"], w["cel"].get("liczba")) for w in dane["wpisy"]], [("kosz-usun", 3)])
        self.assertEqual((dane["akcje"], dane["serwery"], dane["wiecej"], dane["niepelna"]), ({"kosz-usun": 1}, ["danaco-nexus", "danaco-server"], False, False))
        status, _, dane = self.json("GET", "/api/akcje/dziennik?akcja=restart-uslugi&wynik=ok")
        self.assertEqual([w["serwer"] for w in dane["wpisy"]], ["danaco-server"])
        for zapytanie in ("akcja=Z%C5%81A", "serwer=..%2Fetc", "wynik=dobry", "limit=0", "limit=5000", "limit=abc", "limit=%C2%B2", "limit=%D9%A1",
                          "wszystkie=tak", "wszystkie=1&akcja=restart-uslugi"):
            with self.subTest(zapytanie=zapytanie):
                status, _, dane = self.json("GET", "/api/akcje/dziennik?" + zapytanie)
                self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))

    def test_dziennik_akcji_dawny_widok_ze_wszystkimi_wpisami(self) -> None:
        dziennik = self.dziennik
        dziennik.ustaw_katalog_akcji(self.katalog / "logs")
        self.addCleanup(dziennik.ustaw_katalog_akcji, None)
        dziennik.akcja("info", zdarzenie="logowanie", zrodlo="10.77.0.10", wynik="ok")
        dziennik.akcja("info", akcja="restart-uslugi", serwer="danaco-nexus", cel={"jednostka": "a.service"}, zrodlo="10.77.0.10", wynik="ok", zdarzenie="przygotuj")
        for nr in range(2):
            dziennik.akcja("info", akcja="kosz-usun", serwer="danaco-nexus", cel={"wpis": f"/kosz/{nr}"}, zrodlo="10.77.0.10", wynik="ok", zdarzenie="wykonanie")
        status, _, dane = self.json("GET", "/api/akcje/dziennik?wszystkie=1")
        self.assertEqual(status, 200)
        self.assertEqual([w["zdarzenie"] for w in dane["wpisy"]], ["wykonanie", "wykonanie", "przygotuj", "logowanie"])
        self.assertNotIn("akcje", dane)
        self.assertEqual(len(self.json("GET", "/api/akcje/dziennik?wszystkie=1&limit=1")[2]["wpisy"]), 1)
        self.assertEqual(len(self.json("GET", "/api/akcje/dziennik?wszystkie=0")[2]["wpisy"]), 1)


class TestCors(PodstawaSerwera):
    def test_get_z_dozwolonych_zrodel(self) -> None:
        for origin in ("null", "http://127.0.0.1:18999", "http://localhost:18999", "http://10.77.0.2:8960"):
            with self.subTest(origin=origin):
                _, naglowki, _ = self.zapytanie("GET", "/api/zdrowie", naglowki={"Origin": origin})
                self.assertEqual(naglowki["access-control-allow-origin"], origin)
                self.assertEqual(naglowki["vary"], "Origin")
                self.assertEqual(naglowki["access-control-allow-private-network"], "true")

    def test_get_z_obcego_zrodla_nie_dostaje_naglowkow_cors(self) -> None:
        status, naglowki, _ = self.zapytanie("GET", "/api/zdrowie", naglowki={"Origin": "http://zly.example"})
        self.assertEqual(status, 200)
        self.assertNotIn("access-control-allow-origin", naglowki)

    def test_preflight(self) -> None:
        status, naglowki, tresc = self.zapytanie("OPTIONS", "/api/akcje/wykonaj", naglowki={"Origin": "null", "Access-Control-Request-Method": "POST"})
        self.assertEqual((status, tresc), (204, b""))
        self.assertEqual(naglowki["access-control-allow-origin"], "null")
        self.assertEqual(naglowki["access-control-allow-methods"], "GET, POST, OPTIONS")
        self.assertEqual(naglowki["access-control-allow-headers"], "Content-Type, Authorization")
        self.assertEqual(naglowki["access-control-allow-private-network"], "true")
        self.assertEqual(naglowki["access-control-max-age"], "600")
        status, naglowki, _ = self.zapytanie("OPTIONS", "/api/akcje/wykonaj", naglowki={"Origin": "http://zly.example"})
        self.assertEqual(status, 403)
        self.assertNotIn("access-control-allow-origin", naglowki)
        self.assertEqual(self.zapytanie("OPTIONS", "/api/akcje/wykonaj")[0], 403)

    def test_dozwolone_zrodla_i_adresy_sasiadow(self) -> None:
        self.assertEqual(dozwolone_zrodla(("http://127.0.0.1:8960", "http://10.77.0.2:8960")), {"null", "http://127.0.0.1:8960", "http://localhost:8960", "http://10.77.0.2:8960"})
        u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960", "http://10.10.0.1:8960"]}])
        self.assertEqual(adresy_sasiadow(u), {"127.0.0.1", "10.77.0.1", "10.10.0.1"})


class TestPost(PodstawaSerwera):
    PRZYGOTUJ: ClassVar[dict[str, Any]] = {"serwer": "danaco-nexus", "akcja": "zwolnij-pamiec-podreczna", "cel": {}}

    def test_wymagania_wobec_zadania(self) -> None:
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", surowe=b"{}", naglowki={"Content-Type": "text/plain"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", surowe=b"nie json", naglowki={"Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", surowe=b"[1]", naglowki={"Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", surowe=b"{" + b" " * 20000 + b"}", naglowki={"Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", naglowki={"Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_dlugosc_tresci_z_cyfra_spoza_ascii(self) -> None:
        for dlugosc in (b"\xb2", b"\xb9\xb2"):
            with self.subTest(dlugosc=dlugosc), socket.create_connection(("127.0.0.1", self.port), timeout=10) as gniazdo:
                gniazdo.sendall(b"POST /api/akcje/przygotuj HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: " + dlugosc + b"\r\n\r\n{}")
                odpowiedz = b""
                while kawalek := gniazdo.recv(65536):
                    odpowiedz += kawalek
                naglowek, _, tresc = odpowiedz.partition(b"\r\n\r\n")
                self.assertTrue(naglowek.startswith(b"HTTP/1.0 400"), naglowek[:40])
                self.assertEqual(json.loads(tresc)["kod"], "zle-zadanie")
        self.assertFalse(any("ValueError" in t for _, t in self.wpisy))

    def test_zrodlo_zadania(self) -> None:
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ, {"Origin": "http://zly.example"})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertTrue(any("zdarzenie=przygotuj zrodlo=127.0.0.1 wynik=odmowa:zrodlo-niedozwolone" in t for _, t in self.wpisy))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ, {"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ, {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()})
        self.assertEqual((status, dane["ok"]), (200, True))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ)
        self.assertEqual((status, dane["ok"]), (200, True))

    def test_logowanie_otwiera_podglad_i_naprawy_bez_hasla(self) -> None:
        self.usluga.zbiorczy = b'{"serwery":{}}'
        strona = {"Origin": "null"}
        for sciezka in ("/api/stan", "/api/akcje/dziennik"):
            status, _, dane = self.json("GET", sciezka, naglowki=strona)
            self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/sesja/zaloguj", {"haslo": "zle-haslo-xx"}, strona)
        self.assertEqual((status, dane["kod"]), (403, "zle-haslo"))
        status, _, dane = self.json("POST", "/api/sesja/zaloguj", {"haslo": HASLO_PROBNE}, strona)
        self.assertEqual((dane["klucz_dostepu"], dane["kod_email"], dane["email"]), (None, True, "w***l@example.pl"))
        status, _, dane = self.json("GET", "/api/stan", naglowki={**strona, "Authorization": "Bearer " + dane["logowanie"]})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        zalogowana = {**strona, "Authorization": "Bearer " + self.zaloguj()}
        self.assertEqual(self.zapytanie("GET", "/api/stan", naglowki=zalogowana)[:3:2], (200, b'{"serwery":{}}'))
        self.assertEqual(self.json("GET", "/api/akcje/dziennik", naglowki=zalogowana)[0], 200)
        self.assertEqual(self.json("POST", "/api/sesja/aktywnosc", {}, zalogowana)[0], 200)
        status, odpowiedz_naglowki, przygotowanie = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ, zalogowana)
        self.assertEqual(odpowiedz_naglowki["access-control-allow-origin"], "null")
        self.assertEqual(przygotowanie["wygasa_s"], 120)
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": przygotowanie["token"]}, zalogowana)
        self.assertEqual((status, dane["ok"]), (200, True))
        self.assertIn("Pamięć podręczna została zwolniona", dane["komunikat"])
        self.assertEqual((self.katalog / "drop_caches").read_text(encoding="ascii"), "3\n")
        self.assertEqual(self.json("POST", "/api/sesja/wyloguj", {}, zalogowana)[0], 200)
        status, _, dane = self.json("GET", "/api/stan", naglowki=zalogowana)
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        tekst = "\n".join(t for _, t in self.wpisy)
        self.assertIn("zdarzenie=logowanie", tekst)
        self.assertIn("zdarzenie=wylogowanie", tekst)
        self.assertNotIn(zalogowana["Authorization"][7:], tekst)
        powiadomienie = self.wiadomosci[-1]
        self.assertEqual((powiadomienie["To"], powiadomienie["Subject"]), ("wlasciciel@example.pl", "Logowanie kodem z e-maila"))

    def test_odswiezanie_stanu_nie_przedluza_sesji(self) -> None:
        self.usluga.zbiorczy = b'{"serwery":{}}'
        zalogowana = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        for _ in range(2):
            self.zegar.przesun(1800)
            self.assertEqual(self.zapytanie("GET", "/api/stan", naglowki=zalogowana)[0], 200 if _ == 0 else 401)

    def test_stan_lokalny_tylko_dla_drugiego_serwera(self) -> None:
        self.usluga.lokalny = b'{"serwer":"danaco-nexus"}'
        status, _, dane = self.json("GET", "/api/stan/lokalny", naglowki={"Origin": "null", "Authorization": "Bearer " + self.zaloguj()})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_bez_sesji_przez_strone_z_haslem_w_wykonaniu(self) -> None:
        naglowki = {"Origin": "null"}
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": "x", "haslo": HASLO_PROBNE}, naglowki)
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        przygotowanie = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ)[2]
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": przygotowanie["token"]})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        przygotowanie = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ)[2]
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": przygotowanie["token"], "haslo": HASLO_PROBNE})
        self.assertEqual((status, dane["ok"]), (200, True))
        self.assertIn("Pamięć podręczna została zwolniona", dane["komunikat"])
        self.assertEqual((self.katalog / "drop_caches").read_text(encoding="ascii"), "3\n")

    def test_piec_zlych_hasel_blokuje_do_zmiany_hasla(self) -> None:
        przygotowania = [self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ)[2] for _ in range(6)]
        for przygotowanie in przygotowania[:4]:
            self.assertEqual(self.json("POST", "/api/akcje/wykonaj", {"token": przygotowanie["token"], "haslo": "zle-haslo-xx"})[0], 403)
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": przygotowania[4]["token"], "haslo": "zle-haslo-xx"})
        self.assertEqual((status, dane["kod"]), (423, "haslo-zablokowane"))
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": przygotowania[5]["token"], "haslo": HASLO_PROBNE})
        self.assertEqual((status, dane["kod"]), (423, "haslo-zablokowane"))

    def test_blad_wewnetrzny_nie_ujawnia_szczegolow(self) -> None:
        with mock.patch.object(self.akcje, "przygotuj", side_effect=RuntimeError("TAJNY-SLAD-STOSU")):
            status, _, tresc = self.zapytanie("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ)
        self.assertEqual(status, 500)
        self.assertNotIn(b"TAJNY", tresc)
        self.assertNotIn(b"Traceback", tresc)
        self.assertEqual(json.loads(tresc)["kod"], "blad-wykonania")
        self.assertTrue(any("RuntimeError" in t for _, t in self.wpisy))

    def test_haslo_nieustawione_wylacza_akcje_i_zdrowie_to_mowi(self) -> None:
        (self.katalog / "skrot").unlink()
        _, _, zdrowie = self.json("GET", "/api/zdrowie")
        self.assertEqual(zdrowie["akcje_mozliwe"], False)
        self.assertIn("nie jest ustawione", zdrowie["akcje_powod"])
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", self.PRZYGOTUJ)
        self.assertEqual((status, dane["kod"]), (409, "haslo-nieustawione"))


class TestTresciZadania(PodstawaSerwera):
    """Treść żądania POST jest czytana dopiero po sprawdzeniu źródła i sesji; odmowa wysłana wcześniej nie zrywa połączenia klientowi."""

    NAGLOWKI_ZAPISU = b"POST /api/pliki/zapisz HTTP/1.0\r\nHost: 127.0.0.1\r\nOrigin: null\r\nContent-Type: application/json\r\n"

    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()

    def odpowiedz(self, gniazdo: socket.socket) -> tuple[bytes, dict[str, Any]]:
        odpowiedz = b""
        while b"\r\n\r\n" not in odpowiedz or len(odpowiedz.partition(b"\r\n\r\n")[2]) < int(re.search(rb"Content-Length: (\d+)", odpowiedz).group(1)):
            kawalek = gniazdo.recv(65536)
            if not kawalek:
                break
            odpowiedz += kawalek
        naglowek, _, tresc = odpowiedz.partition(b"\r\n\r\n")
        return naglowek, json.loads(tresc)

    def test_duza_tresc_bez_sesji_jest_odrzucana_przed_odczytem(self) -> None:
        """Klient wysyła nagłówki i tylko początek 1 MB treści: odmowa sesji przychodzi od razu, zanim usługa odebrała resztę."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as gniazdo:
            gniazdo.sendall(self.NAGLOWKI_ZAPISU + b"Content-Length: 1000000\r\n\r\n" + b'{"serwer": "danaco-nexus", "tresc": "' + b"x" * 1000)
            gniazdo.settimeout(3)
            naglowek, dane = self.odpowiedz(gniazdo)
        self.assertTrue(naglowek.startswith(b"HTTP/1.0 401"), naglowek[:40])
        self.assertEqual(dane["kod"], "sesja-wygasla")
        self.usluga.pliki.json.assert_not_called()

    def test_odmowa_zrodla_z_duza_trescia_dociera_do_klienta_mimo_dalszego_wysylania(self) -> None:
        """Po odmowie usługa porzuca nieprzeczytaną treść: klient, który po odebraniu 403 wysyła dalej 3 MB, kończy bez zerwania połączenia."""
        reszta = b"x" * 3_000_000 + b'"}'
        poczatek = b'{"serwer": "danaco-nexus", "tresc": "'
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as gniazdo:
            gniazdo.sendall(self.NAGLOWKI_ZAPISU.replace(b"Origin: null", b"Origin: http://zly.example") + b"Content-Length: "
                            + str(len(poczatek) + len(reszta)).encode() + b"\r\n\r\n" + poczatek)
            naglowek, dane = self.odpowiedz(gniazdo)
            for od in range(0, len(reszta), 65536):
                gniazdo.sendall(reszta[od:od + 65536])
        self.assertTrue(naglowek.startswith(b"HTTP/1.0 403"), naglowek[:40])
        self.assertEqual(dane["kod"], "zrodlo-niedozwolone")
        self.assertTrue(any("zdarzenie=pliki zrodlo=127.0.0.1 wynik=odmowa:zrodlo-niedozwolone" in t for _, t in self.wpisy))

    def test_zalogowany_zapisuje_duza_tresc_po_sprawdzeniu_sesji(self) -> None:
        self.usluga.pliki.json.return_value = {"zapisano": True}
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("POST", "/api/pliki/zapisz", {"serwer": "danaco-nexus", "sciezka": "/etc/a", "tresc": "x" * 500_000, "zmieniono_ns": 1}, naglowki)
        self.assertEqual((status, dane["ok"]), (200, True))
        self.assertEqual(self.usluga.pliki.json.call_args.args[:2], ("danaco-nexus", "zapisz"))

    def test_komunikaty_o_dlugosci_tresci(self) -> None:
        polaczenie = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            polaczenie.putrequest("POST", "/api/akcje/przygotuj", skip_accept_encoding=True)
            polaczenie.putheader("Content-Type", "application/json")
            polaczenie.endheaders()
            dane = json.loads(polaczenie.getresponse().read())
        finally:
            polaczenie.close()
        self.assertEqual((dane["kod"], dane["komunikat"]), ("zle-zadanie", "Żądanie nie ma długości treści."))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", surowe=b"{" + b" " * 20000 + b"}", naglowki={"Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"], dane["komunikat"]), (400, "zle-zadanie", "Treść żądania jest za duża (limit 16,0 KiB)."))

    def test_strumien_terminala_bez_naglowkow_cudzych_serwerow(self) -> None:
        def strumien(*_: Any):
            yield {"typ": "koniec"}
        self.usluga.terminale = mock.Mock()
        self.usluga.terminale.strumien.side_effect = strumien
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, odpowiedz, tresc = self.zapytanie("POST", "/api/terminal/wyjscie", {"id": "t1", "od": 0}, naglowki)
        self.assertEqual((status, odpowiedz["content-type"]), (200, "text/event-stream; charset=utf-8"))
        self.assertNotIn("x-accel-buffering", odpowiedz)
        self.assertEqual(tresc, b'data: {"typ": "koniec"}\n\n')


class TestPrzezCaddy(PodstawaSerwera):
    """Zasady dla ruchu z Caddy sprawdzane na prawdziwym wejściu Caddy, czyli na gnieździe uniksowym (`SerwerHTTPGniazdo`)."""

    PUBLICZNY = "https://diagnostyka.example.pl"

    def polaczenie(self) -> http.client.HTTPConnection:
        return PolaczenieGniazda(self.gniazdo, timeout=10)

    def setUp(self) -> None:
        super().setUp()
        self.zatrzymaj()
        self.gniazdo = self.katalog / "caddy-ruch.sock"
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), adresy_strony=["http://127.0.0.1:18999"], adres_publiczny=self.PUBLICZNY)
        self.uw = Uwierzytelnianie(self.u, self.zegar, self.zegar_unix)
        self.uw.zwloka_po_bledzie_s = 0.0
        self.akcje = Akcje(self.u, self.uw, FalszywiSasiedzi(), sciezka_zrzutu_pamieci=str(self.katalog / "drop_caches"))
        self.usluga = FalszywaUsluga(self.u, self.akcje, self.uw)
        self.usluga.logowanie = self.logowanie_probne(self.u, self.uw)
        self.usluga.zbiorczy = b'{"serwery":{}}'
        self.usluga.lokalny = b'{"serwer":"danaco-nexus"}'
        self.serwer = SerwerHTTPGniazdo(self.gniazdo, self.usluga, "grupa-ktorej-nie-ma")
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()

    def test_bez_wyjatku_dla_narzedzi_lokalnych(self) -> None:
        status, _, dane = self.json("GET", "/api/stan")
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", TestPost.PRZYGOTUJ)
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_adres_klienta_z_naglowka_caddy(self) -> None:
        klient = {"Origin": self.PUBLICZNY, "X-Forwarded-For": "203.0.113.5"}
        sesja = self.zaloguj(klient)
        self.assertTrue(any("zrodlo=203.0.113.5" in t for _, t in self.wpisy))
        status, naglowki, _ = self.zapytanie("GET", "/api/stan", naglowki={**klient, "Authorization": "Bearer " + sesja})
        self.assertEqual((status, naglowki["access-control-allow-origin"]), (200, self.PUBLICZNY))
        status, _, dane = self.json("GET", "/api/stan", naglowki={**klient, "X-Forwarded-For": "198.51.100.7", "Authorization": "Bearer " + sesja})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_trasy_miedzy_serwerami_zamkniete(self) -> None:
        self.assertEqual(self.json("GET", "/api/stan/lokalny")[0], 403)
        self.assertEqual(self.json("POST", "/api/wewnetrzne/akcja", {})[0], 403)

    def test_klucz_dostepu_tylko_pod_adresem_publicznym(self) -> None:
        sesja = self.zaloguj({"Origin": self.PUBLICZNY, "X-Forwarded-For": "203.0.113.5"})
        z_pliku = {"Origin": "null", "X-Forwarded-For": "203.0.113.5", "Authorization": "Bearer " + sesja}
        # Przez Caddy Origin „null” (plik z dysku albo obca strona w ramce sandbox) jest odrzucany od razu.
        status, _, dane = self.json("POST", "/api/profil/urzadzenie/opcje", {}, z_pliku)
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        status, _, dane = self.json("POST", "/api/profil/urzadzenie/opcje", {}, {**z_pliku, "Origin": self.PUBLICZNY})
        self.assertEqual((status, dane["opcje"]["rp"]["id"]), (200, "diagnostyka.example.pl"))


class TestPoleceniaWewnetrznych(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.zatrzymaj()
        odbiorca = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"),
                                      sasiedzi=[{"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:8960"]}])
        uw = Uwierzytelnianie(odbiorca, self.zegar, self.zegar_unix)
        akcje = Akcje(odbiorca, uw, FalszywiSasiedzi(), sciezka_zrzutu_pamieci=str(self.katalog / "drop_odbiorcy"))
        self.usluga_odbiorcy = FalszywaUsluga(odbiorca, akcje, uw)
        self.serwer = SerwerHTTP(("127.0.0.1", 0), self.usluga_odbiorcy)
        self.port = self.serwer.server_address[1]
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()

    def test_drugi_serwer_nie_loguje_i_nie_pokazuje_stanu_stronie(self) -> None:
        self.usluga_odbiorcy.zbiorczy = b'{"serwery":{}}'
        status, _, dane = self.json("GET", "/api/stan", naglowki={"Origin": "null", "Authorization": "Bearer x"})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertIn("danaco-nexus", dane["komunikat"])

    def polecenie(self, tryb: str = "wykonaj") -> tuple[bytes, str]:
        tresc, podpis = self.uw.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": tryb})
        return tresc.encode(), podpis

    def test_poprawnie_podpisane_polecenie(self) -> None:
        tresc, podpis = self.polecenie()
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=tresc, naglowki={"Content-Type": "application/json", "X-Danaco-Diagnostic-Podpis": podpis})
        self.assertEqual((status, dane["ok"]), (200, True))
        self.assertEqual((self.katalog / "drop_odbiorcy").read_text(encoding="ascii"), "3\n")
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=tresc, naglowki={"Content-Type": "application/json", "X-Danaco-Diagnostic-Podpis": podpis})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_odrzuca_przegladarke_brak_podpisu_i_zly_podpis(self) -> None:
        tresc, podpis = self.polecenie()
        naglowki = {"Content-Type": "application/json", "X-Danaco-Diagnostic-Podpis": podpis}
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=tresc, naglowki={**naglowki, "Origin": "null"})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=tresc, naglowki={"Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=tresc, naglowki={**naglowki, "X-Danaco-Diagnostic-Podpis": "0" * 64})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=b"", naglowki=naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        odmowy = [t for _, t in self.wpisy if "zdarzenie=polecenie-podpisane" in t]
        self.assertEqual(len(odmowy), 4)
        self.assertTrue(all("zrodlo=127.0.0.1 wynik=odmowa:" in t for t in odmowy))

    def test_serwer_naprawczy_nie_przyjmuje_polecen_wewnetrznych(self) -> None:
        self.zatrzymaj()
        self.serwer = SerwerHTTP(("127.0.0.1", 0), self.usluga)
        self.port = self.serwer.server_address[1]
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()
        tresc, podpis = self.polecenie()
        status, _, dane = self.json("POST", "/api/wewnetrzne/akcja", surowe=tresc, naglowki={"Content-Type": "application/json", "X-Danaco-Diagnostic-Podpis": podpis})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertFalse((self.katalog / "drop_odbiorcy").exists())


class TestPolaczen(PodstawaSerwera):
    def test_ograniczenie_liczby_polaczen(self) -> None:
        self.assertEqual(limity.MAKS_POLACZEN, 64)
        polaczenia = []
        try:
            for _ in range(limity.MAKS_POLACZEN + 5):
                gniazdo = socket.create_connection(("127.0.0.1", self.port), timeout=5)
                polaczenia.append(gniazdo)
        finally:
            for gniazdo in polaczenia:
                gniazdo.close()
        # Miejsca zwalniają wątki żądań po zamknięciu połączeń przez klienta, więc serwer znów przyjmuje żądania po krótkiej chwili.
        status = None
        for _ in range(50):
            try:
                status, _, _ = self.json("GET", "/api/zdrowie")
                break
            except (http.client.RemoteDisconnected, ConnectionError):
                time.sleep(0.1)
        self.assertEqual(status, 200)


class TestProxy(PodstawaSerwera):
    def test_zadanie_przez_proxy_http_jest_odrzucane(self) -> None:
        self.usluga.zbiorczy = b'{"serwery":{}}'
        for naglowek, wartosc in (("X-Forwarded-For", "203.0.113.7"), ("Forwarded", "for=203.0.113.7"), ("Via", "1.1 Caddy")):
            with self.subTest(naglowek=naglowek):
                status, naglowki, dane = self.json("GET", "/api/stan", naglowki={naglowek: wartosc})
                self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
                self.assertNotIn("access-control-allow-origin", naglowki)
        self.assertEqual(self.zapytanie("GET", "/api/stan")[0], 200)

    def test_post_bez_origin_przez_proxy_nie_uchodzi_za_lokalny(self) -> None:
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", {"akcja": "x"}, naglowki={"X-Forwarded-For": "203.0.113.7"})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))

    def test_preflight_przez_proxy_bez_naglowkow_cors(self) -> None:
        status, naglowki, _ = self.zapytanie("OPTIONS", "/api/stan", naglowki={"Origin": "null", "X-Forwarded-For": "203.0.113.7"})
        self.assertEqual(status, 403)
        self.assertNotIn("access-control-allow-origin", naglowki)


if __name__ == "__main__":
    unittest.main()


class TestDodawaniaSerwera(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.dodawanie = DodawanieSerwerow(lambda: self.u, lambda _: None, self.katalog / "ustawienia.json", Path("/instalator"), konto_ssh="danaco-official",
                                                  wykonaj=lambda polecenie, czas_s: (255, ""))

    def test_wymaga_logowania_i_sprawdza_dane(self) -> None:
        for metoda, sciezka in (("GET", "/api/serwery/dodawanie"), ("POST", "/api/serwery/dodaj"), ("POST", "/api/serwery/usun")):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json(metoda, sciezka, {} if metoda == "POST" else None, {"Origin": "null"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("GET", "/api/serwery/dodawanie", None, naglowki)
        self.assertEqual((status, dane["dodawanie"]), (200, None))
        status, _, dane = self.json("POST", "/api/serwery/dodaj", {"nazwa": "Zła nazwa", "adres": "1.2.3.4"}, naglowki)
        self.assertEqual((status, dane["kod"]), (400, "nazwa-niepoprawna"))
        status, _, dane = self.json("POST", "/api/serwery/usun", {"nazwa": "danaco-server"}, naglowki)
        self.assertEqual((status, dane["kod"]), (404, "serwer-nieznany"))


class TestPlikowWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.usluga.pliki.json.return_value = {"sciezka": "/etc", "wpisy": []}

    def test_wymaga_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        for naglowki in ({}, {"Origin": "null"}):
            with self.subTest(naglowki=naglowki):
                status, _, dane = self.json("POST", "/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/etc"}, naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.odbierz_pobranie.side_effect = BladAkcji("token-niewazny", "Link do pobrania wygasł.")
        status, _, dane = self.json("GET", "/api/pliki/plik?t=zly")
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))
        self.usluga.pliki.odbierz_pobranie.assert_called_once_with("zly", "127.0.0.1")
        self.usluga.pliki.json.assert_not_called()

    def test_lista_i_zmiana_z_wpisem_w_dzienniku(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("POST", "/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/etc"}, naglowki)
        self.assertEqual((status, dane["sciezka"]), (200, "/etc"))
        self.usluga.pliki.json.return_value = {"sciezka": "/etc/nowy"}
        status, _, dane = self.json("POST", "/api/pliki/katalog", {"serwer": "danaco-nexus", "sciezka": "/etc/nowy"}, naglowki)
        self.assertEqual(status, 200)
        self.assertTrue(any("akcja=pliki-katalog" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))
        self.usluga.pliki.json.side_effect = BladAkcji("istnieje", "/etc/nowy już istnieje.")
        status, _, dane = self.json("POST", "/api/pliki/katalog", {"serwer": "danaco-nexus", "sciezka": "/etc/nowy"}, naglowki)
        self.assertEqual((status, dane["kod"]), (409, "istnieje"))


class TestKontroliSkladniWApi(PodstawaSerwera):
    def test_kontrola_przed_zapisem_bez_zapisu_i_z_wierszem_bledu(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        self.usluga.pliki = mock.Mock()
        status, _, dane = self.json("POST", "/api/pliki/sprawdz", {"serwer": "danaco-nexus", "sciezka": "/etc/a.json", "tresc": "{\n  \"a\": 1,\n}\n"}, naglowki)
        self.assertEqual(status, 200)
        self.assertEqual((dane["kontrola"]["rodzaj"], dane["kontrola"]["ok"], dane["kontrola"]["wiersz"]), ("json", False, 2))
        status, _, dane = self.json("POST", "/api/pliki/sprawdz", {"serwer": "danaco-server", "sciezka": "/etc/b.toml", "tresc": "a = 1\n"}, naglowki)
        self.assertEqual((status, dane["kontrola"]["ok"]), (200, True))
        self.usluga.pliki.json.assert_not_called()
        status, _, dane = self.json("POST", "/api/pliki/sprawdz", {"serwer": "danaco-nexus", "sciezka": "/etc/a.json"}, naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))
        status, _, dane = self.json("POST", "/api/pliki/sprawdz", {"serwer": "danaco-nexus", "sciezka": "/etc/a.json", "tresc": "{}"}, {"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))


class TestZadanWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.zadania_serwerow = mock.Mock()
        self.usluga.zadania_serwerow.szczegoly.return_value = {"zadanie": "danaco-x.timer", "przebiegi": [], "dziennik": []}

    def test_szczegoly_wymagaja_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        for naglowki in ({}, {"Origin": "null"}):
            with self.subTest(naglowki=naglowki):
                status, _, dane = self.json("POST", "/api/zadania/szczegoly", {"serwer": "danaco-nexus", "zadanie": "danaco-x.timer"}, naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.zadania_serwerow.szczegoly.assert_not_called()

    def test_szczegoly_zalogowanego(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("POST", "/api/zadania/szczegoly", {"serwer": "danaco-server", "zadanie": "danaco-x.timer"}, naglowki)
        self.assertEqual((status, dane["ok"], dane["zadanie"]), (200, True, "danaco-x.timer"))
        self.usluga.zadania_serwerow.szczegoly.assert_called_once_with("danaco-server", "danaco-x.timer")

    def test_odczyt_nie_przedluza_sesji(self) -> None:
        sesja = self.zaloguj()
        naglowki = {"Origin": "null", "Authorization": "Bearer " + sesja}
        przed = self.uw._sesje[sesja].wygasa
        self.zegar.przesun(120)
        status, _, _ = self.json("POST", "/api/zadania/szczegoly", {"serwer": "danaco-nexus", "zadanie": "danaco-x.timer"}, naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(self.uw._sesje[sesja].wygasa, przed)

    def test_odmowy_sa_przekazane_z_wlasciwym_statusem(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        self.usluga.zadania_serwerow.szczegoly.side_effect = BladAkcji("zadanie-nieznane", "Zadania x.timer nie ma na tym serwerze.")
        status, _, dane = self.json("POST", "/api/zadania/szczegoly", {"serwer": "danaco-nexus", "zadanie": "x.timer"}, naglowki)
        self.assertEqual((status, dane["kod"]), (404, "zadanie-nieznane"))
        self.usluga.zadania_serwerow.szczegoly.side_effect = BladAkcji("serwer-niedostepny", "Brak połączenia SSH z serwerem danaco-server.")
        status, _, dane = self.json("POST", "/api/zadania/szczegoly", {"serwer": "danaco-server", "zadanie": "x.timer"}, naglowki)
        self.assertEqual((status, dane["kod"]), (502, "serwer-niedostepny"))

    def test_zle_zadanie_http(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        for tresc in ({}, {"serwer": "danaco-nexus"}, {"zadanie": "x.timer"}, {"serwer": 5, "zadanie": "x.timer"}, {"serwer": "danaco-nexus", "zadanie": ["x.timer"]}):
            with self.subTest(tresc=tresc):
                status, _, dane = self.json("POST", "/api/zadania/szczegoly", tresc, naglowki)
                self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        self.usluga.zadania_serwerow.szczegoly.assert_not_called()


class TestOdczytowZarzadzaniaWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.odczyty = mock.Mock()
        self.usluga.odczyty.odczytaj.return_value = {"konta": []}
        self.zlecenie = {"serwer": "danaco-nexus", "odczyt": "konta", "parametry": {"a": 1}}

    def test_odczyt_wymaga_sesji_takze_od_narzedzi_lokalnych(self) -> None:
        for naglowki in ({}, {"Origin": "null"}):
            with self.subTest(naglowki=naglowki):
                status, _, dane = self.json("POST", "/api/zarzadzanie/odczyt", self.zlecenie, naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.odczyty.odczytaj.assert_not_called()

    def test_odczyt_zalogowanego_nie_przedluza_sesji(self) -> None:
        sesja = self.zaloguj()
        naglowki = {"Origin": "null", "Authorization": "Bearer " + sesja}
        przed = self.uw._sesje[sesja].wygasa
        self.zegar.przesun(120)
        status, _, dane = self.json("POST", "/api/zarzadzanie/odczyt", self.zlecenie, naglowki)
        self.assertEqual((status, dane), (200, {"ok": True, "konta": []}))
        self.usluga.odczyty.odczytaj.assert_called_once_with("danaco-nexus", "konta", {"a": 1})
        self.assertEqual(self.uw._sesje[sesja].wygasa, przed)

    def test_odmowy_sa_przekazane_z_wlasciwym_statusem(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        for kod, status_oczekiwany in (("serwer-nieznany", 404), ("serwer-niedostepny", 502), ("zle-zadanie", 400), ("nie-ma", 404), ("cel-niedozwolony", 409)):
            with self.subTest(kod=kod):
                self.usluga.odczyty.odczytaj.side_effect = BladAkcji(kod, "Odmowa.")
                status, _, dane = self.json("POST", "/api/zarzadzanie/odczyt", self.zlecenie, naglowki)
                self.assertEqual((status, dane["kod"]), (status_oczekiwany, kod))

    def test_pomiar_katalogu_trafia_do_dziennika_akcji(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        self.usluga.odczyty.odczytaj.return_value = {"id": "a" * 12, "sciezka": "/etc", "limit_s": 90}
        status, _, _ = self.json("POST", "/api/zarzadzanie/odczyt", {**self.zlecenie, "odczyt": "pomiar-start"}, naglowki)
        self.assertEqual(status, 200)
        self.assertTrue(any("akcja=pomiar-katalogu" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))


class TestKoszaWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def test_lista_i_rozmiar_z_serwera_wskazanego_przez_strone(self) -> None:
        self.usluga.pliki.json.return_value = {"dostepny": True, "wpisy": []}
        status, _, dane = self.json("POST", "/api/kosz/lista", {"serwer": "danaco-server"}, self.naglowki)
        self.assertEqual((status, dane["wpisy"]), (200, []))
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-server", "kosz-lista", {}))
        self.usluga.pliki.json.return_value = {"rozmiary": {"/kosz/x": 5}, "przerwane": False}
        status, _, dane = self.json("POST", "/api/kosz/rozmiar", {"serwer": "danaco-server", "sciezki": ["/kosz/x"]}, self.naglowki)
        self.assertEqual((status, dane["rozmiary"]), (200, {"/kosz/x": 5}))
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-server", "kosz-rozmiar", {"sciezki": ["/kosz/x"]}))

    def test_przywracanie_wpisuje_do_dziennika_jeden_wpis_na_paczke(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [
            {"wpis": "/kosz/a", "status": "przywrocono", "cel": "/x/a"}, {"wpis": "/kosz/b", "status": "konflikt", "cel": "/x/b"},
            {"wpis": "/kosz/c", "status": "zniknal", "kod": "wpis-zniknal", "komunikat": "Ten wpis już zniknął z kosza."}]}
        status, _, dane = self.json("POST", "/api/kosz/przywroc", {"serwer": "danaco-nexus", "wpisy": ["/kosz/a", "/kosz/b", "/kosz/c"], "konflikt": "nowa-nazwa"}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(len(dane["wyniki"]), 3)
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-nexus", "kosz-przywroc", {"wpisy": ["/kosz/a", "/kosz/b", "/kosz/c"], "konflikt": "nowa-nazwa"}))
        akcje = [tekst for _, tekst in self.wpisy if "akcja=kosz-przywroc" in tekst]
        self.assertEqual(len(akcje), 1)
        self.assertIn("wynik=czesciowo", akcje[0])
        self.assertIn('"do":"/x/a"', akcje[0])
        self.assertIn('"wynik":"blad:wpis-zniknal"', akcje[0])
        self.assertNotIn("/kosz/b", akcje[0])

    def test_usuwanie_z_kosza_i_odmowa_serwera(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [{"wpis": "/kosz/a", "status": "usunieto", "zrodlo": "/x/a"}]}
        status, _, _ = self.json("POST", "/api/kosz/usun", {"serwer": "danaco-nexus", "wpisy": ["/kosz/a"]}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertTrue(any("akcja=kosz-usun" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))
        self.usluga.pliki.json.side_effect = BladAkcji("poza-koszem", "To nie jest wpis kosza.")
        status, _, dane = self.json("POST", "/api/kosz/usun", {"serwer": "danaco-nexus", "wpisy": ["/etc/passwd"]}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "poza-koszem"))
        self.assertTrue(any("akcja=kosz-usun" in tekst and "wynik=blad:poza-koszem" in tekst for _, tekst in self.wpisy))

    def test_oproznienie_kosza_to_jeden_wpis_dziennika_z_ograniczona_lista(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [{"wpis": f"/kosz/{n}", "status": "usunieto", "zrodlo": f"/x/{n}"} for n in range(700)], "obcieto": False}
        status, _, dane = self.json("POST", "/api/kosz/oproznij", {"serwer": "danaco-nexus"}, self.naglowki)
        self.assertEqual((status, len(dane["wyniki"])), (200, 700))
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-nexus", "kosz-oproznij", {}))
        akcje = [tekst for _, tekst in self.wpisy if "akcja=kosz-oproznij" in tekst]
        self.assertEqual(len(akcje), 1)
        self.assertIn("wynik=ok", akcje[0])
        self.assertIn('"liczba":700', akcje[0])
        self.assertEqual(akcje[0].count('"zrodlo"'), 500)

    def test_oproznienie_pustego_kosza_tez_jest_w_dzienniku(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [], "obcieto": False}
        status, _, _ = self.json("POST", "/api/kosz/oproznij", {"serwer": "danaco-nexus"}, self.naglowki)
        self.assertEqual(status, 200)
        akcje = [tekst for _, tekst in self.wpisy if "akcja=kosz-oproznij" in tekst]
        self.assertEqual(len(akcje), 1)
        self.assertIn("wynik=ok", akcje[0])
        self.assertIn('"liczba":0', akcje[0])
        self.assertIn('"obcieto":false', akcje[0])

    def test_oproznienie_przyciete_do_limitu_zapisuje_w_dzienniku_obcieto(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [{"wpis": "/kosz/1", "status": "usunieto", "zrodlo": "/x/1"}], "obcieto": True}
        self.json("POST", "/api/kosz/oproznij", {"serwer": "danaco-nexus"}, self.naglowki)
        akcje = [tekst for _, tekst in self.wpisy if "akcja=kosz-oproznij" in tekst]
        self.assertEqual(len(akcje), 1)
        self.assertIn('"obcieto":true', akcje[0])

    def test_przywrocenie_i_usuniecie_nie_dopisuja_obcieto_do_dziennika(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [{"wpis": "/kosz/1", "status": "usunieto", "zrodlo": "/x/1"}]}
        self.json("POST", "/api/kosz/usun", {"serwer": "danaco-nexus", "wpisy": ["/kosz/1"]}, self.naglowki)
        akcje = [tekst for _, tekst in self.wpisy if "akcja=kosz-usun" in tekst]
        self.assertEqual(len(akcje), 1)
        self.assertNotIn("obcieto", akcje[0])

    def test_odmowa_oproznienia_trafia_do_dziennika_bez_liczby_wpisow(self) -> None:
        self.usluga.pliki.json.side_effect = BladAkcji("serwer-niedostepny", "Serwer nie odpowiada.")
        status, _, dane = self.json("POST", "/api/kosz/oproznij", {"serwer": "danaco-nexus"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (502, "serwer-niedostepny"))
        self.assertTrue(any("akcja=kosz-oproznij" in tekst and "wynik=blad:serwer-niedostepny" in tekst and "cel={}" in tekst for _, tekst in self.wpisy))

    def test_oproznienie_ignoruje_dawne_pole_potwierdzenia_z_wpisanym_slowem(self) -> None:
        self.usluga.pliki.json.return_value = {"wyniki": [], "obcieto": False}
        status, _, _ = self.json("POST", "/api/kosz/oproznij", {"serwer": "danaco-nexus", "potwierdzenie": "cokolwiek"}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3], ("danaco-nexus", "kosz-oproznij", {}))

    def test_trasy_kosza_wymagaja_sesji(self) -> None:
        for sciezka in ("lista", "rozmiar", "przywroc", "usun", "oproznij"):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", "/api/kosz/" + sciezka, {"serwer": "danaco-nexus", "wpisy": ["/kosz/a"]})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()


class TestNarzedziLokalnychBezSesji(PodstawaSerwera):
    """Proces na tym serwerze (127.0.0.1, bez Origin i bez sesji) nie dostaje profilu ani zarządzania serwerami."""

    def setUp(self) -> None:
        super().setUp()
        self.usluga.dodawanie = mock.Mock()
        self.usluga.pliki = mock.Mock()
        self.usluga.push = mock.Mock()

    def test_profil_serwery_i_pliki_wymagaja_sesji(self) -> None:
        trasy = [
            ("GET", "/api/profil", None), ("GET", "/api/serwery/dodawanie", None),
            ("POST", "/api/serwery/dodaj", {"nazwa": "obcy", "adres": "203.0.113.5"}), ("POST", "/api/serwery/usun", {"nazwa": "danaco-server"}),
            ("POST", "/api/serwery/wylacz", {"nazwa": "danaco-server", "wylaczony": True}), ("POST", "/api/profil/urzadzenie/usun", {"id": "x"}),
            ("POST", "/api/profil/sesja/wyloguj", {"id": "x"}), ("POST", "/api/profil/haslo", {"obecne": "a", "nowe": "b"}),
            ("POST", "/api/profil/email/kod", {"email": "a@example.pl"}), ("POST", "/api/sesja/aktywnosc", {}),
            ("POST", "/api/pliki/lista", {"serwer": "danaco-nexus", "sciezka": "/"}),
            ("POST", "/api/zadania/szczegoly", {"serwer": "danaco-nexus", "zadanie": "danaco-x.timer"}),
            ("POST", "/api/zarzadzanie/odczyt", {"serwer": "danaco-nexus", "odczyt": "konta"}),
            ("GET", "/api/profil/powiadomienia", None), ("POST", "/api/profil/powiadomienia/subskrypcja", {"subskrypcja": {}}),
            ("POST", "/api/profil/powiadomienia/usun", {"id": "x"}), ("POST", "/api/profil/powiadomienia/proba", {}),
        ]
        for metoda, sciezka, tresc in trasy:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json(metoda, sciezka, tresc)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.push.zapisz_subskrypcje.assert_not_called()
        self.usluga.push.usun.assert_not_called()
        self.usluga.push.proba.assert_not_called()
        self.usluga.dodawanie.rozpocznij.assert_not_called()
        self.usluga.dodawanie.usun.assert_not_called()
        self.usluga.dodawanie.ustaw_wylaczony.assert_not_called()


class TestCaddyPrzezGniazdo(PodstawaSerwera):
    """Caddy przez gniazdo uniksowe: te same zasady co nasłuch dla Caddy na porcie, gniazdo niedostępne dla innych kont."""

    PUBLICZNY = "https://diagnostyka.example.pl"

    def setUp(self) -> None:
        super().setUp()
        self.zatrzymaj()
        self.gniazdo = self.katalog / "caddy.sock"
        self.serwer = SerwerHTTPGniazdo(self.gniazdo, self.usluga, "grupa-ktorej-nie-ma")
        self.watek = threading.Thread(target=self.serwer.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.watek.start()

    def zapytanie_gniazdem(self, metoda: str, sciezka: str, naglowki: dict[str, str]) -> tuple[int, dict]:
        polaczenie = PolaczenieGniazda(self.gniazdo, timeout=10)
        try:
            polaczenie.request(metoda, sciezka, headers=naglowki)
            odpowiedz = polaczenie.getresponse()
            return odpowiedz.status, json.loads(odpowiedz.read())
        finally:
            polaczenie.close()

    def test_gniazdo_dostepne_tylko_dla_wlasciciela_i_zasady_caddy(self) -> None:
        self.assertEqual(self.gniazdo.stat().st_mode & 0o777, 0o600)
        status, dane = self.zapytanie_gniazdem("GET", "/api/zdrowie", {})
        self.assertEqual((status, dane["ok"]), (200, True))
        status, dane = self.zapytanie_gniazdem("GET", "/api/stan", {"X-Forwarded-For": "203.0.113.5"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, dane = self.zapytanie_gniazdem("GET", "/api/stan/lokalny", {"X-Forwarded-For": "203.0.113.5"})
        self.assertEqual(status, 403)
        self.serwer.shutdown()
        self.serwer.server_close()
        self.assertFalse(self.gniazdo.exists())

    def utworz_gniazdo(self, chown: mock.Mock, zmiana_wlasciciela: bool) -> Path:
        """Gniazdo z podstawionym `chown` i grupą „caddy” o numerze 4242; o właścicielu decyduje `moze_zmieniac_wlasciciela()` (root
        albo CAP_CHOWN), nie `geteuid`, więc test działa tak samo jako root i jako zwykłe konto."""
        sciezka = self.katalog / "caddy-prawa.sock"
        with mock.patch.object(http_serwer, "moze_zmieniac_wlasciciela", return_value=zmiana_wlasciciela), mock.patch.object(http_serwer.os, "chown", chown), \
                mock.patch.object(http_serwer.grp, "getgrnam", return_value=mock.Mock(gr_gid=4242)):
            gniazdo = SerwerHTTPGniazdo(sciezka, self.usluga, "caddy")
        self.addCleanup(gniazdo.server_close)
        return sciezka

    def utworz_gniazdo_bez_roota(self, chown: mock.Mock) -> Path:
        return self.utworz_gniazdo(chown, zmiana_wlasciciela=False)

    def test_bez_roota_zmienia_tylko_grupe_i_daje_0660(self) -> None:
        chown = mock.Mock()
        sciezka = self.utworz_gniazdo_bez_roota(chown)
        chown.assert_called_once_with(sciezka, -1, 4242)
        self.assertEqual(sciezka.stat().st_mode & 0o777, 0o660)

    def test_z_prawem_zmiany_wlasciciela_gniazdo_dostaje_roota_i_grupe_caddy(self) -> None:
        chown = mock.Mock()
        sciezka = self.utworz_gniazdo(chown, zmiana_wlasciciela=True)
        chown.assert_called_once_with(sciezka, 0, 4242)
        self.assertEqual(sciezka.stat().st_mode & 0o777, 0o660)

    def test_gniazdo_nigdy_nie_ma_praw_szerszych_niz_0660(self) -> None:
        """Podgląd praw między `bind` a `listen` (w `server_activate`) przy umask 0022 jak w jednostce systemd: gniazdo ma już prawa
        końcowe, nigdy 0755 z umask; umask procesu wraca do poprzedniej wartości."""
        prawa: list[int] = []

        class Podglad(SerwerHTTPGniazdo):
            def server_activate(gniazdo) -> None:
                prawa.append(gniazdo.sciezka.stat().st_mode & 0o777)
                super().server_activate()

        poprzednia = os.umask(0o022)
        try:
            with mock.patch.object(http_serwer.grp, "getgrnam", return_value=mock.Mock(gr_gid=os.getgid())):
                gniazdo = Podglad(self.katalog / "caddy-umask.sock", self.usluga, "grupa-uslugi")
            self.addCleanup(gniazdo.server_close)
            self.assertEqual(os.umask(0o022), 0o022)
        finally:
            os.umask(poprzednia)
        self.assertEqual(prawa, [0o660])
        self.assertEqual(gniazdo.sciezka.stat().st_mode & 0o777, 0o660)

    def test_bez_roota_odmowa_chown_zostawia_0600_i_zapisuje_w_dzienniku(self) -> None:
        with mock.patch.object(self.dziennik, "ostrzezenie") as ostrzezenie:
            sciezka = self.utworz_gniazdo_bez_roota(mock.Mock(side_effect=PermissionError(1, "Operation not permitted")))
        self.assertEqual(sciezka.stat().st_mode & 0o777, 0o600)
        ostrzezenie.assert_called_once()
        self.assertIn("grupy „caddy”", ostrzezenie.call_args.args[0])


class TestAplikacjiIPowiadomien(PodstawaSerwera):
    """Pliki aplikacji instalowanej są jawne; trasy powiadomień wymagają sesji i działają na profilu właściciela."""

    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch("danaco_diagnostic.powiadomienia_push.dziennik", self.dziennik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.usluga.aplikacja = Aplikacja(KATALOG_APLIKACJI)
        self.wyslane: list[tuple[str, dict[str, str], bytes]] = []
        self.usluga.push = PowiadomieniaPush(self.usluga.logowanie.profil, KluczeVapid(self.katalog / "vapid.key"), lambda: None,
                                             transport=lambda adres, naglowki, tresc: self.wyslane.append((adres, naglowki, tresc)) or 201)
        self.usluga.push.przygotuj()

    def test_pliki_aplikacji_bez_logowania_z_typami_i_naglowkami(self) -> None:
        typy = {"/manifest.webmanifest": "application/manifest+json", "/service-worker.js": "text/javascript"}
        for sciezka in PLIKI_APLIKACJI:
            with self.subTest(sciezka=sciezka):
                status, naglowki, tresc = self.zapytanie("GET", sciezka)
                self.assertEqual(status, 200)
                self.assertTrue(naglowki["content-type"].startswith(typy.get(sciezka, "image/png")), naglowki["content-type"])
                self.assertEqual((naglowki["cache-control"], naglowki["x-content-type-options"]), ("no-store", "nosniff"))
                self.assertEqual(naglowki["cross-origin-resource-policy"], "cross-origin")
                self.assertNotIn("access-control-allow-origin", naglowki)
                if sciezka.endswith(".png"):
                    self.assertEqual(tresc[:8], b"\x89PNG\r\n\x1a\n")

    def test_pakiet_edytora_jawny_z_etagiem_i_ponownym_sprawdzaniem(self) -> None:
        status, naglowki, tresc = self.zapytanie("GET", "/edytor.js")
        self.assertEqual(status, 200)
        self.assertTrue(naglowki["content-type"].startswith("text/javascript"), naglowki["content-type"])
        self.assertEqual((naglowki["cache-control"], naglowki["x-content-type-options"]), ("no-cache", "nosniff"))
        self.assertEqual(naglowki["cross-origin-resource-policy"], "cross-origin", "strona otwarta z dysku wczytuje pakiet jako skrypt z innego pochodzenia")
        self.assertEqual(tresc, (KATALOG_APLIKACJI / "szablon" / "edytor" / "edytor.js").read_bytes())
        self.assertIn("DanacoEdytor", tresc.decode("utf-8"))
        status, naglowki2, pusta = self.zapytanie("GET", "/edytor.js", naglowki={"If-None-Match": naglowki["etag"]})
        self.assertEqual((status, pusta, naglowki2["etag"]), (304, b"", naglowki["etag"]))
        self.assertEqual(self.zapytanie("GET", "/edytor.js", naglowki={"If-None-Match": '"inny"'})[0], 200)

    def test_licencje_edytora_jawne_z_etagiem_i_odnosnikiem_w_pakiecie(self) -> None:
        status, naglowki, tresc = self.zapytanie("GET", "/edytor-licencje.txt")
        self.assertEqual(status, 200)
        self.assertTrue(naglowki["content-type"].startswith("text/plain"), naglowki["content-type"])
        self.assertEqual(naglowki["cache-control"], "no-cache")
        self.assertIn(b"MIT", tresc)
        self.assertEqual(self.zapytanie("GET", "/edytor-licencje.txt", naglowki={"If-None-Match": naglowki["etag"]})[0], 304)
        pakiet = self.zapytanie("GET", "/edytor.js")[2].decode("utf-8")
        self.assertIn("/edytor-licencje.txt", pakiet[:400])

    def test_pakiet_terminala_jawny_z_etagiem_i_licencjami(self) -> None:
        status, naglowki, tresc = self.zapytanie("GET", "/terminal.js")
        self.assertEqual(status, 200)
        self.assertTrue(naglowki["content-type"].startswith("text/javascript"), naglowki["content-type"])
        self.assertEqual((naglowki["cache-control"], naglowki["x-content-type-options"]), ("no-cache", "nosniff"))
        self.assertEqual(tresc, (KATALOG_APLIKACJI / "szablon" / "terminal" / "terminal.js").read_bytes())
        self.assertIn("DanacoTerminal", tresc.decode("utf-8"))
        self.assertIn("/terminal-licencje.txt", tresc.decode("utf-8")[:400])
        self.assertEqual(self.zapytanie("GET", "/terminal.js", naglowki={"If-None-Match": naglowki["etag"]})[0], 304)
        status, naglowki, licencje = self.zapytanie("GET", "/terminal-licencje.txt")
        self.assertEqual((status, naglowki["cache-control"]), (200, "no-cache"))
        self.assertIn(b"@xterm/xterm 6.0.0 (MIT)", licencje)

    def test_pakiet_karty_hooki_idzie_wylacznie_przez_api_pakiet_a_nie_osobny_adres(self) -> None:
        self.assertEqual(self.zapytanie("GET", "/config-hooks.js")[0], 404)

    def test_limit_zapisu_jest_mniejszy_niz_limit_caddy(self) -> None:
        self.assertLess(limity.MAKS_TRESC_ZAPISU_B, 12 * 1000 * 1000)

    def test_pakiet_edytora_dla_strony_z_dozwolonego_zrodla_ma_naglowki_cors(self) -> None:
        _, naglowki, _ = self.zapytanie("GET", "/edytor.js", naglowki={"Origin": "null"})
        self.assertEqual(naglowki.get("access-control-allow-origin"), "null")
        _, obce, _ = self.zapytanie("GET", "/edytor.js", naglowki={"Origin": "https://obca.example"})
        self.assertNotIn("access-control-allow-origin", obce)

    def test_brak_pakietu_edytora_to_blad_uslugi_a_nie_wyjatek(self) -> None:
        self.usluga.aplikacja = Aplikacja(self.katalog)
        status, _, dane = self.json("GET", "/edytor.js")
        self.assertEqual((status, dane["kod"]), (503, "stan-niegotowy"))

    def test_manifest_wskazuje_serwowane_ikony_o_deklarowanych_rozmiarach(self) -> None:
        manifest = json.loads(self.zapytanie("GET", "/manifest.webmanifest")[2])
        self.assertEqual((manifest["display"], manifest["start_url"], manifest["scope"], manifest["name"], manifest["short_name"]),
                         ("standalone", "/", "/", "Stan serwerów Danaco", "Diagnostyka"))
        self.assertEqual({(i["sizes"], i["purpose"]) for i in manifest["icons"]}, {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")})
        for ikona in manifest["icons"]:
            tresc = self.zapytanie("GET", ikona["src"])[2]
            szerokosc, wysokosc = int.from_bytes(tresc[16:20], "big"), int.from_bytes(tresc[20:24], "big")
            self.assertEqual(f"{szerokosc}x{wysokosc}", ikona["sizes"])
        apple = self.zapytanie("GET", "/ikony/apple-touch-ikona.png")[2]
        self.assertEqual((int.from_bytes(apple[16:20], "big"), int.from_bytes(apple[20:24], "big")), (180, 180))

    def test_skrot_aplikacji_otwiera_strone_z_rozmowa_glosowa(self) -> None:
        manifest = json.loads(self.zapytanie("GET", "/manifest.webmanifest")[2])
        self.assertEqual([(s["name"], s["url"]) for s in manifest["shortcuts"]], [("Rozmowa głosowa", "/?rozmowa=glosowa")])
        skrot = manifest["shortcuts"][0]
        self.assertTrue(skrot["url"].startswith(manifest["scope"]))
        self.assertGreater(len(skrot["description"]), 20)
        for ikona in skrot["icons"]:
            tresc = self.zapytanie("GET", ikona["src"])[2]
            self.assertEqual(f"{int.from_bytes(tresc[16:20], 'big')}x{int.from_bytes(tresc[20:24], 'big')}", ikona["sizes"])
        self.usluga.html = "<!doctype html><p>strona</p>".encode()
        status, _, tresc = self.zapytanie("GET", skrot["url"])
        self.assertEqual((status, tresc), (200, self.usluga.html))

    def test_service_worker_dostaje_wersje_programu(self) -> None:
        tresc = self.zapytanie("GET", "/service-worker.js")[2].decode("utf-8")
        self.assertNotIn("{{WERSJA}}", tresc)
        self.assertRegex(tresc.splitlines()[0], r"^// Wersja programu: \S+$")

    def test_brak_pliku_aplikacji_to_blad_uslugi_a_nie_wyjatek(self) -> None:
        self.usluga.aplikacja = Aplikacja(self.katalog)
        status, _, dane = self.json("GET", "/service-worker.js")
        self.assertEqual((status, dane["kod"]), (503, "stan-niegotowy"))

    def test_zapis_proba_i_usuniecie_urzadzenia_przez_api(self) -> None:
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("GET", "/api/profil/powiadomienia", naglowki=naglowki)
        self.assertEqual((status, dane["dostepne"], dane["urzadzenia"]), (200, True, []))
        self.assertEqual(dane["klucz_publiczny"], self.usluga.push.klucze.publiczny)
        urzadzenie = UrzadzenieProbne()
        status, _, zapis = self.json("POST", "/api/profil/powiadomienia/subskrypcja", {"subskrypcja": urzadzenie.subskrypcja(), "nazwa": "Mój telefon"}, naglowki)
        self.assertEqual(status, 200)
        dane = self.json("GET", "/api/profil/powiadomienia", naglowki=naglowki)[2]
        self.assertEqual([(u["id"], u["nazwa"]) for u in dane["urzadzenia"]], [(zapis["id"], "Mój telefon")])
        self.assertTrue(any("zdarzenie=powiadomienia-push" in t and "wynik=dodano" in t for _, t in self.wpisy))
        status, _, wynik = self.json("POST", "/api/profil/powiadomienia/proba", {}, naglowki)
        self.assertEqual((status, wynik["wyslano"], len(self.wyslane)), (200, 1, 1))
        self.assertEqual(json.loads(urzadzenie.odszyfruj(self.wyslane[0][2]))["tytul"], "Próbne powiadomienie")
        status, _, dane = self.json("POST", "/api/profil/powiadomienia/usun", {"id": zapis["id"]}, naglowki)
        self.assertEqual(status, 200)
        status, _, dane = self.json("POST", "/api/profil/powiadomienia/usun", {"id": zapis["id"]}, naglowki)
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))
        status, _, dane = self.json("POST", "/api/profil/powiadomienia/proba", {}, naglowki)
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))

    def test_obcy_adres_subskrypcji_i_zle_zrodlo_zadania(self) -> None:
        sesja = self.zaloguj()
        naglowki = {"Origin": "null", "Authorization": "Bearer " + sesja}
        zla = {**UrzadzenieProbne().subskrypcja(), "endpoint": "https://obcy.example.org/x"}
        status, _, dane = self.json("POST", "/api/profil/powiadomienia/subskrypcja", {"subskrypcja": zla}, naglowki)
        self.assertEqual((status, dane["kod"]), (400, "subskrypcja-niepoprawna"))
        status, _, dane = self.json("POST", "/api/profil/powiadomienia/subskrypcja", {"subskrypcja": UrzadzenieProbne().subskrypcja()},
                                    {"Origin": "https://obcy.example.org", "Authorization": "Bearer " + sesja})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertEqual(self.usluga.logowanie.profil.subskrypcje(), [])

    def test_push_bez_klucza_serwera_to_503(self) -> None:
        plik = self.katalog / "zepsuty.klucz"
        plik.write_text("zepsute\n", encoding="ascii")
        self.usluga.push = PowiadomieniaPush(self.usluga.logowanie.profil, KluczeVapid(plik), lambda: None)
        self.usluga.push.przygotuj()
        naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}
        status, _, dane = self.json("POST", "/api/profil/powiadomienia/subskrypcja", {"subskrypcja": UrzadzenieProbne(ADRES_FCM).subskrypcja()}, naglowki)
        self.assertEqual((status, dane["kod"]), (503, "push-niedostepny"))
        dane = self.json("GET", "/api/profil/powiadomienia", naglowki=naglowki)[2]
        self.assertEqual((dane["dostepne"], dane["klucz_publiczny"]), (False, None))
