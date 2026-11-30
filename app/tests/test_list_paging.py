# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Porcje list (`limit`, `offset`, `before`, odpowiedź z `total` i `has_more`): Kosz, Dziennik systemowy i Historia logowań.

Sprawdzają: zachowanie bez parametrów (jak przed wprowadzeniem porcji), kolejne porcje składające się na całą listę, koniec listy, chwilę odniesienia
`before` oraz błędne parametry (kod `zle-zadanie` w dziennikach i historii, `dane-niepoprawne` w koszu; oba dają odpowiedź 400)."""

import io
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import trash_entries, paging
from danaco_diagnostic.explorer import BladPliku, ZasadyKosza

from . import test_system_log as log
from . import test_trash_entries as trash
from . import test_login_history as historia


class TestParametrowPorcji(unittest.TestCase):
    def test_bez_parametrow_to_brak_porcji(self) -> None:
        self.assertIsNone(paging.read_window(None, max_limit=100, max_end=1000, default_limit=10))
        self.assertIsNone(paging.read_window({"limit": None, "offset": None, "inne": 1}, max_limit=100, max_end=1000, default_limit=10))

    def test_limit_i_offset_maja_wartosci_domyslne(self) -> None:
        self.assertEqual(paging.read_window({"limit": 20}, max_limit=100, max_end=1000, default_limit=10), (20, 0))
        self.assertEqual(paging.read_window({"offset": 30}, max_limit=100, max_end=1000, default_limit=10), (10, 30))
        self.assertEqual(paging.read_window({"limit": 100, "offset": 900}, max_limit=100, max_end=1000, default_limit=10), (100, 900))

    def test_bledne_parametry(self) -> None:
        for parametry in ({"limit": 0}, {"limit": 101}, {"limit": "5"}, {"limit": True}, {"limit": 2.5}, {"offset": -1}, {"offset": "0"}, {"offset": 1001},
                          {"limit": 100, "offset": 901}, {"limit": [1]}):
            with self.subTest(parametry=parametry), self.assertRaises(paging.PagingError):
                paging.read_window(parametry, max_limit=100, max_end=1000, default_limit=10)

    def test_chwila_odniesienia(self) -> None:
        self.assertIsNone(paging.read_before(None))
        self.assertIsNone(paging.read_before(""))
        self.assertEqual(paging.read_before("2026-10-07T12:30:00Z"), 1791376200.0)
        for zla in ("wczoraj", "2026-10-07", 5, True):
            with self.subTest(zla=zla), self.assertRaises(paging.PagingError):
                paging.read_before(zla)


class TestKoszaWPorcjach(trash.PodstawaKosza):
    ZNACZNIK = "2025-10-07T10-00-{:02d}-5-5"

    def setUp(self) -> None:
        super().setUp()
        # Siedem wpisów, wpis 1 najstarszy, wpis 7 najnowszy; nazwy „plik-N” pozwalają szukać po nazwie.
        self.wpisy = [self.wpis(Path("/tmp/x"), f"plik-{i}", "1", self.ZNACZNIK.format(i)) for i in range(1, 8)]

    def nazwy(self, wynik: dict[str, Any]) -> list[str]:
        return [w["nazwa"] for w in wynik["wpisy"]]

    def zapytanie(self, **parametry: Any) -> dict[str, Any]:
        wynik = trash_entries.wykonaj("kosz-lista", parametry, self.zasady, io.BytesIO(), io.BytesIO(), glowny_kosz=self.kosz)
        assert wynik is not None
        return wynik

    def test_bez_parametrow_cala_lista_jak_dotad(self) -> None:
        wynik = self.zapytanie()
        self.assertEqual(self.nazwy(wynik), [f"plik-{i}" for i in range(7, 0, -1)])
        self.assertEqual((wynik["total"], wynik["pasuje"], wynik["has_more"], wynik["offset"], wynik["limit"], wynik["obcieto"]), (7, 7, False, 0, None, False))
        self.assertRegex(wynik["before"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_kolejne_porcje_skladaja_sie_na_cala_liste(self) -> None:
        pierwsza = self.zapytanie(limit=3)
        self.assertEqual((self.nazwy(pierwsza), pierwsza["total"], pierwsza["has_more"], pierwsza["offset"], pierwsza["limit"]), (["plik-7", "plik-6", "plik-5"], 7, True, 0, 3))
        druga = self.zapytanie(limit=3, offset=3, before=pierwsza["before"])
        self.assertEqual((self.nazwy(druga), druga["has_more"], druga["offset"]), (["plik-4", "plik-3", "plik-2"], True, 3))
        trzecia = self.zapytanie(limit=3, offset=6, before=pierwsza["before"])
        self.assertEqual((self.nazwy(trzecia), trzecia["has_more"], trzecia["total"]), (["plik-1"], False, 7))
        self.assertEqual(self.nazwy(pierwsza) + self.nazwy(druga) + self.nazwy(trzecia), self.nazwy(self.zapytanie()))
        self.assertFalse(pierwsza["obcieto"])

    def test_porcja_dokladnie_do_konca_nie_zapowiada_dalszych(self) -> None:
        wynik = self.zapytanie(limit=4, offset=3)
        self.assertEqual((self.nazwy(wynik), wynik["has_more"]), (["plik-4", "plik-3", "plik-2", "plik-1"], False))

    def test_poza_koncem_listy_jest_puste(self) -> None:
        wynik = self.zapytanie(limit=5, offset=40)
        self.assertEqual((wynik["wpisy"], wynik["has_more"], wynik["total"]), ([], False, 7))

    def test_sam_offset_daje_porcje_o_domyslnym_rozmiarze(self) -> None:
        wynik = self.zapytanie(offset=5)
        self.assertEqual((self.nazwy(wynik), wynik["limit"]), (["plik-2", "plik-1"], trash_entries.DOMYSLNY_LIMIT_PORCJI))

    def test_szukanie_zaweza_total(self) -> None:
        wynik = self.zapytanie(szukaj="plik-1", limit=1)
        self.assertEqual((self.nazwy(wynik), wynik["total"], wynik["has_more"]), (["plik-1"], 1, False))
        wynik = self.zapytanie(szukaj="PLIK", limit=2, offset=2)
        self.assertEqual((self.nazwy(wynik), wynik["total"], wynik["has_more"]), (["plik-5", "plik-4"], 7, True))

    def test_before_pomija_nowsze_usuniecia_i_nie_przesuwa_porcji(self) -> None:
        przed = "2025-10-07T10:00:05Z"
        pierwsza = self.zapytanie(limit=2, before=przed)
        self.assertEqual((self.nazwy(pierwsza), pierwsza["total"], pierwsza["before"]), (["plik-5", "plik-4"], 5, przed))
        self.wpis(Path("/tmp/x"), "plik-nowy", "1", self.ZNACZNIK.format(30))  # usunięty po pobraniu pierwszej porcji
        druga = self.zapytanie(limit=2, offset=2, before=przed)
        self.assertEqual((self.nazwy(druga), druga["total"]), (["plik-3", "plik-2"], 5))
        self.assertEqual(self.nazwy(self.zapytanie(limit=1))[0], "plik-nowy")

    def test_rowny_czas_usuniecia_ma_stala_kolejnosc(self) -> None:
        for nazwa in ("b", "a", "c"):
            self.wpis(Path("/tmp/y"), nazwa, "1", "2025-10-07T11-00-00-5-5")
        kolejnosc = self.nazwy(self.zapytanie())[:3]
        self.assertEqual(sorted(kolejnosc), ["a", "b", "c"])
        self.assertEqual(self.nazwy(self.zapytanie(limit=1)), kolejnosc[:1])
        self.assertEqual(self.nazwy(self.zapytanie(limit=2, offset=1)), kolejnosc[1:3])

    def test_dalej_niz_siega_lista_to_obciecie(self) -> None:
        with mock.patch.object(trash_entries, "MAKS_WPISOW_LISTY", 5):
            wynik = trash_entries.lista(self.kosz, self.zasady, None, (3, 2))
        self.assertEqual((self.nazwy(wynik), wynik["total"], wynik["has_more"], wynik["obcieto"]), (["plik-5", "plik-4", "plik-3"], 7, False, True))
        with mock.patch.object(trash_entries, "MAKS_WPISOW_LISTY", 5):
            wynik = trash_entries.lista(self.kosz, self.zasady, None, (2, 0))
        self.assertEqual((self.nazwy(wynik), wynik["has_more"], wynik["obcieto"]), (["plik-7", "plik-6"], True, True))

    def test_kosz_niedostepny_ma_pola_porcji(self) -> None:
        wynik = trash_entries.lista(self.kosz, ZasadyKosza(None), None, (5, 0))
        self.assertEqual((wynik["dostepny"], wynik["wpisy"], wynik["total"], wynik["has_more"], wynik["limit"]), (False, [], 0, False, 5))

    def test_bledne_parametry_to_dane_niepoprawne(self) -> None:
        for parametry in ({"limit": 0}, {"limit": trash_entries.MAKS_LIMIT_PORCJI + 1}, {"limit": "3"}, {"limit": True}, {"offset": -1}, {"offset": "1"}, {"offset": 1.5},
                          {"limit": 100, "offset": trash_entries.MAKS_WPISOW_LISTY - 99}, {"before": "wczoraj"}, {"before": 5}):
            with self.subTest(parametry=parametry), self.assertRaises(BladPliku) as kontekst:
                self.zapytanie(**parametry)
            self.assertEqual(kontekst.exception.kod, "dane-niepoprawne")


class TestDziennikaWPorcjach(log.PodstawaDziennika):
    def wpisy(self, ile: int, wzor: str = "wpis {}") -> None:
        self.odpowiedz = (0, log.jako_json([log.wpis(i, wzor.format(i)) for i in range(1, ile + 1)]))

    def test_bez_parametrow_jak_dotad_z_polami_porcji(self) -> None:
        self.wpisy(150)
        wynik = self.odczyt()
        self.assertEqual((len(wynik["wpisy"]), wynik["strona"], wynik["jest_wiecej"], wynik["has_more"], wynik["offset"], wynik["limit"], wynik["total"]), (100, 1, True, True, 0, 100, None))
        self.assertEqual((wynik["before"], wynik["kotwica"]), ("2026-10-07T12:00:00Z", "2026-10-07T12:00:00Z"))
        self.assertEqual(self.wywolania[0][6], "101")

    def test_porcje_skladaja_sie_na_strony(self) -> None:
        self.wpisy(250)
        strona2 = self.odczyt({"strona": 2})["wpisy"]
        okno = self.odczyt({"limit": 100, "offset": 100})
        self.assertEqual(okno["wpisy"], strona2)
        self.assertEqual((okno["has_more"], okno["offset"], okno["limit"], okno["strona"]), (True, 100, 100, None))
        self.assertEqual(self.wywolania[-1][6], "201")
        ostatnia = self.odczyt({"limit": 100, "offset": 200})
        self.assertEqual((len(ostatnia["wpisy"]), ostatnia["has_more"], ostatnia["wpisy"][0]["tekst"]), (50, False, "wpis 201"))

    def test_rozmiar_porcji_dowolny(self) -> None:
        self.wpisy(40)
        wynik = self.odczyt({"limit": 25, "offset": 10})
        self.assertEqual(([w["tekst"] for w in wynik["wpisy"]][0], len(wynik["wpisy"]), wynik["has_more"]), ("wpis 11", 25, True))
        self.assertEqual(self.wywolania[-1][6], "36")
        wynik = self.odczyt({"limit": 25, "offset": 15})
        self.assertEqual((len(wynik["wpisy"]), wynik["has_more"]), (25, False))

    def test_sam_limit_i_sam_offset(self) -> None:
        self.wpisy(150)
        self.assertEqual((len(self.odczyt({"limit": 30})["wpisy"]), self.wywolania[-1][6]), (30, "31"))
        wynik = self.odczyt({"offset": 100})
        self.assertEqual((len(wynik["wpisy"]), wynik["limit"], wynik["has_more"]), (50, log.ds.NA_STRONE, False))

    def test_koniec_zasiegu_listy_nie_zapowiada_dalszych(self) -> None:
        self.wpisy(2100)
        wynik = self.odczyt({"limit": 100, "offset": 1900})
        self.assertEqual((len(wynik["wpisy"]), wynik["has_more"]), (100, False))
        wynik = self.odczyt({"limit": 100, "offset": 1800})
        self.assertTrue(wynik["has_more"])

    def test_szukanie_podaje_total_dopoki_odczyt_jest_pelny(self) -> None:
        self.odpowiedz = (0, log.jako_json([log.wpis(i, f"trafienie {i}" if i % 2 else f"pudło {i}") for i in range(1, 402)]))
        wynik = self.odczyt({"szukaj": "trafienie", "limit": 50, "offset": 100})
        self.assertEqual((len(wynik["wpisy"]), wynik["total"], wynik["has_more"], wynik["wpisy"][0]["tekst"]), (50, 201, True, "trafienie 201"))
        self.odpowiedz = (0, log.jako_json([log.wpis(i, "trafienie") for i in range(1, log.ds.MAKS_PRZESZUKIWANYCH + 1)]))
        wynik = self.odczyt({"szukaj": "trafienie", "limit": 10})
        self.assertEqual((wynik["total"], wynik["przeszukano_do_limitu"]), (None, True))

    def test_before_to_kotwica(self) -> None:
        self.wpisy(3)
        wynik = self.odczyt({"przedzial": "15m", "before": "2026-10-07T11:50:00Z", "limit": 10})
        argv = self.wywolania[-1]
        self.assertEqual(argv[argv.index("--until") + 1], "2026-10-07 11:50:00 UTC")
        self.assertEqual((wynik["before"], wynik["kotwica"]), ("2026-10-07T11:50:00Z", "2026-10-07T11:50:00Z"))
        self.odczyt({"przedzial": "15m", "before": "2026-10-07T11:50:00Z", "kotwica": "2026-10-07T11:50:00Z"})

    def test_koniec_listy_i_pusty_odczyt(self) -> None:
        self.odpowiedz = (1, "")
        wynik = self.odczyt({"limit": 10, "offset": 20})
        self.assertEqual((wynik["wpisy"], wynik["has_more"], wynik["total"]), ([], False, None))

    def test_bledne_parametry_to_zle_zadanie(self) -> None:
        for parametry in (
            {"limit": 0}, {"limit": 501}, {"limit": "10"}, {"limit": True}, {"limit": 1.5}, {"offset": -1}, {"offset": "0"}, {"offset": 2001},
            {"limit": 100, "offset": 1950}, {"limit": 10, "strona": 1}, {"offset": 5, "strona": 2}, {"before": "jutro"}, {"before": 7},
            {"before": "2026-10-07T11:50:00Z", "kotwica": "2026-10-07T11:40:00Z"},
        ):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(parametry), "zle-zadanie")
        self.assertEqual(self.wywolania, [])


class TestHistoriiLogowanWPorcjach(historia.PodstawaHistorii):
    PARAMETRY = {"usluga": "", "okres": "30d"}

    def lista(self, **parametry: Any) -> dict[str, Any]:
        return self.odczyt({**self.PARAMETRY, **parametry})["lista"]

    def identyfikatory(self, lista: dict[str, Any]) -> list[str]:
        return [w["id"] for w in lista["wiersze"]]

    def test_bez_parametrow_jak_dotad_z_polami_porcji(self) -> None:
        wynik = self.odczyt()
        lista = wynik["lista"]
        self.assertEqual((lista["razem"], lista["strona"], lista["na_stronie"], lista["stron"]), (len(lista["wiersze"]), 1, 50, 1))
        self.assertEqual((lista["total"], lista["offset"], lista["limit"], lista["has_more"], lista["before"]), (lista["razem"], 0, 50, False, "2026-10-21T12:00:00Z"))
        self.assertEqual(wynik["zakres"]["do"], "2026-10-21T12:00:00Z")

    def test_strony_maja_offset_i_has_more(self) -> None:
        pierwsza = self.lista(na_stronie=25)
        druga = self.lista(na_stronie=25, strona=2)
        self.assertEqual((pierwsza["offset"], pierwsza["has_more"], druga["offset"], druga["limit"]), (0, True, 25, 25))

    def test_porcje_skladaja_sie_na_cala_liste(self) -> None:
        wszystkie = self.lista(na_stronie=100)
        razem = wszystkie["razem"]
        self.assertGreater(razem, 25)
        pierwsza = self.lista(limit=10)
        self.assertEqual((len(pierwsza["wiersze"]), pierwsza["total"], pierwsza["razem"], pierwsza["has_more"], pierwsza["offset"], pierwsza["limit"]), (10, razem, razem, True, 0, 10))
        for pole in ("strona", "na_stronie", "stron"):
            self.assertNotIn(pole, pierwsza)
        zebrane: list[str] = []
        przesuniecie = 0
        while True:
            porcja = self.lista(limit=10, offset=przesuniecie, before=pierwsza["before"])
            zebrane += self.identyfikatory(porcja)
            self.assertEqual(porcja["has_more"], przesuniecie + 10 < razem)
            if not porcja["has_more"]:
                break
            przesuniecie += 10
        self.assertEqual(zebrane, self.identyfikatory(wszystkie)[:razem])
        self.assertEqual(len(zebrane), razem)

    def test_porcja_jak_strona(self) -> None:
        self.assertEqual(self.identyfikatory(self.lista(limit=25, offset=25)), self.identyfikatory(self.lista(na_stronie=25, strona=2)))

    def test_koniec_listy(self) -> None:
        razem = self.lista(limit=1)["total"]
        ostatnia = self.lista(limit=10, offset=razem - 3)
        self.assertEqual((len(ostatnia["wiersze"]), ostatnia["has_more"]), (3, False))
        dokladnie = self.lista(limit=5, offset=razem - 5)
        self.assertEqual((len(dokladnie["wiersze"]), dokladnie["has_more"]), (5, False))
        poza = self.lista(limit=10, offset=razem + 100)
        self.assertEqual((poza["wiersze"], poza["has_more"], poza["total"]), ([], False, razem))

    def test_sam_offset_daje_porcje_o_domyslnym_rozmiarze(self) -> None:
        lista = self.lista(offset=2)
        self.assertEqual((lista["limit"], len(lista["wiersze"]), lista["offset"]), (50, min(50, lista["total"] - 2), 2))

    def test_filtry_zmieniaja_total(self) -> None:
        lista = self.lista(usluga="ssh", wynik="failed", okres="7d", limit=4)
        self.assertEqual((lista["total"], len(lista["wiersze"]), lista["has_more"], {w["wynik"] for w in lista["wiersze"]}), (9, 4, True, {"failed"}))

    def test_sortowanie_zostaje_przy_porcjach(self) -> None:
        pierwsza = self.lista(usluga="ssh", sortuj="konto", kierunek="rosnaco", limit=5)
        druga = self.lista(usluga="ssh", sortuj="konto", kierunek="rosnaco", limit=5, offset=5)
        konta = [w["konto"].lower() for w in pierwsza["wiersze"] + druga["wiersze"]]
        self.assertEqual(konta, sorted(konta))

    def test_najnowsze_pierwsze_i_before_odcina_nowsze_zdarzenia(self) -> None:
        wszystkie = self.lista(limit=200)["wiersze"]
        czasy = [w["czas"] for w in wszystkie]
        self.assertEqual(czasy, sorted(czasy, reverse=True))
        przed = czasy[len(czasy) // 2]
        odciete = self.odczyt({**self.PARAMETRY, "limit": 200, "before": przed})
        self.assertTrue(all(w["czas"] <= przed for w in odciete["lista"]["wiersze"]))
        self.assertEqual((odciete["lista"]["before"], odciete["zakres"]["do"]), (przed, przed))
        self.assertGreaterEqual(odciete["lista"]["total"], len([c for c in czasy if c <= przed]))
        self.assertEqual(odciete["lista"]["total"], len(odciete["lista"]["wiersze"]))
    def test_before_pozniejszy_niz_teraz_nie_wydluza_listy(self) -> None:
        self.assertEqual(self.lista(limit=5, before="2026-12-31T00:00:00Z")["before"], "2026-10-21T12:00:00Z")

    def test_bledne_parametry_to_zle_zadanie(self) -> None:
        for parametry in (
            {"limit": 0}, {"limit": 201}, {"limit": "10"}, {"limit": True}, {"limit": 2.5}, {"offset": -1}, {"offset": "0"}, {"offset": 20001},
            {"limit": 200, "offset": 19900}, {"limit": 10, "strona": 1}, {"offset": 10, "na_stronie": 25}, {"before": "jutro"}, {"before": 7},
        ):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(parametry), "zle-zadanie")
        self.assertEqual(self.wywolania, [])


if __name__ == "__main__":
    unittest.main()
