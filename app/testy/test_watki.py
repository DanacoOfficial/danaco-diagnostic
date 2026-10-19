"""Pętle i rejestr wątków usługi (`usluga/watki.py`): jedna klasa pętli z jednym miejscem obsługi błędów i zatrzymania, wspólne zdarzenie zatrzymania."""

import queue
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic.usluga import watki
from danaco_diagnostic.usluga.watki import Petla, Watki

LIMIT_OCZEKIWANIA_S = 10.0


def zegar(*chwile: float) -> SimpleNamespace:
    """Zamiast modułu `time` w `watki`: kolejne odczyty `monotonic` dają podane chwile (czas trwania kroku bez czekania na prawdziwy upływ)."""
    return SimpleNamespace(monotonic=mock.Mock(side_effect=list(chwile)))


def zdarzenie_z_obrotami(obroty: int) -> mock.Mock:
    """Zdarzenie zatrzymania, które po podanej liczbie sprawdzeń mówi „zatrzymaj”; `wait` tylko zapamiętuje, na ile sekund pętla chciała zasnąć."""
    zdarzenie = mock.Mock()
    zdarzenie.is_set.side_effect = [False] * obroty + [True]
    return zdarzenie


class TestPetli(unittest.TestCase):
    def test_okres_liczony_od_poczatku_kroku_ale_nie_krocej_niz_minimum(self) -> None:
        zatrzymanie = zdarzenie_z_obrotami(3)
        petla = Petla("zbieranie", 10, mock.Mock(), mock.Mock(), zatrzymanie=zatrzymanie, minimum_s=0.5)
        # Krok trwał 3 s, 9,8 s i 30 s: do następnego początku zostaje 7 s, potem minimum, potem znowu minimum.
        with mock.patch.object(watki, "time", zegar(100.0, 103.0, 200.0, 209.8, 300.0, 330.0)):
            petla.wykonaj()
        self.assertEqual([c.args[0] for c in zatrzymanie.wait.call_args_list], [7.0, 0.5, 0.5])

    def test_stala_przerwa_po_kroku_nie_zalezy_od_jego_czasu(self) -> None:
        zatrzymanie = zdarzenie_z_obrotami(2)
        petla = Petla("punkty-kopii", 60, mock.Mock(), mock.Mock(), zatrzymanie=zatrzymanie, od_poczatku=False)
        with mock.patch.object(watki, "time", zegar(0.0, 45.0, 100.0, 101.0)):
            petla.wykonaj()
        self.assertEqual([c.args[0] for c in zatrzymanie.wait.call_args_list], [60, 60])

    def test_okres_z_funkcji_jest_czytany_przy_kazdym_obrocie(self) -> None:
        zatrzymanie = zdarzenie_z_obrotami(2)
        okresy = iter([5, 20])
        petla = Petla("strona", lambda: next(okresy), mock.Mock(), mock.Mock(), zatrzymanie=zatrzymanie, od_poczatku=False)
        petla.wykonaj()
        self.assertEqual([c.args[0] for c in zatrzymanie.wait.call_args_list], [5, 20])

    def test_blad_kroku_trafia_do_dziennika_pod_nazwa_zrodla_i_nie_konczy_petli(self) -> None:
        dziennik = mock.Mock()
        blad = ValueError("źródło odpadło")
        krok = mock.Mock(side_effect=[blad, None])
        petla = Petla("sasiedzi", 1, krok, dziennik, zatrzymanie=zdarzenie_z_obrotami(2), zrodlo_bledu="odpytywanie-sasiadow")
        petla.wykonaj()
        self.assertEqual(krok.call_count, 2, "po błędzie pętla robi następny obrót")
        dziennik.blad_zrodla.assert_called_once_with("odpytywanie-sasiadow", blad)

    def test_zrodlo_bledu_domyslnie_nazywa_sie_jak_petla(self) -> None:
        dziennik = mock.Mock()
        petla = Petla("strona", 1, mock.Mock(side_effect=OSError("brak szablonu")), dziennik, zatrzymanie=zdarzenie_z_obrotami(1))
        petla.wykonaj()
        self.assertEqual(dziennik.blad_zrodla.call_args.args[0], "strona")

    def test_zatrzymanie_ustawione_przed_startem_nie_wykonuje_zadnego_kroku(self) -> None:
        krok = mock.Mock()
        petla = Petla("strona", 1, krok, mock.Mock())
        petla.zdarzenie_stop.set()
        petla.wykonaj()
        krok.assert_not_called()

    def test_opoznienie_pierwszego_kroku_konczy_sie_przy_zatrzymaniu(self) -> None:
        krok = mock.Mock()
        petla = Petla("strony", 1, krok, mock.Mock(), opoznienie_s=3600)
        watek = petla.uruchom()
        petla.zatrzymaj(LIMIT_OCZEKIWANIA_S)
        self.assertFalse(watek.is_alive())
        krok.assert_not_called()

    def test_zatrzymanie_przerywa_odczekiwanie_i_konczy_watek(self) -> None:
        pierwszy = threading.Event()
        petla = Petla("zbieranie", 3600, pierwszy.set, mock.Mock())
        watek = petla.uruchom()
        self.assertTrue(pierwszy.wait(LIMIT_OCZEKIWANIA_S), "pierwszy krok wykonuje się od razu")
        self.assertTrue(watek.is_alive(), "po kroku pętla czeka na kolejny okres")
        petla.zatrzymaj(LIMIT_OCZEKIWANIA_S)
        self.assertFalse(watek.is_alive())
        self.assertEqual(watek.name, "zbieranie")
        self.assertTrue(watek.daemon)

    def test_budzik_wznawia_petle_przed_koncem_okresu(self) -> None:
        budzik = threading.Event()
        kroki: queue.Queue[int] = queue.Queue()

        def krok() -> None:
            budzik.clear()
            kroki.put(1)

        petla = Petla("zbieranie", 3600, krok, mock.Mock(), budzik=budzik)
        petla.uruchom()
        self.addCleanup(petla.zatrzymaj, LIMIT_OCZEKIWANIA_S)
        kroki.get(timeout=LIMIT_OCZEKIWANIA_S)
        budzik.set()
        kroki.get(timeout=LIMIT_OCZEKIWANIA_S)  # drugi krok bez czekania na okres

    def test_zatrzymanie_budzi_tez_petle_czekajaca_na_wlasny_budzik(self) -> None:
        budzik = threading.Event()
        pierwszy = threading.Event()
        petla = Petla("zbieranie", 3600, pierwszy.set, mock.Mock(), budzik=budzik)
        watek = petla.uruchom()
        pierwszy.wait(LIMIT_OCZEKIWANIA_S)
        petla.zatrzymaj(LIMIT_OCZEKIWANIA_S)
        self.assertFalse(watek.is_alive())
        self.assertTrue(budzik.is_set())

    def test_druga_petla_na_tym_samym_obiekcie_nie_wystartuje(self) -> None:
        petla = Petla("strona", 3600, mock.Mock(), mock.Mock())
        petla.uruchom()
        self.addCleanup(petla.zatrzymaj, LIMIT_OCZEKIWANIA_S)
        with self.assertRaisesRegex(RuntimeError, "już została uruchomiona"):
            petla.uruchom()

    def test_zatrzymaj_bez_uruchomienia_tylko_ustawia_zdarzenia(self) -> None:
        petla = Petla("strona", 1, mock.Mock(), mock.Mock())
        petla.zatrzymaj(1.0)
        self.assertTrue(petla.zdarzenie_stop.is_set())


