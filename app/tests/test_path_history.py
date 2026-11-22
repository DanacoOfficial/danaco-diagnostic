# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest

from danaco_diagnostic import path_history as h


def wpis(akcja: str, cel: dict, serwer: str = "danaco-nexus", wynik: str = "ok", zdarzenie: str = "wykonanie", **reszta) -> dict:
    return {"czas": "2026-10-08T10:00:00Z", "akcja": akcja, "serwer": serwer, "cel": cel, "wynik": wynik, "zdarzenie": zdarzenie, **reszta}


class TestHistoriiSciezki(unittest.TestCase):
    def historia(self, akcje: list[dict], sciezka: str = "/srv/a/plik.txt", serwer: str = "danaco-nexus", **nazwane) -> list[dict]:
        return h.wpisy_dla_sciezki(akcje, serwer, sciezka, **nazwane)

    def test_wpis_dotyczy_celu_wyniku_i_nowej_nazwy(self) -> None:
        akcje = [
            wpis("pliki-wyslij", {"katalog": "/srv/a", "nazwa": "plik.txt"}),
            wpis("pliki-nazwa", {"sciezka": "/srv/a/stary.txt", "nowa": "plik.txt"}),
            wpis("pliki-kopiuj", {"sciezka": "/srv/z/x.txt", "katalog": "/srv/a", "do": "/srv/a/plik.txt"}),
            wpis("kosz-przywroc", {"wpis": "/kosz/2026_plik.txt", "do": "/srv/a/plik.txt", "zrodlo": "/srv/a/plik.txt"}),
            wpis("pliki-zapisz", {"sciezka": "/srv/a/plik.txt"}),
            wpis("pliki-zapisz", {"sciezka": "/srv/a/inny.txt"}),
        ]
        self.assertEqual([w["akcja"] for w in self.historia(akcje)], ["pliki-wyslij", "pliki-nazwa", "pliki-kopiuj", "kosz-przywroc", "pliki-zapisz"])

    def test_inne_serwery_pobrania_i_obce_akcje_sa_pomijane(self) -> None:
        akcje = [
            wpis("pliki-zapisz", {"sciezka": "/srv/a/plik.txt"}, serwer="danaco-server"),
            wpis("pliki-pobierz", {"sciezka": "/srv/a/plik.txt"}),
            wpis("restart-uslugi", {"sciezka": "/srv/a/plik.txt"}),
            {"akcja": "pliki-zapisz", "serwer": "danaco-nexus", "cel": "nie-slownik"},
            {"akcja": 5, "serwer": "danaco-nexus", "cel": {"sciezka": "/srv/a/plik.txt"}},
        ]
        self.assertEqual(self.historia(akcje), [])

    def test_sciezka_jest_normalizowana_po_obu_stronach(self) -> None:
        akcje = [wpis("pliki-zapisz", {"sciezka": "/srv/b/../a//plik.txt"})]
        self.assertEqual(len(self.historia(akcje, "/srv/./a/plik.txt")), 1)
        self.assertEqual(self.historia(akcje, "plik.txt"), [])
        self.assertEqual(self.historia(akcje, "/srv/a/plik.txt/inny"), [])

    def test_start_zmiany_znika_gdy_jest_wynik_a_zostaje_gdy_go_brak(self) -> None:
        cel = {"sciezka": "/srv/a/plik.txt", "id": "abc"}
        akcje = [
            wpis("pliki-uprawnienia-ustaw", cel, wynik="ok"),
            wpis("pliki-uprawnienia-ustaw", cel, wynik="start", zdarzenie="start"),
            wpis("pliki-uprawnienia-ustaw", {"sciezka": "/srv/a/plik.txt", "id": "przerwane"}, wynik="start", zdarzenie="start"),
        ]
        wynik = self.historia(akcje)
        self.assertEqual([(w["zdarzenie"], w["wynik"]) for w in wynik], [("wykonanie", "ok"), ("start", "start")])

    def test_szczegoly_zawieraja_tylko_znane_pola(self) -> None:
        akcje = [wpis("pliki-uprawnienia-ustaw", {"sciezka": "/srv/a/plik.txt", "bylo": {"prawa": "0644"}, "jest": {"prawa": "0600"}, "haslo": "x", "zadanie": {"a": 1}})]
        szczegoly = self.historia(akcje)[0]["szczegoly"]
        self.assertEqual(szczegoly, {"bylo": {"prawa": "0644"}, "jest": {"prawa": "0600"}, "z": "/srv/a/plik.txt"})

    def test_limit_i_kolejnosc_od_najnowszej(self) -> None:
        akcje = [wpis("pliki-zapisz", {"sciezka": "/srv/a/plik.txt"}, komunikat=str(numer)) for numer in range(10)]
        wynik = self.historia(akcje, limit=3)
        self.assertEqual([w["komunikat"] for w in wynik], ["0", "1", "2"])

    def test_nowa_nazwa_z_ukosnikiem_nie_tworzy_obcej_sciezki(self) -> None:
        akcje = [wpis("pliki-nazwa", {"sciezka": "/srv/a/stary.txt", "nowa": "../b/plik.txt"})]
        self.assertEqual(self.historia(akcje, "/srv/b/plik.txt"), [])

    def test_paczka_kosza_daje_wpis_elementu_tej_sciezki(self) -> None:
        paczka = {"liczba": 2, "udane": 1, "nieudane": 1, "elementy": [
            {"wpis": "/kosz/2026_inny.txt", "zrodlo": "/srv/a/inny.txt", "do": "/srv/a/inny.txt", "wynik": "ok"},
            {"wpis": "/kosz/2026_plik.txt", "zrodlo": "/srv/a/plik.txt", "do": None, "wynik": "blad:wpis-zniknal", "komunikat": "Ten wpis już zniknął z kosza."},
        ]}
        wynik = self.historia([wpis("kosz-przywroc", paczka, wynik="czesciowo", komunikat="Ten wpis już zniknął z kosza.")])
        self.assertEqual(len(wynik), 1)
        self.assertEqual((wynik[0]["wynik"], wynik[0]["komunikat"], wynik[0]["szczegoly"]), ("blad:wpis-zniknal", "Ten wpis już zniknął z kosza.", {"z": "/srv/a/plik.txt"}))
        self.assertEqual(self.historia([wpis("kosz-przywroc", paczka)], "/srv/a/brak.txt"), [])

    def test_paczka_kosza_z_kilkoma_wpisami_tej_samej_sciezki(self) -> None:
        paczka = {"liczba": 2, "udane": 2, "nieudane": 0, "elementy": [
            {"wpis": "/kosz/2026-10-01_plik.txt", "zrodlo": "/srv/a/plik.txt", "wynik": "ok"},
            {"wpis": "/kosz/2026-10-02_plik.txt", "zrodlo": "/srv/a/plik.txt", "wynik": "ok"},
        ]}
        self.assertEqual(len(self.historia([wpis("kosz-usun", paczka)])), 2)
