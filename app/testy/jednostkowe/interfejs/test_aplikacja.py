"""Pliki aplikacji instalowanej: manifest PWA, service worker z wersją programu, ikony, pakiety edytora i terminala ze skrótem do ETag."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import wersja_programu
from danaco_diagnostic.interfejs import aplikacja
from danaco_diagnostic.interfejs.aplikacja import PLIKI, Aplikacja

KATALOG_APLIKACJI = Path(__file__).resolve().parents[3]


class TestAplikacji(unittest.TestCase):
    def setUp(self) -> None:
        self.aplikacja = Aplikacja(KATALOG_APLIKACJI)

    def test_kazdy_adres_z_listy_daje_tresc_i_typ(self) -> None:
        for adres, (nazwa, typ) in PLIKI.items():
            with self.subTest(adres=adres):
                tresc, typ_odczytu = self.aplikacja.odczytaj(adres)
                self.assertEqual(typ_odczytu, typ)
                self.assertTrue(len(tresc) > 0)
                if nazwa.endswith(".png"):
                    self.assertEqual(tresc[:8], b"\x89PNG\r\n\x1a\n")

    def test_nieznany_adres_to_blad_programu_a_nie_none(self) -> None:
        with self.assertRaises(KeyError):
            self.aplikacja.odczytaj("/nie-ma.txt")
        self.assertFalse(hasattr(self.aplikacja, "katalog_szablonu"))

    def test_brak_pliku_to_blad_instalacji(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                Aplikacja(Path(tmp)).odczytaj("/manifest.webmanifest")

    def test_service_worker_dostaje_wersje_programu_w_pierwszym_wierszu(self) -> None:
        tresc, _ = self.aplikacja.odczytaj("/service-worker.js")
        pierwszy = tresc.decode("utf-8").splitlines()[0]
        self.assertNotIn(aplikacja.ZNACZNIK_WERSJI, pierwszy)
        self.assertEqual(pierwszy, f"// Wersja programu: {wersja_programu()}")

    def test_manifest_nosi_nazwe_produktu_i_krotka_nazwe_ikony(self) -> None:
        manifest = json.loads(self.aplikacja.odczytaj("/manifest.webmanifest")[0])
        self.assertEqual((manifest["name"], manifest["short_name"]), ("Stan serwerów Danaco", "Diagnostyka"))
        self.assertEqual({i["src"] for i in manifest["icons"]} <= set(PLIKI), True)

    def test_pakiety_edytora_i_terminala_ze_skrotem(self) -> None:
        for odczyt, plik in ((self.aplikacja.edytor, aplikacja.PLIK_EDYTORA), (self.aplikacja.terminal, aplikacja.PLIK_TERMINALA)):
            with self.subTest(plik=str(plik)):
                tresc, skrot = odczyt()
                self.assertEqual(tresc, (KATALOG_APLIKACJI / plik).read_bytes())
                self.assertEqual(skrot, hashlib.sha256(tresc).hexdigest())
                licencje, _ = odczyt(licencje=True)
                self.assertIn(b"MIT", licencje)

    def test_adresy_pakietow_nie_koliduja_z_plikami_aplikacji(self) -> None:
        adresy = {aplikacja.ADRES_EDYTORA, aplikacja.ADRES_LICENCJI_EDYTORA, aplikacja.ADRES_TERMINALA, aplikacja.ADRES_LICENCJI_TERMINALA}
        self.assertEqual(len(adresy), 4)
        self.assertEqual(adresy & set(PLIKI), set())


if __name__ == "__main__":
    unittest.main()
