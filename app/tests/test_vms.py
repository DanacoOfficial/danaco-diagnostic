# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import contextlib
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from unittest import mock

from danaco_diagnostic import vms
from danaco_diagnostic.vms import BladMaszyn

from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem, ustawienia_probne

SESJA = {"konto": "admin", "zadanie": "admin-cli", "rola": "admin", "tryb": "praca", "gniazdo": 1, "gotowa": True, "trwa_s": 600, "bezczynna_s": 120, "operacji_w_toku": 0}


def strefa(**pola):
    opis = {"strefa": "linux", "gniazda": 2, "wolne_gb": 26.4, "kolejka": [], "sesje": [], "maszyny": {"1": "zatrzymana", "2": "zatrzymana"}}
    opis.update(pola)
    return opis


@contextlib.contextmanager
def bez_kodu_brokera():
    """Usuwa z pamięci moduły usługi maszyn, żeby test sprawdzał prawdziwe wczytywanie z `srodowiska_kod`."""
    with mock.patch.dict(sys.modules), mock.patch.object(sys, "path", list(sys.path)):
        for nazwa in [n for n in sys.modules if n == "vm_broker" or n.startswith("vm_broker.")]:
            del sys.modules[nazwa]
        yield


class TestMaszyn(PrzypadekZKatalogiem):
    def opisz(self, **pola):
        return vms.opisz_strefe(ustawienia_probne(self.katalog), 1_790_000_000.0, strefa(**pola))["maszyny"]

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

    def test_limity_roli_z_konfiguracji_uslugi_maszyn(self) -> None:
        """Limity roli czyta z pól `idle_s` i `session_max_s` klasy `Role` usługi maszyn (`vm_broker.configuration`)."""
        rola = SimpleNamespace(name="admin", priority=1, slots_max=1, session_max_s=7200, idle_s=900)
        with mock.patch("danaco_diagnostic.vms._moduly", return_value=(SimpleNamespace(role={"admin": rola}), None)):
            self.assertEqual(vms.limity_roli(ustawienia_probne(self.katalog), "admin"), (900, 7200))
            self.assertEqual(vms.limity_roli(ustawienia_probne(self.katalog), "inna"), (vms.DOMYSLNA_BEZCZYNNOSC_S, vms.DOMYSLNA_SESJA_MAKS_S))

    def test_serwer_bez_stref_nie_jest_bledem(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=None))
        with mock.patch("danaco_diagnostic.context.dziennik") as dziennik:
            wynik = vms.zbierz(k)
        self.assertEqual(wynik, {"dostepne": True, "powod": None, "strefy": []})
        dziennik.blad_zrodla.assert_not_called()

    def test_niedostepny_broker_daje_sekcje_niedostepna(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))
        with mock.patch("danaco_diagnostic.vms.zapytaj", side_effect=BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska) nie działa.")):
            wynik = vms.zbierz(k)
        self.assertEqual((wynik["dostepne"], wynik["strefy"]), (False, []))
        self.assertIn("nie działa", wynik["powod"])

    def test_brak_kodu_brokera_nie_przerywa_oceny_maszyn(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        opis = strefa(sesje=[{**SESJA, "bezczynna_s": 5000}], maszyny={"1": "działa", "2": "zatrzymana"})
        with bez_kodu_brokera():
            wynik = vms.opisz_strefe(ustawienia, 1_790_000_000.0, opis)["maszyny"]
        self.assertTrue(wynik[0]["podejrzenie_zawieszenia"])
        self.assertIn("Nikt nie korzysta z maszyny od", wynik[0]["powod_podejrzenia"])

    def test_katalog_strefy_z_konfiguracji_uslugi_maszyn(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))
        konfiguracja = mock.Mock(pools={"windows": mock.Mock(directory=Path("/danaco-nexus/danaco-vm-windows"))})
        with mock.patch("danaco_diagnostic.vms.zapytaj", return_value={"windows": strefa(strefa="windows"), "linux": strefa()}), \
                mock.patch("danaco_diagnostic.vms._moduly", return_value=(konfiguracja, None)):
            wynik = vms.zbierz(k)
        self.assertEqual({s["strefa"]: s["katalog"] for s in wynik["strefy"]}, {"windows": "/danaco-nexus/danaco-vm-windows", "linux": None})
        with mock.patch("danaco_diagnostic.vms._moduly", side_effect=ValueError("zły plik")):
            self.assertEqual(vms.katalogi_stref(k.ustawienia), {})

    def test_zapytanie_bez_kodu_brokera_to_czytelny_blad(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog))
        with bez_kodu_brokera(), self.assertRaises(BladMaszyn) as kontekst:
            vms.zapytaj(ustawienia, {"op": "strefy"}, 1.0)
        self.assertEqual(str(kontekst.exception), "Nie udało się wczytać kodu usługi maszyn wirtualnych.")


