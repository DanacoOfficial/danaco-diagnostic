import json
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import cloudflare_poczta
from danaco_diagnostic.cloudflare_poczta import CZAS_ZAPYTANIA_S, CZAS_ZAPYTANIA_STREFY_S, ROWNOLEGLE_STREFY, CloudflarePoczta
from danaco_diagnostic.uwierzytelnianie import BladAkcji

STREFA = "a" * 32
KONTO = "b" * 32
REGULA = "c" * 32
ADRES = "d" * 32


class MockCloudflare:
    def __init__(self) -> None:
        self.wywolania: list[tuple[str, str, Any, str]] = []
        self.limity_czasu: dict[str, float] = {}
        self.brak_uprawnien = False
        self.reguly = [
            {"id": REGULA, "name": "Kontakt", "enabled": True, "matchers": [{"type": "literal", "field": "to", "value": "kontakt@e-kancelaria.app"}],
             "actions": [{"type": "forward", "value": ["wlasciciel@example.pl"]}]},
            {"id": "e" * 32, "name": "Wszystko", "enabled": True, "matchers": [{"type": "all"}], "actions": [{"type": "drop"}]},
        ]

    def transport(self, metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float = CZAS_ZAPYTANIA_S) -> tuple[int, Any]:
        cialo = json.loads(tresc) if tresc else None
        self.wywolania.append((metoda, sciezka, cialo, token))
        self.limity_czasu[sciezka.split("?")[0]] = czas_s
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

    def test_brak_klucza_dostepu_i_brak_uprawnien(self) -> None:
        self.plik.unlink()
        with self.assertRaises(BladAkcji) as kontekst:
            self.cf.przeglad()
        self.assertEqual(kontekst.exception.kod, "cloudflare-brak-tokenu")
        # Teksty dla właściciela mówią o kluczu dostępu i przekazywaniu poczty, nie o „tokenie” i „Email Routing” bez objaśnienia.
        self.assertTrue(kontekst.exception.komunikat.startswith("Brak klucza dostępu do Cloudflare dla poczty. Wpisz klucz w pliku "), kontekst.exception.komunikat)
        self.plik.write_text("token", encoding="utf-8")
        self.mock_cloudflare.brak_uprawnien = True
        wynik = self.cf.przeglad()
        self.assertIn("uprawnień", wynik["strefy"][0]["blad"])
        self.assertIn("przekazywania poczty (Cloudflare Email Routing)", wynik["strefy"][0]["blad"])
        self.assertEqual(wynik["adresy"], [])
        self.assertIn("uprawnień", wynik["blad_adresow"])

    def test_identyfikator_z_koncowym_znakiem_nowego_wiersza_jest_odrzucany(self) -> None:
        self.assertEqual(self.kod(self.cf.regula_usun, STREFA + "\n", REGULA), "dane-niepoprawne")
        self.assertEqual(self.kod(self.cf.adres_usun, KONTO, ADRES + "\n"), "dane-niepoprawne")
        self.assertEqual(self.mock_cloudflare.wywolania, [])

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

    def test_klucz_bez_odczytu_ustawien_nadal_pokazuje_reguly(self) -> None:
        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float) -> tuple[int, Any]:
            if sciezka.split("?")[0] == f"/zones/{STREFA}/email/routing":
                return 403, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]}
            return self.mock_cloudflare.transport(metoda, sciezka, tresc, token, czas_s)
        strefa = CloudflarePoczta(self.plik, transport).przeglad()["strefy"][0]
        self.assertEqual((strefa["routing"], strefa["blad"], len(strefa["reguly"])), (None, None, 1))

    def test_zapytania_o_strefe_maja_krotszy_limit_czasu_niz_lista_stref(self) -> None:
        self.cf.przeglad()
        limity = self.mock_cloudflare.limity_czasu
        self.assertEqual(limity["/zones"], CZAS_ZAPYTANIA_S)
        self.assertEqual(limity[f"/accounts/{KONTO}/email/routing/addresses"], CZAS_ZAPYTANIA_S)
        for sciezka in (f"/zones/{STREFA}/email/routing", f"/zones/{STREFA}/email/routing/rules", f"/zones/{STREFA}/email/routing/rules/catch_all"):
            self.assertEqual(limity[sciezka], CZAS_ZAPYTANIA_STREFY_S, sciezka)
        self.assertLess(CZAS_ZAPYTANIA_STREFY_S, CZAS_ZAPYTANIA_S)

    def test_zbyt_wiele_stref_to_blad_a_nie_ciche_ucieciete_listy(self) -> None:
        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float) -> tuple[int, Any]:
            return 200, {"success": True, "result": [], "result_info": {"total_pages": 999}}
        with self.assertRaises(BladAkcji) as kontekst:
            CloudflarePoczta(self.plik, transport).przeglad()
        self.assertEqual(kontekst.exception.kod, "cloudflare-blad")

    def test_wiele_stref_jest_czytanych_rownolegle_a_wolna_strefa_dostaje_komunikat(self) -> None:
        stref = [{"id": f"{i:032x}", "name": f"d{i}.pl", "account": {"id": KONTO}} for i in range(12)]
        wspolbieznie = {"teraz": 0, "max": 0}
        blokada = threading.Lock()

        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float) -> tuple[int, Any]:
            if sciezka.startswith("/zones?"):
                return 200, {"success": True, "result": stref, "result_info": {"total_pages": 1}}
            if "/email/routing" in sciezka and "d11" not in sciezka:
                with blokada:
                    wspolbieznie["teraz"] += 1
                    wspolbieznie["max"] = max(wspolbieznie["max"], wspolbieznie["teraz"])
                threading.Event().wait(0.02)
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
        with mock.patch("danaco_diagnostic.cloudflare_poczta.LIMIT_PRZEGLADU_S", 0.05):
            def wolny(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float) -> tuple[int, Any]:
                if sciezka.startswith("/zones?"):
                    return 200, {"success": True, "result": stref[:2], "result_info": {"total_pages": 1}}
                threading.Event().wait(0.4)
                return 200, {"success": True, "result": {}, "result_info": {"total_pages": 1}}
            wynik = CloudflarePoczta(self.plik, wolny).przeglad()
        self.assertTrue(all("na czas" in s["blad"] for s in wynik["strefy"]))

    def test_rownolegle_odswiezenia_dziela_jedna_pule_watkow_i_nie_mnoza_watkow(self) -> None:
        # Strefa, która nie odpowiada w limicie przeglądu, kończy pracę w tle; kolejne odświeżenia nie mogą zostawiać po sobie nowych wątków.
        stref = [{"id": f"{i:032x}", "name": f"d{i}.pl", "account": {"id": KONTO}} for i in range(3)]

        def wolny(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float) -> tuple[int, Any]:
            if sciezka.startswith("/zones?"):
                return 200, {"success": True, "result": stref, "result_info": {"total_pages": 1}}
            threading.Event().wait(0.2)
            return 200, {"success": True, "result": {}, "result_info": {"total_pages": 1}}

        pula = cloudflare_poczta.pula_stref()
        with mock.patch("danaco_diagnostic.cloudflare_poczta.LIMIT_PRZEGLADU_S", 0.02):
            watki = [threading.Thread(target=CloudflarePoczta(self.plik, wolny).przeglad) for _ in range(4)]
            for watek in watki:
                watek.start()
            for watek in watki:
                watek.join(5)
        self.assertIs(cloudflare_poczta.pula_stref(), pula)
        watki_stref = [t for t in threading.enumerate() if t.name.startswith("cloudflare-strefy")]
        self.assertLessEqual(len(watki_stref), ROWNOLEGLE_STREFY)
        self.assertGreater(len(watki_stref), 0)

    def test_pusty_wynik_utworzenia_reguly_to_komunikat(self) -> None:
        def transport(metoda: str, sciezka: str, tresc: bytes | None, token: str, czas_s: float) -> tuple[int, Any]:
            if metoda == "POST":
                return 200, {"success": True, "result": None}
            return self.mock_cloudflare.transport(metoda, sciezka, tresc, token, czas_s)
        cf = CloudflarePoczta(self.plik, transport)
        self.assertEqual(self.kod(cf.regula_dodaj, STREFA, "a@e-kancelaria.app", ["x@example.pl"], ""), "cloudflare-blad")

    def test_blad_cloudflare_i_brak_polaczenia(self) -> None:
        self.assertEqual(self.kod(self.cf.regula_usun, STREFA, "0" * 32), "cloudflare-blad")

        def zerwane(*_: Any) -> tuple[int, Any]:
            raise OSError("brak sieci")
        self.assertEqual(self.kod(CloudflarePoczta(self.plik, zerwane).przeglad), "cloudflare-niedostepny")


if __name__ == "__main__":
    unittest.main()
