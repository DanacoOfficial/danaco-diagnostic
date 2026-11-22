# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import dataclasses
import json
from unittest import mock

from danaco_diagnostic import server as modul_serwera
from danaco_diagnostic.platforms_settings import from_dict

from . import platforms_helpers as p
from .test_server import PodstawaSerwera

TRASY = ("/api/platforms/list", "/api/platforms/detail?id=lex", "/api/platforms/services")


class TestTrasPlatform(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        # Stan próbny ma stałe czasy; zegar modelu stoi w chwili jego powstania, żeby sprawdzenia stron nie były nieaktualne.
        zegar = mock.patch("danaco_diagnostic.platforms_model.time.time", return_value=p.NOW)
        zegar.start()
        self.addCleanup(zegar.stop)
        self.usluga.zbiorczy = json.dumps(p.stan_bazowy()).encode()
        self.naglowki = {"Origin": "null"}

    def zaloguj_sie(self) -> None:
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def odczytaj(self, trasa: str, oczekiwany: int = 200) -> dict:
        status, _, dane = self.json("GET", trasa, naglowki=self.naglowki)
        self.assertEqual(status, oczekiwany, dane)
        return dane

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in TRASY:
            with self.subTest(trasa=trasa):
                status, _, dane = self.json("GET", trasa, naglowki=self.naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_trasy_przyjmuja_tylko_get(self) -> None:
        self.zaloguj_sie()
        for trasa in ("/api/platforms/list", "/api/platforms/services", "/api/platforms/detail"):
            with self.subTest(trasa=trasa):
                status, _, dane = self.json("POST", trasa, {}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))

    def test_lista_platform_z_ocena_i_skladnikami(self) -> None:
        self.zaloguj_sie()
        dane = self.odczytaj("/api/platforms/list")
        self.assertTrue(dane["ok"])
        self.assertEqual([x["id"] for x in dane["platformy"]][:3], ["nexus-2", "nexus-1", "mail"])
        lex = next(x for x in dane["platformy"] if x["id"] == "lex")
        self.assertEqual((lex["stan"], lex["strony"]["razem"], lex["wersja"]["wydanie"]), ("ok", 2, "2026-10-14-990814b4"))
        self.assertEqual({s["serwer"] for s in dane["serwery"]}, {p.SERVER, p.NEXUS})
        self.assertEqual(len(dane["nieprzypisane"]["hosty"]), 1)

    def test_szczegoly_platformy(self) -> None:
        self.zaloguj_sie()
        dane = self.odczytaj("/api/platforms/detail?id=e-kancelaria")
        self.assertEqual(dane["platforma"]["id"], "e-kancelaria")
        self.assertEqual(len(dane["strony"]), 5)
        self.assertEqual({w["program"] for w in dane["wydania"]}, {"website", "analysis"})
        self.assertTrue(any(b["rodzaj"] == "d1" for b in dane["bazy"]))
        self.assertEqual(self.odczytaj("/api/platforms/detail?id=nie-ma", 404)["kod"], "nie-ma")
        for zle in ("/api/platforms/detail", "/api/platforms/detail?id=", "/api/platforms/detail?id=Lex", "/api/platforms/detail?id=" + "a" * 61, "/api/platforms/detail?id=../x"):
            with self.subTest(zle=zle):
                self.assertEqual(self.odczytaj(zle, 400)["kod"], "dane-niepoprawne")

    def test_uslugi_firmy(self) -> None:
        self.zaloguj_sie()
        dane = self.odczytaj("/api/platforms/services")
        self.assertIn("ekancelaria-worker", [u["id"] for u in dane["uslugi"]])
        self.assertTrue(all("certyfikat" in u and "dostepnosc" in u for u in dane["uslugi"]))

    def test_odpowiedzi_nie_zawieraja_sekretow_ani_sciezek_sekretow(self) -> None:
        self.zaloguj_sie()
        for trasa in TRASY:
            with self.subTest(trasa=trasa):
                tekst = json.dumps(self.odczytaj(trasa))
                for zakazane in ("/etc/danaco/secrets", "password", "haslo", "token"):
                    self.assertNotIn(zakazane, tekst)

    def test_stan_niegotowy_uszkodzony_i_modul_wylaczony(self) -> None:
        self.zaloguj_sie()
        self.usluga.zbiorczy = None
        self.assertEqual(self.odczytaj("/api/platforms/list", 503)["kod"], "stan-niegotowy")
        self.usluga.zbiorczy = b"to nie jest json"
        self.assertEqual(self.odczytaj("/api/platforms/list", 503)["kod"], "stan-niegotowy")
        self.usluga.zbiorczy = json.dumps(p.stan_bazowy()).encode()
        self.usluga.ustawienia = dataclasses.replace(self.u, platforms=from_dict({"enabled": False}))
        self.assertEqual(self.odczytaj("/api/platforms/list", 503)["kod"], "konfiguracja-niedostepna")

    def test_ustawienia_serwera_zmieniaja_odpowiedz(self) -> None:
        self.zaloguj_sie()
        self.usluga.ustawienia = dataclasses.replace(self.u, platforms=from_dict({"disabled": ["lynx"], "tls_warning_days": 90}))
        dane = self.odczytaj("/api/platforms/list")
        self.assertNotIn("lynx", [x["id"] for x in dane["platformy"]])
        self.assertEqual(next(x for x in dane["platformy"] if x["id"] == "lex")["stan"], "warning", "certyfikat 60 dni przy progu 90 dni to ostrzeżenie")

    def test_konto_probne_moze_odczytywac_platformy(self) -> None:
        for trasa in ("/api/platforms/list", "/api/platforms/detail", "/api/platforms/services"):
            self.assertTrue(modul_serwera.trasa_dla_dowodow("GET", trasa))
        self.assertFalse(modul_serwera.trasa_dla_dowodow("POST", "/api/platforms/list"))
