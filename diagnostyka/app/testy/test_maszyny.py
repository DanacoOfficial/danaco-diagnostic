import contextlib
import sys
import unittest
from unittest import mock

from diagnostyka import maszyny
from diagnostyka.maszyny import BladMaszyn

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

SESJA = {"konto": "admin", "zadanie": "admin-cli", "rola": "admin", "tryb": "praca", "gniazdo": 1, "gotowa": True, "trwa_s": 600, "bezczynna_s": 120, "operacji_w_toku": 0}


def strefa(**pola):
    opis = {"strefa": "linux", "gniazda": 2, "wolne_gb": 26.4, "kolejka": [], "sesje": [], "maszyny": {"1": "zatrzymana", "2": "zatrzymana"}}
    opis.update(pola)
    return opis


@contextlib.contextmanager
def bez_kodu_posrednika():
    """Usuwa z pamięci moduły usługi maszyn, żeby test sprawdzał prawdziwe wczytywanie z `srodowiska_kod`."""
    with mock.patch.dict(sys.modules), mock.patch.object(sys, "path", list(sys.path)):
        for nazwa in [n for n in sys.modules if n == "srodowiska" or n.startswith("srodowiska.")]:
            del sys.modules[nazwa]
        yield


class TestMaszyn(PrzypadekZKatalogiem):
    def opisz(self, **pola):
        return maszyny.opisz_strefe(ustawienia_probne(self.katalog), 1_790_000_000.0, strefa(**pola))["maszyny"]

    def test_wszystkie_zatrzymane(self) -> None:
        wynik = self.opisz()
        self.assertEqual([(m["gniazdo"], m["stan"], m["sesja"], m["akcje"], m["podejrzenie_zawieszenia"]) for m in wynik], [(1, "zatrzymana", None, [], False), (2, "zatrzymana", None, [], False)])

    def test_dzialajaca_maszyna_z_sesja(self) -> None:
        wynik = self.opisz(sesje=[SESJA], maszyny={"1": "działa", "2": "zatrzymana"})
        pierwsza = wynik[0]
        self.assertEqual((pierwsza["stan"], pierwsza["sesja"], pierwsza["wlasciciel"], pierwsza["rola"], pierwsza["akcje"]), ("dziala", "admin-cli", "admin", "admin", ["zatrzymaj-maszyne"]))
        self.assertEqual(pierwsza["od"], "2026-09-21T14:03:20Z")
        self.assertFalse(pierwsza["podejrzenie_zawieszenia"])

    def test_maszyna_bez_sesji_jest_podejrzana(self) -> None:
        wynik = self.opisz(maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertEqual((wynik[0]["stan"], wynik[0]["podejrzenie_zawieszenia"], wynik[0]["akcje"]), ("dziala", True, ["zatrzymaj-maszyne"]))
        self.assertIn("nie ma przypisanej sesji", wynik[0]["powod_podejrzenia"])

    def test_sesja_bez_dzialajacej_maszyny_jest_podejrzana(self) -> None:
        wynik = self.opisz(sesje=[SESJA])
        self.assertEqual((wynik[0]["stan"], wynik[0]["podejrzenie_zawieszenia"]), ("zatrzymana", True))
        self.assertEqual(wynik[0]["akcje"], ["zatrzymaj-maszyne"])

    def test_zbyt_dlugi_start(self) -> None:
        sesja = {**SESJA, "gotowa": False, "trwa_s": 1000}
        wynik = self.opisz(sesje=[sesja], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertEqual((wynik[0]["stan"], wynik[0]["podejrzenie_zawieszenia"]), ("uruchamia", True))
        swieza = self.opisz(sesje=[{**sesja, "trwa_s": 20}], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertEqual((swieza[0]["stan"], swieza[0]["podejrzenie_zawieszenia"]), ("uruchamia", False))

    def test_sesja_bezczynna_ponad_limit_roli_i_za_dluga(self) -> None:
        bezczynna = self.opisz(sesje=[{**SESJA, "bezczynna_s": 5000}], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertTrue(bezczynna[0]["podejrzenie_zawieszenia"])
        self.assertIn("bezczynna od", bezczynna[0]["powod_podejrzenia"])
        za_dluga = self.opisz(sesje=[{**SESJA, "trwa_s": 20000}], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertIn("Sesja trwa", za_dluga[0]["powod_podejrzenia"])

    def test_serwer_bez_stref_nie_jest_bledem(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=None))
        with mock.patch("diagnostyka.kontekst.dziennik") as dziennik:
            wynik = maszyny.zbierz(k)
        self.assertEqual(wynik, {"dostepne": False, "powod": maszyny.BRAK_STREF, "strefy": []})
        dziennik.blad_zrodla.assert_not_called()

    def test_niedostepny_posrednik_daje_sekcje_niedostepna(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))
        with mock.patch("diagnostyka.maszyny.zapytaj", side_effect=BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska) nie działa.")):
            wynik = maszyny.zbierz(k)
        self.assertEqual((wynik["dostepne"], wynik["strefy"]), (False, []))
        self.assertIn("nie działa", wynik["powod"])

    def test_brak_kodu_posrednika_nie_przerywa_oceny_maszyn(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        opis = strefa(sesje=[{**SESJA, "bezczynna_s": 5000}], maszyny={"1": "działa", "2": "zatrzymana"})
        with bez_kodu_posrednika():
            wynik = maszyny.opisz_strefe(ustawienia, 1_790_000_000.0, opis)["maszyny"]
        self.assertTrue(wynik[0]["podejrzenie_zawieszenia"])
        self.assertIn("bezczynna od", wynik[0]["powod_podejrzenia"])

    def test_zapytanie_bez_kodu_posrednika_to_czytelny_blad(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        with bez_kodu_posrednika(), self.assertRaises(BladMaszyn) as kontekst:
            maszyny.zapytaj(ustawienia, {"op": "strefy"}, 1.0)
        self.assertEqual(str(kontekst.exception), "Nie udało się wczytać kodu usługi maszyn wirtualnych.")


@unittest.skipUnless(__import__("os").path.exists("/run/danaco-srodowiska/api.sock"), "brak pośrednika stref na tym serwerze")
class TestNaZywoPosrednika(PrzypadekZKatalogiem):
    def test_stan_stref_z_prawdziwego_posrednika(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod="/danaco/uslugi/srodowiska"))
        wynik = maszyny.zbierz(k)
        if wynik["dostepne"] is False and "Brak dostępu" in (wynik["powod"] or ""):
            self.skipTest("konto testu nie ma dostępu do gniazda pośrednika")
        self.assertTrue(wynik["dostepne"], wynik["powod"])
        self.assertEqual({s["strefa"] for s in wynik["strefy"]}, {"android", "linux", "windows"})
        for strefa_wpis in wynik["strefy"]:
            self.assertEqual(len(strefa_wpis["maszyny"]), strefa_wpis["gniazda"])


if __name__ == "__main__":
    unittest.main()
