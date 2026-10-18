import contextlib
import errno
import io
import os
import shlex
import stat
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from danaco_diagnostic import eksplorator as e
from danaco_diagnostic import kopiowanie as k
from danaco_diagnostic import wlasciwosci as w
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza
from danaco_diagnostic.wspolne import sciezki
from danaco_diagnostic.kosz_wpisy import NAZWA_KATALOGU_ROBOCZEGO, SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO, Korzen, korzen_dysku_danych, prywatny_katalog_roboczy
from danaco_diagnostic.kosz_wpisy import _korzen_systemu_plikow as korzen_systemu_plikow

from .podstawa import PrzypadekZKatalogiem


def typ_systemu_plikow(katalog: str) -> str:
    """Typ systemu plików katalogu (`tmpfs`, `ext4`…) według `stat -f`; pusty tekst, gdy nie da się ustalić."""
    return subprocess.run(["stat", "-f", "-c", "%T", katalog], capture_output=True, text=True, check=False).stdout.strip()


class PodstawaKopiowania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        # Program nie tworzy prywatnego katalogu roboczego kopii na tmpfs ani w nakładce (`SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO`), więc
        # te testy wymagają katalogu tymczasowego na zwykłym dysku; inaczej padają z przyczyn, których test nie bada.
        typ = typ_systemu_plikow(str(self.katalog))
        if typ in SYSTEMY_PLIKOW_BEZ_KATALOGU_ROBOCZEGO:
            self.skipTest(f"Katalog tymczasowy leży na systemie plików {typ}, na którym program nie tworzy katalogu roboczego kopii (ustaw TMPDIR na zwykły dysk).")
        self.k = str(self.katalog)
        self.zrodlo = self.katalog / "zrodlo"
        self.cel = self.katalog / "cel"
        self.zrodlo.mkdir()
        self.cel.mkdir()
        (self.zrodlo / "plik.txt").write_text("treść\n", encoding="utf-8")
        os.chmod(self.zrodlo / "plik.txt", 0o640)
        (self.zrodlo / "katalog" / "glebiej").mkdir(parents=True)
        (self.zrodlo / "katalog" / "glebiej" / "a.txt").write_text("a")
        os.symlink("plik.txt", self.zrodlo / "link")
        os.symlink(self.k + "/zrodlo/katalog", self.zrodlo / "link-do-katalogu")
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] && exec mv -- "$3" {shlex.quote(str(self.kosz))}/\nexit 9\n', encoding="utf-8")
        nakladka.chmod(0o755)
        self.z_koszem = ZasadyKosza(nakladka)
        self.bez_kosza = ZasadyKosza(None)
        self.korzenie = [Korzen(str(self.kosz), self.k)]

    def kod(self, funkcja, *argumenty, **nazwane) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception.kod

    def przenies(self, sciezka: str, katalog: str, zasady=None, **reszta):
        return k.przenies({"sciezka": sciezka, "katalog": katalog, **reszta}, zasady or self.z_koszem, self.korzenie)

    def kopiuj(self, sciezka: str, katalog: str, zasady=None, **reszta):
        return k.kopiuj({"sciezka": sciezka, "katalog": katalog, **reszta}, zasady or self.z_koszem, self.korzenie)

    def tymczasowe(self) -> list[str]:
        return [str(p) for p in self.katalog.rglob(".danaco-*") if p.name != NAZWA_KATALOGU_ROBOCZEGO]


