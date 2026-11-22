# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API okna „Ustawienia asystenta”: sesja i źródło żądania, odmowy, zapis ustawień, rozmowy, instrukcja i wpisy w dzienniku akcji."""

import json
import threading
from unittest import mock

from danaco_diagnostic import assistant_settings
from danaco_diagnostic.assistant import przygotuj_zapytanie
from danaco_diagnostic.log import Dziennik

from .test_assistant import ProcesProbny, tekst_delta, wiersz
from .test_assistant_api import PodstawaApiAsystenta
from .test_assistant_settings import POPRAWNA_INSTRUKCJA

TRASY_ODCZYTU = ("/api/asystent/ustawienia", "/api/asystent/rozmowy", "/api/asystent/instrukcja", "/api/asystent/instrukcja/wersja?id=domyslna")
TRASY_ZMIAN = (("/api/asystent/ustawienia", {"ustawienia": {"tempo": 1.2}}), ("/api/asystent/rozmowy/usun", {"wszystkie": True}),
               ("/api/asystent/instrukcja", {"tekst": POPRAWNA_INSTRUKCJA, "wersja": "x"}), ("/api/asystent/instrukcja/przywroc", {"id": "domyslna", "wersja": "x"}))


class PodstawaApiUstawien(PodstawaApiAsystenta):
    def setUp(self) -> None:
        super().setUp()
        zalozenie = mock.patch.object(assistant_settings, "dziennik", Dziennik(wyslij=lambda p, t: None))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def wpisy_akcji(self, akcja: str) -> list[str]:
        return [t for _, t in self.wpisy if f"akcja={akcja} " in t + " "]

    def pytanie(self, tresc: str = "Jak serwer?") -> str:
        _, _, odpowiedz = self.zapytanie("POST", "/api/asystent/zapytanie", {"pytanie": tresc}, self.naglowki)
        return self.zdarzenia(odpowiedz)[0]["rozmowa"]


class TestOchronyTras(PodstawaApiUstawien):
    def test_trasy_wymagaja_sesji_nawet_z_adresu_lokalnego(self) -> None:
        for sciezka in TRASY_ODCZYTU:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        for sciezka, tresc in TRASY_ZMIAN:
            with self.subTest(sciezka=sciezka):
                for naglowki in (None, {"Authorization": "Bearer zla-sesja"}):
                    status, _, dane = self.json("POST", sciezka, tresc, naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertFalse((self.u_asystenta.katalog_danych_asystenta / assistant_settings.PLIK_USTAWIEN).exists())
        self.assertFalse((self.u_asystenta.katalog_danych_asystenta / "instructions.txt").exists())

    def test_obce_zrodlo_zmiany_jest_odrzucone_i_zapisane_w_dzienniku(self) -> None:
        for sciezka, tresc in TRASY_ZMIAN:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", sciezka, tresc, {"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
                self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertEqual(len([t for _, t in self.wpisy if "wynik=odmowa:zrodlo-niedozwolone" in t]), len(TRASY_ZMIAN))
        self.assertFalse((self.u_asystenta.katalog_danych_asystenta / assistant_settings.PLIK_USTAWIEN).exists())

    def test_zmiana_wymaga_metody_post_i_typu_json(self) -> None:
        status, _, dane = self.json("GET", "/api/asystent/rozmowy/usun", None, self.naglowki)
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))
        status, _, dane = self.json("POST", "/api/asystent/ustawienia", surowe=b"tempo=1.2", naglowki={**self.naglowki, "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))


class TestUstawien(PodstawaApiUstawien):
    def test_odczyt_z_zakresami_i_podgladem_modelu(self) -> None:
        status, naglowki, dane = self.json("GET", "/api/asystent/ustawienia", None, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual(naglowki["cache-control"], "no-store")
        self.assertEqual((dane["ustawienia"]["tempo"], dane["zakresy"]["retencja_dni"]["max"], dane["model"]["model"]), (1.0, 365, "claude-opus-5-5"))

    def test_zapis_dziala_od_razu_i_trafia_do_dziennika_akcji(self) -> None:
        status, _, dane = self.json("POST", "/api/asystent/ustawienia", {"ustawienia": {"tempo": 1.2, "wypelniacz": False}}, self.naglowki)
        self.assertEqual((status, dane["ustawienia"]["tempo"], dane["zmienione"]), (200, 1.2, ["tempo", "wypelniacz"]))
        _, _, stan = self.json("GET", "/api/asystent/stan", None, self.naglowki)
        self.assertEqual((stan["ustawienia"]["tempo"], stan["ustawienia"]["wypelniacz"]), (1.2, False))
        wpisy = self.wpisy_akcji("asystent-ustawienia")
        self.assertEqual(len(wpisy), 1)
        self.assertIn('"tempo":1.2', wpisy[0])
        self.assertIn("wynik=ok", wpisy[0])

    def test_odmowa_walidacji_ma_komunikat_i_wpis_w_dzienniku(self) -> None:
        for tresc in ({"ustawienia": {"retencja_dni": 0}}, {"ustawienia": {"nieznane": 1}}, {"ustawienia": []}, {}):
            with self.subTest(tresc=tresc):
                status, _, dane = self.json("POST", "/api/asystent/ustawienia", tresc, self.naglowki)
                self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        self.assertIn("od 1 do 365", self.json("POST", "/api/asystent/ustawienia", {"ustawienia": {"retencja_dni": 0}}, self.naglowki)[2]["komunikat"])
        self.assertTrue(all("wynik=odmowa:zle-zadanie" in t for t in self.wpisy_akcji("asystent-ustawienia")))

    def test_mowa_bez_tempa_w_zadaniu_bierze_tempo_wlasciciela(self) -> None:
        self.google.dostepny_ = True
        self.json("POST", "/api/asystent/ustawienia", {"ustawienia": {"tempo": 1.35}}, self.naglowki)
        status, _, _ = self.zapytanie("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry.", "glos": "google:pl-PL-Chirp3-HD-Aoede"}, self.naglowki)
        self.assertEqual((status, self.google.wywolania[-1][3]), (200, 1.35))
        self.zapytanie("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry.", "glos": "google:pl-PL-Chirp3-HD-Aoede", "tempo": 0.9}, self.naglowki)
        self.assertEqual(self.google.wywolania[-1][3], 0.9)
        status, _, dane = self.json("POST", "/api/asystent/mowa", {"tekst": "Dzień dobry.", "tempo": True}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))


