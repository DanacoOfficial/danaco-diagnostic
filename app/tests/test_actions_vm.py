# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Uruchomienie maszyny w strefie (akcja `uruchom-maszyne`) i ostrzeżenia o wynikach przy zatrzymaniu maszyny."""

import threading
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import assistant, vms
from danaco_diagnostic.actions import AKCJE

from .base import LIMIT_AWARYJNY_S, ustawienia_probne
from .test_actions import PodstawaAkcji

SESJA_CUDZA = {"konto": "admin", "zadanie": "admin-cli", "rola": "admin", "tryb": "praca", "gniazdo": 1, "gotowa": True, "trwa_s": 600, "bezczynna_s": 120, "operacji_w_toku": 0}
SESJA_STRONY = {**SESJA_CUDZA, "konto": "root", "zadanie": vms.IDENTYFIKATOR_ZADANIA}


def strefy(**pola: Any) -> dict[str, Any]:
    opis = {"strefa": "linux", "gniazda": 2, "wolne_gb": 26.4, "kolejka": [], "sesje": [], "maszyny": {"1": "zatrzymana", "2": "zatrzymana"}}
    opis.update(pola)
    return {"linux": opis}


class PodstawaMaszyn(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.strefy = strefy()
        self.uruchomienia: list[str] = []
        self.blokada_startu = threading.Event()
        self.blokada_startu.set()
        self.blad_startu: Exception | None = None

        def uruchom(k: Any, strefa: str) -> dict[str, Any]:
            self.blokada_startu.wait(LIMIT_AWARYJNY_S)
            if self.blad_startu is not None:
                raise self.blad_startu
            self.uruchomienia.append(strefa)
            return {"sesja": {**SESJA_STRONY, "gniazdo": 2, "gotowa": True}}

        for nazwa, wartosc in (("odczytaj_strefy", mock.Mock(side_effect=lambda k: self.strefy)), ("uruchom", mock.Mock(side_effect=uruchom))):
            zalozenie = mock.patch.object(vms, nazwa, wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def poczekaj_na_start(self, strefa: str = "linux") -> None:
        watek = self.akcje.starty_maszyn._watki.get(strefa)
        if watek is not None:
            watek.join(LIMIT_AWARYJNY_S)

    def wpisy_akcji(self, akcja: str) -> list[dict[str, Any]]:
        return [w for w in self.dziennik.ostatnie_akcje(50) if w.get("akcja") == akcja]


class TestUruchomieniaMaszyny(PodstawaMaszyn):
    def test_akcja_jest_zarejestrowana_i_nieproponowana_asystentowi(self) -> None:
        self.assertIn("uruchom-maszyne", AKCJE)
        self.assertIn("uruchom-maszyne", assistant.NIEPROPONOWANE)

    def test_walidacja_celu(self) -> None:
        for cel in (None, {}, {"strefa": "linux", "gniazdo": 1}, {"strefa": "Zla Strefa"}, {"strefa": "linux\n"}, {"strefa": 5}, {"gniazdo": 1}):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(self.przygotuj, "uruchom-maszyne", cel), "zle-zadanie")

    def test_opis_przed_uruchomieniem(self) -> None:
        opis = self.przygotuj("uruchom-maszyne", {"strefa": "linux"})
        self.assertEqual(opis["opis"], "Uruchomić maszynę wirtualną w strefie linux na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("srednie", "tak"))
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        szczegoly = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual((szczegoly["Wolne gniazda"], szczegoly["Maszyna"]), ("2 z 2", "czysta, ze wzorca strefy"))
        self.assertEqual((szczegoly["Sesja trwa najwyżej"], szczegoly["Zamknięcie po bezczynności"]), ("4 godz.", "30 min"))
        tekst = " ".join(opis["ostrzezenia"])
        self.assertIn("Wyniki pracy pobierz przed zatrzymaniem", tekst)
        self.assertIn("jednorazowe", tekst)
        self.assertEqual(self.uruchomienia, [])

    def test_wykonanie_odpowiada_od_razu_a_start_idzie_w_tle(self) -> None:
        self.blokada_startu.clear()
        wynik = self.wykonaj(self.przygotuj("uruchom-maszyne", {"strefa": "linux"})["token"])
        self.assertEqual(wynik["komunikat"], "Uruchamianie maszyny w strefie linux ruszyło. Maszyna pojawi się na liście jako „Działa”, gdy będzie gotowa.")
        self.assertEqual(wynik["szczegoly"], {"strefa": "linux"})
        self.assertEqual(self.uruchomienia, [])
        self.blokada_startu.set()
        self.poczekaj_na_start()
        self.assertEqual(self.uruchomienia, ["linux"])
        wpis = self.wpisy_akcji("uruchom-maszyne")
        self.assertEqual([(w["zdarzenie"], w["wynik"]) for w in wpis if w["zdarzenie"] in ("wykonanie", "maszyna-gotowa")], [("maszyna-gotowa", "ok"), ("wykonanie", "ok")])
        gotowa = next(w for w in wpis if w["zdarzenie"] == "maszyna-gotowa")
        self.assertEqual(gotowa["cel"], {"strefa": "linux", "gniazdo": 2})

    def test_nieudany_start_trafia_do_dziennika_jako_blad(self) -> None:
        self.blad_startu = vms.BladMaszyn("strefa linux jest zajęta (gniazdo 1: admin, trwa 30 s); spróbuj ponownie później")
        self.wykonaj(self.przygotuj("uruchom-maszyne", {"strefa": "linux"})["token"])
        self.poczekaj_na_start()
        blad = next(w for w in self.wpisy_akcji("uruchom-maszyne") if w["wynik"].startswith("blad:"))
        self.assertEqual((blad["zdarzenie"], blad["wynik"], blad["cel"]), ("wykonanie", "blad:blad-wykonania", {"strefa": "linux"}))
        self.assertIn("nie wystartowała: strefa linux jest zajęta", blad["komunikat"])
        self.assertFalse(any(w["zdarzenie"] == "maszyna-gotowa" for w in self.wpisy_akcji("uruchom-maszyne")))

    def test_drugi_start_w_tej_samej_strefie_jest_odrzucony_do_konca_pierwszego(self) -> None:
        self.blokada_startu.clear()
        token = self.przygotuj("uruchom-maszyne", {"strefa": "linux"})["token"]
        drugi = self.przygotuj("uruchom-maszyne", {"strefa": "linux"})["token"]
        self.wykonaj(token)
        self.assertEqual(self.kod_bledu(self.przygotuj, "uruchom-maszyne", {"strefa": "linux"}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.wykonaj, drugi), "cel-niedozwolony")
        self.blokada_startu.set()
        self.poczekaj_na_start()
        self.assertEqual(self.uruchomienia, ["linux"])

    def test_strefa_bez_wolnych_gniazd(self) -> None:
        self.strefy = strefy(sesje=[SESJA_CUDZA, {**SESJA_CUDZA, "gniazdo": 2, "zadanie": "agent-cli"}], maszyny={"1": "działa", "2": "działa"}, kolejka=[{"zadanie": "x"}])
        with self.assertRaises(Exception) as kontekst:
            self.przygotuj("uruchom-maszyne", {"strefa": "linux"})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertEqual(kontekst.exception.komunikat, "Wszystkie gniazda strefy linux są zajęte (w kolejce: 1). Poczekaj, aż któraś maszyna się zwolni.")

    def test_strefa_z_maszyna_uruchomiona_z_tej_strony(self) -> None:
        self.strefy = strefy(sesje=[SESJA_STRONY], maszyny={"1": "działa", "2": "zatrzymana"})
        with self.assertRaises(Exception) as kontekst:
            self.przygotuj("uruchom-maszyne", {"strefa": "linux"})
        self.assertEqual(kontekst.exception.komunikat, "W strefie linux działa już maszyna uruchomiona z tej strony (gniazdo 1). Użyj jej albo ją zatrzymaj.")
        self.assertEqual(self.uruchomienia, [])

    def test_nieznana_strefa_i_serwer_bez_stref(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, "uruchom-maszyne", {"strefa": "android"}), "cel-niedozwolony")
        self.akcje.ustawienia = ustawienia_probne(self.katalog, haslo_modul=str(self.modul))
        with self.assertRaises(Exception) as kontekst:
            self.przygotuj("uruchom-maszyne", {"strefa": "linux"})
        self.assertEqual(kontekst.exception.komunikat, vms.BRAK_STREF)

    def test_niedostepny_broker_to_blad_wykonania(self) -> None:
        vms.odczytaj_strefy.side_effect = vms.BladMaszyn("Usługa maszyn wirtualnych (danaco-srodowiska) nie działa.")
        self.assertEqual(self.kod_bledu(self.przygotuj, "uruchom-maszyne", {"strefa": "linux"}), "blad-wykonania")

    def test_wymaga_hasla_jak_kazda_naprawa(self) -> None:
        token = self.przygotuj("uruchom-maszyne", {"strefa": "linux"})["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token, haslo="zle-haslo"), "zle-haslo")
        self.assertEqual(self.uruchomienia, [])


class TestOstrzezenPrzyZatrzymaniu(PodstawaMaszyn):
    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch.object(vms, "zatrzymaj", mock.Mock(return_value={"zakonczono": True, "gniazdo": 1}))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def ostrzezenia(self, **pola: Any) -> str:
        self.strefy = strefy(**pola)
        return " ".join(self.przygotuj("zatrzymaj-maszyne", {"strefa": "linux", "gniazdo": 1})["ostrzezenia"])

    def test_maszyna_uruchomiona_z_tej_strony_odsyla_do_przycisku_pobrania(self) -> None:
        tekst = self.ostrzezenia(sesje=[SESJA_STRONY], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertIn("Wyniki pracy możesz jeszcze pobrać z karty maszyny", tekst)
        self.assertNotIn("danaco-srodowisko linux pobierz", tekst)

    def test_cudza_maszyna_odsyla_do_polecenia_wlasciciela_sesji(self) -> None:
        tekst = self.ostrzezenia(sesje=[SESJA_CUDZA], maszyny={"1": "działa", "2": "zatrzymana"})
        self.assertIn("Wyniki z tej maszyny może pobrać tylko właściciel jej sesji, poleceniem danaco-srodowisko linux pobierz <ścieżki> --do <katalog>", tekst)
        self.assertNotIn("możesz jeszcze pobrać", tekst)


if __name__ == "__main__":
    unittest.main()
