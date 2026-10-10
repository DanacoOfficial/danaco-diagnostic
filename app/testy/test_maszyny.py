import contextlib
import sys
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

from danaco_diagnostic import maszyny
from danaco_diagnostic.maszyny import BladMaszyn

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

    def test_maszyna_bez_sesji_jest_podejrzana_ale_bez_przycisku(self) -> None:
        wynik = self.opisz(maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertEqual((wynik[0]["stan"], wynik[0]["podejrzenie_zawieszenia"], wynik[0]["akcje"]), ("dziala", True, []))
        self.assertIn("nie jest przypisana do żadnej sesji", wynik[0]["powod_podejrzenia"])
        self.assertIn("ponowne uruchomienie usługi danaco-srodowiska", wynik[0]["powod_podejrzenia"])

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
        self.assertIn("Nikt nie korzysta z maszyny od", bezczynna[0]["powod_podejrzenia"])
        za_dluga = self.opisz(sesje=[{**SESJA, "trwa_s": 20000}], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertIn("Sesja trwa już", za_dluga[0]["powod_podejrzenia"])

    def test_serwer_bez_stref_nie_jest_bledem(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=None))
        with mock.patch("danaco_diagnostic.kontekst.dziennik") as dziennik:
            wynik = maszyny.zbierz(k)
        self.assertEqual(wynik, {"dostepne": True, "powod": None, "strefy": []})
        dziennik.blad_zrodla.assert_not_called()

    def test_niedostepny_posrednik_daje_sekcje_niedostepna(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))
        with mock.patch("danaco_diagnostic.maszyny.zapytaj", side_effect=BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska) nie działa.")):
            wynik = maszyny.zbierz(k)
        self.assertEqual((wynik["dostepne"], wynik["strefy"]), (False, []))
        self.assertIn("nie działa", wynik["powod"])

    def test_brak_kodu_posrednika_nie_przerywa_oceny_maszyn(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        opis = strefa(sesje=[{**SESJA, "bezczynna_s": 5000}], maszyny={"1": "działa", "2": "zatrzymana"})
        with bez_kodu_posrednika():
            wynik = maszyny.opisz_strefe(ustawienia, 1_790_000_000.0, opis)["maszyny"]
        self.assertTrue(wynik[0]["podejrzenie_zawieszenia"])
        self.assertIn("Nikt nie korzysta z maszyny od", wynik[0]["powod_podejrzenia"])

    def test_katalog_strefy_z_konfiguracji_uslugi_maszyn(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))
        konfiguracja = mock.Mock(strefy={"windows": mock.Mock(katalog=Path("/danaco-nexus/danaco-vm-windows"))})
        with mock.patch("danaco_diagnostic.maszyny.zapytaj", return_value={"windows": strefa(strefa="windows"), "linux": strefa()}), \
                mock.patch("danaco_diagnostic.maszyny._moduly", return_value=(konfiguracja, None)):
            wynik = maszyny.zbierz(k)
        self.assertEqual({s["strefa"]: s["katalog"] for s in wynik["strefy"]}, {"windows": "/danaco-nexus/danaco-vm-windows", "linux": None})
        with mock.patch("danaco_diagnostic.maszyny._moduly", side_effect=ValueError("zły plik")):
            self.assertEqual(maszyny.katalogi_stref(k.ustawienia), {})

    def test_zapytanie_bez_kodu_posrednika_to_czytelny_blad(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        with bez_kodu_posrednika(), self.assertRaises(BladMaszyn) as kontekst:
            maszyny.zapytaj(ustawienia, {"op": "strefy"}, 1.0)
        self.assertEqual(str(kontekst.exception), "Nie udało się wczytać kodu usługi maszyn wirtualnych.")


class FalszywePolaczenie:
    """Połączenie z pośrednikiem stref, które zapisuje wysłany nagłówek i oddaje zadane ramki odpowiedzi."""

    wyslane: ClassVar[list[dict]] = []
    ramki_odpowiedzi: ClassVar[list[dict]] = []

    def __init__(self, sciezka: str, czas_s: float) -> None:
        self.sciezka = sciezka

    def wyslij(self, naglowek: dict) -> None:
        FalszywePolaczenie.wyslane.append(naglowek)

    def ramki(self):
        yield from FalszywePolaczenie.ramki_odpowiedzi

    def zamknij(self) -> None:
        pass


class TestZatrzymaniaMaszyny(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        FalszywePolaczenie.wyslane = []
        konfiguracja = mock.Mock(gniazdo=self.katalog / "api.sock", role={})
        zalozenie = mock.patch.object(maszyny, "_moduly", return_value=(konfiguracja, FalszywePolaczenie))
        self.moduly = zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))

    def odpowiedz(self, **ramka) -> None:
        FalszywePolaczenie.ramki_odpowiedzi = [{"typ": "postep", "tekst": "Zatrzymywanie maszyny"}, {"typ": "koniec", **ramka}]

    def test_zakonczona_sesja(self) -> None:
        self.odpowiedz(ok=True, wynik={"zakonczono": True, "gniazdo": 1})
        self.assertEqual(maszyny.zatrzymaj(self.k, "linux", 1), {"zakonczono": True, "gniazdo": 1})
        self.assertEqual(FalszywePolaczenie.wyslane, [{"op": "koniec", "strefa": "linux", "wymus": True, "gniazdo": 1, "zadanie": "danaco-diagnostic"}])

    def test_gniazdo_bez_sesji_to_blad_a_nie_sukces(self) -> None:
        self.odpowiedz(ok=True, wynik={"sesja": None})
        with self.assertRaises(BladMaszyn) as kontekst:
            maszyny.zatrzymaj(self.k, "linux", 2)
        self.assertIn("W gnieździe 2 strefy linux nie ma sesji", str(kontekst.exception))

    def test_niezrozumiala_odpowiedz_to_blad(self) -> None:
        self.odpowiedz(ok=True, wynik=None)
        with self.assertRaises(BladMaszyn) as kontekst:
            maszyny.zatrzymaj(self.k, "linux", 1)
        self.assertIn("nie potwierdziła zatrzymania", str(kontekst.exception))

    def test_odmowa_posrednika(self) -> None:
        self.odpowiedz(ok=False, blad="trwa kilka sesji — wskaż gniazdo (--gniazdo N)")
        with self.assertRaises(BladMaszyn) as kontekst:
            maszyny.zatrzymaj(self.k, "linux", 1)
        self.assertEqual(str(kontekst.exception), "trwa kilka sesji — wskaż gniazdo (--gniazdo N)")

    def test_gniazdo_zero_nie_trafia_do_posrednika(self) -> None:
        with self.assertRaises(BladMaszyn):
            maszyny.zatrzymaj(self.k, "linux", 0)
        self.moduly.assert_not_called()
        self.assertEqual(FalszywePolaczenie.wyslane, [])


@unittest.skipUnless(__import__("os").path.exists("/run/danaco-srodowiska/api.sock"), "brak pośrednika stref na tym serwerze")
class TestNaZywoPosrednika(PrzypadekZKatalogiem):
    def test_stan_stref_z_prawdziwego_posrednika(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod="/danaco-nexus/danaco-services/vm-broker"))
        wynik = maszyny.zbierz(k)
        if wynik["dostepne"] is False and "Brak dostępu" in (wynik["powod"] or ""):
            self.skipTest("konto testu nie ma dostępu do gniazda pośrednika")
        self.assertTrue(wynik["dostepne"], wynik["powod"])
        self.assertEqual({s["strefa"] for s in wynik["strefy"]}, {"android", "linux", "windows"})
        for strefa_wpis in wynik["strefy"]:
            self.assertEqual(len(strefa_wpis["maszyny"]), strefa_wpis["gniazda"])


if __name__ == "__main__":
    unittest.main()
