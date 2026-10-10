import unittest

from danaco_diagnostic import historia_napraw as h
from danaco_diagnostic import kosz_wpisy


def wpis(akcja: str | None, cel: dict, czas: str = "2026-10-09T22:49:15Z", serwer: str | None = "danaco-nexus", wynik: str = "ok",
         zdarzenie: str = "wykonanie", zrodlo: str = "10.77.0.10", **reszta) -> dict:
    w = {"czas": czas, "akcja": akcja, "serwer": serwer, "cel": cel, "zrodlo": zrodlo, "wynik": wynik, "zdarzenie": zdarzenie, **reszta}
    return {k: v for k, v in w.items() if v is not None}


def element_kosza(nr: int, czas: str, **reszta) -> dict:
    return wpis("kosz-usun", {"wpis": f"/kosz/2026_{nr}", "do": None, "zrodlo": f"/srv/dane/{nr}"}, czas=czas, **reszta)


class TestWyboruNapraw(unittest.TestCase):
    def test_tylko_wykonania_i_odrzucone_hasla(self) -> None:
        akcje = [
            wpis("restart-uslugi", {"jednostka": "a.service"}),
            wpis("restart-uslugi", {"jednostka": "a.service"}, zdarzenie="przygotuj"),
            wpis("restart-uslugi", {"jednostka": "a.service"}, zdarzenie="haslo", wynik="odmowa:zle-haslo"),
            wpis("restart-uslugi", {"jednostka": "a.service"}, zdarzenie="haslo"),
            {"czas": "2026-10-09T22:00:00Z", "zdarzenie": "logowanie", "wynik": "ok"},
            "nie-slownik",
        ]
        wynik = h.historia(akcje)["wpisy"]
        self.assertEqual([(w["zdarzenie"], w["wynik"]) for w in wynik], [("wykonanie", "ok"), ("haslo", "odmowa:zle-haslo")])

    def test_rodzaj_wyniku(self) -> None:
        self.assertEqual([h.rodzaj_wyniku(w) for w in ("ok", "czesciowo", "odmowa:zle-haslo", "blad:wpis-zniknal", None, "start")],
                         ["ok", "czesciowo", "nieudane", "nieudane", "nieudane", "nieudane"])


