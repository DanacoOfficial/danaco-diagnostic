import json
import unittest
from pathlib import Path

from danaco_diagnostic import ustawienia
from danaco_diagnostic.ustawienia import BladUstawien, z_slownika

from .podstawa import PrzypadekZKatalogiem

MINIMALNE = {"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic"}


class TestUstawien(PrzypadekZKatalogiem):
    def test_wycofany_port_bramy(self) -> None:
        self.assertIsNotNone(z_slownika({**MINIMALNE, "port_bramy": None}))
        with self.assertRaisesRegex(BladUstawien, "port_bramy"):
            z_slownika({**MINIMALNE, "port_bramy": 9182})

    def test_wartosci_domyslne(self) -> None:
        u = z_slownika(MINIMALNE)
        self.assertEqual(u.port, 9180)
        self.assertEqual(u.nasluch, ("127.0.0.1",))
        self.assertEqual(u.progi["dysk_proc"], (85, 95))
        self.assertEqual(u.co_ile_s["probka"], 10)
        self.assertEqual(u.katalog_aplikacji, Path("/danaco-nexus/danaco-services/danaco-diagnostic/app"))
        self.assertEqual(u.katalog_logow, Path("/danaco-nexus/danaco-services/danaco-diagnostic/logs"))
        self.assertTrue(u.serwer_wydaje_polecenia)

    def test_serwer_akcji_inny_niz_biezacy(self) -> None:
        u = z_slownika({**MINIMALNE, "serwer": "danaco-server", "serwer_akcji": "danaco-nexus"})
        self.assertFalse(u.serwer_wydaje_polecenia)

    def test_sasiedzi_i_adresy(self) -> None:
        u = z_slownika({
            **MINIMALNE, "adresy_strony": ["http://127.0.0.1:8960/"],
            "sasiedzi": [{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server"}],
        })
        self.assertEqual(u.adresy_strony, ("http://127.0.0.1:8960",))
        self.assertEqual(u.sasiad("danaco-server").ssh_konto, "admin")
        self.assertIsNone(u.sasiad("brak"))

    def test_zarzadzanie_poczta_z_wartosciami_domyslnymi_i_walidacja(self) -> None:
        self.assertIsNone(z_slownika(MINIMALNE).zarzadzanie_poczta)
        poczta = z_slownika({**MINIMALNE, "zarzadzanie_poczta": {"serwer": "danaco-server"}}).zarzadzanie_poczta
        self.assertEqual((poczta.serwer, poczta.adres_api, poczta.uzytkownik), ("danaco-server", "http://127.0.0.1:2580", "admin"))
        self.assertEqual(poczta.plik_hasla, Path("/etc/danaco/danaco-hotmail/admin.haslo"))
        zle = [
            {"serwer": "Zla Nazwa"}, {"serwer": "danaco-server", "adres_api": "http://10.0.0.5:2580"}, {"serwer": "danaco-server", "plik_hasla": "wzgledna"},
            {"serwer": "danaco-server", "nieznane": 1}, {}, "tekst",
        ]
        for wartosc in zle:
            with self.subTest(wartosc=wartosc):
                with self.assertRaisesRegex(BladUstawien, "zarzadzanie_poczta"):
                    z_slownika({**MINIMALNE, "zarzadzanie_poczta": wartosc})

    def test_nadpisanie_progu(self) -> None:
        u = z_slownika({**MINIMALNE, "progi": {"dysk_proc": [70, 90]}})
        self.assertEqual(u.progi["dysk_proc"], (70, 90))
        self.assertEqual(u.progi["inody_proc"], (85, 95))

    def test_chronione_zadania_maja_wartosc_domyslna_i_mozna_je_rozszerzyc(self) -> None:
        self.assertEqual(z_slownika(MINIMALNE).zadania_chronione, ustawienia.ZADANIA_CHRONIONE_DOMYSLNE)
        self.assertEqual(
            z_slownika({**MINIMALNE, "zadania_chronione": ["moje-*.timer"]}).zadania_chronione,
            (*ustawienia.ZADANIA_CHRONIONE_DOMYSLNE, "moje-*.timer"),
        )
        for zla in ("nie lista", [""], [5], [None]):
            with self.subTest(zla=zla), self.assertRaises(BladUstawien):
                z_slownika({**MINIMALNE, "zadania_chronione": zla})

    def test_odrzuca_bledne_wartosci(self) -> None:
        zle = [
            {**MINIMALNE, "nieznane": 1},
            {**MINIMALNE, "port": 0},
            {**MINIMALNE, "port": True},
            {**MINIMALNE, "wyjscie": "wzgledna/sciezka"},
            {**MINIMALNE, "serwer": "Zly Serwer"},
            {**MINIMALNE, "nasluch": ["nie-adres"]},
            {**MINIMALNE, "adresy_strony": ["ftp://x"]},
            {**MINIMALNE, "progi": {"nieznany": [1, 2]}},
            {**MINIMALNE, "progi": {"dysk_proc": [1]}},
            {**MINIMALNE, "co_ile_s": {"probka": 0}},
            {**MINIMALNE, "zapomniane": {"wzorce": ["("]}},
            {**MINIMALNE, "siec": {"vrack": "za-dluga-nazwa-interfejsu"}},
            {**MINIMALNE, "sasiedzi": [{"serwer": "x"}]},
        ]
        for dane in zle:
            with self.subTest(dane=dane), self.assertRaises(BladUstawien):
                z_slownika(dane)

    def test_wczytaj_z_pliku(self) -> None:
        plik = self.katalog / "ustawienia.json"
        plik.write_text(json.dumps(MINIMALNE), encoding="utf-8")
        self.assertEqual(ustawienia.wczytaj(plik).serwer, "danaco-nexus")

    def test_brak_pliku_i_zly_json(self) -> None:
        with self.assertRaisesRegex(BladUstawien, "nie można odczytać"):
            ustawienia.wczytaj(self.katalog / "brak.json")
        plik = self.katalog / "zly.json"
        plik.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(BladUstawien, "nie jest poprawnym JSON"):
            ustawienia.wczytaj(plik)


if __name__ == "__main__":
    unittest.main()