class TestPrzenoszenia(PodstawaKopiowania):
    def test_plik_trafia_do_katalogu_docelowego(self) -> None:
        wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual((wynik["status"], wynik["cel"]), ("przeniesiono", self.k + "/cel/plik.txt"))
        self.assertFalse((self.zrodlo / "plik.txt").exists())
        self.assertEqual((self.cel / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual(stat.S_IMODE(os.stat(self.cel / "plik.txt").st_mode), 0o640)

    def test_katalog_z_zawartoscia_i_nowa_nazwa(self) -> None:
        wynik = self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel", nazwa="inny")
        self.assertEqual(wynik["cel"], self.k + "/cel/inny")
        self.assertEqual((self.cel / "inny" / "glebiej" / "a.txt").read_text(), "a")
        self.assertFalse((self.zrodlo / "katalog").exists())

    def test_dowiazanie_jest_przenoszone_jako_dowiazanie(self) -> None:
        self.przenies(self.k + "/zrodlo/link-do-katalogu", self.k + "/cel")
        self.assertTrue(os.path.islink(self.cel / "link-do-katalogu"))
        self.assertTrue((self.zrodlo / "katalog" / "glebiej" / "a.txt").exists())

    def test_zmiana_nazwy_w_tym_samym_katalogu(self) -> None:
        self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/zrodlo", nazwa="nowy.txt")
        self.assertTrue((self.zrodlo / "nowy.txt").exists())
        self.assertFalse((self.zrodlo / "plik.txt").exists())

    def test_to_samo_miejsce_jest_odmowa(self) -> None:
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/zrodlo"), "to-samo-miejsce")
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/zrodlo/../zrodlo/"), "to-samo-miejsce")

    def test_katalog_nie_trafia_do_wlasnego_wnetrza(self) -> None:
        for cel in ("/zrodlo/katalog", "/zrodlo/katalog/glebiej"):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/katalog", self.k + cel), "cel-w-zrodle")
        os.symlink(self.k + "/zrodlo/katalog/glebiej", self.katalog / "alias")
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/katalog", self.k + "/alias"), "cel-w-zrodle")
        self.assertTrue((self.zrodlo / "katalog" / "glebiej" / "a.txt").exists())

    def test_konflikt_nazwy_pyta_i_niczego_nie_zmienia(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual((wynik["status"], wynik["cel"], wynik["cel_typ"]), ("konflikt", self.k + "/cel/plik.txt", "plik"))
        self.assertRegex(wynik["proponowana_nazwa"], r"^plik \(przeniesione \d{4}-\d\d-\d\d \d\d-\d\d\)\.txt$")
        self.assertEqual((self.cel / "plik.txt").read_text(), "stary")
        self.assertTrue((self.zrodlo / "plik.txt").exists())

    def test_konflikt_z_nowa_nazwa(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel", konflikt="nowa-nazwa")
        self.assertRegex(wynik["cel"], r"/cel/plik \(przeniesione .*\)\.txt$")
        self.assertEqual((self.cel / "plik.txt").read_text(), "stary")
        self.assertEqual(Path(wynik["cel"]).read_text(encoding="utf-8"), "treść\n")

    def test_zamiana_wysyla_obecny_wpis_do_kosza(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel", konflikt="zamien")
        self.assertTrue(wynik["zastapiono"])
        self.assertEqual((self.cel / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual((self.kosz / "plik.txt").read_text(), "stary")

    def test_zamiana_bez_kosza_niczego_nie_zmienia(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/cel", self.bez_kosza, konflikt="zamien"), "bez-kosza")
        self.assertEqual((self.cel / "plik.txt").read_text(), "stary")
        self.assertTrue((self.zrodlo / "plik.txt").exists())

    def test_zamiana_nie_usunie_katalogu_nadrzednego_ani_samego_zrodla(self) -> None:
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/katalog/glebiej", self.k + "/zrodlo", konflikt="zamien", nazwa="katalog"), "cel-w-zrodle")
        self.assertTrue((self.zrodlo / "katalog" / "glebiej" / "a.txt").exists())
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/zrodlo", konflikt="zamien", nazwa="plik.txt"), "to-samo-miejsce")
        self.assertTrue((self.zrodlo / "plik.txt").exists())
        self.assertEqual(os.listdir(self.kosz), [])

    def test_wpis_krytyczny_da_sie_przeniesc(self) -> None:
        krytyczny = self.k + "/zrodlo/katalog"
        with mock.patch.object(sciezki, "KATALOGI_KRYTYCZNE", frozenset({krytyczny})):
            self.assertTrue(e.sciezka_krytyczna(krytyczny))
            wynik = self.przenies(krytyczny, self.k + "/cel")
        self.assertEqual((wynik["status"], wynik["cel"]), ("przeniesiono", self.k + "/cel/katalog"))
        self.assertTrue((self.cel / "katalog" / "glebiej" / "a.txt").exists())
        self.assertFalse((self.zrodlo / "katalog").exists())

    def test_zamiana_wpisu_krytycznego_wysyla_go_do_kosza(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        with mock.patch.object(sciezki, "KATALOGI_KRYTYCZNE", frozenset({self.k + "/cel/plik.txt"})):
            wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel", konflikt="zamien")
        self.assertTrue(wynik["zastapiono"])
        self.assertEqual((self.cel / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual((self.kosz / "plik.txt").read_text(), "stary")

    def test_kosz_jest_tylko_do_odczytu_w_obie_strony(self) -> None:
        (self.kosz / "wpis").write_text("w koszu")
        self.assertEqual(self.kod(self.przenies, self.k + "/kosz/wpis", self.k + "/cel"), "kosz-tylko-odczyt")
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/kosz"), "kosz-tylko-odczyt")
        os.symlink(self.kosz, self.katalog / "do-kosza")
        self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/do-kosza"), "kosz-tylko-odczyt")
        self.assertTrue((self.zrodlo / "plik.txt").exists())
        self.assertEqual(os.listdir(self.kosz), ["wpis"])

    def test_niepoprawne_parametry(self) -> None:
        przypadki = [
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/brak"}, "nie-ma"),
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/zrodlo/plik.txt"}, "nie-katalog"),
            ({"sciezka": self.k + "/zrodlo/brak", "katalog": self.k + "/cel"}, "nie-ma"),
            ({"sciezka": "zrodlo", "katalog": self.k + "/cel"}, "sciezka-niepoprawna"),
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": None}, "sciezka-niepoprawna"),
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/cel", "nazwa": "a/b"}, "nazwa-niepoprawna"),
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/cel", "nazwa": ".."}, "nazwa-niepoprawna"),
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/cel", "nazwa": "x" * 300}, "nazwa-niepoprawna"),
            ({"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/cel", "konflikt": "nadpisz"}, "dane-niepoprawne"),
        ]
        for parametry, kod in przypadki:
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(k.przenies, parametry, self.z_koszem, self.korzenie), kod)
        self.assertTrue((self.zrodlo / "plik.txt").exists())
        self.assertEqual(os.listdir(self.cel), [])

    def test_przeniesienie_miedzy_dyskami_kopiuje_i_dopiero_potem_usuwa_zrodlo(self) -> None:
        with mock.patch.object(k, "_na_innym_dysku", return_value=True):
            wynik = self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertTrue(wynik["miedzy_dyskami"])
        self.assertEqual((self.cel / "katalog" / "glebiej" / "a.txt").read_text(), "a")
        self.assertFalse((self.zrodlo / "katalog").exists())
        self.assertEqual(self.tymczasowe(), [])

    def test_przeniesienie_miedzy_dyskami_z_zamiana_najpierw_kopiuje(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        with mock.patch.object(k, "_na_innym_dysku", return_value=True):
            self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/cel", self.bez_kosza, konflikt="zamien"), "bez-kosza")
        self.assertEqual((self.cel / "plik.txt").read_text(), "stary")
        self.assertTrue((self.zrodlo / "plik.txt").exists())
        self.assertEqual(self.tymczasowe(), [])

    def test_rozbiezna_kopia_przy_przenoszeniu_miedzy_dyskami_nie_kasuje_zrodla(self) -> None:
        with mock.patch.object(k, "_na_innym_dysku", return_value=True), \
                mock.patch("danaco_diagnostic.kosz_wpisy._odcisk", side_effect=[(1, 1), (2, 2)]):
            self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/katalog", self.k + "/cel"), "kopiowanie-nieudane")
        self.assertTrue((self.zrodlo / "katalog" / "glebiej" / "a.txt").exists())
        self.assertFalse((self.cel / "katalog").exists())
        self.assertEqual(self.tymczasowe(), [])

    def test_exdev_na_tym_samym_dysku_konczy_sie_kopia_z_usunieciem_zrodla(self) -> None:
        prawdziwe = k.przemianuj_bez_nadpisania
        wywolania = []

        def zglos_exdev_za_pierwszym_razem(zrodlo, cel):
            wywolania.append((zrodlo, cel))
            if len(wywolania) == 1:
                raise OSError(errno.EXDEV, "Invalid cross-device link", cel)
            prawdziwe(zrodlo, cel)

        with mock.patch.object(k, "przemianuj_bez_nadpisania", zglos_exdev_za_pierwszym_razem), \
                mock.patch.object(k, "przemianuj_przez_wspolne_montowanie", return_value=False):
            wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual(len(wywolania), 1)
        self.assertTrue(wynik["miedzy_dyskami"])
        self.assertEqual(((self.cel / "plik.txt").read_text(encoding="utf-8"), (self.zrodlo / "plik.txt").exists()), ("treść\n", False))
        self.assertEqual(self.tymczasowe(), [])

    def test_punkt_montowania_nie_jest_przenoszony(self) -> None:
        punkt = self.k + "/zrodlo/katalog"
        with mock.patch.object(k, "odczyt_montowan", return_value=[(1, "/", punkt)]):
            self.assertEqual(self.kod(self.przenies, punkt, self.k + "/cel"), "punkt-montowania")
        self.assertEqual((os.listdir(self.cel), (self.zrodlo / "katalog" / "glebiej" / "a.txt").exists()), ([], True))

    def test_katalog_na_innym_urzadzeniu_niz_rodzic_to_punkt_montowania(self) -> None:
        prawdziwy = os.stat

        def inne_urzadzenie(sciezka, *argumenty, **nazwane):
            st = prawdziwy(sciezka, *argumenty, **nazwane)
            if sciezka != "katalog":
                return st
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev + 1, st.st_nlink, st.st_uid, st.st_gid, st.st_size, 0, 0, 0))

        with mock.patch.object(k.os, "stat", inne_urzadzenie):
            self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/katalog", self.k + "/cel"), "punkt-montowania")
        self.assertTrue((self.zrodlo / "katalog").exists())

    def test_przeniesienie_zwyklego_katalogu_nie_jest_bledem_punktu_montowania(self) -> None:
        self.assertEqual(self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel")["status"], "przeniesiono")


class TestKopiowania(PodstawaKopiowania):
    def test_plik_zachowuje_tresc_prawa_i_zrodlo(self) -> None:
        wynik = self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual((wynik["status"], wynik["cel"]), ("skopiowano", self.k + "/cel/plik.txt"))
        self.assertEqual((self.cel / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual(stat.S_IMODE(os.stat(self.cel / "plik.txt").st_mode), 0o640)
        self.assertTrue((self.zrodlo / "plik.txt").exists())
        self.assertEqual(self.tymczasowe(), [])

    def test_katalog_rekurencyjnie_z_dowiazaniami_jako_dowiazaniami(self) -> None:
        self.kopiuj(self.k + "/zrodlo", self.k + "/cel", nazwa="kopia-zrodla")
        glowny = self.cel / "kopia-zrodla"
        self.assertEqual((glowny / "katalog" / "glebiej" / "a.txt").read_text(), "a")
        self.assertTrue(os.path.islink(glowny / "link"))
        self.assertEqual(os.readlink(glowny / "link-do-katalogu"), self.k + "/zrodlo/katalog")

    def test_dowiazanie_do_katalogu_kopiuje_sam_link(self) -> None:
        self.kopiuj(self.k + "/zrodlo/link-do-katalogu", self.k + "/cel")
        self.assertTrue(os.path.islink(self.cel / "link-do-katalogu"))

    def test_kopia_w_tym_samym_katalogu_pyta_o_nazwe_i_potem_ja_tworzy(self) -> None:
        wynik = self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/zrodlo")
        self.assertEqual(wynik["status"], "konflikt")
        self.assertRegex(wynik["proponowana_nazwa"], r"^plik \(kopia \d{4}-\d\d-\d\d \d\d-\d\d\)\.txt$")
        kopia = self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/zrodlo", konflikt="nowa-nazwa")
        self.assertEqual(Path(kopia["cel"]).read_text(encoding="utf-8"), "treść\n")
        drugi = self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/zrodlo", konflikt="nowa-nazwa")
        self.assertNotEqual(kopia["cel"], drugi["cel"])

    def test_zamiana_samego_siebie_jest_odmowa(self) -> None:
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/zrodlo", konflikt="zamien"), "to-samo-miejsce")
        self.assertEqual((self.zrodlo / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual(os.listdir(self.kosz), [])

    def test_zamiana_wysyla_obecny_do_kosza_a_bez_kosza_odmawia(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel", self.bez_kosza, konflikt="zamien"), "bez-kosza")
        self.assertEqual((self.cel / "plik.txt").read_text(), "stary")
        self.assertEqual(self.tymczasowe(), [])
        self.assertTrue(self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel", konflikt="zamien")["zastapiono"])
        self.assertEqual((self.kosz / "plik.txt").read_text(), "stary")

    def test_katalog_nie_trafia_do_wlasnego_wnetrza(self) -> None:
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo", self.k + "/zrodlo/katalog"), "cel-w-zrodle")
        self.assertEqual(self.tymczasowe(), [])

    def test_system_pseudoplikow_i_kosz_sa_odrzucane(self) -> None:
        self.assertEqual(self.kod(self.kopiuj, "/proc/self/status", self.k + "/cel"), "nie-plik")
        self.assertEqual(self.kod(self.kopiuj, "/sys/kernel", self.k + "/cel"), "nie-plik")
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/kosz"), "kosz-tylko-odczyt")
        (self.kosz / "wpis").write_text("w koszu")
        self.assertEqual(self.kod(self.kopiuj, self.k + "/kosz/wpis", self.k + "/cel"), "kosz-tylko-odczyt")

    def test_za_malo_miejsca_przerywa_przed_kopiowaniem(self) -> None:
        pusty = os.statvfs_result((4096, 4096, 10, 0, 0, 0, 0, 0, 0, 255))
        with mock.patch("os.statvfs", return_value=pusty):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo", self.k + "/cel"), "brak-miejsca")
        self.assertEqual(os.listdir(self.cel), [])

    def test_blad_programu_cp_sprzata_plik_tymczasowy(self) -> None:
        with mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", return_value=mock.Mock(returncode=1)):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "kopiowanie-nieudane")
        self.assertEqual(self.tymczasowe(), [])

    def test_znikniecie_zrodla_w_trakcie_kopiowania(self) -> None:
        def kopiuj_i_usun(polecenie, limit):
            os.unlink(self.zrodlo / "plik.txt")
            return mock.Mock(returncode=0)

        with mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", side_effect=kopiuj_i_usun):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "nie-ma")
        self.assertEqual(self.tymczasowe(), [])

    def test_ucieczka_przez_kropki_nie_wychodzi_poza_podana_sciezke(self) -> None:
        wynik = self.kopiuj(self.k + "/zrodlo/katalog/../plik.txt", self.k + "/cel/../cel")
        self.assertEqual(wynik["cel"], self.k + "/cel/plik.txt")
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel", nazwa="../ucieczka"), "nazwa-niepoprawna")
        self.assertFalse((self.katalog / "ucieczka").exists())


class TestPodmianyKataloguWTrakcieOperacji(PodstawaKopiowania):
    """Katalogi są otwierane raz; podmiana ich ścieżki na dowiązanie po otwarciu nie może przekierować operacji."""

    def setUp(self) -> None:
        super().setUp()
        self.obce = self.katalog / "obce"
        self.obce.mkdir()
        (self.obce / "plik.txt").write_text("cudzy plik\n", encoding="utf-8")

    def podmien_po_otwarciu(self, katalog: Path) -> Any:
        """Przy wyborze miejsca docelowego (po otwarciu katalogów) zamienia `katalog` na dowiązanie do katalogu `obce`."""
        prawdziwa = k.rozwiaz_miejsce

        def z_podmiana(*argumenty, **nazwane):
            wynik = prawdziwa(*argumenty, **nazwane)
            os.rename(katalog, str(katalog) + "-prawdziwy")
            os.symlink(self.obce, katalog)
            return wynik

        return mock.patch.object(k, "rozwiaz_miejsce", z_podmiana)

    def test_przeniesienie_trafia_do_otwartego_katalogu_a_nie_do_podmienionego(self) -> None:
        with self.podmien_po_otwarciu(self.cel):
            wynik = self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertEqual(wynik["cel"], self.k + "/cel/katalog")
        self.assertTrue((self.katalog / "cel-prawdziwy" / "katalog" / "glebiej" / "a.txt").exists())
        self.assertEqual(sorted(os.listdir(self.obce)), ["plik.txt"])

    def test_kopiowanie_trafia_do_otwartego_katalogu_a_nie_do_podmienionego(self) -> None:
        with self.podmien_po_otwarciu(self.cel):
            self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual((self.katalog / "cel-prawdziwy" / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual(sorted(os.listdir(self.obce)), ["plik.txt"])
        self.assertEqual((self.obce / "plik.txt").read_text(encoding="utf-8"), "cudzy plik\n")

    def test_przeniesienie_miedzy_dyskami_trafia_do_otwartego_katalogu(self) -> None:
        with mock.patch.object(k, "_na_innym_dysku", return_value=True), self.podmien_po_otwarciu(self.cel):
            self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertTrue((self.katalog / "cel-prawdziwy" / "katalog" / "glebiej" / "a.txt").exists())
        self.assertEqual(sorted(os.listdir(self.obce)), ["plik.txt"])
        self.assertEqual(self.tymczasowe(), [])

    def test_przenoszony_wpis_pochodzi_z_otwartego_katalogu_nadrzednego(self) -> None:
        with self.podmien_po_otwarciu(self.zrodlo):
            self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual((self.cel / "plik.txt").read_text(encoding="utf-8"), "treść\n")
        self.assertEqual((self.obce / "plik.txt").read_text(encoding="utf-8"), "cudzy plik\n")

    def test_zamiana_po_podmianie_katalogu_nie_wysyla_obcego_wpisu_do_kosza(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        with self.podmien_po_otwarciu(self.cel):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel", konflikt="zamien"), "plik-zmieniony")
        self.assertEqual((self.obce / "plik.txt").read_text(encoding="utf-8"), "cudzy plik\n")
        self.assertEqual((os.listdir(self.kosz), self.tymczasowe()), ([], []))


class TestBitowSpecjalnychWKopii(PodstawaKopiowania):
    def setUp(self) -> None:
        super().setUp()
        self.drzewo = self.zrodlo / "drzewo"
        (self.drzewo / "wew").mkdir(parents=True)
        for sciezka, tryb in (("suid", 0o4755), ("sgid", 0o2755), ("oba", 0o6755), ("wew/suid", 0o4750), ("zwykly", 0o644)):
            (self.drzewo / sciezka).write_text("x")
            os.chmod(self.drzewo / sciezka, tryb)
        os.chmod(self.drzewo / "wew", 0o2775)
        os.chmod(self.drzewo, 0o2775)
        os.chmod(self.zrodlo / "plik.txt", 0o4755)

    def tryby(self, korzen: Path) -> dict[str, int]:
        return {str(p.relative_to(korzen)): stat.S_IMODE(os.lstat(p).st_mode) for p in sorted(korzen.rglob("*")) if not p.is_symlink()}

    def test_kopia_pliku_i_katalogu_nie_ma_suid_ani_sgid(self) -> None:
        self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.kopiuj(self.k + "/zrodlo/drzewo", self.k + "/cel")
        self.assertEqual(stat.S_IMODE(os.stat(self.cel / "plik.txt").st_mode), 0o755)
        kopia = self.tryby(self.cel / "drzewo")
        self.assertEqual({n: t & 0o6000 for n, t in kopia.items()}, {n: 0 for n in kopia})
        self.assertEqual((kopia["suid"], kopia["oba"], kopia["wew/suid"], kopia["wew"], kopia["zwykly"]), (0o755, 0o755, 0o750, 0o775, 0o644))
        self.assertEqual(stat.S_IMODE(os.stat(self.cel / "drzewo").st_mode), 0o775)

    def test_zrodlo_zachowuje_bity_specjalne(self) -> None:
        self.kopiuj(self.k + "/zrodlo/drzewo", self.k + "/cel")
        self.assertEqual((self.tryby(self.drzewo)["suid"], stat.S_IMODE(os.stat(self.zrodlo / "plik.txt").st_mode)), (0o4755, 0o4755))

    def test_dowiazanie_nie_pozwala_zdjac_bitow_z_obcego_pliku(self) -> None:
        obcy = self.katalog / "obcy-suid"
        obcy.write_text("x")
        os.chmod(obcy, 0o4755)
        os.symlink(obcy, self.drzewo / "link-do-obcego")
        self.kopiuj(self.k + "/zrodlo/drzewo", self.k + "/cel")
        self.assertTrue(os.path.islink(self.cel / "drzewo" / "link-do-obcego"))
        self.assertEqual(stat.S_IMODE(os.stat(obcy).st_mode), 0o4755)

    def test_przeniesienie_zachowuje_bity_specjalne(self) -> None:
        self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual(stat.S_IMODE(os.stat(self.cel / "plik.txt").st_mode), 0o4755)

    def test_zdejmowanie_bitow_ma_termin(self) -> None:
        with self.assertRaises(TimeoutError):
            k.zdejmij_bity_specjalne(self.k + "/zrodlo/drzewo", time.monotonic() - 1)


class TestPrywatnegoKataloguRoboczego(PodstawaKopiowania):
    """Kopia powstaje poza katalogiem docelowym, do którego mogą zapisywać inne konta."""

    def setUp(self) -> None:
        super().setUp()
        os.chmod(self.cel, 0o777)
        self.ofiara = self.katalog / "ofiara"
        self.ofiara.mkdir()
        self.robocze = self.katalog / NAZWA_KATALOGU_ROBOCZEGO

    def test_cp_nie_pisze_w_katalogu_docelowym_dostepnym_dla_innych(self) -> None:
        # Atak: konto z zapisem w katalogu docelowym podmienia w trakcie cp katalog tymczasowy na dowiązanie do cudzego miejsca.
        from danaco_diagnostic import kosz_wpisy
        prawdziwe = kosz_wpisy._uruchom
        widziane = []

        def atakujacy(polecenie, limit):
            if polecenie[0].endswith("/cp"):
                widziane.append((polecenie[-1], sorted(os.listdir(self.cel)), self.robocze.is_dir() and stat.S_IMODE(os.stat(self.robocze).st_mode)))
            return prawdziwe(polecenie, limit)

        with mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", side_effect=atakujacy):
            self.kopiuj(self.k + "/zrodlo/katalog", self.k + "/cel")
        cel_cp, zawartosc_katalogu_docelowego, tryb_roboczego = widziane[0]
        self.assertEqual(tryb_roboczego, 0o700)
        self.assertTrue(cel_cp.startswith("/proc/"), cel_cp)
        self.assertEqual(zawartosc_katalogu_docelowego, [])
        self.assertTrue((self.cel / "katalog" / "glebiej" / "a.txt").exists())
        self.assertEqual(os.listdir(self.ofiara), [])
        self.assertFalse(self.robocze.exists())

    def test_przeniesienie_miedzy_dyskami_tez_kopiuje_do_katalogu_roboczego(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        prawdziwe = kosz_wpisy._uruchom
        widziane = []

        def podgladaj(polecenie, limit):
            if polecenie[0].endswith("/cp"):
                widziane.append((polecenie[-1], sorted(os.listdir(self.cel))))
            return prawdziwe(polecenie, limit)

        with mock.patch.object(k, "_na_innym_dysku", return_value=True), mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", side_effect=podgladaj):
            self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertTrue(widziane[0][0].startswith("/proc/"))
        self.assertEqual(widziane[0][1], [])
        self.assertTrue((self.cel / "katalog").exists())

    def test_brak_prywatnego_katalogu_i_zapisywalny_cel_to_odmowa(self) -> None:
        with mock.patch("danaco_diagnostic.kosz_wpisy._korzen_systemu_plikow", return_value=None):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "katalog-niebezpieczny")
            os.chmod(self.cel, 0o770)
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "katalog-niebezpieczny")
            os.chmod(self.cel, 0o1777)
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "katalog-niebezpieczny")
        self.assertEqual((os.listdir(self.cel), self.tymczasowe()), ([], []))

    def test_brak_prywatnego_katalogu_i_cel_tylko_dla_wlasciciela_kopiuje_do_celu(self) -> None:
        os.chmod(self.cel, 0o755)
        with mock.patch("danaco_diagnostic.kosz_wpisy._korzen_systemu_plikow", return_value=None), \
                mock.patch("danaco_diagnostic.kosz_wpisy._katalogi_do_sprawdzenia", side_effect=lambda rzeczywisty: [rzeczywisty]):
            self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual(os.listdir(self.cel), ["plik.txt"])

    def test_podstawiony_katalog_roboczy_nie_jest_uzywany(self) -> None:
        # Dowiązanie, katalog z zapisem dla innych i katalog cudzego właściciela nie nadają się na katalog roboczy.
        os.symlink(self.ofiara, self.robocze)
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "katalog-niebezpieczny")
        self.assertEqual(os.listdir(self.ofiara), [])
        os.unlink(self.robocze)
        os.mkdir(self.robocze, 0o755)
        os.chmod(self.robocze, 0o755)
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "katalog-niebezpieczny")
        self.assertEqual(os.listdir(self.robocze), [])
        os.chmod(self.robocze, 0o700)
        self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertTrue((self.cel / "plik.txt").exists())
        self.assertFalse(self.robocze.exists())

    def test_zly_typ_kopii_jest_odrzucony(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        prawdziwe = kosz_wpisy._uruchom

        def podstawia_dowiazanie(polecenie, limit):
            if polecenie[0].endswith("/cp"):
                os.symlink(self.ofiara, polecenie[-1])
                return mock.Mock(returncode=0)
            return prawdziwe(polecenie, limit)

        with mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", side_effect=podstawia_dowiazanie):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/katalog", self.k + "/cel"), "kopiowanie-nieudane")
        self.assertEqual((os.listdir(self.cel), os.listdir(self.ofiara), self.robocze.exists()), ([], [], False))

    def test_blad_zdejmowania_bitow_przerywa_operacje_i_sprzata(self) -> None:
        with mock.patch.object(k, "zdejmij_bity_specjalne", side_effect=OSError(errno.ELOOP, "Too many levels of symbolic links")):
            with self.assertRaises(OSError):
                self.kopiuj(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertEqual((os.listdir(self.cel), self.robocze.exists()), ([], False))

    def test_wpis_zamieniony_na_dowiazanie_w_trakcie_zdejmowania_bitow_to_blad(self) -> None:
        drzewo = self.zrodlo / "drzewo"
        drzewo.mkdir()
        (drzewo / "f").write_text("x")
        os.chmod(drzewo / "f", 0o4755)
        prawdziwy = os.stat

        def podmien_po_stat(sciezka, *argumenty, **nazwane):
            wynik = prawdziwy(sciezka, *argumenty, **nazwane)
            if sciezka == "f" and nazwane.get("dir_fd") is not None:
                os.unlink("f", dir_fd=nazwane["dir_fd"])
                os.symlink(self.ofiara, "f", dir_fd=nazwane["dir_fd"])
            return wynik

        with mock.patch.object(k.os, "stat", podmien_po_stat):
            with self.assertRaises(OSError) as kontekst:
                k.zdejmij_bity_specjalne(str(drzewo), time.monotonic() + 60)
        self.assertEqual(kontekst.exception.errno, errno.ELOOP)

    def test_kopia_z_gniazdem_i_potokiem_nie_psuje_zdejmowania_bitow(self) -> None:
        drzewo = self.zrodlo / "drzewo"
        drzewo.mkdir()
        os.mkfifo(drzewo / "potok")
        k.zdejmij_bity_specjalne(str(drzewo), time.monotonic() + 60)
        self.assertTrue(stat.S_ISFIFO(os.lstat(drzewo / "potok").st_mode))

    def test_przywracanie_z_kosza_tez_kopiuje_do_katalogu_roboczego(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        from contextlib import ExitStack
        (self.kosz / "wpis").write_text("z kosza")
        wpis = kosz_wpisy.Wpis(Korzen(str(self.kosz), self.k), str(self.kosz / "wpis"), "wpis", "plik.txt", str(self.cel))
        widziane = []
        prawdziwe = kosz_wpisy._uruchom

        def podgladaj(polecenie, limit):
            if polecenie[0].endswith("/cp"):
                widziane.append((polecenie[-1], sorted(os.listdir(self.cel))))
            return prawdziwe(polecenie, limit)

        with ExitStack() as stos, mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", side_effect=podgladaj):
            tymczasowy = kosz_wpisy._skopiuj(wpis.sciezka, e.otworz_katalog(stos, str(self.cel)), "plik.txt", stos)
            self.assertTrue(tymczasowy.startswith("/proc/"))
            self.assertEqual(Path(tymczasowy).read_text(encoding="utf-8"), "z kosza")
        self.assertEqual(widziane[0][1], [])


class TestMiejscaKataloguRoboczego(PodstawaKopiowania):
    """Gdzie powstaje katalog roboczy, kiedy znika i kiedy go nie wolno zakładać."""

    def setUp(self) -> None:
        super().setUp()
        self.robocze = self.katalog / NAZWA_KATALOGU_ROBOCZEGO
        self.urzadzenie = os.stat(self.katalog).st_dev
        # Urządzenie umowne, na pewno inne niż system plików „/”: testy wyboru korzenia dostają montowania z atrapy
        # (`_odczyt_montowan_z_typem`), więc nie mogą zależeć od tego, na jakim dysku leży katalog tymczasowy tej maszyny.
        self.urzadzenie_umowne = os.stat("/").st_dev + 1

    def korzen(self, montowania, rzeczywisty=None):
        with mock.patch("danaco_diagnostic.kosz_wpisy._odczyt_montowan_z_typem", return_value=montowania):
            return korzen_systemu_plikow(rzeczywisty or self.k + "/cel", self.urzadzenie_umowne)

    def test_katalog_roboczy_jest_w_korzeniu_systemu_plikow_a_nie_w_montowaniu_wiazanym(self) -> None:
        dev = self.urzadzenie_umowne
        montowania = [(dev, "/", "/dane", "ext4"), (dev, "/wolumeny/baza/_data", "/var/lib/docker/volumes/baza/_data", "ext4"), (dev, "/projekty", "/projekty", "ext4")]
        self.assertEqual(self.korzen(montowania, "/var/lib/docker/volumes/baza/_data/pg"), "/dane")
        self.assertEqual(self.korzen(montowania, "/projekty/x"), "/dane")
        self.assertIsNone(self.korzen([montowania[1], montowania[2]]))

    def test_katalog_roboczy_nie_powstaje_na_systemie_plikow_root_ani_w_pamieci(self) -> None:
        dev = self.urzadzenie_umowne
        for typ in ("tmpfs", "ramfs", "devtmpfs", "overlay"):
            self.assertIsNone(self.korzen([(dev, "/", "/tmp", typ)]), typ)
        self.assertEqual(self.korzen([(dev, "/", "/dane", "ext4")]), "/dane")
        with mock.patch("danaco_diagnostic.kosz_wpisy.os.stat", return_value=SimpleNamespace(st_dev=dev)):
            self.assertIsNone(self.korzen([(dev, "/", "/", "ext4")]))

    def test_wiele_korzeni_tego_samego_systemu_plikow_wybiera_ten_ze_sciezka_celu(self) -> None:
        dev = self.urzadzenie_umowne
        montowania = [(dev, "/", "/a", "ext4"), (dev, "/", "/b/c", "ext4")]
        self.assertEqual(self.korzen(montowania, "/b/c/x"), "/b/c")
        self.assertEqual(self.korzen(montowania, "/inne"), "/a")

    def test_katalog_roboczy_znika_po_operacji_gdy_jest_pusty(self) -> None:
        self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertFalse(self.robocze.exists())
        with mock.patch.object(k, "_na_innym_dysku", return_value=True):
            self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertFalse(self.robocze.exists())
        self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/brak", self.k + "/cel"), "nie-ma")
        self.assertFalse(self.robocze.exists())

    def test_niepusty_katalog_roboczy_zostaje_a_operacja_sie_udaje(self) -> None:
        self.robocze.mkdir(mode=0o700)
        os.chmod(self.robocze, 0o700)
        (self.robocze / "cudza-kopia").write_text("inna operacja")
        self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual(os.listdir(self.robocze), ["cudza-kopia"])
        self.assertTrue((self.cel / "plik.txt").exists())

    def test_katalog_roboczy_znika_dopiero_po_zamknieciu_stosu(self) -> None:
        with contextlib.ExitStack() as stos:
            sciezka = prywatny_katalog_roboczy(stos, self.k + "/cel")
            self.assertIsNotNone(sciezka)
            self.assertTrue(self.robocze.is_dir())
        self.assertFalse(self.robocze.exists())

    def test_korzen_zapisywalny_dla_innych_nie_dostaje_katalogu_roboczego(self) -> None:
        for tryb in (0o777, 0o1777, 0o770, 0o775):
            os.chmod(self.katalog, tryb)
            with self.subTest(tryb=oct(tryb)), contextlib.ExitStack() as stos:
                self.assertIsNone(prywatny_katalog_roboczy(stos, self.k + "/cel"))
                self.assertFalse(self.robocze.exists())
        os.chmod(self.katalog, 0o700)

    def test_korzen_dysku_danych_to_punkt_montowania_katalogu_a_dla_brakujacego_katalogu_nic(self) -> None:
        self.assertEqual(korzen_dysku_danych(self.k + "/cel"), str(self.katalog))
        self.assertIsNone(korzen_dysku_danych(self.k + "/brak/nie-ma"))

    def test_zapisywalny_przodek_celu_blokuje_kopie_wprost_do_celu(self) -> None:
        os.chmod(self.cel, 0o755)
        os.chmod(self.katalog, 0o775)
        with mock.patch("danaco_diagnostic.kosz_wpisy._korzen_systemu_plikow", return_value=None):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "katalog-niebezpieczny")
        os.chmod(self.katalog, 0o700)
        self.assertEqual((os.listdir(self.cel), self.tymczasowe()), ([], []))

    def test_kopia_wprost_do_celu_wymaga_wszystkich_przodkow_bez_zapisu_dla_innych(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        sprawdzone = kosz_wpisy._katalogi_do_sprawdzenia(self.k + "/cel")
        self.assertEqual(sprawdzone[0], self.k + "/cel")
        self.assertEqual(sprawdzone[-1], "/")
        self.assertIn(self.k, sprawdzone)

    def test_kopia_w_katalogu_roboczym_na_innym_montowaniu_niz_cel_idzie_przez_wspolne_montowanie(self) -> None:
        # Korzeń systemu plików (katalog roboczy) i cel w montowaniu wiązanym: zwykłe przemianowanie daje EXDEV.
        korzen = self.katalog / "korzen"
        korzen.mkdir(mode=0o700)
        prawdziwe = k.przemianuj_bez_nadpisania
        proby = []

        def exdev_za_pierwszym_razem(zrodlo, cel):
            proby.append((zrodlo, cel))
            if len(proby) == 1:
                raise OSError(errno.EXDEV, "Invalid cross-device link", cel)
            prawdziwe(zrodlo, cel)

        montowania = [(self.urzadzenie, "/", self.k), (self.urzadzenie, "/korzen", str(korzen)), (self.urzadzenie, "/cel", str(self.cel))]
        with mock.patch("danaco_diagnostic.kosz_wpisy._korzen_systemu_plikow", return_value=str(korzen)), \
                mock.patch("danaco_diagnostic.kosz_wpisy.przemianuj_bez_nadpisania", exdev_za_pierwszym_razem), \
                mock.patch("danaco_diagnostic.kosz_wpisy.odczyt_montowan", return_value=montowania):
            self.kopiuj(self.k + "/zrodlo/katalog", self.k + "/cel")
        self.assertEqual(len(proby), 2)
        self.assertTrue((self.cel / "katalog" / "glebiej" / "a.txt").exists())
        self.assertEqual((os.listdir(korzen), self.tymczasowe()), ([], []))

    def test_exdev_bez_wspolnego_montowania_to_odmowa_a_nie_cicha_kopia(self) -> None:
        def zawsze_exdev(zrodlo, cel):
            raise OSError(errno.EXDEV, "Invalid cross-device link", cel)

        with mock.patch("danaco_diagnostic.kosz_wpisy.przemianuj_bez_nadpisania", zawsze_exdev), \
                mock.patch("danaco_diagnostic.kosz_wpisy.odczyt_montowan", return_value=[]):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/plik.txt", self.k + "/cel"), "blad-systemu")
        self.assertEqual((os.listdir(self.cel), self.tymczasowe(), self.robocze.exists()), ([], [], False))


class TestWspolnegoMontowania(PodstawaKopiowania):
    """Przeniesienie między montowaniami wiązanymi jednego dysku idzie przez wspólne montowanie, na deskryptorach."""

    def setUp(self) -> None:
        super().setUp()
        self.urzadzenie = os.stat(self.katalog).st_dev
        self.zrodlo_bind = (self.urzadzenie, "/zrodlo", self.k + "/zrodlo")
        self.cel_bind = (self.urzadzenie, "/cel", self.k + "/cel")
        self.wspolne = (self.urzadzenie, "/", self.k)
        prawdziwe = k.przemianuj_bez_nadpisania
        self.wywolania = []
        self.wspolne_wywolania = []

        def exdev_przy_pierwszej_probie(zrodlo, cel):
            self.wywolania.append((zrodlo, cel))
            raise OSError(errno.EXDEV, "Invalid cross-device link", cel)

        def zapamietaj_przemianowanie(zrodlo, cel):
            self.wspolne_wywolania.append((zrodlo, cel))
            prawdziwe(zrodlo, cel)

        for zalozenie in (mock.patch.object(k, "przemianuj_bez_nadpisania", exdev_przy_pierwszej_probie),
                          mock.patch("danaco_diagnostic.kosz_wpisy.przemianuj_bez_nadpisania", zapamietaj_przemianowanie)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def przenies_z_montowaniami(self, montowania, **reszta):
        with mock.patch("danaco_diagnostic.kosz_wpisy.odczyt_montowan", return_value=montowania), mock.patch.object(k, "_usun_na_stale") as usun:
            wynik = self.przenies(self.k + "/zrodlo/katalog", self.k + "/cel", **reszta)
        return wynik, usun

    def test_wspolne_montowanie_przemianowuje_bez_kopiowania_i_kasowania(self) -> None:
        wynik, usun = self.przenies_z_montowaniami([self.wspolne, self.zrodlo_bind, self.cel_bind])
        self.assertNotIn("miedzy_dyskami", wynik)
        self.assertEqual((len(self.wywolania), len(self.wspolne_wywolania)), (1, 1))
        pid = f"/proc/{os.getpid()}/fd/"
        self.assertTrue(all(sciezka.startswith(pid) for sciezka in self.wspolne_wywolania[0]), self.wspolne_wywolania)
        usun.assert_not_called()
        self.assertEqual(((self.cel / "katalog" / "glebiej" / "a.txt").read_text(), (self.zrodlo / "katalog").exists()), ("a", False))

    def test_bez_wspolnego_montowania_zostaje_kopia(self) -> None:
        wynik, _ = self.przenies_z_montowaniami([self.zrodlo_bind, self.cel_bind])
        self.assertTrue(wynik["miedzy_dyskami"])
        self.assertTrue((self.cel / "katalog" / "glebiej" / "a.txt").exists())

    def test_wspolne_montowanie_z_innymi_katalogami_nie_przekierowuje_przeniesienia(self) -> None:
        # Mock „wspólnego montowania” ma własne katalogi o tych samych nazwach: samestat odrzuca je i przenoszenie nie trafia do nich.
        mock_montowania = self.katalog / "mock_montowania"
        (mock_montowania / "zrodlo").mkdir(parents=True)
        (mock_montowania / "cel").mkdir()
        wynik, _ = self.przenies_z_montowaniami([(self.urzadzenie, "/", str(mock_montowania)), self.zrodlo_bind, self.cel_bind])
        self.assertTrue(wynik["miedzy_dyskami"])
        self.assertEqual((os.listdir(mock_montowania / "zrodlo"), os.listdir(mock_montowania / "cel")), ([], []))
        self.assertTrue((self.cel / "katalog").exists())

    def test_dowiazanie_na_drodze_do_katalogu_we_wspolnym_montowaniu_nie_jest_rozwijane(self) -> None:
        mock_montowania = self.katalog / "mock_montowania"
        mock_montowania.mkdir()
        os.symlink(self.zrodlo, mock_montowania / "zrodlo")
        os.symlink(self.cel, mock_montowania / "cel")
        wynik, _ = self.przenies_z_montowaniami([(self.urzadzenie, "/", str(mock_montowania)), self.zrodlo_bind, self.cel_bind])
        self.assertTrue(wynik["miedzy_dyskami"])

    def test_inne_urzadzenie_wspolnego_montowania_jest_pomijane(self) -> None:
        wynik, _ = self.przenies_z_montowaniami([(self.urzadzenie + 1, "/", self.k), self.zrodlo_bind, self.cel_bind])
        self.assertTrue(wynik["miedzy_dyskami"])


class TestTerminuOperacji(PodstawaKopiowania):
    def test_jeden_termin_obejmuje_cala_operacje(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        przekazane = []
        prawdziwa = kosz_wpisy.skopiuj_obok

        def zapamietaj(*a, **kw):
            przekazane.append(kw["termin"])
            return prawdziwa(*a, **kw)

        przed = time.monotonic()
        with mock.patch.object(k, "skopiuj_obok", zapamietaj):
            self.kopiuj(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual(len(przekazane), 1)
        self.assertTrue(przed + k.LIMIT_KOPIOWANIA_S <= przekazane[0] <= time.monotonic() + k.LIMIT_KOPIOWANIA_S)

    def test_limit_kopiowania_jest_krotszy_od_limitu_uslugi(self) -> None:
        from danaco_diagnostic import serwer
        self.assertLess(k.LIMIT_KOPIOWANIA_S, serwer.LIMIT_KOPIOWANIA_PLIKOW_S)

    def test_przekroczony_termin_przerywa_przed_kopiowaniem(self) -> None:
        with mock.patch.object(k, "LIMIT_KOPIOWANIA_S", -1):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo", self.k + "/cel"), "limit-czasu")
        self.assertEqual((os.listdir(self.cel), self.tymczasowe()), ([], []))

    def test_termin_przekroczony_w_porownaniu_drzew_sprzata_plik_tymczasowy(self) -> None:
        with mock.patch.object(k, "_na_innym_dysku", return_value=True), \
                mock.patch("danaco_diagnostic.kosz_wpisy._odcisk", side_effect=TimeoutError()):
            self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/katalog", self.k + "/cel"), "limit-czasu")
        self.assertTrue((self.zrodlo / "katalog").exists())
        self.assertEqual((os.listdir(self.cel), self.tymczasowe()), ([], []))

    def test_termin_przekroczony_w_programie_cp_sprzata_plik_tymczasowy(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        prawdziwe = kosz_wpisy._uruchom

        def cp_trwa_za_dlugo(polecenie, limit):
            if polecenie[0].endswith("/rm"):
                return prawdziwe(polecenie, limit)
            os.makedirs(polecenie[-1])
            raise subprocess.TimeoutExpired(polecenie, limit)

        with mock.patch("danaco_diagnostic.kosz_wpisy._uruchom", side_effect=cp_trwa_za_dlugo):
            self.assertEqual(self.kod(self.kopiuj, self.k + "/zrodlo/katalog", self.k + "/cel"), "limit-czasu")
        self.assertEqual((os.listdir(self.cel), self.tymczasowe()), ([], []))

    def test_porownanie_drzew_respektuje_termin(self) -> None:
        from danaco_diagnostic import kosz_wpisy
        self.assertEqual(kosz_wpisy._odcisk(self.k + "/zrodlo")[0] > 3, True)
        with self.assertRaises(TimeoutError):
            kosz_wpisy._odcisk(self.k + "/zrodlo", time.monotonic() - 1)


class TestWykonawcyKopiowania(PodstawaKopiowania):
    def test_operacje_przechodza_przez_wykonawce_z_koszem_tylko_do_odczytu(self) -> None:
        wykonaj = w.wykonawca(mock.Mock(), self.kosz)
        wynik = wykonaj("kopiuj", {"sciezka": self.k + "/zrodlo/plik.txt", "katalog": self.k + "/cel"}, self.z_koszem, io.BytesIO(), io.BytesIO())
        self.assertEqual(wynik["status"], "skopiowano")
        with self.assertRaises(BladPliku) as kontekst:
            wykonaj("przenies", {"sciezka": self.k + "/cel/plik.txt", "katalog": self.k + "/kosz"}, self.z_koszem, io.BytesIO(), io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")

    def test_wyczerpany_czas_to_odmowa_a_nie_awaria(self) -> None:
        wykonaj = w.wykonawca(mock.Mock(), None)
        with mock.patch("danaco_diagnostic.kosz_wpisy.rozmiar_drzewa", side_effect=TimeoutError()):
            with self.assertRaises(BladPliku) as kontekst:
                wykonaj("kopiuj", {"sciezka": self.k + "/zrodlo", "katalog": self.k + "/cel"}, self.z_koszem, io.BytesIO(), io.BytesIO())
        self.assertEqual(kontekst.exception.kod, "limit-czasu")

