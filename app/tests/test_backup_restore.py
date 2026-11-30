# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import hashlib
import json
import os
import re
from pathlib import Path
from unittest import mock

from danaco_diagnostic import backup_restore as br
from danaco_diagnostic import copying, backup_points
from danaco_diagnostic.backup_restore import Env, Source
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.backup_points import Miejsca

from .base import ustawienia_probne
from .test_copying import PodstawaKopiowania
from .test_backup_points import ID_INNEGO, ID_PUNKTU, ID_SESJI_KOPII, ID_USZKODZONEGO, NAGLOWEK_SESJI, PodstawaPunktow

DAY = 86400
T0 = 1_792_000_000  # 2026-10-14T..Z, stały punkt odniesienia
INFO_SESJI = """Backup session
   ID: {{{sesja}}}
   Job name: vspc-tenant-14d_retention
   OIB ID: {{{oib}}}
   State: Success
   Progress details:
      Processed: {przetworzone}
      Transferred: {przeslane}
"""


class PodstawaKopii(PodstawaKopiowania):
    """Katalog testowy z kopiami plikowymi (dwa dni, dwa pliki na dzień) i środowiskiem operacji bez agenta Veeam."""

    def setUp(self) -> None:
        super().setUp()
        self.ustawienia = ustawienia_probne(self.katalog, kosz=str(self.kosz))
        self.kopie = self.katalog / "kopie"
        self.kopie.mkdir()
        self.zywy = self.katalog / "zywy"
        self.zywy.mkdir()
        self.zapisz("dane-Mon.dump", b"PGDMP\x00dane poniedzialek", 0)
        self.zapisz("config-Mon.php", b"<?php\n$a = 1;\n$b = 2;\n", 0)
        self.zapisz("dane-Tue.dump", b"PGDMP\x00dane wtorek", DAY)
        self.zapisz("config-Tue.php", b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n", DAY)
        self.zrodlo_kopii = Source("test-baza", "Baza testowa", str(self.kopie), "Zrzut do prób.", "pg_dump", "7 dni", "danaco-test-backup.timer",
                                   counterparts=((r"config-.*\.php", str(self.zywy / "config.php")),))

    def zapisz(self, nazwa: str, tresc: bytes, przesuniecie: int) -> Path:
        sciezka = self.kopie / nazwa
        sciezka.write_bytes(tresc)
        os.utime(sciezka, (T0 + przesuniecie, T0 + przesuniecie))
        return sciezka

    def env(self, **nadpisania) -> Env:
        dane = dict(settings=self.ustawienia, sources=(self.zrodlo_kopii,), veeam=None, places=Miejsca.z_ustawien(self.ustawienia), trash=self.z_koszem,
                    trash_roots=self.korzenie, restore_dir=self.katalog / "przywrocone", now=lambda: float(T0 + 3 * DAY))
        dane.update(nadpisania)
        return Env(**dane)

    def punkty(self, **nadpisania) -> list[dict]:
        return br.op_points(self.env(**nadpisania), {})["points"]

    def id_punktu(self, dzien: str) -> str:
        return next(p["id"] for p in self.punkty() if any(dzien in n for n in p["names"]))


class TestZrodlaIPunkty(PodstawaKopii):
    def test_pliki_z_jednego_przebiegu_tworza_jeden_punkt_od_najnowszego(self) -> None:
        punkty = self.punkty()
        self.assertEqual(len(punkty), 2)
        wtorek, poniedzialek = punkty
        self.assertGreater(wtorek["created"], poniedzialek["created"])
        self.assertEqual(wtorek["names"], ["config-Tue.php", "dane-Tue.dump"])
        self.assertEqual(wtorek["size_bytes"], len(b"PGDMP\x00dane wtorek") + len(b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n"))
        self.assertEqual((wtorek["kind"], wtorek["files"], wtorek["source"]), ("files", 2, "test-baza"))
        self.assertEqual(wtorek["content"], "2 pliki: config-Tue.php, dane-Tue.dump")
        self.assertRegex(wtorek["id"], r"^test-baza:\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_pliki_robocze_i_opis_katalogu_nie_sa_kopia(self) -> None:
        for nazwa in ("README.md", ".ukryty", "dane-Wed.dump.tworzenie", "x.partial"):
            self.zapisz(nazwa, b"x", 2 * DAY)
        self.assertEqual(len(self.punkty()), 2)

    def test_podkatalog_jest_osobnym_punktem_z_liczba_plikow(self) -> None:
        (self.kopie / "2026-10-13" / "baza").mkdir(parents=True)
        (self.kopie / "2026-10-13" / "baza" / "a.sql").write_text("select 1;\n")
        (self.kopie / "2026-10-13" / "b.txt").write_text("b\n")
        punkt = next(p for p in self.punkty() if p["kind"] == "directory")
        self.assertEqual((punkt["files"], punkt["id"].split(":", 1)[1]), (2, "d:2026-10-13"))
        self.assertIn("2 pliki", punkt["content"])

    def test_zrodla_maja_podsumowanie_i_opis_zadania(self) -> None:
        wynik = br.op_sources(self.env(), {})
        zrodlo = wynik["sources"][0]
        self.assertEqual((zrodlo["id"], zrodlo["points"], zrodlo["timer"], zrodlo["kind"]), ("test-baza", 2, "danaco-test-backup.timer", "files"))
        self.assertEqual(zrodlo["latest"], self.punkty()[0]["created"])
        self.assertEqual(wynik["restore_directory"], str(self.katalog / "przywrocone"))

    def test_zrodlo_bez_katalogu_to_blad_w_zrodle_a_nie_w_calosci(self) -> None:
        brak = Source("brak", "Brak", str(self.katalog / "nie-ma"), "x", "x", "x")
        wynik = br.op_sources(self.env(sources=(self.zrodlo_kopii, brak)), {})
        self.assertEqual([z["error"] is not None for z in wynik["sources"]], [False, True])
        self.assertEqual(br.op_points(self.env(sources=(self.zrodlo_kopii, brak)), {})["errors"][0]["source"], "brak")

    def test_punkty_jednego_zrodla_i_nieznane_zrodlo(self) -> None:
        self.assertEqual(len(br.op_points(self.env(), {"source": "test-baza"})["points"]), 2)
        self.assertEqual(self.kod(br.op_points, self.env(), {"source": "inne"}), "zrodlo-nieznane")

    def test_env_z_ustawien_pomija_zrodla_bez_katalogu(self) -> None:
        brak = Source("brak", "Brak", str(self.katalog / "nie-ma"), "x", "x", "x")
        with mock.patch.object(br.shutil, "which", return_value=None):
            env = Env.from_settings(self.ustawienia, self.z_koszem, (self.zrodlo_kopii, brak))
        self.assertEqual([s.id for s in env.sources], ["test-baza"])
        self.assertIsNone(env.veeam)


class TestPrzegladanie(PodstawaKopii):
    def test_korzen_punktu_plikowego_pokazuje_tylko_jego_pliki(self) -> None:
        wynik = br.op_tree(self.env(), {"point": self.id_punktu("Tue"), "path": "/"})
        self.assertEqual([e["name"] for e in wynik["entries"]], ["config-Tue.php", "dane-Tue.dump"])
        self.assertEqual(wynik["entries"][0]["path"], "/config-Tue.php")
        self.assertEqual((wynik["total"], wynik["truncated"]), (2, False))

    def test_drzewo_podkatalogu_ma_katalogi_przed_plikami(self) -> None:
        (self.kopie / "d1" / "podkatalog").mkdir(parents=True)
        (self.kopie / "d1" / "a.txt").write_text("a")
        (self.kopie / "d1" / "podkatalog" / "b.txt").write_text("bb")
        os.symlink("a.txt", self.kopie / "d1" / "link")
        punkt = "test-baza:d:d1"
        glowny = br.op_tree(self.env(), {"point": punkt, "path": "/"})
        self.assertEqual([(e["name"], e["type"]) for e in glowny["entries"]], [("podkatalog", "directory"), ("a.txt", "file"), ("link", "link")])
        self.assertEqual(glowny["entries"][2]["target"], "a.txt")
        glebiej = br.op_tree(self.env(), {"point": punkt, "path": "/podkatalog"})
        self.assertEqual([(e["name"], e["path"], e["size_bytes"]) for e in glebiej["entries"]], [("b.txt", "/podkatalog/b.txt", 2)])

    def test_sciezki_wychodzace_poza_punkt_sa_odrzucane(self) -> None:
        (self.kopie / "d1").mkdir()
        (self.zywy / "sekret.txt").write_text("sekret")
        os.symlink(str(self.zywy), self.kopie / "d1" / "wyjscie")
        for sciezka in ("/../zywy", "/a/../../zywy", "wzgledna", "/a\nb"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(self.kod(br.op_tree, self.env(), {"point": "test-baza:d:d1", "path": sciezka}), "sciezka-niepoprawna")
        self.assertEqual(self.kod(br.op_tree, self.env(), {"point": "test-baza:d:d1", "path": "/wyjscie"}), "poza-punktem")
        self.assertEqual(self.kod(br.op_preview, self.env(), {"point": "test-baza:d:d1", "path": "/wyjscie/sekret.txt"}), "poza-punktem")

    def test_plik_spoza_punktu_nie_jest_widoczny(self) -> None:
        self.assertEqual(self.kod(br.op_preview, self.env(), {"point": self.id_punktu("Tue"), "path": "/dane-Mon.dump"}), "nie-ma")

    def test_nieznany_i_niepoprawny_punkt(self) -> None:
        self.assertEqual(self.kod(br.op_tree, self.env(), {"point": "test-baza:2020-01-01T00:00:00Z"}), "nie-ma-punktu")
        self.assertEqual(self.kod(br.op_tree, self.env(), {"point": "nieznane:x"}), "zrodlo-nieznane")
        for punkt in (None, "bez-dwukropka", 5, "test-baza:../../etc"):
            with self.subTest(punkt=punkt):
                self.assertIn(self.kod(br.op_tree, self.env(), {"point": punkt}), ("dane-niepoprawne", "nie-ma-punktu"))

    def test_podglad_pliku_tekstowego_z_suma_i_rodzajem(self) -> None:
        wynik = br.op_preview(self.env(), {"point": self.id_punktu("Tue"), "path": "/config-Tue.php"})
        self.assertEqual((wynik["binary"], wynik["content"], wynik["format"]), (False, "<?php\n$a = 1;\n$b = 3;\n$c = 4;\n", "plik PHP"))
        self.assertEqual(wynik["sha256"], hashlib.sha256(b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n").hexdigest())

    def test_podglad_ukrywa_wartosci_hasel_i_sekretow(self) -> None:
        self.zapisz("sekrety-Tue.php", b"<?php\n$CONFIG = [\n  'dbname' => 'baza',\n  'dbpassword' => 'tajne-haslo-123',\n  'passwordsalt' => 'sol',\n  \"secret\" => \"x\",\n  'DB_TOKEN=abc',\n];\nAPI_KEY=klucz-456\n", DAY)
        wynik = br.op_preview(self.env(), {"point": self.id_punktu("Tue"), "path": "/sekrety-Tue.php"})
        self.assertNotIn("tajne-haslo-123", wynik["content"])
        self.assertNotIn("klucz-456", wynik["content"])
        self.assertIn("'dbname' => 'baza',", wynik["content"])
        self.assertIn("'dbpassword' => " + br.MASK + ",", wynik["content"])
        self.assertIn("API_KEY=" + br.MASK, wynik["content"])
        self.assertEqual(wynik["masked"], 5)

    def test_podglad_pliku_binarnego_nie_zwraca_tresci(self) -> None:
        wynik = br.op_preview(self.env(), {"point": self.id_punktu("Tue"), "path": "/dane-Tue.dump"})
        self.assertEqual((wynik["binary"], wynik["content"]), (True, None))
        self.assertIn("pg_restore", wynik["format"])
        self.assertEqual(wynik["size_bytes"], len(b"PGDMP\x00dane wtorek"))

    def test_podglad_obcina_duzy_plik_na_granicy_znaku(self) -> None:
        self.zapisz("duzy-Tue.txt", ("zażółć\n" * 100_000).encode("utf-8"), DAY)
        wynik = br.op_preview(self.env(), {"point": self.id_punktu("Tue"), "path": "/duzy-Tue.txt"})
        self.assertTrue(wynik["truncated"])
        self.assertFalse(wynik["binary"])
        self.assertLessEqual(len(wynik["content"].encode("utf-8")), br.MAX_PREVIEW_B)

    def test_podglad_katalogu_to_odmowa(self) -> None:
        (self.kopie / "d1").mkdir()
        self.assertEqual(self.kod(br.op_preview, self.env(), {"point": "test-baza:d:d1", "path": "/"}), "sciezka-niepoprawna")


class TestPorownanie(PodstawaKopii):
    def test_roznica_miedzy_kopia_a_obecnym_plikiem(self) -> None:
        (self.zywy / "config.php").write_text("<?php\n$a = 1;\n$b = 9;\n", encoding="utf-8")
        wynik = br.op_compare(self.env(), {"point": self.id_punktu("Tue"), "path": "/config-Tue.php"})
        self.assertEqual((wynik["differs"], wynik["target"], wynik["added"], wynik["removed"]), (True, str(self.zywy / "config.php"), 1, 2))
        self.assertIn("-$b = 3;", wynik["diff"])
        self.assertIn("+$b = 9;", wynik["diff"])
        self.assertNotEqual(wynik["sha256_copy"], wynik["sha256_target"])

    def test_roznica_nie_pokazuje_wartosci_sekretow_ale_pokazuje_zmiane(self) -> None:
        self.zapisz("sekret-Tue.php", b"<?php\n'dbpassword' => 'stare-haslo',\n'a' => 1,\n", DAY)
        (self.zywy / "config.php").write_text("<?php\n'dbpassword' => 'nowe-haslo',\n'a' => 2,\n", encoding="utf-8")
        wynik = br.op_compare(self.env(), {"point": self.id_punktu("Tue"), "path": "/sekret-Tue.php", "target": str(self.zywy / "config.php")})
        self.assertTrue(wynik["differs"])
        self.assertNotIn("stare-haslo", wynik["diff"])
        self.assertNotIn("nowe-haslo", wynik["diff"])
        self.assertIn("-'dbpassword' => " + br.MASK + ",", wynik["diff"])
        self.assertIn("+'dbpassword' => " + br.MASK + ",", wynik["diff"])
        self.assertIn("-'a' => 1,", wynik["diff"])
        self.assertEqual((wynik["added"], wynik["removed"], wynik["masked"]), (2, 2, 2))

    def test_taki_sam_plik_nie_rozni_sie(self) -> None:
        (self.zywy / "config.php").write_bytes(b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n")
        wynik = br.op_compare(self.env(), {"point": self.id_punktu("Tue"), "path": "/config-Tue.php"})
        self.assertEqual((wynik["differs"], wynik["diff"]), (False, ""))

    def test_brak_obecnego_pliku_to_rozni_sie_bez_roznicy_wierszy(self) -> None:
        wynik = br.op_compare(self.env(), {"point": self.id_punktu("Tue"), "path": "/config-Tue.php"})
        self.assertEqual((wynik["target_exists"], wynik["differs"]), (False, True))

    def test_kopia_bez_odpowiednika_wymaga_wskazania_celu(self) -> None:
        self.assertEqual(self.kod(br.op_compare, self.env(), {"point": self.id_punktu("Tue"), "path": "/dane-Tue.dump"}), "brak-celu")
        (self.zywy / "inny.dump").write_bytes(b"PGDMP\x00dane wtorek")
        wynik = br.op_compare(self.env(), {"point": self.id_punktu("Tue"), "path": "/dane-Tue.dump", "target": str(self.zywy / "inny.dump")})
        self.assertEqual((wynik["binary"], wynik["differs"]), (True, False))
        (self.zywy / "inny.dump").write_bytes(b"PGDMP\x00cos innego")
        self.assertTrue(br.op_compare(self.env(), {"point": self.id_punktu("Tue"), "path": "/dane-Tue.dump", "target": str(self.zywy / "inny.dump")})["differs"])


class TestWyszukiwanie(PodstawaKopii):
    def test_nazwa_jest_szukana_we_wszystkich_kopiach_od_najnowszej(self) -> None:
        wynik = br.op_search(self.env(), {"pattern": "config"})
        self.assertEqual([(r["path"], r["created"][:10] == self.punkty()[i]["created"][:10]) for i, r in enumerate(wynik["results"])], [("/config-Tue.php", True), ("/config-Mon.php", True)])
        self.assertEqual((wynik["scanned_points"], wynik["truncated"], wynik["skipped"]), (2, False, []))
        self.assertEqual({r["point"] for r in wynik["results"]}, {p["id"] for p in self.punkty()})

    def test_wzor_z_gwiazdka_i_wielkosc_liter(self) -> None:
        self.assertEqual([r["path"] for r in br.op_search(self.env(), {"pattern": "DANE-*.DUMP"})["results"]], ["/dane-Tue.dump", "/dane-Mon.dump"])

    def test_szukanie_w_podkatalogach_punktu_katalogowego(self) -> None:
        (self.kopie / "d1" / "glebiej").mkdir(parents=True)
        (self.kopie / "d1" / "glebiej" / "sekret-notatki.txt").write_text("x")
        wynik = br.op_search(self.env(), {"pattern": "notatki", "source": "test-baza"})
        self.assertEqual([(r["path"], r["point"]) for r in wynik["results"]], [("/glebiej/sekret-notatki.txt", "test-baza:d:d1")])

    def test_zbyt_krotki_wzor_i_nieznane_pola(self) -> None:
        for wzor in ("a", " ", None, 3):
            with self.subTest(wzor=wzor):
                self.assertEqual(self.kod(br.op_search, self.env(), {"pattern": wzor}), "dane-niepoprawne")

    def test_limit_wynikow_obcina_i_zglasza_to(self) -> None:
        for numer in range(8):
            self.zapisz(f"seria-{numer}.txt", b"x", 2 * DAY + numer)
        with mock.patch.object(br, "MAX_SEARCH_RESULTS", 3):
            wynik = br.op_search(self.env(), {"pattern": "seria"})
        self.assertEqual((len(wynik["results"]), wynik["truncated"]), (3, True))


class TestPlanIPrzywracanie(PodstawaKopii):
    def plan(self, sciezki, tryb="obok", **reszta) -> dict:
        return br.op_restore_plan(self.env(), {"point": self.id_punktu("Tue"), "paths": sciezki, "mode": tryb, **reszta})

    def przywroc(self, sciezki, tryb="obok", **reszta) -> dict:
        return br.op_restore(self.env(), {"point": self.id_punktu("Tue"), "paths": sciezki, "mode": tryb, **reszta})

    def test_plan_obok_domyslnie_do_katalogu_przywracania_z_data_kopii(self) -> None:
        plan = self.plan(["/dane-Tue.dump"])
        element = plan["items"][0]
        data = self.punkty()[0]["created"][:10]
        self.assertEqual(element["target"], str(self.katalog / "przywrocone" / "test-baza" / f"dane-Tue.dump{br.RESTORE_SUFFIX}{data}"))
        self.assertEqual((element["replace"], element["creates_directory"], element["existing"], plan["total_bytes"]), (False, True, None, len(b"PGDMP\x00dane wtorek")))
        self.assertFalse(plan["needs_password"])
        self.assertFalse((self.katalog / "przywrocone").exists(), "plan niczego nie tworzy")

    def test_przywrocenie_obok_kopiuje_plik_i_sprawdza_sume(self) -> None:
        wynik = self.przywroc(["/config-Tue.php", "/dane-Tue.dump"])
        self.assertEqual(wynik["status"], "przywrocono")
        for r in wynik["results"]:
            self.assertEqual((r["status"], r["checksum"]["match"], r["replaced"]), ("przywrocono", True, False))
            self.assertEqual(r["checksum"]["sha256_source"], r["checksum"]["sha256_copy"])
        cel = Path(wynik["results"][0]["target"])
        self.assertEqual(cel.read_bytes(), b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n")
        self.assertEqual(cel.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.kopie / "config-Tue.php").read_bytes(), b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n", "kopia pozostaje nietknięta")
        self.assertEqual(sorted(p.name for p in self.kopie.iterdir()), ["config-Mon.php", "config-Tue.php", "dane-Mon.dump", "dane-Tue.dump"])

    def test_obok_w_wybranym_katalogu_i_kolizja_nazwy_daje_nowa_nazwe(self) -> None:
        cel = self.katalog / "cel"
        pierwszy = self.przywroc(["/config-Tue.php"], directory=str(cel))["results"][0]["target"]
        drugi = self.przywroc(["/config-Tue.php"], directory=str(cel))["results"][0]["target"]
        self.assertNotEqual(pierwszy, drugi)
        self.assertEqual(Path(pierwszy).parent, cel)
        self.assertRegex(Path(drugi).name, rf"^config-Tue\.php{re.escape(br.RESTORE_SUFFIX)}\d{{4}}-\d\d-\d\d-2$")
        self.assertEqual(Path(pierwszy).read_bytes(), Path(drugi).read_bytes())

    def test_katalog_z_dowiazaniem_jest_przywracany_z_sumami_calego_drzewa(self) -> None:
        (self.kopie / "d1" / "gleb").mkdir(parents=True)
        (self.kopie / "d1" / "gleb" / "a.txt").write_text("a")
        (self.kopie / "d1" / "b.txt").write_text("bbb")
        os.symlink("b.txt", self.kopie / "d1" / "link")
        wynik = br.op_restore(self.env(), {"point": "test-baza:d:d1", "paths": ["/gleb", "/b.txt", "/link"], "mode": "obok", "directory": str(self.katalog / "cel")})
        self.assertEqual([r["status"] for r in wynik["results"]], ["przywrocono"] * 3)
        katalog = Path(wynik["results"][0]["target"])
        self.assertEqual((katalog / "a.txt").read_text(), "a")
        self.assertEqual(wynik["results"][0]["checksum"]["files"], 1)
        self.assertTrue(os.path.islink(wynik["results"][2]["target"]))
        self.assertEqual(os.readlink(wynik["results"][2]["target"]), "b.txt")

    def test_na_miejsce_wysyla_obecny_wpis_do_kosza_i_przywraca_wersje_z_kopii(self) -> None:
        (self.zywy / "config.php").write_text("zmieniony", encoding="utf-8")
        plan = self.plan(["/config-Tue.php"], "na-miejsce")
        element = plan["items"][0]
        self.assertEqual((element["target"], element["replace"], element["to_trash"], element["existing"]["type"]), (str(self.zywy / "config.php"), True, True, "file"))
        wynik = self.przywroc(["/config-Tue.php"], "na-miejsce")
        self.assertEqual((wynik["status"], wynik["results"][0]["replaced"]), ("przywrocono", True))
        self.assertEqual((self.zywy / "config.php").read_bytes(), b"<?php\n$a = 1;\n$b = 3;\n$c = 4;\n")
        self.assertEqual([p.read_text() for p in self.kosz.iterdir()], ["zmieniony"])

    def test_na_miejsce_bez_kosza_nie_zastepuje(self) -> None:
        (self.zywy / "config.php").write_text("zmieniony", encoding="utf-8")
        env = self.env(trash=self.bez_kosza)
        with self.assertRaises(BladPliku) as kontekst:
            br.op_restore(env, {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "na-miejsce"})
        self.assertEqual(kontekst.exception.kod, "bez-kosza")
        self.assertEqual((self.zywy / "config.php").read_text(), "zmieniony")

    def test_na_miejsce_bez_odpowiednika_to_brak_celu_a_wskazanie_celu_dziala(self) -> None:
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/dane-Tue.dump"], "mode": "na-miejsce"}), "brak-celu")
        cel = str(self.zywy / "wskazany.dump")
        wynik = self.przywroc(["/dane-Tue.dump"], "na-miejsce", targets={"/dane-Tue.dump": cel})
        self.assertEqual((wynik["status"], wynik["results"][0]["target"]), ("przywrocono", cel))
        self.assertEqual(Path(cel).read_bytes(), b"PGDMP\x00dane wtorek")

    def test_na_miejsce_z_katalogiem_docelowym_to_odmowa(self) -> None:
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "na-miejsce", "directory": str(self.zywy)}), "dane-niepoprawne")

    def test_katalog_kopii_i_punkt_sa_tylko_do_odczytu(self) -> None:
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "obok", "directory": str(self.kopie)}), "kopia-tylko-odczyt")
        (self.kopie / "d1").mkdir()
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "obok", "directory": str(self.kopie / "d1")}), "kopia-tylko-odczyt")

    def test_nieistniejacy_wskazany_katalog_to_odmowa_a_domyslny_jest_tworzony(self) -> None:
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "obok", "directory": str(self.katalog / "brak")}), "nie-ma")
        self.assertEqual(self.przywroc(["/config-Tue.php"])["status"], "przywrocono")
        self.assertTrue((self.katalog / "przywrocone" / "test-baza").is_dir())

    def test_dwa_wpisy_w_to_samo_miejsce_sa_odrzucone(self) -> None:
        (self.kopie / "d1" / "a").mkdir(parents=True)
        (self.kopie / "d1" / "b").mkdir()
        (self.kopie / "d1" / "a" / "x.txt").write_text("1")
        (self.kopie / "d1" / "b" / "x.txt").write_text("2")
        parametry = {"point": "test-baza:d:d1", "paths": ["/a/x.txt", "/b/x.txt"], "mode": "obok", "directory": str(self.katalog / "cel")}
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), parametry), "dane-niepoprawne")

    def test_za_duzo_pozycji(self) -> None:
        paths = [f"/p{i}" for i in range(br.MAX_ITEMS + 1)]
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": paths, "mode": "obok"}), "limit-wpisow")

    def test_pusta_lista_zly_tryb_i_cala_kopia(self) -> None:
        for parametry in ({"paths": []}, {"paths": "x"}, {"paths": ["/config-Tue.php"], "mode": "wszedzie"}, {"paths": [5]}, {}):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), **parametry}), "dane-niepoprawne")
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/"], "mode": "obok"}), "sciezka-niepoprawna")

    def test_niezgodna_suma_to_blad_pozycji_a_kopia_zostaje_do_obejrzenia(self) -> None:
        prawdziwe = copying.kopiuj

        def psuje(zadanie, zasady, korzenie):
            wynik = prawdziwe(zadanie, zasady, korzenie)
            Path(wynik["cel"]).write_bytes(b"inna tresc")
            return wynik

        with mock.patch.object(copying, "kopiuj", side_effect=psuje):
            wynik = self.przywroc(["/config-Tue.php"])
        self.assertEqual((wynik["status"], wynik["results"][0]["status"]), ("blad", "suma-niezgodna"))
        self.assertFalse(wynik["results"][0]["checksum"]["match"])
        self.assertTrue(Path(wynik["results"][0]["target"]).exists())

    def test_blad_jednej_pozycji_nie_przerywa_pozostalych(self) -> None:
        prawdziwe = copying.kopiuj

        def zawodzi_na_pierwszej(zadanie, zasady, korzenie):
            if zadanie["sciezka"].endswith("config-Tue.php"):
                raise BladPliku("brak-miejsca", "Brak miejsca.")
            return prawdziwe(zadanie, zasady, korzenie)

        with mock.patch.object(copying, "kopiuj", side_effect=zawodzi_na_pierwszej):
            wynik = self.przywroc(["/config-Tue.php", "/dane-Tue.dump"])
        self.assertEqual((wynik["status"], [r["status"] for r in wynik["results"]], wynik["results"][0]["code"]), ("czesciowo", ["blad", "przywrocono"], "brak-miejsca"))

    def test_brak_wolnego_miejsca_w_planie(self) -> None:
        with mock.patch.object(br.shutil, "disk_usage", return_value=mock.Mock(free=10)):
            self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "obok"}), "brak-miejsca")

    def test_plik_krytyczny_na_miejscu_wymaga_hasla(self) -> None:
        etc = self.katalog / "etc"
        etc.mkdir()
        (etc / "fstab").write_text("stary")
        with mock.patch.object(backup_points, "rodzaj_krytyczny", return_value="fstab"):
            plan = br.op_restore_plan(self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "na-miejsce", "targets": {"/config-Tue.php": str(etc / "fstab")}})
        self.assertTrue(plan["needs_password"])
        self.assertEqual(plan["items"][0]["critical"], "fstab")

    def test_odciski_pliku_katalogu_i_dowiazania(self) -> None:
        (self.zywy / "d" / "g").mkdir(parents=True)
        (self.zywy / "d" / "a.txt").write_text("a")
        (self.zywy / "d" / "g" / "b.txt").write_text("bb")
        odcisk = br.tree_fingerprint(str(self.zywy / "d"))
        self.assertEqual((odcisk["files"], odcisk["bytes"]), (2, 3))
        (self.zywy / "d" / "g" / "b.txt").write_text("bc")
        self.assertNotEqual(br.tree_fingerprint(str(self.zywy / "d"))["sha256"], odcisk["sha256"])
        self.assertEqual(br.tree_fingerprint(str(self.zywy / "d" / "a.txt"))["sha256"], hashlib.sha256(b"a").hexdigest())
        os.symlink("a.txt", self.zywy / "d" / "link")
        self.assertEqual(br.tree_fingerprint(str(self.zywy / "d" / "link"))["files"], 0)

    def test_limit_czasu_weryfikacji_to_niezweryfikowano(self) -> None:
        with mock.patch.object(br, "tree_fingerprint", side_effect=BladPliku("limit-czasu", "Za długo.")):
            wynik = self.przywroc(["/config-Tue.php"])
        self.assertEqual((wynik["status"], wynik["results"][0]["status"]), ("blad", "niezweryfikowano"))


