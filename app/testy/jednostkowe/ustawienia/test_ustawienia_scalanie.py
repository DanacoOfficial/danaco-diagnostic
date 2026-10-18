"""Scalanie żywych ustawień z plikiem startowym przy instalacji (`ustawienia/scalanie.py`, dawny heredoc instalatora — A10-20)."""

import contextlib
import copy
import io
import json
import os
import stat
import unittest
from pathlib import Path

from danaco_diagnostic.ustawienia import scalanie
from danaco_diagnostic.ustawienia.domyslne import POLA_WYCOFANE, POLA_WYCOFANE_ASYSTENTA
from testy.pomoce.podstawa import PrzypadekZKatalogiem

WYJSCIE = "/danaco-nexus/danaco-services/danaco-diagnostic"
LOGI = "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production"
DAWNE, SEKRETY = "/etc/danaco/danaco-diagnostic", "/etc/danaco/secrets/danaco-diagnostic"
STARTOWE = {
    "serwer": "danaco-nexus", "wyjscie": WYJSCIE, "katalog_logow": LOGI, "port": 9180, "serwer_akcji": "danaco-server",
    "siec": {"publiczny": "enp6s0"}, "nowe_pole": {"a": 1},
    "asystent": {"wlaczony": False, "nowe_asystenta": True, "mowa": {"wlaczona": True, "mowa_serwer": "danaco-nexus"}},
}
ZYWE = {
    "serwer": "danaco-nexus", "wyjscie": WYJSCIE, "katalog_logow": LOGI, "port": 9181, "serwer_akcji": "danaco-nexus",
    "siec": {"publiczny": "enp6s0"}, "asystent": {"wlaczony": True, "mowa": {"wlaczona": False}},
}
# Żywe ustawienia, które mają już wszystkie pola pliku startowego (własne wartości): scalanie nie ma czego zmieniać.
PELNE = {**ZYWE, "nowe_pole": {"a": 2}, "asystent": {"wlaczony": True, "nowe_asystenta": 1, "mowa": {"wlaczona": False, "mowa_serwer": ""}}}


def scal(zywe, startowe=STARTOWE, **zmiany):
    argumenty = {"wyjscie": WYJSCIE, "serwer": "danaco-nexus", "dawne_sekrety": DAWNE, "sekrety": SEKRETY, "logi": LOGI, "wykryj_interfejs": lambda: "eth9"}
    return scalanie.scal(zywe, startowe, **{**argumenty, **zmiany})


class TestScalania(unittest.TestCase):
    def test_brakujace_pola_z_pliku_startowego_takze_w_sekcjach_asystenta(self) -> None:
        wynik = scal(ZYWE)
        self.assertTrue(wynik.zmieniono)
        self.assertEqual(wynik.brakujace, {"nowe_pole": {"a": 1}, "asystent.nowe_asystenta": True, "asystent.mowa.mowa_serwer": "danaco-nexus"})
        # Istniejące wartości zostają: port, serwer naprawczy, przełączniki asystenta i mowy.
        self.assertEqual((wynik.dane["port"], wynik.dane["serwer_akcji"]), (9181, "danaco-nexus"))
        self.assertEqual(wynik.dane["asystent"], {"wlaczony": True, "nowe_asystenta": True, "mowa": {"wlaczona": False, "mowa_serwer": "danaco-nexus"}})

    def test_bez_zmian_zwraca_zywe_ustawienia_bez_zapisu(self) -> None:
        zywe = copy.deepcopy(PELNE)
        wynik = scal(zywe)
        self.assertFalse(wynik.zmieniono)
        self.assertIs(wynik.dane, zywe)
        self.assertEqual((wynik.brakujace, wynik.wycofane, wynik.przeniesione), ({}, [], []))

    def test_zywe_ustawienia_nie_sa_zmieniane_w_miejscu(self) -> None:
        zywe = copy.deepcopy(ZYWE)
        kopia = copy.deepcopy(zywe)
        scal(zywe)
        self.assertEqual(zywe, kopia)

    def test_pola_wycofane_znikaja_z_najwyzszego_poziomu_i_z_sekcji_asystenta(self) -> None:
        zywe = {**copy.deepcopy(ZYWE), **{pole: [] for pole in POLA_WYCOFANE}}
        zywe["asystent"].update({pole: 1 for pole in POLA_WYCOFANE_ASYSTENTA})
        wynik = scal(zywe, {})
        self.assertTrue(wynik.zmieniono)
        self.assertEqual(wynik.wycofane, [*POLA_WYCOFANE, *(f"asystent.{p}" for p in POLA_WYCOFANE_ASYSTENTA)])
        self.assertEqual(set(wynik.dane) & set(POLA_WYCOFANE), set())
        self.assertEqual(wynik.dane["asystent"], {"wlaczony": True, "mowa": {"wlaczona": False}})

    def test_sciezki_w_dawnym_katalogu_sekretow_wskazuja_nowy(self) -> None:
        zywe = {
            **copy.deepcopy(ZYWE), "poczta": {"plik_hasla": f"{DAWNE}/poczta.haslo"}, "klucz_serwerow": f"{DAWNE}/servers-key",
            "odwiedziny": {"search_console": {"klucz": f"{DAWNE}/google.json"}, "witryny": [f"{DAWNE}/nie-plik.pl"]}, "profil": f"{DAWNE}-inny/wlasciciel.json",
        }
        wynik = scal(zywe, {})
        self.assertEqual(sorted(wynik.przeniesione), ["klucz_serwerow", "odwiedziny.search_console.klucz", "odwiedziny.witryny", "poczta.plik_hasla"])
        self.assertEqual(wynik.dane["poczta"]["plik_hasla"], f"{SEKRETY}/poczta.haslo")
        self.assertEqual(wynik.dane["odwiedziny"]["witryny"], [f"{SEKRETY}/nie-plik.pl"])
        # Ścieżka tylko podobna do dawnego katalogu zostaje; gdy katalogi są te same, nic nie jest przepinane.
        self.assertEqual(wynik.dane["profil"], f"{DAWNE}-inny/wlasciciel.json")
        self.assertFalse(scal(zywe, {}, dawne_sekrety=SEKRETY).przeniesione)

    def test_serwer_naprawczy_tylko_dla_nowych_ustawien(self) -> None:
        zywe = copy.deepcopy(PELNE)
        self.assertFalse(scal(zywe).zmieniono)
        wynik = scal(zywe, serwer_akcji_nowych="danaco-server")
        self.assertEqual((wynik.zmieniono, wynik.dane["serwer_akcji"]), (True, "danaco-server"))
        self.assertFalse(scal(zywe, serwer_akcji_nowych="danaco-nexus").zmieniono)

    def test_wyjscie_serwer_i_dziennik_odpowiadaja_instalacji(self) -> None:
        zywe = {**copy.deepcopy(ZYWE), "wyjscie": "/stare", "serwer": "stary"}
        wynik = scal(zywe, {}, logi="")
        self.assertEqual((wynik.dane["wyjscie"], wynik.dane["serwer"]), (WYJSCIE, "danaco-nexus"))
        self.assertNotIn("katalog_logow", wynik.dane)
        wynik = scal(copy.deepcopy(ZYWE), {}, logi="/inne/logi")
        self.assertEqual(wynik.dane["katalog_logow"], "/inne/logi")

    def test_interfejs_publiczny_null_wykrywany_z_trasy_domyslnej(self) -> None:
        zywe = {**copy.deepcopy(ZYWE), "siec": {"publiczny": None}}
        wynik = scal(zywe, {})
        self.assertEqual((wynik.zmieniono, wynik.dane["siec"]["publiczny"]), (True, "eth9"))
        # Interfejs podany jawnie albo brak pola: wykrywanie nie jest wołane.
        wolania = []
        scal(copy.deepcopy(ZYWE), {}, wykryj_interfejs=lambda: wolania.append(1))
        scal({**copy.deepcopy(ZYWE), "siec": {}}, {}, wykryj_interfejs=lambda: wolania.append(1))
        self.assertEqual(wolania, [])