class FalszywePolaczenie:
    """Połączenie z brokerem stref, które zapisuje wysłany nagłówek i oddaje zadane ramki odpowiedzi."""

    wyslane: ClassVar[list[dict]] = []
    ramki_odpowiedzi: ClassVar[list[dict]] = []
    dane: ClassVar[bytes] = b""

    def __init__(self, sciezka: str, czas_s: float) -> None:
        self.sciezka = sciezka

    def send(self, naglowek: dict) -> None:
        FalszywePolaczenie.wyslane.append(naglowek)

    def frames(self, target=None):
        if target is not None:
            target.write(FalszywePolaczenie.dane)
        yield from FalszywePolaczenie.ramki_odpowiedzi

    def close(self) -> None:
        pass


class TestZatrzymaniaMaszyny(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        FalszywePolaczenie.wyslane = []
        konfiguracja = mock.Mock(socket_path=self.katalog / "api.sock", role={})
        zalozenie = mock.patch.object(vms, "_moduly", return_value=(konfiguracja, FalszywePolaczenie))
        self.moduly = zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))

    def odpowiedz(self, **ramka) -> None:
        FalszywePolaczenie.ramki_odpowiedzi = [{"typ": "postep", "tekst": "Zatrzymywanie maszyny"}, {"typ": "koniec", **ramka}]

    def test_zakonczona_sesja(self) -> None:
        self.odpowiedz(ok=True, wynik={"zakonczono": True, "gniazdo": 1})
        self.assertEqual(vms.zatrzymaj(self.k, "linux", 1), {"zakonczono": True, "gniazdo": 1})
        self.assertEqual(FalszywePolaczenie.wyslane, [{"op": "koniec", "strefa": "linux", "wymus": True, "gniazdo": 1, "zadanie": "danaco-diagnostic-zatrzymanie"}])

    def test_zatrzymanie_nie_idzie_jako_wlasciciel_maszyny_uruchomionej_ze_strony(self) -> None:
        """Broker kończy najpierw sesję pytającego właściciela bez względu na gniazdo; zatrzymanie cudzej maszyny nie może trafić we własną."""
        self.odpowiedz(ok=True, wynik={"zakonczono": True, "gniazdo": 2})
        vms.zatrzymaj(self.k, "linux", 2)
        self.assertNotEqual(FalszywePolaczenie.wyslane[0]["zadanie"], vms.IDENTYFIKATOR_ZADANIA)

    def test_zatrzymanie_innego_gniazda_niz_wskazane_to_blad(self) -> None:
        self.odpowiedz(ok=True, wynik={"zakonczono": True, "gniazdo": 1})
        with self.assertRaises(BladMaszyn) as kontekst:
            vms.zatrzymaj(self.k, "linux", 2)
        self.assertIn("nie potwierdziła zatrzymania", str(kontekst.exception))

    def test_gniazdo_bez_sesji_to_blad_a_nie_sukces(self) -> None:
        self.odpowiedz(ok=True, wynik={"sesja": None})
        with self.assertRaises(BladMaszyn) as kontekst:
            vms.zatrzymaj(self.k, "linux", 2)
        self.assertIn("W gnieździe 2 strefy linux nie ma sesji", str(kontekst.exception))

    def test_niezrozumiala_odpowiedz_to_blad(self) -> None:
        self.odpowiedz(ok=True, wynik=None)
        with self.assertRaises(BladMaszyn) as kontekst:
            vms.zatrzymaj(self.k, "linux", 1)
        self.assertIn("nie potwierdziła zatrzymania", str(kontekst.exception))

    def test_odmowa_brokera(self) -> None:
        self.odpowiedz(ok=False, blad="trwa kilka sesji — wskaż gniazdo (--gniazdo N)")
        with self.assertRaises(BladMaszyn) as kontekst:
            vms.zatrzymaj(self.k, "linux", 1)
        self.assertEqual(str(kontekst.exception), "trwa kilka sesji — wskaż gniazdo (--gniazdo N)")

    def test_przerwana_odpowiedz_brokera_to_blad_maszyn(self) -> None:
        modul = type(sys)("falszywy_protokol")
        modul.ProtocolError = type("ProtocolError", (Exception,), {})

        class Przerywane(FalszywePolaczenie):
            def frames(self, target=None):
                raise modul.ProtocolError("urwane dane odpowiedzi")
                yield

        Przerywane.__module__ = modul.__name__
        self.moduly.return_value = (self.moduly.return_value[0], Przerywane)
        with mock.patch.dict(sys.modules, {modul.__name__: modul}), self.assertRaises(BladMaszyn) as kontekst:
            vms.zatrzymaj(self.k, "linux", 1)
        self.assertIn("przerwała odpowiedź", str(kontekst.exception))

    def test_gniazdo_zero_nie_trafia_do_brokera(self) -> None:
        with self.assertRaises(BladMaszyn):
            vms.zatrzymaj(self.k, "linux", 0)
        self.moduly.assert_not_called()
        self.assertEqual(FalszywePolaczenie.wyslane, [])