class TestWykonawcaIHistoria(PodstawaKopii):
    def test_wykonawca_obsluguje_tylko_swoje_operacje(self) -> None:
        dalej = mock.Mock(return_value={"inne": True})
        wykonaj = br.wykonawca(dalej, self.ustawienia)
        self.assertEqual(wykonaj("lista", {"sciezka": "/"}, self.z_koszem, None, None), {"inne": True})
        dalej.assert_called_once()
        with mock.patch.object(br, "DEFAULT_SOURCES", (self.zrodlo_kopii,)), mock.patch.object(br.shutil, "which", return_value=None):
            wynik = wykonaj("kopie-punkty", {}, self.z_koszem, None, None)
        self.assertEqual(len(wynik["points"]), 2)
        dalej.assert_called_once()
        with self.assertRaises(BladPliku):
            wykonaj("kopie-punkty", "zle", self.z_koszem, None, None)

    def test_wynik_jest_serializowalny_do_json(self) -> None:
        json.dumps(br.op_points(self.env(), {}))
        json.dumps(br.op_restore_plan(self.env(), {"point": self.id_punktu("Tue"), "paths": ["/config-Tue.php"], "mode": "obok"}))

    def test_historia_zawiera_tylko_wykonania_przywracania_dla_serwera(self) -> None:
        akcje = [
            {"akcja": "przywroc-z-kopii", "serwer": "danaco-nexus", "zdarzenie": "przygotuj", "czas": "t0", "wynik": "ok"},
            {"akcja": "przywroc-z-kopii", "serwer": "danaco-nexus", "zdarzenie": "wykonanie", "czas": "t1", "wynik": "ok", "komunikat": "Przywrócono 1 wpis.",
             "cel": {"point": "p:1", "paths": ["/a", "/b"], "mode": "obok"}},
            {"akcja": "przywroc-z-kopii", "serwer": "danaco-server", "zdarzenie": "wykonanie", "czas": "t2", "wynik": "ok"},
            {"akcja": "uruchom-zadanie-teraz", "serwer": "danaco-nexus", "zdarzenie": "wykonanie", "czas": "t3", "wynik": "ok"},
            {"akcja": "przywroc-z-kopii", "serwer": "danaco-nexus", "zdarzenie": "wykonanie", "czas": "t4", "wynik": "odmowa:blad-wykonania", "komunikat": "x", "cel": "zle"},
        ]
        wpisy = br.history_entries(akcje, "danaco-nexus")
        self.assertEqual([(w["time"], w["result"], w["count"]) for w in wpisy], [("t1", "ok", 2), ("t4", "odmowa:blad-wykonania", 0)])
        self.assertEqual((wpisy[0]["point"], wpisy[0]["mode"], wpisy[0]["paths"]), ("p:1", "obok", ["/a", "/b"]))
        self.assertEqual(len(br.history_entries(akcje, "danaco-nexus", limit=1)), 1)

    def test_kazdy_kod_odmowy_modulu_ma_status_http(self) -> None:
        from danaco_diagnostic import server as modul_serwera
        with open(br.__file__, encoding="utf-8") as plik:
            zrodlo = plik.read()
        kody = set(re.findall(r'BladPliku\("([a-z-]+)"', zrodlo))
        self.assertEqual(sorted(k for k in kody if k not in modul_serwera.STATUSY_BLEDOW), [])

    def test_modul_nie_uruchamia_polecen_zmieniajacych_agenta_ani_nie_zapisuje_w_kopiach(self) -> None:
        with open(br.__file__, encoding="utf-8") as plik:
            zrodlo = plik.read()
        for slowo in ('"restore"', '"start"', '"delete"', '"reset"', '"export"', "subprocess", "os.remove", "os.unlink", "shutil.rmtree", "os.rename"):
            self.assertNotIn(slowo, zrodlo)


