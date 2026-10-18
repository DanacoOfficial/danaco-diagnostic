"""Trasy API zakładki Danaco Config: sesja, odczyty (raport, katalog, miejsce, historia, zmiana, wersje), podgląd zmiany i akcje przez okno potwierdzenia."""

import ast
import copy
import json
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import serwer
from danaco_diagnostic.config_usluga import DanacoConfigUslugi
from danaco_diagnostic.domeny import konfiguracja_code_cli
from danaco_diagnostic.domeny.konfiguracja_code_cli import akcje, serwis
from danaco_diagnostic.odczyty_zarzadzania import OdczytySerwerow

from .pomoce_config import MIEJSCE_ASYSTENT, git, zaufany_katalog_testu, wykonawca_lokalny, wywolania, zapisz_mock, zapisz_json, zbuduj_magazyn, zbuduj_repozytorium
from .test_config_wersje import stan as stan_automatu_probny
from .test_serwer import PodstawaSerwera

ID = "diagnostic/asystent"
TRASY_ODCZYTU = (
    "/api/danaco-config/raport", "/api/danaco-config/katalog", f"/api/danaco-config/miejsce?id={ID}", "/api/danaco-config/historia", "/api/danaco-config/wersje",
)


class PodstawaApiConfig(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        pola = copy.deepcopy(MIEJSCE_ASYSTENT)
        pola["tresc"] = {"zrodlo": "repozytorium"}
        self.magazyn = self.katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.korzen = zbuduj_repozytorium(self.katalog, {ID: pola}, {ID: {"instrukcja": "Poufna instrukcja miejsca."}})
        zapisz_mock(self.katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")
        zapisz_json(self.magazyn / "stan-automatu.json", stan_automatu_probny())
        self.akcje.wykonawca = wykonawca_lokalny
        self.usluga.config = DanacoConfigUslugi(lambda: self.u, OdczytySerwerow(lambda: self.u), lambda: [])
        kod, wyjscie = wykonawca_lokalny([str(self.katalog / "danaco-code-cli"), "render", ID], 30)
        self.assertEqual(kod, 0, wyjscie)
        self.sesja = self.zaloguj()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.sesja}

    def get(self, sciezka: str) -> tuple[int, dict[str, Any]]:
        status, _, dane = self.json("GET", sciezka, None, self.naglowki)
        return status, dane

    def post(self, sciezka: str, tresc: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        status, _, dane = self.json("POST", sciezka, tresc, self.naglowki)
        return status, dane


class TestOchrony(PodstawaApiConfig):
    def test_odczyty_wymagaja_sesji_nawet_z_adresu_lokalnego(self) -> None:
        for sciezka in TRASY_ODCZYTU:
            with self.subTest(sciezka=sciezka):
                for naglowki in (None, {"Authorization": "Bearer zla-sesja"}):
                    status, _, dane = self.json("GET", sciezka, None, naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_podglad_wymaga_sesji_i_dozwolonego_zrodla(self) -> None:
        tresc = {"miejsce": ID, "pola": {"model": "claude-sonnet-5-5"}}
        status, _, dane = self.json("POST", "/api/danaco-config/podglad", tresc, {"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/danaco-config/podglad", tresc, {"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertEqual(json.loads((self.korzen / "danaco-code-cli-config/danaco-diagnostic/asystent/profile.json").read_text(encoding="utf-8"))["model"], "claude-opus-5-5")

    def test_podglad_tylko_metoda_post_i_json(self) -> None:
        status, _, dane = self.json("GET", "/api/danaco-config/podglad", None, self.naglowki)
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))
        status, _, dane = self.json("POST", "/api/danaco-config/raport", {}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))
        status, _, dane = self.json("POST", "/api/danaco-config/podglad", surowe=b"x=1", naglowki={**self.naglowki, "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("POST", "/api/danaco-config/podglad", surowe=b"{" + b" " * 70_000 + b"}", naglowki={**self.naglowki, "Content-Type": "application/json"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))


class TestOdczytow(PodstawaApiConfig):
    def test_raport(self) -> None:
        status, dane = self.get("/api/danaco-config/raport")
        self.assertEqual(status, 200)
        self.assertTrue(dane["ok"])
        self.assertEqual([m["id"] for m in dane["miejsca"]], [ID])
        self.assertEqual(dane["miejsca"][0]["serwer"], "danaco-nexus")
        self.assertEqual(dane["podsumowanie"]["miejsc"], 1)
        self.assertEqual(dane["niedostepne"], {})
        self.assertEqual(dane["wersje"]["danaco-nexus"]["produkcja"]["wersja"], "2.1.296")
        self.assertEqual(dane["serwer_zapisu"], "danaco-nexus")
        self.assertEqual(dane["konta_claude"], [])
        self.assertIn("wygenerowano", dane)

    def test_katalog(self) -> None:
        status, dane = self.get("/api/danaco-config/katalog")
        self.assertEqual(status, 200)
        # Modele z `opcje/modele.json` repozytorium próbnego (A05-10), nie z listy wpisanej w kod.
        self.assertEqual([m["wartosc"] for m in dane["opcje"]["modele"]], ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"])
        self.assertIn("model", [p["pole"] for p in dane["pola"]])
        self.assertEqual(len(dane["sekcje"]), 5)

    def test_miejsce_i_blad_nieznanego_miejsca(self) -> None:
        status, dane = self.get(f"/api/danaco-config/miejsce?id={ID}")
        self.assertEqual(status, 200)
        self.assertEqual(dane["pola"]["model"], "claude-opus-5-5")
        self.assertIn("Poufna instrukcja miejsca.", [s["tresc"] for s in dane["sekcje"]])
        status, dane = self.get("/api/danaco-config/miejsce?id=diagnostic/brak")
        self.assertEqual(dane["kod"], "cel-zmienil-sie")
        status, dane = self.get("/api/danaco-config/miejsce")
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_historia_i_zmiana(self) -> None:
        status, dane = self.get(f"/api/danaco-config/historia?miejsce={ID}&limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(len(dane["zmiany"]), 1)
        skrot = dane["zmiany"][0]["commit"]
        status, dane = self.get(f"/api/danaco-config/zmiana?commit={skrot}")
        self.assertEqual(status, 200)
        self.assertIn("profile.json", dane["roznice"])
        status, dane = self.get("/api/danaco-config/historia?limit=zero")
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, dane = self.get("/api/danaco-config/zmiana?commit=xyz")
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_wersje(self) -> None:
        status, dane = self.get("/api/danaco-config/wersje")
        self.assertEqual(status, 200)
        self.assertEqual(dane["wersje"]["danaco-nexus"]["akcje"]["wroc"]["wersja"], "2.1.289")


class TestZapisuPrzezAkcje(PodstawaApiConfig):
    def przygotuj(self, akcja: str, cel: dict[str, Any], serwer: str = "danaco-nexus") -> tuple[int, dict[str, Any]]:
        return self.post("/api/akcje/przygotuj", {"serwer": serwer, "akcja": akcja, "cel": cel})

    def test_podglad_przygotowanie_i_wykonanie_zapisu(self) -> None:
        status, podglad = self.post("/api/danaco-config/podglad", {"miejsce": ID, "pola": {"model": "claude-sonnet-5-5"}, "tresc": {"styl": "Prywatny styl odpowiedzi."}})
        self.assertEqual(status, 200)
        self.assertTrue(podglad["ok"])
        self.assertIn("claude-sonnet-5-5", podglad["zlozone"]["ustawienia.json"])
        cel = {"miejsce": ID, "propozycja": podglad["propozycja"]}
        status, opis = self.przygotuj("zapisz-konfiguracje-miejsca", cel)
        self.assertEqual(status, 200, opis)
        self.assertEqual(opis["opis"], f"Zapisać zmianę konfiguracji miejsca {ID}?")
        etykiety = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual(etykiety["Model"], "claude-opus-5-5 → claude-sonnet-5-5")
        self.assertEqual(etykiety["Treść: Styl"], "0 → 25 znaków")
        self.assertEqual(etykiety["Autor zmiany"], "właściciel")
        self.assertEqual(opis["ryzyko"], "niskie")
        status, wynik = self.post("/api/akcje/wykonaj", {"token": opis["token"]})
        self.assertEqual(status, 200, wynik)
        self.assertTrue(wynik["szczegoly"]["zlozono"])
        self.assertEqual(json.loads((self.korzen / "danaco-code-cli-config/danaco-diagnostic/asystent/profile.json").read_text(encoding="utf-8"))["model"], "claude-sonnet-5-5")
        self.assertIn("Zmienil: wlasciciel", git(self.korzen, "log", "-1", "--format=%B"))
        tekst_dziennika = "\n".join(t for _, t in self.wpisy)
        self.assertIn("akcja=zapisz-konfiguracje-miejsca", tekst_dziennika)
        self.assertIn("akcja=config-podglad", tekst_dziennika)
        self.assertNotIn("Prywatny styl odpowiedzi.", tekst_dziennika)
        self.assertNotIn("Poufna instrukcja", tekst_dziennika)

    def test_zapis_z_nieistniejaca_propozycja_i_zly_cel(self) -> None:
        status, dane = self.przygotuj("zapisz-konfiguracje-miejsca", {"miejsce": ID, "propozycja": "0" * 32})
        self.assertEqual((status, dane["kod"]), (409, "cel-zmienil-sie"))
        for cel in ({"miejsce": ID}, {"miejsce": ID, "propozycja": "zly"}, {"miejsce": "../x", "propozycja": "0" * 32}, {}):
            with self.subTest(cel=cel):
                status, dane = self.przygotuj("zapisz-konfiguracje-miejsca", cel)
                self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_zapis_na_serwerze_innym_niz_serwer_zapisu_jest_odrzucony(self) -> None:
        self.u = type(self.u)(**{**self.u.__dict__, "serwer_akcji": "danaco-server"})
        self.akcje.ustawienia = self.u
        status, podglad = self.post("/api/danaco-config/podglad", {"miejsce": ID, "pola": {"model": "claude-sonnet-5-5"}})
        self.assertEqual((status, podglad["kod"]), (403, "zrodlo-niedozwolone"))

    def test_cofniecie_przez_akcje(self) -> None:
        _, podglad = self.post("/api/danaco-config/podglad", {"miejsce": ID, "pola": {"pamiec.dni": 10}})
        _, opis = self.przygotuj("zapisz-konfiguracje-miejsca", {"miejsce": ID, "propozycja": podglad["propozycja"]})
        _, zapisano = self.post("/api/akcje/wykonaj", {"token": opis["token"]})
        skrot = zapisano["szczegoly"]["commit"]
        status, opis = self.przygotuj("cofnij-zmiane-konfiguracji", {"commit": skrot})
        self.assertEqual(status, 200, opis)
        self.assertIn(f"Cofnąć zmianę {skrot} w miejscu {ID}?", opis["opis"])
        status, wynik = self.post("/api/akcje/wykonaj", {"token": opis["token"]})
        self.assertEqual(status, 200, wynik)
        self.assertEqual(json.loads((self.korzen / "danaco-code-cli-config/danaco-diagnostic/asystent/profile.json").read_text(encoding="utf-8"))["pamiec"]["dni"], 30)
        status, dane = self.przygotuj("cofnij-zmiane-konfiguracji", {"commit": skrot})
        self.assertEqual((status, dane["kod"]), (409, "cel-niedozwolony"))

    def test_cofniecie_wersji_code_cli_bez_wpisywania_slowa(self) -> None:
        status, opis = self.przygotuj("wroc-wersje-code-cli", {})
        self.assertEqual(status, 200, opis)
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertEqual(wywolania(self.magazyn), ["render diagnostic/asystent"])
        status, dane = self.post("/api/akcje/wykonaj", {"token": opis["token"]})
        self.assertEqual(status, 200, dane)
        self.assertEqual(wywolania(self.magazyn)[1:], ["--server danaco-nexus rollback production", "--server danaco-nexus check production"])

    def test_publikacja_bez_wlaczenia_zwraca_powod(self) -> None:
        _, opis = self.przygotuj("opublikuj-konfiguracje", {})
        status, dane = self.post("/api/akcje/wykonaj", {"token": opis["token"]})
        self.assertEqual((status, dane["kod"]), (500, "blad-wykonania"))
        self.assertIn("Publikacja jest wyłączona", dane["komunikat"])


class TestKodowBledowDomeny(unittest.TestCase):
    """`serwis.KODY_BLEDOW` to dokładnie kody `BladAkcji` użyte w modułach domeny (bez podpakietów uruchomień i hooków), z tymi samymi statusami co `serwer.STATUSY_BLEDOW`."""

    def kody_ze_zrodel(self) -> set[str]:
        korzen = Path(konfiguracja_code_cli.__file__).parent
        pliki = [*korzen.glob("*.py"), *(korzen / "miejsca").glob("*.py"), *(korzen / "zasoby").glob("*.py")]
        kody: set[str] = set()
        for plik in pliki:
            for wezel in ast.walk(ast.parse(plik.read_text(encoding="utf-8"))):
                if isinstance(wezel, ast.Call) and getattr(wezel.func, "id", None) == "BladAkcji" and wezel.args and isinstance(wezel.args[0], ast.Constant):
                    kody.add(wezel.args[0].value)
        return kody

    def test_kody_domeny_pokrywaja_sie_z_kodami_w_zrodlach(self) -> None:
        self.assertEqual(set(serwis.KODY_BLEDOW), self.kody_ze_zrodel())

    def test_statusy_sa_takie_jak_w_serwerze(self) -> None:
        for kod, status in serwis.KODY_BLEDOW.items():
            self.assertEqual(status, serwer.STATUSY_BLEDOW[kod], kod)

    def test_stara_nazwa_klasy_serwisu_jest_aliasem(self) -> None:
        self.assertIs(DanacoConfigUslugi, serwis.SerwisKonfiguracji)


class TestOpisowAkcji(unittest.TestCase):
    """Okno potwierdzenia ma opis dla każdej akcji domeny: tabela `OPISY_AKCJI`, a wdrożenie miejsca to opis domyślny."""

    def test_kazda_akcja_ma_opis_a_wdrozenie_miejsca_jest_domyslne(self) -> None:
        self.assertEqual(set(akcje.OPISY_AKCJI) | {akcje.WDROZ}, set(akcje.AKCJE))
        self.assertNotIn(akcje.WDROZ, akcje.OPISY_AKCJI)