SESJA_STRONY = {**SESJA, "zadanie": vms.IDENTYFIKATOR_ZADANIA, "konto": "root"}


class TestPolPrzyciskowStrefy(PrzypadekZKatalogiem):
    def opisz(self, **pola):
        return vms.opisz_strefe(ustawienia_probne(self.katalog), 1_790_000_000.0, strefa(**pola))

    def test_wolna_strefa_oferuje_uruchomienie(self) -> None:
        wynik = self.opisz()
        self.assertEqual((wynik["wolne_gniazda"], wynik["akcje"]), (2, ["uruchom-maszyne"]))
        self.assertEqual([(m["uruchomiona_stad"], m["mozna_pobrac_wyniki"]) for m in wynik["maszyny"]], [(False, False), (False, False)])

    def test_gniazdo_z_cudza_sesja_jest_zajete_ale_nie_do_pobrania(self) -> None:
        wynik = self.opisz(sesje=[SESJA], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertEqual((wynik["wolne_gniazda"], wynik["akcje"]), (1, ["uruchom-maszyne"]))
        self.assertEqual((wynik["maszyny"][0]["uruchomiona_stad"], wynik["maszyny"][0]["mozna_pobrac_wyniki"]), (False, False))

    def test_maszyna_uruchomiona_z_tej_strony_ma_wyniki_i_blokuje_drugie_uruchomienie(self) -> None:
        wynik = self.opisz(sesje=[SESJA_STRONY], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertEqual((wynik["maszyny"][0]["uruchomiona_stad"], wynik["maszyny"][0]["mozna_pobrac_wyniki"]), (True, True))
        self.assertEqual((wynik["wolne_gniazda"], wynik["akcje"]), (1, []))

    def test_maszyna_w_trakcie_startu_i_zatrzymana_nie_maja_wynikow(self) -> None:
        start = self.opisz(sesje=[{**SESJA_STRONY, "gotowa": False, "trwa_s": 20}], maszyny={"1": "działa", "2": "zatrzymana"})["maszyny"][0]
        self.assertEqual((start["stan"], start["uruchomiona_stad"], start["mozna_pobrac_wyniki"]), ("uruchamia", True, False))
        martwa = self.opisz(sesje=[SESJA_STRONY])["maszyny"][0]
        self.assertEqual((martwa["stan"], martwa["mozna_pobrac_wyniki"]), ("zatrzymana", False))

    def test_pelna_strefa_nie_oferuje_uruchomienia_takze_gdy_maszyna_dziala_bez_sesji(self) -> None:
        pelna = self.opisz(sesje=[SESJA], maszyny={"1": "działa", "2": "działa"})
        self.assertEqual((pelna["wolne_gniazda"], pelna["akcje"]), (0, []))
        self.assertEqual(self.opisz(maszyny={"1": "działa", "2": "zatrzymana"})["wolne_gniazda"], 1)


class TestUruchomieniaMaszyny(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        FalszywePolaczenie.wyslane = []
        FalszywePolaczenie.dane = b""
        konfiguracja = mock.Mock(socket_path=self.katalog / "api.sock", role={})
        zalozenie = mock.patch.object(vms, "_moduly", return_value=(konfiguracja, FalszywePolaczenie))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))

    def odpowiedz(self, **ramka) -> None:
        FalszywePolaczenie.ramki_odpowiedzi = [{"typ": "postep", "tekst": "Start maszyny"}, {"typ": "koniec", **ramka}]

    def test_start_zaklada_sesje_z_krotkim_czekaniem_na_gniazdo(self) -> None:
        self.odpowiedz(ok=True, wynik={"sesja": {**SESJA_STRONY, "gotowa": True, "gniazdo": 2}})
        self.assertEqual(vms.uruchom(self.k, "linux")["sesja"]["gniazdo"], 2)
        self.assertEqual(FalszywePolaczenie.wyslane, [{"op": "start", "strefa": "linux", "tryb": "praca", "czekaj_s": vms.CZEKANIE_NA_GNIAZDO_S, "zadanie": "danaco-diagnostic"}])

    def test_odmowa_brokera_gdy_strefa_zajeta(self) -> None:
        self.odpowiedz(ok=False, blad="strefa linux jest zajęta (gniazdo 1: admin, trwa 30 s); spróbuj ponownie później")
        with self.assertRaises(BladMaszyn) as kontekst:
            vms.uruchom(self.k, "linux")
        self.assertIn("strefa linux jest zajęta", str(kontekst.exception))

    def test_sesja_niegotowa_albo_brak_sesji_to_blad(self) -> None:
        for wynik in (None, {}, {"sesja": None}, {"sesja": {"gniazdo": 1, "gotowa": False}}, {"sesja": {"gotowa": True}}):
            with self.subTest(wynik=wynik):
                self.odpowiedz(ok=True, wynik=wynik)
                with self.assertRaises(BladMaszyn) as kontekst:
                    vms.uruchom(self.k, "linux")
                self.assertIn("nie potwierdziła, że maszyna jest gotowa", str(kontekst.exception))


class TestWynikowMaszyny(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        FalszywePolaczenie.wyslane = []
        FalszywePolaczenie.dane = b"\x1f\x8bdane"
        konfiguracja = mock.Mock(socket_path=self.katalog / "api.sock", role={})
        zalozenie = mock.patch.object(vms, "_moduly", return_value=(konfiguracja, FalszywePolaczenie))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod=str(self.katalog)))

    def test_sciezki_sa_przycinane_i_bez_powtorzen(self) -> None:
        self.assertEqual(vms.sciezki_wynikow(["  wyniki ", "raport.txt", "wyniki", "a/b c/d.txt", "."]), ["wyniki", "raport.txt", "a/b c/d.txt", "."])
        self.assertEqual(vms.sciezki_wynikow(["/sdcard/Download/x.txt"]), ["/sdcard/Download/x.txt"])

    def test_niepoprawne_sciezki_sa_odrzucane_przed_wyslaniem(self) -> None:
        zle = (None, [], "wyniki", [5], [""], ["   "], ["../x"], ["a/../b"], ["x;rm"], ["x|y"], ["x`y"], ["x$y"], ["x\ny"], ["x'y"], ['x"y'], ["x" * 201], [f"p{i}" for i in range(21)])
        for sciezki in zle:
            with self.subTest(sciezki=sciezki), self.assertRaises(BladMaszyn):
                vms.sciezki_wynikow(sciezki)
        self.assertEqual(FalszywePolaczenie.wyslane, [])

    def test_pobranie_zapisuje_archiwum_i_oddaje_opis(self) -> None:
        FalszywePolaczenie.ramki_odpowiedzi = [{"typ": "dane", "rozmiar": 7}, {"typ": "koniec", "ok": True, "wynik": {"plikow": 3, "bajtow": 1500, "pominiete": []}}]
        with tempfile.TemporaryFile() as plik:
            opis = vms.pobierz_wyniki(self.k, "linux", ["wyniki"], plik)
            plik.seek(0)
            self.assertEqual(plik.read(), b"\x1f\x8bdane")
        self.assertEqual(opis["plikow"], 3)
        self.assertEqual(FalszywePolaczenie.wyslane, [{"op": "pobierz", "strefa": "linux", "sciezki": ["wyniki"], "zadanie": "danaco-diagnostic"}])

    def test_odmowa_brokera_i_odpowiedz_bez_opisu(self) -> None:
        FalszywePolaczenie.ramki_odpowiedzi = [{"typ": "koniec", "ok": False, "blad": "brak Twojej sesji w strefie linux — zacznij od operacji start"}]
        with tempfile.TemporaryFile() as plik, self.assertRaises(BladMaszyn) as kontekst:
            vms.pobierz_wyniki(self.k, "linux", ["wyniki"], plik)
        self.assertIn("brak Twojej sesji", str(kontekst.exception))
        FalszywePolaczenie.ramki_odpowiedzi = [{"typ": "koniec", "ok": True, "wynik": None}]
        with tempfile.TemporaryFile() as plik, self.assertRaises(BladMaszyn) as kontekst:
            vms.pobierz_wyniki(self.k, "linux", ["wyniki"], plik)
        self.assertIn("nie potwierdziła pobrania wyników", str(kontekst.exception))


