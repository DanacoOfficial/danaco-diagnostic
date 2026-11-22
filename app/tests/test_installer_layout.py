# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Układ danaco-services w instalatorze (tryb próbny `--korzen`): domyślne wyjście, dziennik akcji w katalogu dzienników,
przeniesienie działającej instalacji z danymi (ponawialne, bez nadpisywania, odwracalne tą samą opcją `--wyjscie`)."""

import json
import os
import re
import subprocess
import unittest
from pathlib import Path

from .base import PrzypadekZKatalogiem

APLIKACJA = Path(__file__).resolve().parents[1]
KATALOG_GLOWNY_SERWERA = Path("/") / os.uname().nodename.split(".")[0]


@unittest.skipUnless((KATALOG_GLOWNY_SERWERA / "danaco-services").is_dir(), "układ danaco-services wymaga katalogu głównego serwera Danaco")
class TestUkladuDanacoServices(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = self.katalog / "korzen"
        self.stare = self.korzen / "stare" / "danaco-diagnostic"
        self.nowe = self.korzen / "nowe" / "danaco-services" / "danaco-diagnostic"
        self.logi_nowe = self.korzen / "nowe" / "danaco-services" / "logs" / "danaco-diagnostic" / "production"

    def instalator(self, *dodatkowe: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-install"), "--korzen", str(self.korzen), "--serwer", "nowy-serwer", "--wersja", "probna", *dodatkowe],
            capture_output=True, text=True, timeout=180, check=False,
        )

    def zainstaluj(self, wyjscie: Path) -> subprocess.CompletedProcess:
        wynik = self.instalator("--wyjscie", str(wyjscie))
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        return wynik

    def ustawienia(self) -> dict:
        zywe = next(self.korzen.rglob("secrets/danaco-diagnostic/settings.json"))
        return json.loads(zywe.read_text(encoding="utf-8"))

    def zainstaluj_dawny_uklad(self) -> None:
        self.zainstaluj(self.stare)
        (self.stare / "data" / "visits" / "visits.sqlite").write_bytes(b"baza")
        (self.stare / "data" / "pages-history.json").write_text('{"strony": 1}', encoding="utf-8")
        (self.stare / "logs" / "akcje-2026-10.jsonl").write_text('{"akcja": "restart"}\n', encoding="utf-8")

    def test_wyjscie_w_katalogu_uslug_ma_dziennik_akcji_w_katalogu_dziennikow(self) -> None:
        self.zainstaluj(self.nowe)
        self.assertTrue((self.nowe / "app" / "danaco_diagnostic").is_dir())
        self.assertTrue((self.nowe / "data" / "visits").is_dir())
        self.assertFalse((self.nowe / "logs").exists())
        self.assertTrue((self.logi_nowe / "README.md").is_file())
        self.assertIn("danaco-diagnostic", (self.logi_nowe.parent / "README.md").read_text(encoding="utf-8"))
        ustawienia = self.ustawienia()
        self.assertEqual((ustawienia["wyjscie"], ustawienia["katalog_logow"]), (str(self.nowe), str(self.logi_nowe)))

    def test_instalator_zaklada_jednostke_i_czasomierz_agregacji_kosztow(self) -> None:
        wynik = self.zainstaluj(self.nowe)
        systemd = self.korzen / "etc" / "systemd" / "system"
        usluga = (systemd / "danaco-diagnostic-costs.service").read_text(encoding="utf-8")
        czasomierz = (systemd / "danaco-diagnostic-costs.timer").read_text(encoding="utf-8")
        self.assertIn("ExecStart=/usr/local/sbin/danaco-diagnostic koszty", usluga)
        self.assertIn(f"Documentation=file:{self.nowe}/README.md", usluga)  # @WYJSCIE@ podstawione
        self.assertNotIn("@WYJSCIE@", usluga)
        self.assertIn("OnUnitActiveSec=5min", czasomierz)
        self.assertIn("danaco-diagnostic-costs.timer", wynik.stdout)
        self.assertEqual(oct((systemd / "danaco-diagnostic-costs.timer").stat().st_mode & 0o777), "0o644")

    def test_inne_wyjscie_trzyma_dziennik_obok_programu_bez_pola_w_ustawieniach(self) -> None:
        self.zainstaluj(self.stare)
        self.assertTrue((self.stare / "logs" / "README.md").is_file())
        self.assertNotIn("katalog_logow", self.ustawienia())

    def test_przeniesienie_dawnego_ukladu_zachowuje_dane_i_dziennik_akcji(self) -> None:
        self.zainstaluj_dawny_uklad()
        wynik = self.zainstaluj(self.nowe)
        self.assertIn("Katalog wyjścia przeniesiony", wynik.stdout)
        self.assertIn("Dziennik akcji przeniesiony", wynik.stdout)
        self.assertFalse(self.stare.exists())
        self.assertEqual((self.nowe / "data" / "visits" / "visits.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.nowe / "data" / "pages-history.json").read_text(encoding="utf-8"), '{"strony": 1}')
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertFalse((self.nowe / "logs").exists())
        self.assertEqual(self.ustawienia()["katalog_logow"], str(self.logi_nowe))

    def test_ponowne_uruchomienie_niczego_nie_przenosi_ani_nie_zmienia(self) -> None:
        self.zainstaluj_dawny_uklad()
        self.zainstaluj(self.nowe)
        wynik = self.zainstaluj(self.nowe)
        self.assertNotIn("przeniesion", wynik.stdout)
        self.assertEqual((self.nowe / "data" / "visits" / "visits.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')

    def test_ta_sama_opcja_wyjscie_z_dawnym_katalogiem_cofa_przeniesienie(self) -> None:
        self.zainstaluj_dawny_uklad()
        self.zainstaluj(self.nowe)
        (self.logi_nowe / "akcje-2026-11.jsonl").write_text('{"akcja": "nowy"}\n', encoding="utf-8")
        self.zainstaluj(self.stare)
        self.assertFalse(self.nowe.exists())
        self.assertFalse(self.logi_nowe.parent.exists())
        self.assertEqual((self.stare / "data" / "visits" / "visits.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.stare / "logs" / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertEqual((self.stare / "logs" / "akcje-2026-11.jsonl").read_text(encoding="utf-8"), '{"akcja": "nowy"}\n')
        ustawienia = self.ustawienia()
        self.assertEqual(ustawienia["wyjscie"], str(self.stare))
        self.assertNotIn("katalog_logow", ustawienia)

    def test_istniejacy_szkielet_nowego_katalogu_nie_blokuje_przeniesienia(self) -> None:
        """Opis wdrożony z konfiguracji przed instalacją (`README.md`, `index.html`) nie może zostawić danych w dawnym katalogu."""
        self.zainstaluj_dawny_uklad()
        self.nowe.mkdir(parents=True)
        (self.nowe / "README.md").write_text("opis z konfiguracji", encoding="utf-8")
        self.zainstaluj(self.nowe)
        self.assertFalse(self.stare.exists())
        self.assertEqual((self.nowe / "data" / "visits" / "visits.sqlite").read_bytes(), b"baza")
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertNotEqual((self.nowe / "README.md").read_text(encoding="utf-8"), "opis z konfiguracji")

    def test_przeniesienie_przerwane_po_przeniesieniu_katalogu_konczy_sie_przy_nastepnym_uruchomieniu(self) -> None:
        self.zainstaluj_dawny_uklad()
        self.nowe.parent.mkdir(parents=True)
        os.rename(self.stare, self.nowe)
        self.zainstaluj(self.nowe)
        self.assertEqual((self.logi_nowe / "akcje-2026-10.jsonl").read_text(encoding="utf-8"), '{"akcja": "restart"}\n')
        self.assertFalse((self.nowe / "logs").exists())
        self.assertEqual(self.ustawienia()["katalog_logow"], str(self.logi_nowe))

    def test_konflikt_nazw_przerywa_przeniesienie_bez_nadpisania(self) -> None:
        self.zainstaluj_dawny_uklad()
        (self.nowe / "data" / "visits").mkdir(parents=True)
        (self.nowe / "data" / "visits" / "visits.sqlite").write_bytes(b"inna")
        wynik = self.instalator("--wyjscie", str(self.nowe))
        self.assertNotEqual(wynik.returncode, 0)
        self.assertIn("visits.sqlite", wynik.stderr)
        self.assertEqual((self.nowe / "data" / "visits" / "visits.sqlite").read_bytes(), b"inna")
        self.assertEqual((self.stare / "data" / "visits" / "visits.sqlite").read_bytes(), b"baza")

    def test_wdrozenie_zdalne_ustala_katalog_wyjscia_w_katalogu_uslug_drugiego_serwera(self) -> None:
        """Polecenie wykonywane na drugim serwerze (tu: na tym) wybiera katalog usług, a nie dawny katalog główny serwera."""
        tekst = (APLIKACJA / "danaco-diagnostic-install").read_text(encoding="utf-8")
        blok = re.search(r"^ZDALNE_WYJSCIE=.*?fi'$", tekst, re.S | re.M)
        self.assertIsNotNone(blok)
        wynik = subprocess.run(["bash", "-c", blok.group(0) + '\nbash -c "$ZDALNE_WYJSCIE"'], capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(wynik.stdout.strip(), f"{KATALOG_GLOWNY_SERWERA}/danaco-services/danaco-diagnostic", wynik.stderr)

    def test_instalator_zainstalowanej_kopii_odtwarza_katalog_dziennika_akcji(self) -> None:
        """Uruchomienie z `<wyjscie>/app` (źródło równe wyjściu) nie kopiuje programu, ale dziennik akcji musi istnieć."""
        self.zainstaluj(self.nowe)
        for plik in self.logi_nowe.iterdir():
            plik.unlink()
        self.logi_nowe.rmdir()
        wynik = subprocess.run([str(self.nowe / "app" / "danaco-diagnostic-install"), "--korzen", str(self.korzen), "--serwer", "nowy-serwer", "--wyjscie", str(self.nowe)],
                               capture_output=True, text=True, timeout=180, check=False)
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        self.assertTrue(self.logi_nowe.is_dir())

    def test_odinstalowanie_z_katalogiem_usuwa_tez_dziennik_akcji_poza_programem(self) -> None:
        self.zainstaluj(self.nowe)
        wynik = self.instalator("--odinstaluj", "--z-katalogiem", "--wyjscie", str(self.nowe))
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        self.assertFalse(self.nowe.exists())
        self.assertFalse(self.logi_nowe.parent.exists())


class TestNazwyPlikuUstawien(PrzypadekZKatalogiem):
    """Żywe ustawienia nazywają się `settings.json` (to, co czyta usługa); dawna nazwa `ustawienia.json` służy tylko do przemianowania istniejącej instalacji."""

    def instalator(self, *dodatkowe: str) -> subprocess.CompletedProcess:
        korzen = self.katalog / "korzen"
        return subprocess.run(
            [str(APLIKACJA / "danaco-diagnostic-install"), "--korzen", str(korzen), "--serwer", "nowy-serwer", "--wyjscie", str(korzen / "wyjscie"), "--wersja", "probna", *dodatkowe],
            capture_output=True, text=True, timeout=180, check=False,
        )

    def katalog_sekretow(self) -> Path:
        return next((self.katalog / "korzen").rglob("secrets/danaco-diagnostic"))

    def test_nowa_instalacja_zaklada_tylko_settings_json_z_prawami_0600(self) -> None:
        wynik = self.instalator()
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        sekrety = self.katalog_sekretow()
        self.assertTrue((sekrety / "settings.json").is_file())
        self.assertFalse((sekrety / "ustawienia.json").exists())
        self.assertEqual(oct((sekrety / "settings.json").stat().st_mode & 0o777), "0o600")

    def test_instalacja_sprzed_zmiany_nazwy_dostaje_settings_json_z_ta_sama_trescia_a_dawny_plik_zostaje(self) -> None:
        self.assertEqual(self.instalator().returncode, 0)
        sekrety = self.katalog_sekretow()
        dane = json.loads((sekrety / "settings.json").read_text(encoding="utf-8"))
        dane["port"] = 19123
        (sekrety / "settings.json").unlink()
        (sekrety / "ustawienia.json").write_text(json.dumps(dane), encoding="utf-8")
        (sekrety / "ustawienia.json").chmod(0o600)
        wynik = self.instalator()
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        self.assertIn("Ustawienia przemianowane", wynik.stdout)
        zywe = json.loads((sekrety / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(zywe["port"], 19123, "treść żywych ustawień przechodzi bez zmian, a nie wraca do wartości startowych")
        self.assertEqual(oct((sekrety / "settings.json").stat().st_mode & 0o777), "0o600")
        self.assertTrue((sekrety / "ustawienia.json").is_file(), "instalator nie kasuje dawnego pliku")
        self.assertEqual(json.loads((sekrety / "ustawienia.json").read_text(encoding="utf-8"))["port"], 19123)

    def test_istniejacy_settings_json_wygrywa_z_dawnym_plikiem_i_nie_jest_nadpisywany(self) -> None:
        self.assertEqual(self.instalator().returncode, 0)
        sekrety = self.katalog_sekretow()
        zywe = json.loads((sekrety / "settings.json").read_text(encoding="utf-8"))
        zywe["port"] = 19124
        (sekrety / "settings.json").write_text(json.dumps(zywe), encoding="utf-8")
        (sekrety / "ustawienia.json").write_text(json.dumps({**zywe, "port": 1}), encoding="utf-8")
        wynik = self.instalator()
        self.assertEqual(wynik.returncode, 0, wynik.stdout + wynik.stderr)
        self.assertNotIn("przemianowane", wynik.stdout)
        self.assertEqual(json.loads((sekrety / "settings.json").read_text(encoding="utf-8"))["port"], 19124)

    def wynik_polecenia_zdalnego(self, katalog_ustawien: Path) -> str:
        """Polecenie `ZDALNE_WYJSCIE` z instalatora, uruchomione tu na serwerze bez katalogu usług, z katalogiem ustawień w katalogu testu i bez sudo."""
        tekst = (APLIKACJA / "danaco-diagnostic-install").read_text(encoding="utf-8")
        blok = re.search(r"^ZDALNE_WYJSCIE=.*?fi'$", tekst, re.S | re.M)
        self.assertIsNotNone(blok)
        polecenie = blok.group(0).replace("/etc/danaco/danaco-diagnostic", str(katalog_ustawien)).replace("sudo -n /usr/bin/python3", "/usr/bin/python3")
        polecenie = polecenie.replace("k=/$(hostname -s);", "k=/serwer-bez-katalogu-uslug;")
        wynik = subprocess.run(["bash", "-c", polecenie + '\nbash -c "$ZDALNE_WYJSCIE"'], capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(wynik.returncode, 0, wynik.stderr)
        return wynik.stdout.strip()

    def test_wdrozenie_zdalne_czyta_wyjscie_z_settings_json_a_dawna_nazwa_jest_awaryjna(self) -> None:
        katalog = self.katalog / "etc"
        katalog.mkdir()
        self.assertEqual(self.wynik_polecenia_zdalnego(katalog), "/danaco-services/danaco-diagnostic", "bez żadnego pliku obowiązuje domyślne wyjście")
        (katalog / "ustawienia.json").write_text(json.dumps({"wyjscie": "/dawne/wyjscie"}), encoding="utf-8")
        self.assertEqual(self.wynik_polecenia_zdalnego(katalog), "/dawne/wyjscie")
        (katalog / "settings.json").write_text(json.dumps({"wyjscie": "/nowe/wyjscie"}), encoding="utf-8")
        self.assertEqual(self.wynik_polecenia_zdalnego(katalog), "/nowe/wyjscie", "settings.json ma pierwszeństwo przed dawną nazwą")


class TestPlikowStartowychUkladu(unittest.TestCase):
    def pliki(self) -> dict[str, dict]:
        katalog = APLIKACJA.parent / "diagnostic-config"
        return {p.stem.removeprefix("settings-"): json.loads(p.read_text(encoding="utf-8")) for p in katalog.glob("settings-*.json")}

    def test_serwery_danaco_maja_program_w_katalogu_uslug_a_dziennik_akcji_w_katalogu_dziennikow(self) -> None:
        for serwer in ("danaco-nexus",):
            with self.subTest(serwer=serwer):
                dane = self.pliki()[serwer]
                self.assertEqual(dane["wyjscie"], f"/{serwer}/danaco-services/danaco-diagnostic")
                self.assertEqual(dane["katalog_logow"], f"/{serwer}/danaco-services/logs/danaco-diagnostic/production")

    def test_zaden_plik_startowy_nie_wskazuje_dawnego_katalogu_glownego_serwera(self) -> None:
        for serwer, dane in self.pliki().items():
            with self.subTest(serwer=serwer):
                self.assertNotRegex(dane["wyjscie"], r"^/danaco-(nexus|server|system|web|data)/danaco-diagnostic$")
                self.assertTrue(dane["wyjscie"].endswith("/danaco-services/danaco-diagnostic"), dane["wyjscie"])


if __name__ == "__main__":
    unittest.main()