class TestRozmow(PodstawaApiUstawien):
    def test_lista_i_usuniecie_pojedynczej_z_wpisem_w_dzienniku(self) -> None:
        pierwsza, druga = self.pytanie("Pierwsze?"), self.pytanie("Drugie?")
        _, _, dane = self.json("GET", "/api/asystent/rozmowy", None, self.naglowki)
        self.assertEqual([(r["id"], r["pierwsze_pytanie"], r["wiadomosci"]) for r in dane["rozmowy"]], [(druga, "Drugie?", 2), (pierwsza, "Pierwsze?", 2)])
        status, _, dane = self.json("POST", "/api/asystent/rozmowy/usun", {"id": pierwsza}, self.naglowki)
        self.assertEqual((status, dane["usuniete"]), (200, 1))
        self.assertEqual([r["id"] for r in self.json("GET", "/api/asystent/rozmowy", None, self.naglowki)[2]["rozmowy"]], [druga])
        self.assertIn(f'"rozmowa":"{pierwsza}"', self.wpisy_akcji("asystent-rozmowa-usun")[0])
        status, _, dane = self.json("POST", "/api/asystent/rozmowy/usun", {"id": pierwsza}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "rozmowa-nieznana"))
        self.assertIn("wynik=odmowa:rozmowa-nieznana", self.wpisy_akcji("asystent-rozmowa-usun")[-1])

    def test_usuniecie_wszystkich(self) -> None:
        self.pytanie(), self.pytanie()
        status, _, dane = self.json("POST", "/api/asystent/rozmowy/usun", {"wszystkie": True}, self.naglowki)
        self.assertEqual((status, dane["usuniete"]), (200, 2))
        self.assertEqual(self.json("GET", "/api/asystent/rozmowy", None, self.naglowki)[2]["rozmowy"], [])
        self.assertIn('"liczba":2', self.wpisy_akcji("asystent-rozmowy-usun")[0])

    def test_niejednoznaczne_albo_zle_zadanie_usuniecia(self) -> None:
        for tresc in ({}, {"id": "../x"}, {"id": "0123456789abcdef", "wszystkie": True}, {"wszystkie": "tak"}, {"id": 5}):
            with self.subTest(tresc=tresc):
                status, _, dane = self.json("POST", "/api/asystent/rozmowy/usun", tresc, self.naglowki)
                self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_rozmowa_w_trakcie_odpowiedzi_to_409(self) -> None:
        blokada = threading.Event()
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zaczynam")], blokuj=blokada)]
        przebieg = self.usluga.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "długie"}))
        strumien = przebieg.zdarzenia()
        for zdarzenie in strumien:
            if zdarzenie["typ"] == "tekst":
                break
        try:
            for tresc in ({"id": przebieg.rozmowa}, {"wszystkie": True}):
                status, _, dane = self.json("POST", "/api/asystent/rozmowy/usun", tresc, self.naglowki)
                self.assertEqual((status, dane["kod"]), (409, "rozmowa-trwa"))
            self.assertTrue(self.json("GET", "/api/asystent/rozmowy", None, self.naglowki)[2]["rozmowy"][0]["aktywna"])
        finally:
            strumien.close()


