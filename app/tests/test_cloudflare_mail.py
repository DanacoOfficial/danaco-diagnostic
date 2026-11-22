# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic.cloudflare_mail import CloudflarePoczta
from danaco_diagnostic.authentication import BladAkcji

from .base import LIMIT_AWARYJNY_S

STREFA = "a" * 32
KONTO = "b" * 32
REGULA = "c" * 32
ADRES = "d" * 32


class MockCloudflare:
    def __init__(self) -> None:
        self.wywolania: list[tuple[str, str, Any, str]] = []
        self.brak_uprawnien = False
        self.reguly = [
            {"id": REGULA, "name": "Kontakt", "enabled": True, "matchers": [{"type": "literal", "field": "to", "value": "kontakt@e-kancelaria.app"}],
             "actions": [{"type": "forward", "value": ["wlasciciel@example.pl"]}]},
            {"id": "e" * 32, "name": "Wszystko", "enabled": True, "matchers": [{"type": "all"}], "actions": [{"type": "drop"}]},
        ]

    def transport(self, metoda: str, sciezka: str, tresc: bytes | None, token: str) -> tuple[int, Any]:
        cialo = json.loads(tresc) if tresc else None
        self.wywolania.append((metoda, sciezka, cialo, token))
        if self.brak_uprawnien and "/email/" in sciezka:
            return 403, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]}
        sciezka = sciezka.split("?")[0]
        if sciezka == "/zones":
            return 200, {"success": True, "result": [{"id": STREFA, "name": "e-kancelaria.app", "account": {"id": KONTO}}], "result_info": {"total_pages": 1}}
        if sciezka == f"/zones/{STREFA}":
            return 200, {"success": True, "result": {"id": STREFA, "name": "e-kancelaria.app"}}
        if sciezka == f"/zones/{STREFA}/email/routing":
            return 200, {"success": True, "result": {"enabled": True, "status": "ready"}}
        if sciezka == f"/zones/{STREFA}/email/routing/rules" and metoda == "GET":
            return 200, {"success": True, "result": self.reguly, "result_info": {"total_pages": 1}}
        if sciezka == f"/zones/{STREFA}/email/routing/rules/catch_all":
            return 200, {"success": True, "result": {"id": "f" * 32, "enabled": False, "matchers": [{"type": "all"}], "actions": [{"type": "drop"}]}}
        if sciezka == f"/zones/{STREFA}/email/routing/rules" and metoda == "POST":
            return 200, {"success": True, "result": {"id": "9" * 32, **cialo}}
        if sciezka == f"/zones/{STREFA}/email/routing/rules/{REGULA}" and metoda == "DELETE":
            return 200, {"success": True, "result": self.reguly[0]}
        if sciezka == f"/accounts/{KONTO}/email/routing/addresses" and metoda == "GET":
            return 200, {"success": True, "result": [{"id": ADRES, "email": "wlasciciel@example.pl", "verified": "2026-10-01T00:00:00Z", "created": "2026-09-01T00:00:00Z"}], "result_info": {"total_pages": 1}}
        if sciezka == f"/accounts/{KONTO}/email/routing/addresses" and metoda == "POST":
            return 200, {"success": True, "result": {"id": "8" * 32, "email": cialo["email"], "verified": None}}
        if sciezka == f"/accounts/{KONTO}/email/routing/addresses/{ADRES}" and metoda == "DELETE":
            return 200, {"success": True, "result": {"id": ADRES, "email": "wlasciciel@example.pl"}}
        return 404, {"success": False, "errors": [{"code": 7003, "message": "No route for the URI"}]}