class TestSeriiKosza(unittest.TestCase):
    def test_dawne_wpisy_kosza_po_jednym_elemencie_sa_jednym_wpisem(self) -> None:
        akcje = [element_kosza(i, f"2026-10-09T22:49:{15 - i:02d}Z") for i in range(12)]
        akcje[3] = element_kosza(3, "2026-10-09T22:49:12Z", wynik="blad:wpis-zniknal", komunikat="Ten wpis już zniknął z kosza.")
        wynik = h.historia(akcje)["wpisy"]
        self.assertEqual(len(wynik), 1)
        seria = wynik[0]
        self.assertEqual((seria["czas"], seria["wynik"], seria["komunikat"]), ("2026-10-09T22:49:15Z", "czesciowo", "Ten wpis już zniknął z kosza."))
        self.assertEqual((seria["cel"]["liczba"], seria["cel"]["udane"], seria["cel"]["nieudane"]), (12, 11, 1))
        self.assertEqual(seria["seria"], {"wpisow": 12, "od": "2026-10-09T22:49:04Z"})
        self.assertEqual(seria["cel"]["elementy"][0], {"zrodlo": "/srv/dane/0", "wynik": "ok"})
        self.assertEqual(seria["cel"]["elementy"][3], {"zrodlo": "/srv/dane/3", "wynik": "blad:wpis-zniknal", "komunikat": "Ten wpis już zniknął z kosza."})
        self.assertNotIn("wpis", seria["cel"]["elementy"][0])

    def test_seria_konczy_sie_po_przerwie_innym_serwerze_zrodle_albo_akcji(self) -> None:
        akcje = [
            element_kosza(1, "2026-10-09T22:49:15Z"),
            element_kosza(2, "2026-10-09T22:49:10Z"),
            element_kosza(3, "2026-10-09T22:40:00Z"),
            element_kosza(4, "2026-10-09T22:39:59Z", serwer="danaco-server"),
            element_kosza(5, "2026-10-09T22:39:58Z", zrodlo="10.77.0.11"),
            wpis("kosz-przywroc", {"wpis": "/kosz/x", "do": "/srv/x", "zrodlo": "/srv/x"}, czas="2026-10-09T22:39:57Z"),
            wpis("restart-uslugi", {"jednostka": "a.service"}, czas="2026-10-09T22:39:56Z"),
            element_kosza(6, "2026-10-09T22:39:55Z"),
        ]
        wynik = h.historia(akcje)["wpisy"]
        self.assertEqual([(w["akcja"], w["cel"].get("liczba")) for w in wynik],
                         [("kosz-usun", 2), ("kosz-usun", 1), ("kosz-usun", 1), ("kosz-usun", 1), ("kosz-przywroc", 1), ("restart-uslugi", None), ("kosz-usun", 1)])

    def test_kolejne_paczki_jednej_operacji_sumuja_sie(self) -> None:
        paczka = kosz_wpisy.wpis_dziennika_paczki([{"wpis": f"/kosz/{i}", "status": "usunieto", "zrodlo": f"/srv/{i}"} for i in range(100)])
        druga = kosz_wpisy.wpis_dziennika_paczki([{"wpis": "/kosz/x", "status": "blad", "kod": "usuwanie-nieudane", "komunikat": "Nie udało się."}])
        akcje = [
            wpis("kosz-usun", druga["cel"], czas="2026-10-09T22:49:20Z", wynik=druga["wynik"], komunikat=druga["komunikat"]),
            wpis("kosz-usun", paczka["cel"], czas="2026-10-09T22:49:15Z", wynik=paczka["wynik"]),
        ]
        seria = h.historia(akcje)["wpisy"][0]
        self.assertEqual((seria["cel"]["liczba"], seria["cel"]["udane"], seria["cel"]["nieudane"], seria["wynik"]), (101, 100, 1, "czesciowo"))
        self.assertEqual(len(seria["cel"]["elementy"]), h.MAKS_ELEMENTOW_W_ODPOWIEDZI)
        self.assertEqual(seria["cel"]["elementy"][0]["wynik"], "blad:usuwanie-nieudane")

    def test_odmowa_calej_paczki_i_same_bledy(self) -> None:
        akcje = [
            wpis("kosz-usun", {"wpisy": 3}, wynik="blad:poza-koszem", komunikat="To nie jest wpis kosza."),
            element_kosza(1, "2026-10-09T20:00:00Z", wynik="blad:wpis-zniknal"),
        ]
        wynik = h.historia(akcje)["wpisy"]
        self.assertEqual([(w["wynik"], w["cel"]["liczba"], w["cel"]["nieudane"], w["cel"]["elementy"] == []) for w in wynik],
                         [("blad:poza-koszem", 3, 3, True), ("blad:wpis-zniknal", 1, 1, False)])