class TestVeeam(PodstawaPunktow):
    """Punkty obrazu maszyny z agenta (mock `veeamconfig`): lista z rozmiarami z `session info`, stan montowania i operacje na zamontowanym punkcie."""

    SESJA_KOPII_1 = "11111111-fcde-40d7-b296-1779b95b6417"
    SESJA_KOPII_2 = "22222222-fcde-40d7-b296-1779b95b6417"

    def setUp(self) -> None:
        super().setUp()
        self.zywy = self.katalog / "zywy"
        self.zywy.mkdir()
        self.sesje[self.SESJA_KOPII_1] = ("Backup", "Success")
        self.sesje[self.SESJA_KOPII_2] = ("Backup", "Failed")
        self.rozmiary = {self.SESJA_KOPII_1: ("1.3 TB", "2.6 GB", ID_INNEGO), self.SESJA_KOPII_2: ("1 KB", "1 KB", ID_PUNKTU)}
        self.dozwolone_polecenia = list(backup_points.POLECENIA_VEEAMCONFIG)

    def agent(self, argv, czas_s):
        polecenie = tuple(argv[1:3])
        if polecenie == ("session", "list"):
            wiersze = [f"x-14d_retention  {typ}  {{{i}}}  {stan}  2026-10-09 20:26  2026-10-09 20:26" for i, (typ, stan) in self.sesje.items()]
            return 0, "\n".join([NAGLOWEK_SESJI, *wiersze, f"Total amount: {len(wiersze)}"]) + "\n"
        if polecenie == ("session", "info"):
            self.polecenia_agenta.append(argv)
            przetworzone, przeslane, oib = self.rozmiary.get(argv[4], ("1 GB", "1 GB", "99999999-9999-4999-9999-999999999999"))
            return 0, INFO_SESJI.format(sesja=argv[4], oib=oib, przetworzone=przetworzone, przeslane=przeslane)
        return super().agent(argv, czas_s)

    def env(self, **nadpisania) -> Env:
        dane = dict(settings=self.ustawienia, sources=(), veeam=self.agent, places=self.miejsca, trash=self.z_koszem, trash_roots=self.korzenie,
                    restore_dir=self.katalog / "przywrocone", now=lambda: float(T0))
        dane.update(nadpisania)
        return Env(**dane)

    def test_session_info_jest_dozwolone_jako_odczyt(self) -> None:
        self.assertIn(("session", "info"), backup_points.POLECENIA_VEEAMCONFIG)

    def test_punkty_maja_rozmiary_z_udanych_sesji_i_stan_montowania(self) -> None:
        punkty = {p["id"]: p for p in br.op_points(self.env(), {})["points"]}
        self.assertEqual(set(punkty), {f"veeam:{ID_PUNKTU}", f"veeam:{ID_INNEGO}", f"veeam:{ID_USZKODZONEGO}"})
        inny = punkty[f"veeam:{ID_INNEGO}"]
        self.assertEqual((inny["size_bytes"], inny["processed_bytes"], inny["type"], inny["mounted"]), (int(2.6 * 1024 ** 3), int(1.3 * 1024 ** 4), "increment", False))
        self.assertEqual(punkty[f"veeam:{ID_USZKODZONEGO}"]["corrupt"], True)
        self.assertIsNone(punkty[f"veeam:{ID_USZKODZONEGO}"]["size_bytes"])
        self.assertEqual(inny["content"], "Obraz całej maszyny (przyrostowa)")
        self.assertEqual([p["created"] for p in br.op_points(self.env(), {})["points"]], sorted((p["created"] for p in punkty.values()), reverse=True))

    def test_niezakonczone_sesje_nie_daja_rozmiaru_i_nie_sa_pytane(self) -> None:
        br.op_points(self.env(), {})
        zapytane = [a[4] for a in self.polecenia_agenta if a[1:3] == ["session", "info"]]
        self.assertEqual(sorted(zapytane), sorted([self.SESJA_KOPII_1, ID_SESJI_KOPII]))

    def test_zrodla_pokazuja_obraz_maszyny_jako_pierwsze_zrodlo(self) -> None:
        zrodla = br.op_sources(self.env(), {})["sources"]
        self.assertEqual((zrodla[0]["id"], zrodla[0]["kind"], zrodla[0]["points"]), ("veeam", "image", 3))

    def test_przegladanie_wymaga_zamontowanego_punktu(self) -> None:
        self.assertEqual(self.kod(br.op_tree, self.env(), {"point": f"veeam:{ID_PUNKTU}", "path": "/"}), "punkt-niezamontowany")
        self.montuj()
        self.assertEqual(self.kod(br.op_tree, self.env(), {"point": f"veeam:{ID_INNEGO}", "path": "/"}), "inny-punkt-zamontowany")
        self.assertEqual(self.kod(br.op_tree, self.env(), {"point": "veeam:nie-uuid", "path": "/"}), "dane-niepoprawne")

    def test_drzewo_podglad_i_stan_zamontowania_zamontowanego_punktu(self) -> None:
        self.montuj()
        punkty = {p["id"]: p for p in br.op_points(self.env(), {})["points"]}
        self.assertTrue(punkty[f"veeam:{ID_PUNKTU}"]["mounted"])
        glowny = br.op_tree(self.env(), {"point": f"veeam:{ID_PUNKTU}", "path": "/"})
        self.assertEqual([e["name"] for e in glowny["entries"]], ["md5"])
        etc = br.op_tree(self.env(), {"point": f"veeam:{ID_PUNKTU}", "path": "/md5/etc"})
        self.assertEqual([e["path"] for e in etc["entries"]], ["/md5/etc/konfiguracja.conf", "/md5/etc/tylko-w-kopii.txt"])
        podglad = br.op_preview(self.env(), {"point": f"veeam:{ID_PUNKTU}", "path": "/md5/etc/konfiguracja.conf"})
        self.assertEqual(podglad["content"], "wersja z kopii\n")

    def test_wyszukiwanie_obejmuje_otwarty_punkt_i_mowi_o_zamknietych(self) -> None:
        self.montuj()
        wynik = br.op_search(self.env(), {"pattern": "tylko-w-kopii"})
        self.assertEqual([(r["path"], r["source"]) for r in wynik["results"]], [("/md5/etc/tylko-w-kopii.txt", "veeam")])
        self.assertIn("2 punktów", wynik["skipped"][0]["message"])

    def test_plan_i_przywrocenie_na_miejsce_z_punktu_obrazu(self) -> None:
        self.montuj()
        cel = self.zywy / "konfiguracja.conf"
        cel.write_text("obecna wersja\n")
        parametry = {"point": f"veeam:{ID_PUNKTU}", "paths": ["/md5/etc/konfiguracja.conf"], "mode": "na-miejsce", "targets": {"/md5/etc/konfiguracja.conf": str(cel)}}
        self.assertEqual(br.op_restore_plan(self.env(), parametry)["items"][0]["to_trash"], True)
        wynik = br.op_restore(self.env(), parametry)
        self.assertEqual((wynik["status"], wynik["point"]["id"]), ("przywrocono", f"veeam:{ID_PUNKTU}"))
        self.assertEqual(cel.read_text(), "wersja z kopii\n")
        self.assertEqual([p.read_text() for p in self.kosz.iterdir()], ["obecna wersja\n"])

    def test_przywrocenie_calego_katalogu_najwyzszego_poziomu_jest_odrzucone(self) -> None:
        self.montuj()
        self.assertEqual(self.kod(br.op_restore_plan, self.env(), {"point": f"veeam:{ID_PUNKTU}", "paths": ["/md5"], "mode": "obok"}), "caly-wolumin")

    def test_cel_w_zamontowanym_punkcie_jest_odrzucony(self) -> None:
        self.montuj()
        with mock.patch.object(backup_points, "_montowania_pod", side_effect=self._montowania_pod):
            parametry = {"point": f"veeam:{ID_PUNKTU}", "paths": ["/md5/etc/konfiguracja.conf"], "mode": "obok", "directory": str(self.miejsca.montaz / "md5" / "dane")}
            self.assertEqual(self.kod(br.op_restore_plan, self.env(), parametry), "kopia-tylko-odczyt")

    def test_sesje_i_przywracanie_nie_uruchamiaja_polecen_zmieniajacych(self) -> None:
        self.montuj()
        br.op_points(self.env(), {})
        polecenia = {tuple(p[1:3]) for p in self.polecenia_agenta}
        self.assertLessEqual(polecenia, set(backup_points.POLECENIA_VEEAMCONFIG))
