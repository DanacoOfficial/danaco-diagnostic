"""Wersje Code CLI w zakładce Danaco Config: dane aktualizacji ze stanu automatu, naruszenia do alarmów i akcje „Wróć do poprzedniej” oraz ręczne przypięcie."""

import copy
import json
import unittest
from datetime import datetime, timezone
from typing import Any

from danaco_diagnostic import config_wersje as cw
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne
from .pomoce_config import wykonawca_lokalny, wywolania, zapisz_mock, zapisz_json, zbuduj_magazyn, zbuduj_repozytorium

TERAZ = datetime(2026, 10, 10, 12, 0, 0, tzinfo=timezone.utc).timestamp()


def iso(sekundy_temu: float) -> str:
    return datetime.fromtimestamp(TERAZ - sekundy_temu, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stan(**nadpisania: Any) -> dict[str, Any]:
    """Stan automatu z dotychczasowymi kluczami etapu (`przedsionek`); program czyta je obok nowych (`staging`, `production`)."""
    podstawa: dict[str, Any] = {
        "format": 1, "serwer": "danaco-nexus", "zapisano": iso(3600), "dostepna": {"wersja": "2.1.296", "sprawdzono": iso(3600)},
        "przedsionek": {"wersja": "2.1.296", "od": iso(7200)}, "produkcja": {"wersja": "2.1.296", "od": iso(7000)},
        "poprzednia_produkcja": {"wersja": "2.1.289", "od": iso(900000)}, "wymagana_kontrola_produkcji": None, "wycofane": {},
        "automat": {"czas": iso(3600), "wynik": "aktualne", "przyczyny": []},
        "testy": {"przedsionek": {
            "etap": "przedsionek", "wersja": "2.1.296", "czas": iso(7100), "czas_trwania_s": 4.8, "wynik": "zaliczony", "przyczyny": [],
            "pozycje": [{"grupa": "code-cli", "nazwa": "wersja programu", "wynik": "ok", "opis": "2.1.296"}, {"grupa": "model", "nazwa": "claude-haiku-5-5", "wynik": "uwaga", "opis": "tylko w katalogu"}],
        }},
        "ocena": {"kod": "brak-aktualizacji", "tekst": "brak nowszej wersji", "mozna_wdrozyc": False, "alarm": False, "wersja": None, "produkcja_najwczesniej": None},
    }
    podstawa.update(nadpisania)
    return podstawa


def stan_z_ocena(kod: str, **ocena: Any) -> dict[str, Any]:
    s = stan()
    s["ocena"] = {**s["ocena"], "kod": kod, **ocena}
    return s


class PodstawaWersji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.magazyn = self.katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.korzen = zbuduj_repozytorium(self.katalog)
        self.program = zapisz_mock(self.katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")
        self.u = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.korzen), "magazyn": str(self.magazyn), "program": str(self.program)})

    def zapisz_stan(self, dane: dict[str, Any]) -> None:
        zapisz_json(self.magazyn / "stan-automatu.json", dane)


class TestWidoku(PodstawaWersji):
    def test_brak_pliku_stanu_i_nieznany_format(self) -> None:
        wynik = cw.widok(self.u, TERAZ)
        self.assertFalse(wynik["dostepne"])
        self.assertIn("Brak stanu automatu", wynik["powod"])
        self.zapisz_stan({"format": 2})
        self.assertIn("Nieznany format", cw.widok(self.u, TERAZ)["powod"])

    def test_widok_bez_aktualizacji(self) -> None:
        self.zapisz_stan(stan())
        wynik = cw.widok(self.u, TERAZ)
        self.assertTrue(wynik["dostepne"])
        self.assertEqual((wynik["produkcja"]["wersja"], wynik["staging"]["wersja"], wynik["poprzednia_produkcja"]["wersja"]), ("2.1.296", "2.1.296", "2.1.289"))
        self.assertEqual(wynik["aktualizacja"]["kod"], "brak-aktualizacji")
        self.assertFalse(wynik["aktualizacja"]["mozna_przypiac"])
        self.assertEqual(wynik["akcje"]["wroc"], {"dostepna": True, "wersja": "2.1.289", "powod": None})
        self.assertFalse(wynik["akcje"]["przypnij"]["dostepna"])
        self.assertFalse(wynik["nieswiezy"])
        test = wynik["test_staging"]
        self.assertEqual((test["wynik"], test["liczba_pozycji"]), ("zaliczony", 2))
        self.assertEqual([p["nazwa"] for p in test["pozycje_do_uwagi"]], ["claude-haiku-5-5"])

    def test_stan_z_nowymi_nazwami_etapu_i_pliku_daje_ten_sam_widok(self) -> None:
        dotychczasowy = stan()
        nowy = {k: v for k, v in dotychczasowy.items() if k not in ("przedsionek", "testy", "produkcja")}
        nowy |= {"staging": dotychczasowy["przedsionek"], "production": dotychczasowy["produkcja"], "testy": {"staging": dotychczasowy["testy"]["przedsionek"]}}
        self.zapisz_stan(dotychczasowy)
        przed = cw.widok(self.u, TERAZ)
        (self.magazyn / "stan-automatu.json").unlink()
        zapisz_json(self.magazyn / "autoupdate-state.json", nowy)
        self.assertEqual(cw.widok(self.u, TERAZ), przed)

    def test_przetestowana_wersja_i_wycofanie_wczesniej(self) -> None:
        self.zapisz_stan(stan_z_ocena("przetestowana-mozna-wdrozyc", mozna_wdrozyc=True, wersja="2.1.299", produkcja_najwczesniej=iso(5000)) | {"wycofane": {"2.1.299": iso(90000)}})
        wynik = cw.widok(self.u, TERAZ)
        self.assertTrue(wynik["aktualizacja"]["przetestowana"])
        self.assertEqual(wynik["akcje"]["przypnij"], {"dostepna": True, "wersja": "2.1.299", "powod": None})
        self.assertEqual(wynik["aktualizacja"]["wycofana_wczesniej"], iso(90000))

    def test_brak_poprzedniej_wersji_wylacza_cofniecie(self) -> None:
        self.zapisz_stan(stan(poprzednia_produkcja=None))
        akcja = cw.widok(self.u, TERAZ)["akcje"]["wroc"]
        self.assertEqual((akcja["dostepna"], akcja["wersja"]), (False, None))
        self.assertIn("nie zawiera poprzedniej wersji", akcja["powod"])

    def test_stan_nieswiezy(self) -> None:
        self.zapisz_stan(stan(zapisano=iso(3 * 86400)))
        self.assertTrue(cw.widok(self.u, TERAZ)["nieswiezy"])