class TestWatkow(unittest.TestCase):
    def test_petla_z_rejestru_dzieli_zdarzenie_zatrzymania_a_wlasny_budzik_jest_budzony(self) -> None:
        w = Watki()
        budzik = threading.Event()
        z_budzikiem = w.petla("zbieranie", 1, mock.Mock(), mock.Mock(), budzik=budzik)
        bez_budzika = w.petla("strona", 1, mock.Mock(), mock.Mock())
        self.assertIs(z_budzikiem.zdarzenie_stop, w.zdarzenie_stop)
        self.assertIs(bez_budzika.zdarzenie_stop, w.zdarzenie_stop)
        self.assertIs(bez_budzika.budzik, w.zdarzenie_stop)
        w.zglos_zatrzymanie()
        self.assertTrue(w.zdarzenie_stop.is_set())
        self.assertTrue(budzik.is_set(), "pętla zbierania czeka na własny budzik, więc zatrzymanie musi go ustawić")

    def test_wszystkie_watki_koncza_sie_po_zgloszeniu_zatrzymania(self) -> None:
        w = Watki()
        gotowe = [threading.Event(), threading.Event(), threading.Event()]
        w.uruchom_petle(w.petla("a", 3600, gotowe[0].set, mock.Mock()))
        w.uruchom_petle(w.petla("b", 3600, gotowe[1].set, mock.Mock()))
        w.uruchom("celem-dowolnym", lambda: (gotowe[2].set(), w.zdarzenie_stop.wait(LIMIT_OCZEKIWANIA_S)))
        for zdarzenie in gotowe:
            self.assertTrue(zdarzenie.wait(LIMIT_OCZEKIWANIA_S))
        self.assertEqual(sorted(t.name for t in w.aktywne()), ["a", "b", "celem-dowolnym"])
        w.zglos_zatrzymanie()
        w.poczekaj_na_koniec()
        self.assertEqual(w.aktywne(), [])
        self.assertEqual(w.wszystkie(), [], "po oczekiwaniu rejestr jest pusty")

    def test_oczekiwanie_ma_laczny_limit_i_nie_wisi_na_watku_ktory_nie_konczy(self) -> None:
        w = Watki(limit_konczenia_s=0.3)
        zwolnienie = threading.Event()
        self.addCleanup(zwolnienie.set)
        w.uruchom("nie-konczy", zwolnienie.wait)
        w.uruchom("tez-nie-konczy", zwolnienie.wait)
        watki = w.wszystkie()
        poczatek = time.monotonic()
        w.poczekaj_na_koniec()
        self.assertLess(time.monotonic() - poczatek, LIMIT_OCZEKIWANIA_S, "limit 0,3 s dotyczy wszystkich wątków łącznie")
        self.assertEqual([watek.is_alive() for watek in watki], [True, True])

    def test_oczekiwanie_nie_czeka_na_wlasny_watek(self) -> None:
        w = Watki(limit_konczenia_s=LIMIT_OCZEKIWANIA_S)
        wynik: queue.Queue[float] = queue.Queue()

        def zatrzymanie_z_wlasnego_watku() -> None:
            poczatek = time.monotonic()
            w.poczekaj_na_koniec()
            wynik.put(time.monotonic() - poczatek)

        w.uruchom("sam", zatrzymanie_z_wlasnego_watku)
        self.assertLess(wynik.get(timeout=LIMIT_OCZEKIWANIA_S), LIMIT_OCZEKIWANIA_S / 2)


if __name__ == "__main__":
    unittest.main()
