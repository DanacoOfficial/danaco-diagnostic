import contextlib
import os
import shlex
import stat
import time
import zipfile
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import archiwum_zip as z
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza
from danaco_diagnostic.wspolne import sciezki
from danaco_diagnostic.kosz_wpisy import Korzen

from .podstawa import PrzypadekZKatalogiem


class TestPakowaniaDoZip(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        self.zrodlo = self.katalog / "projekt"
        (self.zrodlo / "src" / "gleboko").mkdir(parents=True)
        (self.zrodlo / "pusty").mkdir()
        (self.zrodlo / "README.txt").write_text("zażółć gęślą jaźń\n", encoding="utf-8")
        (self.zrodlo / "src" / "gleboko" / "a.bin").write_bytes(os.urandom(5000))
        os.chmod(self.zrodlo / "README.txt", 0o640)
        os.symlink("README.txt", self.zrodlo / "link")
        self.poza = self.katalog / "poza"
        self.poza.mkdir()
        (self.poza / "sekret.txt").write_text("nie do archiwum")
        os.symlink(self.poza, self.zrodlo / "link-na-zewnatrz")
        self.cel = self.katalog / "cel"
        self.cel.mkdir()
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] && exec mv -- "$3" {shlex.quote(str(self.kosz))}/\nexit 9\n', encoding="utf-8")
        nakladka.chmod(0o755)
        self.z_koszem = ZasadyKosza(nakladka)
        self.korzenie = [Korzen(str(self.kosz), self.k)]

    def spakuj(self, sciezka: str, zasady=None, **reszta):
        return z.spakuj({"sciezka": sciezka, **reszta}, zasady or self.z_koszem, self.korzenie)

    def kod(self, **parametry) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            z.spakuj(parametry, self.z_koszem, self.korzenie)
        return kontekst.exception.kod

    def tymczasowe(self) -> list[str]:
        return [str(p) for p in self.katalog.rglob("*danaco-pakowanie*")]

    def test_katalog_trafia_obok_zrodla_z_cala_zawartoscia(self) -> None:
        wynik = self.spakuj(self.k + "/projekt")
        self.assertEqual((wynik["status"], wynik["cel"]), ("spakowano", self.k + "/projekt.zip"))
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertIsNone(archiwum.testzip())
            nazwy = archiwum.namelist()
            self.assertEqual(archiwum.read("projekt/README.txt").decode("utf-8"), "zażółć gęślą jaźń\n")
        self.assertEqual(sorted(nazwy), sorted(["projekt/", "projekt/README.txt", "projekt/link", "projekt/link-na-zewnatrz", "projekt/pusty/",
                                                "projekt/src/", "projekt/src/gleboko/", "projekt/src/gleboko/a.bin"]))
        self.assertEqual((wynik["wpisy"], wynik["rozmiar_b"] > 0), (8, True))
        self.assertEqual(self.tymczasowe(), [])

    def test_dowiazania_sa_zapisane_jako_dowiazania_a_nie_rozwijane(self) -> None:
        self.spakuj(self.k + "/projekt")
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            info = archiwum.getinfo("projekt/link-na-zewnatrz")
            self.assertTrue(stat.S_ISLNK(info.external_attr >> 16))
            self.assertEqual(archiwum.read(info), os.fsencode(self.poza))
            self.assertNotIn("projekt/link-na-zewnatrz/sekret.txt", archiwum.namelist())
            self.assertTrue(stat.S_ISDIR(archiwum.getinfo("projekt/pusty/").external_attr >> 16))
            self.assertEqual(stat.S_IMODE(archiwum.getinfo("projekt/README.txt").external_attr >> 16), 0o640)

    def test_pojedynczy_plik_i_wlasna_nazwa_w_wybranym_katalogu(self) -> None:
        wynik = self.spakuj(self.k + "/projekt/README.txt", katalog=self.k + "/cel", nazwa="raport")
        self.assertEqual(wynik["cel"], self.k + "/cel/raport.zip")
        with zipfile.ZipFile(self.cel / "raport.zip") as archiwum:
            self.assertEqual(archiwum.namelist(), ["README.txt"])

    def test_plik_specjalny_jest_pomijany_i_policzony(self) -> None:
        os.mkfifo(self.zrodlo / "potok")
        wynik = self.spakuj(self.k + "/projekt")
        self.assertEqual(wynik["pominiete"], {"montowania": 0, "specjalne": 1})
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertNotIn("projekt/potok", archiwum.namelist())

    def test_data_sprzed_1980_nie_psuje_archiwum(self) -> None:
        os.utime(self.zrodlo / "README.txt", (0, 0))
        self.spakuj(self.k + "/projekt")
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertEqual(archiwum.getinfo("projekt/README.txt").date_time[0], 1980)

    def test_czas_wpisu_jest_czasem_lokalnym_serwera(self) -> None:
        """Format ZIP nie niesie strefy czasu: po rozpakowaniu w tej samej strefie plik ma tę samą godzinę co na serwerze."""
        chwila = 1_782_000_000  # czerwiec 2026: czas lokalny Polski różni się od UTC o dwie godziny
        os.utime(self.zrodlo / "README.txt", (chwila, chwila))
        self.addCleanup(time.tzset)
        with mock.patch.dict(os.environ, {"TZ": "Europe/Warsaw"}):
            time.tzset()
            self.spakuj(self.k + "/projekt")
            oczekiwany = time.localtime(chwila)[:6]
        time.tzset()
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertEqual(archiwum.getinfo("projekt/README.txt").date_time, oczekiwany)
        self.assertNotEqual(oczekiwany, time.gmtime(chwila)[:6])

    def test_data_po_2107_nie_psuje_archiwum(self) -> None:
        os.utime(self.zrodlo / "README.txt", (5_000_000_000, 5_000_000_000))
        self.spakuj(self.k + "/projekt")
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertEqual(archiwum.getinfo("projekt/README.txt").date_time[0], 2107)

    def test_katalog_o_prawie_najdluzszej_nazwie_daje_archiwum_o_dozwolonej_nazwie(self) -> None:
        nazwa = "ż" * 126
        (self.katalog / nazwa).mkdir()
        (self.katalog / nazwa / "a.txt").write_text("x", encoding="utf-8")
        wynik = self.spakuj(self.k + "/" + nazwa)
        self.assertLessEqual(len(os.path.basename(wynik["cel"]).encode("utf-8")), 255)
        self.assertTrue(os.path.exists(wynik["cel"]))

    def test_archiwum_w_katalogu_zrodlowym_nie_zawiera_samego_siebie(self) -> None:
        self.spakuj(self.k + "/projekt", katalog=self.k + "/projekt", nazwa="kopia.zip")
        drugi = self.spakuj(self.k + "/projekt", katalog=self.k + "/projekt", nazwa="druga.zip")
        with zipfile.ZipFile(self.zrodlo / "druga.zip") as archiwum:
            self.assertIn("projekt/kopia.zip", archiwum.namelist())
            self.assertNotIn("projekt/druga.zip", archiwum.namelist())
        self.assertEqual(drugi["wpisy"], 9)
        self.assertEqual(self.tymczasowe(), [])

    def test_archiwum_ma_zawsze_prawa_0600_i_wlasciciela_procesu(self) -> None:
        # Źródło i katalog docelowy czytelne dla wszystkich nie mogą otworzyć treści plików, które same chronią.
        os.chmod(self.zrodlo, 0o755)
        os.chmod(self.cel, 0o777)
        os.chmod(self.zrodlo / "README.txt", 0o600)
        self.spakuj(self.k + "/projekt", katalog=self.k + "/cel")
        st = os.stat(self.cel / "projekt.zip")
        self.assertEqual((stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid), (0o600, os.geteuid(), os.getegid()))
        wynik = self.spakuj(self.k + "/projekt/README.txt", nazwa="plik")
        self.assertEqual(stat.S_IMODE(os.stat(wynik["cel"]).st_mode), 0o600)

    def test_konflikt_nazwy_pyta_zamienia_i_dopisuje_nazwe(self) -> None:
        (self.katalog / "projekt.zip").write_text("stare")
        konflikt = self.spakuj(self.k + "/projekt")
        self.assertEqual((konflikt["status"], konflikt["cel_typ"]), ("konflikt", "plik"))
        self.assertRegex(konflikt["proponowana_nazwa"], r"^projekt \(spakowane \d{4}-\d\d-\d\d \d\d-\d\d\)\.zip$")
        self.assertEqual((self.katalog / "projekt.zip").read_text(), "stare")
        nowe = self.spakuj(self.k + "/projekt", konflikt="nowa-nazwa")
        self.assertRegex(nowe["cel"], r"projekt \(spakowane .*\)\.zip$")
        zamienione = self.spakuj(self.k + "/projekt", konflikt="zamien")
        self.assertTrue(zamienione["zastapiono"])
        self.assertEqual((self.kosz / "projekt.zip").read_text(), "stare")
        self.assertTrue(zipfile.is_zipfile(self.katalog / "projekt.zip"))

    def test_zamiana_bez_kosza_zostawia_stare_archiwum(self) -> None:
        (self.katalog / "projekt.zip").write_text("stare")
        with self.assertRaises(BladPliku) as kontekst:
            self.spakuj(self.k + "/projekt", ZasadyKosza(None), konflikt="zamien")
        self.assertEqual(kontekst.exception.kod, "bez-kosza")
        self.assertEqual((self.katalog / "projekt.zip").read_text(), "stare")
        self.assertEqual(self.tymczasowe(), [])

    def test_archiwum_nie_zastapi_pakowanego_pliku(self) -> None:
        (self.zrodlo / "inny.zip").write_text("x")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt/inny.zip", katalog=self.k + "/projekt", nazwa="inny", konflikt="zamien"), "to-samo-miejsce")
        self.assertEqual((self.zrodlo / "inny.zip").read_text(), "x")

    def test_limit_rozmiaru_danych_nie_zostawia_sladu(self) -> None:
        with mock.patch.object(z, "MAKS_DANYCH_B", 4000):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt"), "za-duzy")
        self.assertFalse((self.katalog / "projekt.zip").exists())
        self.assertEqual(self.tymczasowe(), [])

    def test_limit_liczby_wpisow(self) -> None:
        with mock.patch.object(z, "MAKS_WPISOW", 3):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt"), "limit-wpisow")
        self.assertFalse((self.katalog / "projekt.zip").exists())

    def test_limit_czasu_usuwa_plik_tymczasowy(self) -> None:
        with mock.patch.object(z, "LIMIT_PAKOWANIA_S", -1):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt"), "limit-czasu")
        self.assertEqual([p.name for p in self.katalog.iterdir() if "zip" in p.name or "pakowanie" in p.name], [])

    def test_za_malo_miejsca(self) -> None:
        pusty = os.statvfs_result((4096, 4096, 10, 0, 0, 0, 0, 0, 0, 255))
        with mock.patch("os.statvfs", return_value=pusty):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt"), "brak-miejsca")
        self.assertFalse((self.katalog / "projekt.zip").exists())

    def test_odmowy_dla_dowiazania_kosza_systemu_pseudoplikow_i_zlych_danych(self) -> None:
        self.assertEqual(self.kod(sciezka=self.k + "/projekt/link"), "nie-plik")
        self.assertEqual(self.kod(sciezka="/proc/self"), "nie-plik")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", katalog=self.k + "/kosz"), "kosz-tylko-odczyt")
        (self.kosz / "wpis").write_text("w koszu")
        self.assertEqual(self.kod(sciezka=self.k + "/kosz/wpis"), "kosz-tylko-odczyt")
        os.symlink(self.kosz, self.katalog / "do-kosza")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", katalog=self.k + "/do-kosza"), "kosz-tylko-odczyt")
        self.assertEqual(self.kod(sciezka=self.k + "/brak"), "nie-ma")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", katalog=self.k + "/brak"), "nie-ma")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", nazwa="a/b"), "nazwa-niepoprawna")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", konflikt="x"), "dane-niepoprawne")
        self.assertEqual(self.kod(sciezka="projekt"), "sciezka-niepoprawna")
        self.assertEqual(os.listdir(self.kosz), ["wpis"])

    def test_zaznaczone_wpisy_katalogu_w_jednym_archiwum(self) -> None:
        wynik = self.spakuj(self.k + "/projekt", nazwy=["README.txt", "src", "README.txt"], katalog=self.k + "/cel", nazwa="wybrane")
        self.assertEqual((wynik["status"], wynik["cel"], wynik["sciezka"], wynik["nazwy"]), ("spakowano", self.k + "/cel/wybrane.zip", self.k + "/projekt", ["README.txt", "src"]))
        with zipfile.ZipFile(self.cel / "wybrane.zip") as archiwum:
            self.assertEqual(sorted(archiwum.namelist()), ["README.txt", "src/", "src/gleboko/", "src/gleboko/a.bin"])
        self.assertEqual(wynik["wpisy"], 4)
        domyslne = self.spakuj(self.k + "/projekt", nazwy=["pusty"])
        self.assertEqual(domyslne["cel"], self.k + "/projekt/projekt.zip")
        self.assertEqual(self.tymczasowe(), [])

    def test_zaznaczone_odmowy_kosza_dowiazania_nazw_i_limitow(self) -> None:
        (self.kosz / "wpis").write_text("w koszu")
        os.symlink(self.kosz, self.katalog / "do-kosza")
        self.assertEqual(self.kod(sciezka=self.k + "/kosz", nazwy=["wpis"]), "kosz-tylko-odczyt")
        self.assertEqual(self.kod(sciezka=self.k, nazwy=["projekt", "kosz"]), "kosz-tylko-odczyt")
        self.assertEqual(self.kod(sciezka=self.k + "/do-kosza", nazwy=["wpis"]), "kosz-tylko-odczyt")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", nazwy=["link"]), "nie-plik")
        for zle in ([], "README.txt", [".."], ["src/gleboko"], [7], ["brak"]):
            with self.subTest(nazwy=zle):
                self.assertIn(self.kod(sciezka=self.k + "/projekt", nazwy=zle), ("dane-niepoprawne", "nazwa-niepoprawna", "nie-ma"))
        self.assertEqual(self.kod(sciezka=self.k + "/projekt/README.txt", nazwy=["x"]), "nie-katalog")
        with mock.patch.object(z, "MAKS_NAZW", 1):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt", nazwy=["README.txt", "src"]), "dane-niepoprawne")
        with mock.patch.object(z, "MAKS_DANYCH_B", 5010):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt", nazwy=["README.txt", "src"]), "za-duzy")
        with mock.patch.object(z, "MAKS_WPISOW", 4):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt", nazwy=["README.txt", "src", "pusty"]), "limit-wpisow")
        self.assertEqual(os.listdir(self.kosz), ["wpis"])
        self.assertEqual(self.tymczasowe(), [])

    def test_zaznaczone_archiwum_nie_zastapi_pakowanego_wpisu(self) -> None:
        (self.zrodlo / "stare.zip").write_text("x")
        self.assertEqual(self.kod(sciezka=self.k + "/projekt", nazwy=["stare.zip", "README.txt"], nazwa="stare.zip", konflikt="zamien"), "to-samo-miejsce")
        self.assertEqual((self.zrodlo / "stare.zip").read_text(), "x")

    def test_sciezka_z_kropkami_jest_normalizowana(self) -> None:
        wynik = self.spakuj(self.k + "/projekt/src/../README.txt")
        self.assertEqual(wynik["cel"], self.k + "/projekt/README.txt.zip")

    def test_katalog_na_innym_systemie_plikow_trafia_jako_pusty(self) -> None:
        prawdziwy = os.scandir

        class WpisNaInnymDysku:
            def __init__(self, wpis: os.DirEntry) -> None:
                self.name, self.path, self._wpis = wpis.name, wpis.path, wpis

            def stat(self, follow_symlinks: bool = True):
                st = self._wpis.stat(follow_symlinks=follow_symlinks)
                pola = {nazwa: getattr(st, nazwa) for nazwa in dir(st) if nazwa.startswith("st_")}
                return SimpleNamespace(**{**pola, "st_dev": st.st_dev + 1})

        @contextlib.contextmanager
        def z_innym_dyskiem(sciezka):
            with prawdziwy(sciezka) as elementy:
                yield [WpisNaInnymDysku(x) if x.name == "src" else x for x in elementy]

        with mock.patch.object(z.os, "scandir", z_innym_dyskiem):
            wynik = self.spakuj(self.k + "/projekt")
        self.assertEqual(wynik["pominiete"]["montowania"], 1)
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertIn("projekt/src/", archiwum.namelist())
            self.assertNotIn("projekt/src/gleboko/a.bin", archiwum.namelist())

    def test_plik_ktory_zniknal_w_trakcie_jest_pomijany(self) -> None:
        prawdziwy = z._zapisz_plik

        def zapisz_po_usunieciu(archiwum, korzen_fd, wpis, termin):
            if wpis.nazwa.endswith("README.txt"):
                os.unlink(self.zrodlo / "README.txt")
            return prawdziwy(archiwum, korzen_fd, wpis, termin)

        with mock.patch.object(z, "_zapisz_plik", zapisz_po_usunieciu):
            self.spakuj(self.k + "/projekt")
        with zipfile.ZipFile(self.katalog / "projekt.zip") as archiwum:
            self.assertNotIn("projekt/README.txt", archiwum.namelist())
            self.assertIsNone(archiwum.testzip())

    def test_pakowanie_katalogu_krytycznego_jest_dozwolone_bo_tylko_czyta(self) -> None:
        chroniony = self.k + "/cel/ssh"
        (self.cel / "ssh").mkdir()
        with mock.patch.object(sciezki, "KATALOGI_KRYTYCZNE", frozenset({chroniony})):
            wynik = self.spakuj(self.k + "/cel/ssh")
        self.assertEqual(wynik["cel"], self.k + "/cel/ssh.zip")

    def test_archiwum_trafia_do_otwartego_katalogu_a_nie_do_podmienionego(self) -> None:
        self.poza.joinpath("obce-archiwum").mkdir()
        prawdziwa = z.rozwiaz_miejsce

        def z_podmiana(*argumenty, **nazwane):
            wynik = prawdziwa(*argumenty, **nazwane)
            os.rename(self.cel, str(self.cel) + "-prawdziwy")
            os.symlink(self.poza, self.cel)
            return wynik

        with mock.patch.object(z, "rozwiaz_miejsce", z_podmiana):
            wynik = self.spakuj(self.k + "/projekt", katalog=self.k + "/cel")
        self.assertEqual(wynik["cel"], self.k + "/cel/projekt.zip")
        self.assertTrue(zipfile.is_zipfile(self.katalog / "cel-prawdziwy" / "projekt.zip"))
        self.assertEqual(sorted(os.listdir(self.poza)), ["obce-archiwum", "sekret.txt"])

    def test_podkatalog_podmieniony_na_dowiazanie_w_trakcie_pakowania_konczy_sie_odmowa(self) -> None:
        prawdziwa = z._zbierz

        def z_podmiana(*argumenty, **nazwane):
            wynik = prawdziwa(*argumenty, **nazwane)
            os.rename(self.zrodlo / "src", self.zrodlo / "src-stary")
            os.symlink(self.poza, self.zrodlo / "src")
            return wynik

        with mock.patch.object(z, "_zbierz", z_podmiana):
            self.assertNotEqual(self.kod(sciezka=self.k + "/projekt"), "")
        self.assertFalse((self.katalog / "projekt.zip").exists())
        self.assertEqual(self.tymczasowe(), [])

    def test_wpis_podmieniony_na_dowiazanie_nie_zapisuje_tresci_celu(self) -> None:
        prawdziwa = z._zbierz

        def z_podmiana(*argumenty, **nazwane):
            wynik = prawdziwa(*argumenty, **nazwane)
            os.unlink(self.zrodlo / "README.txt")
            os.symlink(self.poza / "sekret.txt", self.zrodlo / "README.txt")
            return wynik

        with mock.patch.object(z, "_zbierz", z_podmiana):
            self.assertNotEqual(self.kod(sciezka=self.k + "/projekt"), "")
        self.assertFalse((self.katalog / "projekt.zip").exists())

    def test_zrodlo_w_podmienionym_katalogu_nadrzednym_jest_czytane_z_otwartego(self) -> None:
        prawdziwa = z.rozwiaz_miejsce
        (self.poza / "src").mkdir()
        (self.poza / "src" / "obcy.txt").write_text("obcy")

        def z_podmiana(*argumenty, **nazwane):
            wynik = prawdziwa(*argumenty, **nazwane)
            os.rename(self.zrodlo, str(self.zrodlo) + "-prawdziwy")
            os.symlink(self.poza, self.zrodlo)
            return wynik

        with mock.patch.object(z, "rozwiaz_miejsce", z_podmiana):
            self.spakuj(self.k + "/projekt/src", katalog=self.k + "/cel")
        with zipfile.ZipFile(self.cel / "src.zip") as archiwum:
            self.assertIn("src/gleboko/a.bin", archiwum.namelist())
            self.assertNotIn("src/obcy.txt", archiwum.namelist())

    def test_termin_obejmuje_zbieranie_wpisow(self) -> None:
        with mock.patch.object(z, "LIMIT_PAKOWANIA_S", -1):
            self.assertEqual(self.kod(sciezka=self.k + "/projekt"), "limit-czasu")
        self.assertEqual(self.tymczasowe(), [])