class TestNaruszen(PodstawaWersji):
    def naruszenia(self, dane: dict[str, Any]) -> dict[str, dict[str, Any]]:
        self.zapisz_stan(dane)
        return {n["klucz"]: n for n in cw.naruszenia(self.u, TERAZ)}

    def test_zdrowy_stan_bez_naruszen(self) -> None:
        self.assertEqual(self.naruszenia(stan()), {})

    def test_brak_pliku_stanu_nie_daje_naruszen(self) -> None:
        self.assertEqual(cw.naruszenia(self.u, TERAZ), [])

    def test_bledy_automatu_sa_alarmem_krytycznym_z_przyczyna(self) -> None:
        for kod, fragment in (("blad-automatu", "zakończył się błędem"), ("niezaliczona", "nie został zaliczony"), ("wycofana", "wycofana awaryjnie")):
            with self.subTest(kod=kod):
                dane = stan_z_ocena(kod, alarm=True, wersja="2.1.299")
                dane["automat"] = {"czas": iso(100), "wynik": "blad", "przyczyny": ["brak sieci"]}
                naruszenie = self.naruszenia(dane)[kod]
                self.assertEqual(naruszenie["poziom"], "krytyczny")
                self.assertIn(fragment, naruszenie["tekst"])
                self.assertIn("brak sieci", naruszenie["tekst"])

    def test_niewdrozona_wersja_rosnaca_waga(self) -> None:
        for wiek, poziom in ((3600, None), (2 * 86400, "ostrzezenie"), (4 * 86400, "krytyczny")):
            with self.subTest(wiek=wiek):
                dane = stan_z_ocena("przetestowana-mozna-wdrozyc", mozna_wdrozyc=True, wersja="2.1.299", produkcja_najwczesniej=iso(wiek))
                naruszenie = self.naruszenia(dane).get("niewdrozona")
                self.assertEqual(naruszenie["poziom"] if naruszenie else None, poziom)

    def test_stan_nieswiezy_i_wymagana_kontrola(self) -> None:
        dane = stan(zapisano=iso(3 * 86400), wymagana_kontrola_produkcji={"od": iso(500), "powod": "cofnięcie awaryjne"})
        wynik = self.naruszenia(dane)
        self.assertEqual(wynik["stan-nieswiezy"]["poziom"], "ostrzezenie")
        self.assertIn("nie zapisał stanu", wynik["stan-nieswiezy"]["tekst"])
        self.assertIn("cofnięcie awaryjne", wynik["wymagana-kontrola"]["tekst"])


