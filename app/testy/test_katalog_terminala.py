"""Katalog startowy terminala: operacja eksploratora `katalog-terminala` (istnienie, rodzaj, kosz po obiekcie, dostęp konta) i jej wykonawca."""

import io
import json
import os
import pwd
from unittest import mock

from danaco_diagnostic import eksplorator, katalog_terminala
from danaco_diagnostic.eksplorator import BladPliku, ZasadyKosza
from danaco_diagnostic.kosz_wpisy import Korzen

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

KONTO = pwd.getpwuid(os.geteuid()).pw_name


class TestSprawdzeniaKatalogu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.k = str(self.katalog)
        (self.katalog / "projekt" / "src").mkdir(parents=True)
        (self.katalog / "plik.txt").write_text("x", encoding="utf-8")
        self.kosz = self.katalog / "kosz"
        (self.kosz / "wpis").mkdir(parents=True)
        self.korzenie = [Korzen(str(self.kosz), self.k)]

    def sprawdz(self, sciezka: object, konto: object = KONTO) -> dict:
        return katalog_terminala.sprawdz({"sciezka": sciezka, "konto": konto}, self.korzenie)

    def kod(self, sciezka: object, konto: object = KONTO) -> str:
        with self.assertRaises(BladPliku) as kontekst:
            self.sprawdz(sciezka, konto)
        return kontekst.exception.kod

    def test_istniejacy_katalog_daje_sciezke_rzeczywista(self) -> None:
        self.assertEqual(self.sprawdz(self.k + "/projekt/src"), {"sciezka": self.k + "/projekt/src"})
        self.assertEqual(self.sprawdz(self.k + "/projekt/../projekt//src/"), {"sciezka": self.k + "/projekt/src"})

    def test_dowiazanie_jest_rozwijane_do_katalogu_docelowego(self) -> None:
        os.symlink(self.k + "/projekt", self.k + "/skrot")
        self.assertEqual(self.sprawdz(self.k + "/skrot/src"), {"sciezka": self.k + "/projekt/src"})

    def test_brak_plik_i_zla_sciezka_sa_odrzucone(self) -> None:
        self.assertEqual(self.kod(self.k + "/nie-ma"), "nie-ma")
        self.assertEqual(self.kod(self.k + "/plik.txt"), "nie-katalog")
        for zla in ("wzgledna/sciezka", "", None, 5, "/a\x00b", "/" + "a" * 5000):
            with self.subTest(zla=zla):
                self.assertEqual(self.kod(zla), "sciezka-niepoprawna")

    def test_znaki_sterujace_w_sciezce_sa_odrzucone(self) -> None:
        (self.katalog / "nowy\nwiersz").mkdir()
        self.assertEqual(self.kod(self.k + "/nowy\nwiersz"), "sciezka-niepoprawna")
        self.assertEqual(self.kod(self.k + "/projekt\x1b[31m"), "sciezka-niepoprawna")

    def test_kosz_i_jego_wnetrze_sa_odrzucone_takze_przez_alias(self) -> None:
        os.symlink(str(self.kosz), self.k + "/alias-kosza")
        for sciezka in (str(self.kosz), str(self.kosz / "wpis"), self.k + "/alias-kosza", self.k + "/alias-kosza/wpis"):
            with self.subTest(sciezka=sciezka):
                with self.assertRaises(BladPliku) as kontekst:
                    self.sprawdz(sciezka)
                self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")
                self.assertIn("Terminala nie otwiera się w koszu", kontekst.exception.komunikat)

    def test_kosz_po_obiekcie_bez_wspolnej_sciezki(self) -> None:
        """Ten sam katalog kosza pod inną ścieżką (np. montowanie wiązane) rozpoznaje sprawdzenie na deskryptorze, a nie tekst ścieżki."""
        with mock.patch.object(katalog_terminala.kopiowanie, "poza_koszem"):
            with self.assertRaises(BladPliku) as kontekst:
                self.sprawdz(str(self.kosz / "wpis"))
        self.assertEqual(kontekst.exception.kod, "kosz-tylko-odczyt")

    def test_konto_niepoprawne_albo_nieznane(self) -> None:
        self.assertEqual(self.kod(self.k + "/projekt", "Zle Konto"), "dane-niepoprawne")
        self.assertEqual(self.kod(self.k + "/projekt", "root\n"), "dane-niepoprawne")  # `$` przepuszczał końcowy znak nowego wiersza
        self.assertEqual(self.kod(self.k + "/projekt", None), "dane-niepoprawne")
        self.assertEqual(self.kod(self.k + "/projekt", "konto-ktorego-nie-ma"), "konto-nieznane")

    def test_katalog_bez_prawa_wejscia_dla_konta_jest_odrzucony(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("Root wchodzi do każdego katalogu; próbę z tożsamością konta sprawdza test_proba_z_tozsamoscia_konta.")
        zamkniety = self.katalog / "zamkniety"
        (zamkniety / "w").mkdir(parents=True)
        zamkniety.chmod(0o600)
        self.addCleanup(zamkniety.chmod, 0o755)
        with self.assertRaises(BladPliku) as kontekst:
            self.sprawdz(str(zamkniety))
        self.assertEqual(kontekst.exception.kod, "brak-dostepu")
        self.assertIn(KONTO, kontekst.exception.komunikat)

    def test_proba_z_tozsamoscia_konta(self) -> None:
        if os.geteuid() != 0:
            self.skipTest("Zmiana tożsamości procesu wymaga roota.")
        nobody = pwd.getpwnam("nobody")
        zamkniety = self.katalog / "tylko-root"
        zamkniety.mkdir(mode=0o700)
        self.assertFalse(katalog_terminala.konto_wejdzie(str(zamkniety), nobody))
        self.assertTrue(katalog_terminala.konto_wejdzie("/", nobody))


class TestWykonawcy(PrzypadekZKatalogiem):
    def test_operacja_przez_main_eksploratora_i_przepuszczanie_innych(self) -> None:
        dalej = mock.Mock(return_value={"z": "dalej"})
        wykonaj = katalog_terminala.wykonawca(dalej, None)
        zasady = ZasadyKosza(None)
        self.assertEqual(wykonaj("lista", {"sciezka": "/"}, zasady, io.BytesIO(), io.BytesIO()), {"z": "dalej"})
        wyjscie = io.BytesIO()
        with mock.patch("sys.stdout", mock.Mock(buffer=wyjscie)):
            kod = eksplorator.main(katalog_terminala.OPERACJA, json.dumps({"sciezka": str(self.katalog), "konto": KONTO}), zasady, wykonaj)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wyjscie.getvalue()), {"sciezka": str(self.katalog)})

    def test_odmowa_przez_main_to_kod_2_z_json(self) -> None:
        wykonaj = katalog_terminala.wykonawca(mock.Mock(), None)
        bledy = io.BytesIO()
        with mock.patch("sys.stderr", mock.Mock(buffer=bledy)):
            kod = eksplorator.main(katalog_terminala.OPERACJA, json.dumps({"sciezka": str(self.katalog / "brak"), "konto": KONTO}), ZasadyKosza(None), wykonaj)
        self.assertEqual(kod, eksplorator.KOD_ODMOWY)
        self.assertEqual(json.loads(bledy.getvalue())["kod"], "nie-ma")
        with self.assertRaises(BladPliku):
            wykonaj(katalog_terminala.OPERACJA, ["nie", "slownik"], ZasadyKosza(None), io.BytesIO(), io.BytesIO())

    def test_polecenie_pliki_programu_obsluguje_operacje(self) -> None:
        """Ten sam łańcuch wykonawców co na serwerze (`danaco-diagnostic pliki katalog-terminala -`), z parametrami na standardowym wejściu."""
        from danaco_diagnostic import __main__ as program
        from danaco_diagnostic.pliki_serwerow import OPERACJE_DO_ODCZYTU
        self.assertIn(katalog_terminala.OPERACJA, OPERACJE_DO_ODCZYTU)
        argumenty = program.zbuduj_parser().parse_args(["pliki", katalog_terminala.OPERACJA, "-"])
        wejscie = io.BytesIO(json.dumps({"sciezka": str(self.katalog), "konto": KONTO}).encode("utf-8") + b"\n")
        wyjscie = io.BytesIO()
        with mock.patch("sys.stdin", mock.Mock(buffer=wejscie)), mock.patch("sys.stdout", mock.Mock(buffer=wyjscie)):
            kod = program.polecenie_pliki(ustawienia_probne(self.katalog), argumenty)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wyjscie.getvalue()), {"sciezka": str(self.katalog)})