class TestCloudflarePoczta(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.plik = Path(katalog.name) / "token"
        self.plik.write_text("tajny-token-cloudflare\n", encoding="utf-8")
        self.mock_cloudflare = MockCloudflare()
        self.cf = CloudflarePoczta(self.plik, self.mock_cloudflare.transport)

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod

    def test_przeglad_stref_regul_i_adresow_docelowych(self) -> None:
        wynik = self.cf.przeglad()
        strefa = wynik["strefy"][0]
        self.assertEqual((strefa["nazwa"], strefa["routing"], strefa["blad"]), ("e-kancelaria.app", {"wlaczony": True, "stan": "ready"}, None))
        self.assertEqual([(r["adres"], r["cele"]) for r in strefa["reguly"]], [("kontakt@e-kancelaria.app", ["wlasciciel@example.pl"])])
        self.assertEqual((strefa["catch_all"]["akcja"], strefa["catch_all"]["wlaczona"]), ("drop", False))
        self.assertEqual([(a["email"], a["zweryfikowany"]) for a in wynik["adresy"]], [("wlasciciel@example.pl", True)])
        self.assertTrue(all(w[3] == "tajny-token-cloudflare" for w in self.mock_cloudflare.wywolania))
        self.assertNotIn("tajny-token", json.dumps(wynik))

    def test_brak_tokenu_i_brak_uprawnien(self) -> None:
        self.plik.unlink()
        self.assertEqual(self.kod(self.cf.przeglad), "cloudflare-brak-tokenu")
        self.plik.write_text("token", encoding="utf-8")
        self.mock_cloudflare.brak_uprawnien = True
        wynik = self.cf.przeglad()
        self.assertIn("uprawnień", wynik["strefy"][0]["blad"])
        self.assertEqual(wynik["adresy"], [])
        self.assertIn("uprawnień", wynik["blad_adresow"])

    def test_dodanie_reguly_przekazywania(self) -> None:
        wynik = self.cf.regula_dodaj(STREFA, "Biuro@E-Kancelaria.app", ["Wlasciciel@example.pl"], "")
        self.assertEqual(wynik["regula"]["adres"], "biuro@e-kancelaria.app")
        metoda, sciezka, cialo, _ = self.mock_cloudflare.wywolania[-1]
        self.assertEqual((metoda, sciezka), ("POST", f"/zones/{STREFA}/email/routing/rules"))
        self.assertEqual(cialo["actions"], [{"type": "forward", "value": ["wlasciciel@example.pl"]}])
        self.assertEqual(cialo["matchers"], [{"type": "literal", "field": "to", "value": "biuro@e-kancelaria.app"}])

    def test_walidacja_reguly(self) -> None:
        przypadki = [
            (("zly", "a@e-kancelaria.app", ["x@example.pl"]), "dane-niepoprawne"),
            ((STREFA, "bez-malpy", ["x@example.pl"]), "adres-niepoprawny"),
            ((STREFA, "a@obca.pl", ["x@example.pl"]), "adres-niepoprawny"),
            ((STREFA, "a@e-kancelaria.app", []), "adres-niepoprawny"),
            ((STREFA, "a@e-kancelaria.app", ["zly"]), "adres-niepoprawny"),
            ((STREFA, "a@e-kancelaria.app", "x@example.pl"), "adres-niepoprawny"),
        ]
        for argumenty, oczekiwany in przypadki:
            with self.subTest(argumenty=argumenty):
                self.assertEqual(self.kod(self.cf.regula_dodaj, *argumenty, ""), oczekiwany)

    def test_usuniecie_reguly_i_adresow(self) -> None:
        self.assertEqual(self.cf.regula_usun(STREFA, REGULA)["regula"]["adres"], "kontakt@e-kancelaria.app")
        self.assertEqual(self.cf.adres_dodaj(KONTO, "Nowy@Example.pl")["email"], "nowy@example.pl")
        self.assertEqual(self.cf.adres_usun(KONTO, ADRES)["email"], "wlasciciel@example.pl")
        self.assertEqual(self.kod(self.cf.regula_usun, STREFA, "../x"), "dane-niepoprawne")
        self.assertEqual(self.kod(self.cf.adres_dodaj, KONTO, "zly"), "adres-niepoprawny")

    def test_token_bez_odczytu_ustawien_nadal_pokazuje_reguly(self) -> None:
        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str) -> tuple[int, Any]:
            if sciezka.split("?")[0] == f"/zones/{STREFA}/email/routing":
                return 403, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]}
            return self.mock_cloudflare.transport(metoda, sciezka, tresc, token)
        strefa = CloudflarePoczta(self.plik, transport).przeglad()["strefy"][0]
        self.assertEqual((strefa["routing"], strefa["blad"], len(strefa["reguly"])), (None, None, 1))

    def test_zbyt_wiele_stref_to_blad_a_nie_ciche_ucieciete_listy(self) -> None:
        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str) -> tuple[int, Any]:
            return 200, {"success": True, "result": [], "result_info": {"total_pages": 999}}
        with self.assertRaises(BladAkcji) as kontekst:
            CloudflarePoczta(self.plik, transport).przeglad()
        self.assertEqual(kontekst.exception.kod, "cloudflare-blad")

    def test_wiele_stref_jest_czytanych_rownolegle_a_wolna_strefa_dostaje_komunikat(self) -> None:
        import threading
        from unittest import mock
        stref = [{"id": f"{i:032x}", "name": f"d{i}.pl", "account": {"id": KONTO}} for i in range(12)]
        wspolbieznie = {"teraz": 0, "max": 0}
        blokada = threading.Lock()
        dwa_naraz = threading.Event()

        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str) -> tuple[int, Any]:
            if sciezka.startswith("/zones?"):
                return 200, {"success": True, "result": stref, "result_info": {"total_pages": 1}}
            if "/email/routing" in sciezka and "d11" not in sciezka:
                with blokada:
                    wspolbieznie["teraz"] += 1
                    wspolbieznie["max"] = max(wspolbieznie["max"], wspolbieznie["teraz"])
                    if wspolbieznie["max"] > 1:
                        dwa_naraz.set()
                # Wywołanie czeka na drugie równoległe (a nie stałe 0,02 s, w którym opóźniony wątek mógłby się nie nałożyć); wywołania szeregowe nie doczekają się go.
                dwa_naraz.wait(2.0)
                with blokada:
                    wspolbieznie["teraz"] -= 1
            if sciezka.startswith("/accounts/"):
                return 200, {"success": True, "result": [], "result_info": {"total_pages": 1}}
            if sciezka.endswith("/email/routing/rules/catch_all"):
                return 200, {"success": True, "result": None}
            if sciezka.endswith("/email/routing/rules"):
                return 200, {"success": True, "result": [], "result_info": {"total_pages": 1}}
            if sciezka.endswith("/email/routing"):
                return 200, {"success": True, "result": {"enabled": True, "status": "ready"}}
            return 404, {"success": False, "errors": []}
        wynik = CloudflarePoczta(self.plik, transport).przeglad()
        self.assertEqual(len(wynik["strefy"]), 12)
        self.assertGreater(wspolbieznie["max"], 1)
        self.assertLessEqual(wspolbieznie["max"], 6)
        # Wolna strefa nie odpowiada do końca testu (a nie przez stałe 0,4 s), więc opóźnienia planisty nie dają odpowiedzi przed limitem przeglądu.
        zwolnij = threading.Event()
        self.addCleanup(zwolnij.set)
        with mock.patch("danaco_diagnostic.cloudflare_mail.LIMIT_PRZEGLADU_S", 0.05):
            def wolny(metoda: str, sciezka: str, tresc: bytes | None, token: str) -> tuple[int, Any]:
                if sciezka.startswith("/zones?"):
                    return 200, {"success": True, "result": stref[:2], "result_info": {"total_pages": 1}}
                if sciezka.startswith("/accounts/"):
                    return 200, {"success": True, "result": [], "result_info": {"total_pages": 1}}
                zwolnij.wait(LIMIT_AWARYJNY_S)
                return 200, {"success": True, "result": {}, "result_info": {"total_pages": 1}}
            wynik = CloudflarePoczta(self.plik, wolny).przeglad()
        self.assertTrue(all("na czas" in s["blad"] for s in wynik["strefy"]))

    def test_pusty_wynik_utworzenia_reguly_to_komunikat(self) -> None:
        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str) -> tuple[int, Any]:
            if metoda == "POST":
                return 200, {"success": True, "result": None}
            return self.mock_cloudflare.transport(metoda, sciezka, tresc, token)
        cf = CloudflarePoczta(self.plik, transport)
        self.assertEqual(self.kod(cf.regula_dodaj, STREFA, "a@e-kancelaria.app", ["x@example.pl"], ""), "cloudflare-blad")

    def test_blad_cloudflare_i_brak_polaczenia(self) -> None:
        self.assertEqual(self.kod(self.cf.regula_usun, STREFA, "0" * 32), "cloudflare-blad")

        def zerwane(*_: Any) -> tuple[int, Any]:
            raise OSError("brak sieci")
        self.assertEqual(self.kod(CloudflarePoczta(self.plik, zerwane).przeglad), "cloudflare-niedostepny")


if __name__ == "__main__":
    unittest.main()