class TestAkcjiWersji(PodstawaWersji):
    def setUp(self) -> None:
        super().setUp()
        self.k = self.kontekst(self.u, wykonawca=wykonawca_lokalny)
        self.zapisz_stan(stan())

    def wykonaj(self, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
        cel = cw.waliduj_cel(akcja, cel)
        cw.przygotuj(self.k, self.u, akcja, cel)
        return cw.wykonaj(self.k, self.u, akcja, cel)

    def odmowa(self, akcja: str, cel: Any) -> BladAkcji:
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(akcja, cel)
        return kontekst.exception

    def test_walidacja_celu(self) -> None:
        self.assertEqual(cw.waliduj_cel(cw.WROC, {}), {"etap": "produkcja"})
        self.assertEqual(cw.waliduj_cel(cw.WROC, None), {"etap": "produkcja"})
        self.assertEqual(cw.waliduj_cel(cw.PRZYPNIJ, {"wersja": "2.1.299"}), {"wersja": "2.1.299"})
        self.assertEqual(cw.waliduj_cel(cw.PRZYPNIJ, {"wersja": "10.12.123456"}), {"wersja": "10.12.123456"})  # jeden wzór numeru wersji z `config_zmienne_danaco` (A05-13h)
        for cel in ({"etap": "staging"}, {"x": 1}):
            with self.assertRaises(BladAkcji):
                cw.waliduj_cel(cw.WROC, cel)
        for cel in ({"wersja": "2.1"}, {"wersja": "12345.1.1"}, {"wersja": "1.1.1234567"}, {"wersja": "2.1.299; ls"}, {"wersja": "2.1.299\n"}, {"wersja": "--help"}, {"wersja": 5}, {}, None, {"wersja": "2.1.299", "x": 1}):
            with self.subTest(cel=cel), self.assertRaises(BladAkcji):
                cw.waliduj_cel(cw.PRZYPNIJ, cel)

    def test_opis_cofniecia_bez_wpisywania_slowa(self) -> None:
        opis = cw.przygotuj(self.k, self.u, cw.WROC, {"etap": "produkcja"})
        self.assertIn("2.1.289", opis.opis)
        self.assertEqual((opis.ryzyko, opis.odwracalne), ("srednie", "tak"))
        self.assertNotIn("potwierdzenie", opis._fields)
        self.assertIn(("Polecenie", "danaco-code-cli rollback production"), opis.szczegoly)

    def test_cofniecie_uruchamia_wroc_i_kontrole_produkcji(self) -> None:
        wynik = self.wykonaj(cw.WROC, {})
        self.assertIn("2.1.289", wynik["komunikat"])
        self.assertEqual(wywolania(self.magazyn), ["--server danaco-nexus rollback production", "--server danaco-nexus check production"])

    def test_niepowodzenie_cofniecia_i_kontroli(self) -> None:
        (self.magazyn / "sterowanie" / "rollback-niepowodzenie").write_text("", encoding="utf-8")
        self.assertIn("Cofnięcie produkcji nie powiodło się", self.odmowa(cw.WROC, {}).komunikat)
        (self.magazyn / "sterowanie" / "rollback-niepowodzenie").unlink()
        (self.magazyn / "sterowanie" / "check-niepowodzenie").write_text("", encoding="utf-8")
        self.assertIn("kontrola produkcji zgłasza uwagi", self.odmowa(cw.WROC, {}).komunikat)

    def test_cofniecie_bez_poprzedniej_wersji_jest_odrzucone(self) -> None:
        self.zapisz_stan(stan(poprzednia_produkcja=None))
        self.assertEqual(self.odmowa(cw.WROC, {}).kod, "cel-niedozwolony")
        self.assertEqual(wywolania(self.magazyn), [])

    def test_przypiecie_tylko_przetestowanej_wersji(self) -> None:
        self.assertEqual(self.odmowa(cw.PRZYPNIJ, {"wersja": "2.1.299"}).kod, "cel-zmienil-sie")
        dane = copy.deepcopy(stan_z_ocena("przetestowana-mozna-wdrozyc", mozna_wdrozyc=True, wersja="2.1.299", produkcja_najwczesniej=iso(5000)))
        self.zapisz_stan(dane)
        self.assertEqual(self.odmowa(cw.PRZYPNIJ, {"wersja": "2.1.300"}).kod, "cel-zmienil-sie")
        opis = cw.przygotuj(self.k, self.u, cw.PRZYPNIJ, {"wersja": "2.1.299"})
        self.assertEqual(opis.ryzyko, "niskie")
        wynik = cw.wykonaj(self.k, self.u, cw.PRZYPNIJ, {"wersja": "2.1.299"})
        self.assertIn("2.1.299", wynik["komunikat"])
        self.assertEqual(wywolania(self.magazyn), ["--server danaco-nexus pin production 2.1.299", "--server danaco-nexus check production"])

    def test_brak_stanu_automatu_blokuje_akcje(self) -> None:
        (self.magazyn / "stan-automatu.json").unlink()
        self.assertEqual(self.odmowa(cw.WROC, {}).kod, "cel-niedozwolony")
        self.assertIsInstance(json.dumps(cw.widok(self.u, TERAZ)), str)


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        from danaco_diagnostic import serwer

        domena = importlib.import_module("danaco_diagnostic.domeny.konfiguracja_code_cli.uruchomienia")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), serwer.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(serwer.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")