class TestInstrukcji(PodstawaApiUstawien):
    def odczyt(self) -> dict:
        return self.json("GET", "/api/asystent/instrukcja", None, self.naglowki)[2]

    def test_zapis_historia_i_przywrocenie_domyslnej(self) -> None:
        przed = self.odczyt()
        self.assertTrue(przed["domyslna"])
        status, _, dane = self.json("POST", "/api/asystent/instrukcja", {"tekst": POPRAWNA_INSTRUKCJA, "wersja": przed["wersja"]}, self.naglowki)
        self.assertEqual((status, dane["tekst"], dane["domyslna"], len(dane["wersje"])), (200, POPRAWNA_INSTRUKCJA, False, 1))
        wpis = self.wpisy_akcji("asystent-instrukcja")[0]
        self.assertIn(f'"przed":"{przed["wersja"]}"', wpis)
        self.assertNotIn("Mów krótko", wpis)
        _, _, wersja = self.json("GET", "/api/asystent/instrukcja/wersja?id=" + dane["wersje"][0]["id"], None, self.naglowki)
        self.assertEqual(wersja["tekst"], przed["tekst"])
        status, _, dane = self.json("POST", "/api/asystent/instrukcja/przywroc", {"id": "domyslna", "wersja": dane["wersja"]}, self.naglowki)
        self.assertEqual((status, dane["domyslna"], len(dane["wersje"])), (200, True, 2))
        self.assertIn('"przywroc":"domyslna"', self.wpisy_akcji("asystent-instrukcja-przywroc")[0])

    def test_odmowy_niepoprawnej_starej_i_zbyt_duzej(self) -> None:
        wersja = self.odczyt()["wersja"]
        status, _, dane = self.json("POST", "/api/asystent/instrukcja", {"tekst": "Bez znacznika i pól.", "wersja": wersja}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (422, "instrukcja-niepoprawna"))
        self.assertEqual(len(dane["bledy"]), 2)
        status, _, dane = self.json("POST", "/api/asystent/instrukcja", {"tekst": POPRAWNA_INSTRUKCJA, "wersja": "0" * 16}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (409, "instrukcja-zmieniona"))
        status, _, dane = self.json("POST", "/api/asystent/instrukcja", {"tekst": "x" * 70000, "wersja": wersja}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("POST", "/api/asystent/instrukcja/przywroc", {"id": "../../etc/passwd", "wersja": wersja}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, _, dane = self.json("GET", "/api/asystent/instrukcja/wersja?id=20261010T120000000000Z-0123456789ab", None, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "wersja-nieznana"))
        self.assertTrue(self.odczyt()["domyslna"])
        self.assertEqual(len([t for t in self.wpisy_akcji("asystent-instrukcja") if "wynik=odmowa:" in t]), 2)

    def test_nowa_instrukcja_trafia_do_nastepnego_pytania(self) -> None:
        self.json("POST", "/api/asystent/instrukcja", {"tekst": POPRAWNA_INSTRUKCJA, "wersja": self.odczyt()["wersja"]}, self.naglowki)
        self.pytanie()
        instrukcja = (self.u_asystenta.asystent.katalog_roboczy / "instructions.txt").read_text(encoding="utf-8")
        self.assertTrue(instrukcja.startswith("Mów krótko.\n"))
        self.assertIn("restart-uslugi", instrukcja)
        argumenty = json.loads(self.uruchamiacz.uzyte[-1].stdin.getvalue().split(b"\n")[0])["argumenty"]
        self.assertEqual(argumenty[argumenty.index("--system-prompt-file") + 1], str(self.u_asystenta.asystent.katalog_roboczy / "instructions.txt"))
