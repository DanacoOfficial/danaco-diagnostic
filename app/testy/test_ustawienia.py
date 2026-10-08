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

    def test_odwiedziny_domyslnie_wylaczone_i_katalog_danych_poza_programem(self) -> None:
        u = z_slownika(MINIMALNE)
        self.assertFalse(u.odwiedziny.wlaczone)
        self.assertEqual(u.odwiedziny.retencja_dni, 90)
        self.assertEqual(u.odwiedziny.przerwa_wizyty_min, 30)
        self.assertEqual(u.katalog_odwiedzin, Path("/danaco-nexus/danaco-services/danaco-diagnostic/dane/odwiedziny"))
        self.assertNotIn(u.katalog_aplikacji, u.katalog_odwiedzin.parents)
        self.assertIsNone(u.odwiedziny.search_console)

    def test_odwiedziny_z_ustawien(self) -> None:
        u = z_slownika({**MINIMALNE, "odwiedziny": {
            "wlaczone": True, "katalog_danych": "/dane/odw", "katalogi_dziennikow": ["/logi"], "witryny": ["a.pl"], "retencja_dni": 30, "co_ile_s": 60,
            "search_console": {"klucz": "/etc/klucz.json", "wlasciwosci": ["sc-domain:a.pl"], "opoznienie_dni": 2},
        }})
        self.assertTrue(u.odwiedziny.wlaczone)
        self.assertEqual(u.katalog_odwiedzin, Path("/dane/odw"))
        self.assertEqual((u.odwiedziny.katalogi_dziennikow, u.odwiedziny.witryny, u.odwiedziny.retencja_dni, u.odwiedziny.co_ile_s), ((Path("/logi"),), ("a.pl",), 30, 60))
        self.assertEqual((u.odwiedziny.search_console.klucz, u.odwiedziny.search_console.wlasciwosci, u.odwiedziny.search_console.opoznienie_dni, u.odwiedziny.search_console.uzupelnienie_dni),
                         (Path("/etc/klucz.json"), ("sc-domain:a.pl",), 2, 486))

    def test_adresy_wewnetrzne_maja_domyslne_serwery_danaco_a_pomijanie_logowan_jest_wlaczone(self) -> None:
        domyslne = z_slownika({**MINIMALNE, "odwiedziny": {}}).odwiedziny
        self.assertEqual(domyslne.adresy_wewnetrzne, ("10.77.0.0/24", "5.39.69.152", "193.70.46.37", "57.128.253.74", "137.74.41.149", "162.19.226.145", "2001:41d0:303:c25::/64", "2001:41d0:8:8798::/64", "2001:41d0:601:1100::/64"))
        self.assertTrue(domyslne.pomijaj_adresy_logowania)
        wlasne = z_slownika({**MINIMALNE, "odwiedziny": {"adresy_wewnetrzne": ["91.201.1.0/24", "2001:db8::1"], "pomijaj_adresy_logowania": False}}).odwiedziny
        self.assertEqual((wlasne.adresy_wewnetrzne, wlasne.pomijaj_adresy_logowania), (("91.201.1.0/24", "2001:db8::1"), False))

    def test_odwiedziny_odrzuca_bledne_wartosci(self) -> None:
        zle = [
            {"nieznane": 1}, {"wlaczone": "tak"}, {"retencja_dni": 0}, {"przerwa_wizyty_min": 500}, {"katalogi_dziennikow": ["wzgledna"]}, {"witryny": [""]},
            {"adresy_wewnetrzne": "10.0.0.1"}, {"adresy_wewnetrzne": ["to nie adres"]}, {"adresy_wewnetrzne": [""]}, {"pomijaj_adresy_logowania": "tak"},
            {"search_console": {"klucz": "wzgledny"}}, {"search_console": {}}, {"search_console": {"klucz": "/k", "nieznane": 1}}, {"search_console": {"klucz": "/k", "uzupelnienie_dni": 900}},
            "tekst", [],
        ]
        for odwiedziny in zle:
            with self.subTest(odwiedziny=odwiedziny), self.assertRaises(BladUstawien):
                z_slownika({**MINIMALNE, "odwiedziny": odwiedziny})

    def test_pliki_startowe_serwerow_sa_poprawne(self) -> None:
        katalog = Path(__file__).resolve().parents[2] / "diagnostic-config"
        for plik in sorted(katalog.glob("ustawienia-*.json")):
            with self.subTest(plik=plik.name):
                ustawienia.wczytaj(plik)
        self.assertTrue(ustawienia.wczytaj(katalog / "ustawienia-danaco-nexus.json").odwiedziny.wlaczone)
        self.assertIsNotNone(ustawienia.wczytaj(katalog / "ustawienia-danaco-nexus.json").odwiedziny.search_console)
        self.assertTrue(ustawienia.wczytaj(katalog / "ustawienia-danaco-server.json").odwiedziny.wlaczone)
        self.assertIsNone(ustawienia.wczytaj(katalog / "ustawienia-danaco-server.json").odwiedziny.search_console)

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
