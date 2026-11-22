# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.caddy_validation import opis_bledu

USTAWIENIA = "/etc/caddy/Caddyfile"
DZIENNIK = '{"level":"info","ts":1791599411.9,"msg":"using config from file","file":"/etc/caddy/Caddyfile"}\n'


class TestOpisuBleduWalidacji(unittest.TestCase):
    def test_nieznana_dyrektywa_w_glownym_pliku(self) -> None:
        opis = opis_bledu(DZIENNIK + "Error: adapting config using caddyfile: Caddyfile:2: unrecognized directive: reverse_proxyy\n", USTAWIENIA)
        self.assertEqual(opis, {
            "komunikat": "Plik /etc/caddy/Caddyfile, wiersz 2: nieznana dyrektywa „reverse_proxyy”. Komunikat Caddy: Caddyfile:2: unrecognized directive: reverse_proxyy",
            "opis": "nieznana dyrektywa „reverse_proxyy”", "plik": USTAWIENIA, "wiersz": 2, "tekst_caddy": "Caddyfile:2: unrecognized directive: reverse_proxyy",
        })

    def test_plik_wczytany_importem_ma_pelna_sciezke(self) -> None:
        opis = opis_bledu("Error: adapting config using caddyfile: File to import not found: /etc/caddy/brak.caddy, at /etc/caddy/witryny/a.caddy:7", USTAWIENIA)
        self.assertEqual((opis["plik"], opis["wiersz"], opis["opis"]), ("/etc/caddy/witryny/a.caddy", 7, "nie ma pliku do wczytania (import) /etc/caddy/brak.caddy"))

    def test_sam_numer_wiersza_bez_pliku(self) -> None:
        opis = opis_bledu("Error: adapting config using caddyfile: line 7: unrecognized directive: reverse_prxy", USTAWIENIA)
        self.assertEqual((opis["plik"], opis["wiersz"]), (None, 7))
        self.assertTrue(opis["komunikat"].startswith("Wiersz 7: nieznana dyrektywa „reverse_prxy”."))

    def test_adres_z_portem_nie_jest_miejscem_w_pliku(self) -> None:
        opis = opis_bledu("Error: loading new config: http app module: start: listening on 127.0.0.1:2019: bind: address already in use", USTAWIENIA)
        self.assertEqual((opis["plik"], opis["wiersz"], opis["opis"]), (None, None, None))
        self.assertEqual(opis["komunikat"], "Komunikat Caddy: http app module: start: listening on 127.0.0.1:2019: bind: address already in use")

    def test_wzgledna_nazwa_innego_pliku_daje_tylko_wiersz(self) -> None:
        opis = opis_bledu("Error: adapting config using caddyfile: inny.caddy:3: unrecognized directive: x", USTAWIENIA)
        self.assertEqual((opis["plik"], opis["wiersz"]), (None, 3))

    def test_znane_komunikaty_po_polsku(self) -> None:
        przypadki = {
            "parsing caddyfile tokens for 'respond': wrong argument count or unexpected line ending after 'y', at /etc/caddy/Caddyfile:2":
                "zła liczba argumentów albo przedwczesny koniec wiersza po „y”",
            "parsing caddyfile tokens for 'reverse_proxy': unrecognized subdirective bad_opt, at /etc/caddy/Caddyfile:3": "nieznana poddyrektywa „bad_opt” w dyrektywie „reverse_proxy”",
            "parsing caddyfile tokens for 'root': too few arguments; must have at least a root path, at /etc/caddy/Caddyfile:2": "za mało argumentów dyrektywy „root”",
            "ambiguous site definition: a.example.pl": "adres a.example.pl jest zdefiniowany w więcej niż jednej witrynie",
            "Caddyfile:2: unrecognized global option: emial": "nieznana opcja globalna „emial”",
            "syntax error: unexpected token 'x', expecting '}', at Caddyfile:2 import chain: ['']": "błąd składni: nieoczekiwany element „x”, oczekiwano „}”",
            "subject does not qualify for certificate: '}'": "„}” nie jest poprawnym adresem witryny; zwykle to nadmiarowa klamra zamykająca",
        }
        for tekst, polski in przypadki.items():
            with self.subTest(tekst=tekst):
                self.assertEqual(opis_bledu("Error: " + tekst)["opis"], polski)

    def test_lancuch_importow_jest_pomijany(self) -> None:
        opis = opis_bledu("Error: adapting config using caddyfile: parsing caddyfile tokens for 'respond': wrong argument count or unexpected line ending after 'y', "
                          "at /etc/caddy/witryny/a.caddy:2 import chain ['/etc/caddy/Caddyfile:1 (import)']", USTAWIENIA)
        self.assertEqual((opis["plik"], opis["wiersz"]), ("/etc/caddy/witryny/a.caddy", 2))
        self.assertNotIn("import chain", opis["tekst_caddy"])

    def test_bez_wiersza_error_ostatni_wpis_bledu_z_dziennika(self) -> None:
        opis = opis_bledu(DZIENNIK + '{"level":"error","msg":"nie udało się","error":"powód"}\n')
        self.assertEqual(opis["tekst_caddy"], "nie udało się powód")

    def test_pusty_wynik_i_sekrety(self) -> None:
        self.assertEqual(opis_bledu("")["komunikat"], "Caddy nie podał opisu błędu.")
        opis = opis_bledu("Error: zły token password=tajne123 w ustawieniach")
        self.assertNotIn("tajne123", opis["komunikat"])

    def test_dlugi_komunikat_jest_ucinany(self) -> None:
        self.assertLessEqual(len(opis_bledu("Error: " + "x" * 5000)["tekst_caddy"]), 300)