class TestStartowWTle(unittest.TestCase):
    def test_jeden_start_naraz_na_strefe(self) -> None:
        starty = vms.StartyMaszyn()
        zwolnij, zaczeto = threading.Event(), threading.Event()

        def praca() -> None:
            zaczeto.set()
            zwolnij.wait(LIMIT_AWARYJNY_S)

        watek = starty.rozpocznij("linux", praca)
        self.assertTrue(zaczeto.wait(LIMIT_AWARYJNY_S))
        self.assertTrue(starty.trwa("linux"))
        self.assertFalse(starty.trwa("windows"))
        with self.assertRaises(BladMaszyn) as kontekst:
            starty.rozpocznij("linux", lambda: None)
        self.assertIn("już trwa", str(kontekst.exception))
        starty.rozpocznij("windows", lambda: None).join(LIMIT_AWARYJNY_S)
        zwolnij.set()
        watek.join(LIMIT_AWARYJNY_S)
        self.assertFalse(starty.trwa("linux"))
        starty.rozpocznij("linux", lambda: None).join(LIMIT_AWARYJNY_S)


@unittest.skipUnless(__import__("os").path.exists("/run/danaco-vm-broker/api.sock"), "brak brokera stref na tym serwerze")
class TestNaZywoBrokera(PrzypadekZKatalogiem):
    def test_stan_stref_z_prawdziwego_brokera(self) -> None:
        k = self.kontekst(ustawienia_probne(self.katalog, srodowiska_kod="/danaco-nexus/danaco-services/vm-broker"))
        wynik = vms.zbierz(k)
        if wynik["dostepne"] is False and "Brak dostępu" in (wynik["powod"] or ""):
            self.skipTest("konto testu nie ma dostępu do gniazda brokera")
        self.assertTrue(wynik["dostepne"], wynik["powod"])
        # Broker dopuszcza nowe strefy (np. studio-projektowe-*); test pilnuje tylko stref stałych.
        self.assertLessEqual({"android", "linux", "windows"}, {s["strefa"] for s in wynik["strefy"]})
        for strefa_wpis in wynik["strefy"]:
            self.assertEqual(len(strefa_wpis["maszyny"]), strefa_wpis["gniazda"])


if __name__ == "__main__":
    unittest.main()
