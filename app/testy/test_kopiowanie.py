import errno
import io
import os
import shlex
import stat
import subprocess
import time
from pathlib import Path
from unittest import mock

from danaco_diagnostic import eksplorator as e
from danaco_diagnostic import kopiowanie as k
from danaco_diagnostic import wlasciwosci as w
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza
from danaco_diagnostic.kosz_wpisy import Korzen

from .podstawa import PrzypadekZKatalogiem


class PodstawaKopiowania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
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
        return [str(p) for p in self.katalog.rglob(".danaco-*")]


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

    def test_wpisy_chronione_nie_sa_przenoszone(self) -> None:
        chroniony = self.k + "/zrodlo/katalog"
        with mock.patch.object(e, "CHRONIONE", frozenset({chroniony})):
            self.assertEqual(self.kod(self.przenies, chroniony, self.k + "/cel"), "sciezka-chroniona")
        wyjscie_przez_kropki = self.k + "/zrodlo/plik.txt" + "/.." * 20 + "/usr"
        self.assertEqual(self.kod(self.przenies, wyjscie_przez_kropki, self.k + "/cel"), "sciezka-chroniona")
        self.assertEqual(self.kod(self.przenies, "/", self.k + "/cel"), "sciezka-chroniona")
        self.assertTrue((self.zrodlo / "katalog").exists())

    def test_zamiana_nie_usunie_wpisu_chronionego(self) -> None:
        (self.cel / "plik.txt").write_text("stary")
        with mock.patch.object(e, "CHRONIONE", frozenset({self.k + "/cel/plik.txt"})):
            self.assertEqual(self.kod(self.przenies, self.k + "/zrodlo/plik.txt", self.k + "/cel", konflikt="zamien"), "sciezka-chroniona")
        self.assertEqual((self.cel / "plik.txt").read_text(), "stary")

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

    def test_montowania_wiazane_tego_samego_dysku(self) -> None:
        prawdziwe = k.przemianuj_bez_nadpisania
        wywolania = []

        def zglos_exdev_za_pierwszym_razem(zrodlo, cel):
            wywolania.append((zrodlo, cel))
            if len(wywolania) == 1:
                raise OSError(errno.EXDEV, "Invalid cross-device link", cel)
            prawdziwe(zrodlo, cel)

        with mock.patch.object(k, "przemianuj_bez_nadpisania", zglos_exdev_za_pierwszym_razem), \
                mock.patch.object(k, "sciezki_jednego_montowania", return_value=(self.k + "/zrodlo/plik.txt", self.k + "/cel/plik.txt")):
            wynik = self.przenies(self.k + "/zrodlo/plik.txt", self.k + "/cel")
        self.assertEqual(len(wywolania), 2)
        self.assertNotIn("miedzy_dyskami", wynik)
        self.assertTrue((self.cel / "plik.txt").exists())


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