@unittest.skipIf(shutil.which("caddy") is None, "brak programu caddy")
class TestOpisuPrawdziwychBledowCaddy(unittest.TestCase):
    """Brzmienie komunikatów zmienia się między wersjami Caddy: opis sprawdzany na wyniku zainstalowanego programu."""

    def waliduj(self, witryna: str) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            katalog = Path(tmp)
            (katalog / "witryny").mkdir()
            (katalog / "Caddyfile").write_text(f"import {katalog}/witryny/*.caddy\n", encoding="utf-8")
            (katalog / "witryny" / "a.caddy").write_text(witryna, encoding="utf-8")
            srodowisko = dict(os.environ, XDG_DATA_HOME=tmp, XDG_CONFIG_HOME=tmp)
            wynik = subprocess.run(["caddy", "validate", "--config", str(katalog / "Caddyfile"), "--adapter", "caddyfile"], capture_output=True, text=True, env=srodowisko, timeout=30, check=False)
            self.assertNotEqual(wynik.returncode, 0)
            opis = opis_bledu(wynik.stdout + wynik.stderr, str(katalog / "Caddyfile"))
            self.assertEqual(opis["plik"], str(katalog / "witryny" / "a.caddy"), opis)
            return opis

    def test_bledy_z_plikiem_wierszem_i_opisem(self) -> None:
        przypadki = {
            "a.example.pl {\n\treverse_proxyy x\n}\n": (2, "nieznana dyrektywa „reverse_proxyy”"),
            "a.example.pl {\n\trespond \"a\" 200 x y\n}\n": (2, "zła liczba argumentów albo przedwczesny koniec wiersza po „y”"),
            "a.example.pl {\n\treverse_proxy {\n\t\tbad_opt 1\n\t}\n}\n": (3, "nieznana poddyrektywa „bad_opt” w dyrektywie „reverse_proxy”"),
        }
        for witryna, (wiersz, polski) in przypadki.items():
            with self.subTest(witryna=witryna):
                opis = self.waliduj(witryna)
                self.assertEqual((opis["wiersz"], opis["opis"]), (wiersz, polski))


if __name__ == "__main__":
    unittest.main()