class TestFiltrow(unittest.TestCase):
    def setUp(self) -> None:
        self.akcje = [
            wpis("restart-uslugi", {"jednostka": "a.service"}, czas="2026-10-09T22:50:00Z"),
            wpis("zakoncz-proces", {"pid": 4, "start": "7"}, czas="2026-10-09T22:49:50Z", serwer="danaco-server", wynik="odmowa:cel-zmienil-sie"),
            wpis("poczta-konto-usun", {"adres": "a@example.pl"}, czas="2026-10-09T22:49:40Z", serwer=None),
            element_kosza(1, "2026-10-09T22:49:30Z"),
            element_kosza(2, "2026-10-09T22:49:29Z", wynik="blad:wpis-zniknal"),
            wpis("restart-uslugi", {"jednostka": "b.service"}, czas="2026-10-09T22:40:00Z", wynik="blad:x"),
        ]

    def test_filtr_akcji_serwera_i_wyniku(self) -> None:
        akcje = lambda **f: [w["akcja"] for w in h.historia(self.akcje, **f)["wpisy"]]  # noqa: E731
        self.assertEqual(akcje(akcja="restart-uslugi"), ["restart-uslugi", "restart-uslugi"])
        self.assertEqual(akcje(serwer="danaco-server"), ["zakoncz-proces", "poczta-konto-usun"])
        self.assertEqual(akcje(wynik="nieudane"), ["zakoncz-proces", "restart-uslugi"])
        self.assertEqual(akcje(wynik="czesciowo"), ["kosz-usun"])
        self.assertEqual(akcje(wynik="ok", serwer="danaco-nexus"), ["restart-uslugi", "poczta-konto-usun"])

    def test_liczby_akcji_serwery_i_limit(self) -> None:
        wynik = h.historia(self.akcje, akcja="zakoncz-proces", limit=1)
        self.assertEqual(wynik["akcje"], {"restart-uslugi": 2, "zakoncz-proces": 1, "poczta-konto-usun": 1, "kosz-usun": 1})
        self.assertEqual(wynik["serwery"], ["danaco-nexus", "danaco-server"])
        self.assertFalse(wynik["wiecej"])
        wynik = h.historia(self.akcje, limit=2)
        self.assertEqual((len(wynik["wpisy"]), wynik["wiecej"], wynik["niepelna"]), (2, True, False))
        self.assertEqual(h.historia(self.akcje, serwer="danaco-server")["akcje"], {"zakoncz-proces": 1, "poczta-konto-usun": 1})


class TestWpisuPaczkiKosza(unittest.TestCase):
    def test_jeden_wpis_z_liczbami_i_elementami(self) -> None:
        paczka = kosz_wpisy.wpis_dziennika_paczki([
            {"wpis": "/kosz/a", "status": "przywrocono", "cel": "/x/a"},
            {"wpis": "/kosz/b", "status": "konflikt", "cel": "/x/b"},
            {"wpis": "/kosz/c", "status": "zniknal", "kod": "wpis-zniknal", "komunikat": "Ten wpis już zniknął z kosza."},
            "nie-slownik",
        ])
        self.assertEqual(paczka, {
            "poziom": "ostrzezenie", "wynik": "czesciowo", "komunikat": "Ten wpis już zniknął z kosza.",
            "cel": {"liczba": 2, "udane": 1, "nieudane": 1, "elementy": [
                {"wpis": "/kosz/a", "zrodlo": None, "do": "/x/a", "wynik": "ok"},
                {"wpis": "/kosz/c", "zrodlo": None, "do": None, "wynik": "blad:wpis-zniknal", "komunikat": "Ten wpis już zniknął z kosza."},
            ]},
        })

    def test_same_bledy_same_sukcesy_i_same_konflikty(self) -> None:
        bledy = kosz_wpisy.wpis_dziennika_paczki([{"wpis": "/kosz/a", "status": "blad", "kod": "usuwanie-nieudane"}])
        self.assertEqual((bledy["wynik"], bledy["poziom"], bledy["komunikat"]), ("blad:usuwanie-nieudane", "ostrzezenie", None))
        ok = kosz_wpisy.wpis_dziennika_paczki([{"wpis": "/kosz/a", "status": "usunieto", "zrodlo": "/x/a"}])
        self.assertEqual((ok["wynik"], ok["poziom"], ok["cel"]["udane"]), ("ok", "info", 1))
        self.assertIsNone(kosz_wpisy.wpis_dziennika_paczki([{"wpis": "/kosz/a", "status": "konflikt"}]))
        self.assertIsNone(kosz_wpisy.wpis_dziennika_paczki(None))


if __name__ == "__main__":
    unittest.main()