class TestTrasyDomyslnej(PrzypadekZKatalogiem):
    def test_interfejs_trasy_domyslnej_z_pliku_tras(self) -> None:
        plik = self.katalog / "route"
        plik.write_text(
            "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
            "enp7s0\t00004D0A\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n"
            "enp6s0\t00000000\t0145F305\t0003\t0\t0\t100\t00000000\t0\t0\t0\n",
            encoding="ascii",
        )
        self.assertEqual(scalanie.interfejs_trasy_domyslnej(plik), "enp6s0")
        plik.write_text("Iface\tDestination\n", encoding="ascii")
        self.assertIsNone(scalanie.interfejs_trasy_domyslnej(plik))


class TestProgramu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.plik, self.szablon = self.katalog / "ustawienia.json", self.katalog / "startowe.json"
        self.szablon.write_text(json.dumps(STARTOWE), encoding="utf-8")

    def argumenty(self, serwer_akcji_nowych: str = "", logi: str = LOGI) -> list[str]:
        return ["scalanie", str(self.plik), WYJSCIE, "danaco-nexus", str(self.szablon), DAWNE, SEKRETY, serwer_akcji_nowych, logi]

    def test_zapisuje_scalone_ustawienia_z_prawami_0600(self) -> None:
        self.plik.write_text(json.dumps(ZYWE), encoding="utf-8")
        os.chmod(self.plik, 0o644)
        self.assertEqual(scalanie.main(self.argumenty()), 0)
        dane = json.loads(self.plik.read_text(encoding="utf-8"))
        self.assertEqual((dane["nowe_pole"], dane["asystent"]["mowa"]["mowa_serwer"], dane["port"]), ({"a": 1}, "danaco-nexus", 9181))
        self.assertEqual(stat.S_IMODE(self.plik.stat().st_mode), 0o600)
        self.assertTrue(self.plik.read_text(encoding="utf-8").endswith("}\n"))
        self.assertEqual([p.name for p in self.katalog.iterdir() if p.name.endswith(".tmp")], [])

    def test_bez_zmian_nie_dotyka_pliku(self) -> None:
        self.plik.write_text(json.dumps(STARTOWE), encoding="utf-8")
        os.chmod(self.plik, 0o640)
        przed = self.plik.stat()
        self.assertEqual(scalanie.main(self.argumenty()), 0)
        po = self.plik.stat()
        self.assertEqual((przed.st_ino, przed.st_mtime_ns, stat.S_IMODE(po.st_mode)), (po.st_ino, po.st_mtime_ns, 0o640))

    def test_nowe_ustawienia_dostaja_serwer_naprawczy_wolajacego(self) -> None:
        self.plik.write_text(json.dumps(STARTOWE), encoding="utf-8")
        self.assertEqual(scalanie.main(self.argumenty(serwer_akcji_nowych="danaco-nexus")), 0)
        self.assertEqual(json.loads(self.plik.read_text(encoding="utf-8"))["serwer_akcji"], "danaco-nexus")

    def test_zla_liczba_argumentow_konczy_sie_kodem_2(self) -> None:
        blad = io.StringIO()
        with contextlib.redirect_stderr(blad):
            self.assertEqual(scalanie.main(["scalanie", str(self.plik)]), 2)
        self.assertIn("danaco_diagnostic.ustawienia.scalanie", blad.getvalue())
        self.assertEqual(Path(scalanie.__file__).name, "scalanie.py")
