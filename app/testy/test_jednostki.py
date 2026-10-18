import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import jednostki
from danaco_diagnostic.kontekst import BladPolecenia, Kontekst

from .podstawa import ustawienia_probne


class TestJednostek(unittest.TestCase):
    def kontekst(self, odpowiedzi: list[tuple[int, str]]) -> tuple[Kontekst, list[list[str]]]:
        polecenia: list[list[str]] = []

        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            polecenia.append(argv)
            return odpowiedzi.pop(0) if len(odpowiedzi) > 1 else odpowiedzi[0]

        with tempfile.TemporaryDirectory() as katalog:
            ustawienia = ustawienia_probne(Path(katalog))
        return Kontekst(ustawienia=ustawienia, wykonawca=wykonawca), polecenia

    def test_nazwa_zalezy_od_rodzaju(self) -> None:
        self.assertTrue(jednostki.nazwa_jednostki_poprawna("ssh@2.service", "service"))
        self.assertTrue(jednostki.nazwa_jednostki_poprawna("danaco-x.timer", "timer"))
        self.assertFalse(jednostki.nazwa_jednostki_poprawna("danaco-x.timer", "service"))
        self.assertFalse(jednostki.nazwa_jednostki_poprawna("danaco-x.service", "timer"))

    def test_nazwa_nie_moze_byc_opcja_polecenia(self) -> None:
        for nazwa in ("-H.service", "--now.service", "-.service", ".x.service", "@x.service", "x.service; reboot", "x.service\n", "a b.service",
                      "x" * 200 + ".service", "", None, 5):
            with self.subTest(nazwa=nazwa):
                self.assertFalse(jednostki.nazwa_jednostki_poprawna(nazwa, "service"))

    def test_rozbior_blokow_i_powtarzanych_pol(self) -> None:
        bloki = jednostki.rozbierz_show("Id=a.timer\nTimersCalendar={ A }\nTimersCalendar={ B }\nDescription=x=y\n\nId=b.service\n")
        self.assertEqual(bloki, [{"Id": "a.timer", "TimersCalendar": "{ A }\n{ B }", "Description": "x=y"}, {"Id": "b.service"}])

    def test_odczyt_wlasciwosci_po_nazwie_glownej(self) -> None:
        k, polecenia = self.kontekst([(0, "Id=ssh.service\nActiveState=active\n\nId=b.service\nActiveState=failed\n")])
        wynik = jednostki.odczytaj_wlasciwosci(k, ["sshd.service", "b.service"], ("Id", "ActiveState"))
        self.assertEqual(set(wynik), {"ssh.service", "b.service"})
        self.assertEqual(polecenia[0][:4], ["systemctl", "show", "--timestamp=unix", "--no-pager"])
        self.assertEqual(polecenia[0][-2:], ["sshd.service", "b.service"])

    def test_odczyt_bez_nazw_nie_uruchamia_polecenia(self) -> None:
        k, polecenia = self.kontekst([(0, "")])
        self.assertEqual(jednostki.odczytaj_bloki(k, [], ("Id",)), [])
        self.assertEqual(polecenia, [])

    def test_odczyt_jednej_jednostki_takze_pod_aliasem_i_bez_pola_id(self) -> None:
        k, _ = self.kontekst([(0, "ActiveState=active\n")])
        self.assertEqual(jednostki.odczytaj_jedna(k, "sshd.service", ("ActiveState",)), {"ActiveState": "active"})

    def test_chwilowy_blad_magistrali_jest_ponawiany_raz(self) -> None:
        k, polecenia = self.kontekst([(1, ""), (0, "Id=a.service\nActiveState=active\n")])
        self.assertEqual(jednostki.odczytaj_bloki(k, ["a.service"], ("Id", "ActiveState")), [{"Id": "a.service", "ActiveState": "active"}])
        self.assertEqual(len(polecenia), 2)

    def test_blad_polecenia(self) -> None:
        k, _ = self.kontekst([(1, "")])
        with self.assertRaises(BladPolecenia):
            jednostki.odczytaj_bloki(k, ["a.service"], ("Id",))

    def test_czekanie_konczy_sie_po_osiagnieciu_stanu(self) -> None:
        k, polecenia = self.kontekst([(0, "ActiveState=activating\n"), (0, "ActiveState=active\n")])
        przerwy: list[float] = []
        w = jednostki.poczekaj_na_stan(k, "a.service", ("ActiveState",), lambda x: x.get("ActiveState") == "active", 10, 0.5, przerwy.append)
        self.assertEqual(w, {"ActiveState": "active"})
        self.assertEqual(przerwy, [0.5, 0.5])
        self.assertEqual(len(polecenia), 2)

    def test_czekanie_po_limicie_zwraca_ostatni_stan(self) -> None:
        k, polecenia = self.kontekst([(0, "ActiveState=activating\n")])
        przerwy: list[float] = []
        w = jednostki.poczekaj_na_stan(k, "a.service", ("ActiveState",), lambda x: False, 3, 1.0, przerwy.append)
        self.assertEqual(w, {"ActiveState": "activating"})
        self.assertEqual(len(przerwy), 3)
        self.assertEqual(len(polecenia), 3)

    def test_zerowy_limit_sprawdza_stan_raz(self) -> None:
        k, polecenia = self.kontekst([(0, "ActiveState=inactive\n")])
        jednostki.poczekaj_na_stan(k, "a.service", ("ActiveState",), lambda x: False, 0.0, 0.5, lambda s: None)
        self.assertEqual(len(polecenia), 1)

    def test_niedodatni_odstep_miedzy_odczytami_jest_odrzucany(self) -> None:
        """`odstep_s = 0` kończył się dzieleniem przez zero, ujemny dawał błędną liczbę odczytów (A01-38)."""
        k, polecenia = self.kontekst([(0, "ActiveState=inactive\n")])
        for odstep in (0, 0.0, -1.0):
            with self.subTest(odstep=odstep):
                with self.assertRaises(ValueError):
                    jednostki.poczekaj_na_stan(k, "a.service", ("ActiveState",), lambda x: False, 3, odstep, lambda s: None)
        self.assertEqual(polecenia, [])
