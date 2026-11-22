# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import unittest

from danaco_diagnostic import repair_history as h
from danaco_diagnostic import trash_entries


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
        paczka = trash_entries.wpis_dziennika_paczki([{"wpis": f"/kosz/{i}", "status": "usunieto", "zrodlo": f"/srv/{i}"} for i in range(100)])
        druga = trash_entries.wpis_dziennika_paczki([{"wpis": "/kosz/x", "status": "blad", "kod": "usuwanie-nieudane", "komunikat": "Nie udało się."}])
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


ID_POZYCJI = "rep-20261009224900-1a2b3c4d"
CEL_POZYCJI = {"jednostka": "danaco-x.service"}


def zdarzenie_pozycji(zdarzenie: str, czas: str, wynik: str = "ok", **reszta) -> dict:
    return wpis("uruchom-usluge", CEL_POZYCJI, czas=czas, zdarzenie=zdarzenie, wynik=wynik, kolejka=ID_POZYCJI, przygotowawca="service_start", **reszta)


class TestPrzebieguNaprawyZKolejki(unittest.TestCase):
    """Zdarzenia z kolejki napraw: zatwierdzenie, wykonanie, weryfikacja, cofnięcie w jednym wierszu z polem `przebieg`."""

    def przebieg(self, *, weryfikacja: str | None = "ok", cofniecie: bool = False, skutek: str | None = "ok", wykonanie: str = "ok") -> list[dict]:
        zdarzenia = [
            zdarzenie_pozycji("naprawa-przygotowana", "2026-10-09T22:49:00Z", alarm="usluga:danaco-x.service:ostrzezenie", ryzyko="niskie", zrodlo="kolejka"),
            zdarzenie_pozycji("naprawa-zatwierdzona", "2026-10-09T22:49:10Z", zatwierdzil="klucz „laptop”", tryb="bulk"),
            zdarzenie_pozycji("wykonanie", "2026-10-09T22:49:12Z", wynik=wykonanie, skutek=skutek, komunikat="Usługa uruchomiona."),
        ]
        if weryfikacja:
            zdarzenia.append(zdarzenie_pozycji("weryfikacja", "2026-10-09T22:50:30Z", wynik=weryfikacja, komunikat=None if weryfikacja == "ok" else "ActiveState: oczekiwano active, jest failed",
                                               kontrole=[{"nazwa": "ActiveState", "oczekiwane": "active", "zaobserwowane": "active" if weryfikacja == "ok" else "failed", "ok": weryfikacja == "ok"}]))
        if cofniecie:
            zdarzenia.append(zdarzenie_pozycji("cofniecie", "2026-10-09T22:55:00Z", komunikat="Usługa zatrzymana.", akcja_cofajaca="zatrzymaj-usluge"))
        return list(reversed(zdarzenia))  # dziennik oddaje wpisy od najnowszego

    def test_zdarzenia_jednej_naprawy_to_jeden_wiersz_z_przebiegiem(self) -> None:
        wynik = h.historia(self.przebieg(cofniecie=True))["wpisy"]
        self.assertEqual(len(wynik), 1)
        w = wynik[0]
        self.assertEqual((w["zdarzenie"], w["akcja"], w["wynik"], w["kolejka"], w["komunikat"]), ("wykonanie", "uruchom-usluge", "ok", ID_POZYCJI, "Usługa uruchomiona."))
        p = w["przebieg"]
        self.assertEqual((p["kolejka"], p["zatwierdzil"], p["tryb"]), (ID_POZYCJI, "klucz „laptop”", "bulk"))
        self.assertEqual([z["zdarzenie"] for z in p["zdarzenia"]], ["naprawa-zatwierdzona", "wykonanie", "weryfikacja", "cofniecie"])
        self.assertEqual((p["weryfikacja"]["wynik"], p["weryfikacja"]["kontrole"][0]["zaobserwowane"]), ("ok", "active"))
        self.assertEqual((p["cofniecie"]["akcja_cofajaca"], p["cofniecie"]["wynik"]), ("zatrzymaj-usluge", "ok"))
        self.assertNotIn("zatwierdzil", w)

    def test_przygotowanie_nie_jest_naprawa_a_zatwierdzenie_weryfikacja_i_cofniecie_tak(self) -> None:
        self.assertFalse(h.jest_naprawa(zdarzenie_pozycji("naprawa-przygotowana", "2026-10-09T22:49:00Z")))
        self.assertFalse(h.jest_naprawa(zdarzenie_pozycji("naprawa-wycofana", "2026-10-09T22:49:00Z", powod="wygasla")))
        for zdarzenie in ("naprawa-zatwierdzona", "weryfikacja", "cofniecie", "wykonanie"):
            self.assertTrue(h.jest_naprawa(zdarzenie_pozycji(zdarzenie, "2026-10-09T22:49:00Z")), zdarzenie)

    def test_nieudana_weryfikacja_robi_z_wiersza_blad_choc_wykonanie_sie_udalo(self) -> None:
        w = h.historia(self.przebieg(weryfikacja="blad"))["wpisy"][0]
        self.assertEqual((w["wynik"], w["komunikat"]), ("blad:weryfikacja-nieudana", "ActiveState: oczekiwano active, jest failed"))
        self.assertEqual(h.rodzaj_wyniku(w["wynik"]), "nieudane")
        self.assertEqual([x["wynik"] for x in h.historia(self.przebieg(weryfikacja="blad"), wynik="nieudane")["wpisy"]], ["blad:weryfikacja-nieudana"])
        self.assertEqual(h.historia(self.przebieg(weryfikacja="blad"), wynik="ok")["wpisy"], [])

    def test_wynik_wykonania_inny_niz_ok_zostaje_w_wierszu(self) -> None:
        w = h.historia(self.przebieg(weryfikacja=None, wykonanie="blad:brak-skutku", skutek="brak"))["wpisy"][0]
        self.assertEqual((w["wynik"], w["skutek"]), ("blad:brak-skutku", "brak"))
        w = h.historia(self.przebieg(weryfikacja=None, wykonanie="czesciowo", skutek="czesciowo"))["wpisy"][0]
        self.assertEqual(w["wynik"], "czesciowo")

    def test_weryfikacja_w_toku_to_wiersz_bez_weryfikacji_z_pozycja_ze_stanu(self) -> None:
        pozycje = {ID_POZYCJI: {"state": "running", "name": "Uruchom usługę", "problem": "Usługa się zatrzymała.", "plan": {"command": "x"}}}
        p = h.historia(self.przebieg(weryfikacja=None), pozycje=pozycje)["wpisy"][0]["przebieg"]
        self.assertIsNone(p["weryfikacja"])
        self.assertEqual(p["pozycja"], {"state": "running", "name": "Uruchom usługę", "problem": "Usługa się zatrzymała."})
        self.assertIsNone(h.historia(self.przebieg(weryfikacja=None))["wpisy"][0]["przebieg"]["pozycja"])

    def test_podsumowanie_weryfikacji_ma_gotowa_etykiete_kolumny(self) -> None:
        def podsumowanie(**opcje) -> dict:
            return h.historia(self.przebieg(**opcje))["wpisy"][0]["przebieg"]["podsumowanie"]
        self.assertEqual((podsumowanie()["poziom"], podsumowanie()["tekst"]), ("ok", "Potwierdzona"))
        self.assertEqual(podsumowanie(weryfikacja="blad")["poziom"], "krytyczne")
        self.assertEqual(podsumowanie(weryfikacja="blad")["tekst"], "Bez skutku")
        self.assertEqual(podsumowanie(weryfikacja="blad")["opis"], "ActiveState: oczekiwano active, jest failed")
        self.assertEqual(podsumowanie(cofniecie=True), {"poziom": "neutralna", "tekst": "Cofnięta", "opis": None})
        self.assertEqual(podsumowanie(weryfikacja=None), {"poziom": "uwaga", "tekst": "Brak wyniku", "opis": None})
        w = h.historia(self.przebieg(weryfikacja=None), pozycje={ID_POZYCJI: {"state": "running", "name": "x", "problem": "y"}})["wpisy"][0]["przebieg"]["podsumowanie"]
        self.assertEqual((w["poziom"], w["tekst"]), ("uwaga", "Trwa kontrola"))

    def test_naprawa_odmowa_przy_zmianie_celu_ma_wiersz_z_zatwierdzeniem(self) -> None:
        zdarzenia = list(reversed([
            zdarzenie_pozycji("naprawa-zatwierdzona", "2026-10-09T22:49:10Z", zatwierdzil="hasło", tryb="single"),
            zdarzenie_pozycji("wykonanie", "2026-10-09T22:49:11Z", wynik="odmowa:cel-zmienil-sie", komunikat="Usługa już działa."),
        ]))
        (w,) = h.historia(zdarzenia)["wpisy"]
        self.assertEqual((w["wynik"], w["przebieg"]["zatwierdzil"]), ("odmowa:cel-zmienil-sie", "hasło"))

    def test_filtr_pochodzi_z_kolejki(self) -> None:
        akcje = [*self.przebieg(), wpis("restart-uslugi", {"jednostka": "b.service"}, czas="2026-10-09T22:00:00Z")]
        self.assertEqual([w["akcja"] for w in h.historia(akcje, z_kolejki=True)["wpisy"]], ["uruchom-usluge"])
        self.assertEqual([w["akcja"] for w in h.historia(akcje, z_kolejki=False)["wpisy"]], ["restart-uslugi"])
        self.assertEqual(len(h.historia(akcje)["wpisy"]), 2)
        self.assertEqual(h.historia(akcje)["akcje"], {"uruchom-usluge": 1, "restart-uslugi": 1})

    def test_wiersz_stoi_w_miejscu_najnowszego_zdarzenia_a_inne_wpisy_zostaja_bez_zmian(self) -> None:
        pozniejsza = wpis("zakoncz-proces", {"pid": 5}, czas="2026-10-09T22:52:00Z")
        wczesniejsza = wpis("restart-uslugi", {"jednostka": "b.service"}, czas="2026-10-09T22:30:00Z")
        akcje = [pozniejsza, *self.przebieg(), wczesniejsza]
        self.assertEqual([w["akcja"] for w in h.historia(akcje)["wpisy"]], ["zakoncz-proces", "uruchom-usluge", "restart-uslugi"])

    def test_wykonanie_bez_kolejki_i_weryfikacja_odroczonego_zadania_bez_kolejki_nie_sa_laczone(self) -> None:
        akcje = [
            wpis("uruchom-zadanie-teraz", {"jednostka": "danaco-x.timer"}, czas="2026-10-09T22:49:20Z", zdarzenie="weryfikacja", wynik="blad", komunikat="Zadanie zakończyło się błędem."),
            wpis("uruchom-zadanie-teraz", {"jednostka": "danaco-x.timer"}, czas="2026-10-09T22:49:12Z"),
        ]
        wynik = h.historia(akcje)["wpisy"]
        self.assertEqual([(w["zdarzenie"], w["wynik"]) for w in wynik], [("weryfikacja", "blad"), ("wykonanie", "ok")])
        self.assertTrue(all("przebieg" not in w for w in wynik))

    def test_kontrole_w_wierszu_sa_ograniczone(self) -> None:
        kontrole = [{"nazwa": f"k{i}", "oczekiwane": "a", "zaobserwowane": "a", "ok": True} for i in range(20)]
        zdarzenia = list(reversed([zdarzenie_pozycji("wykonanie", "2026-10-09T22:49:12Z"), zdarzenie_pozycji("weryfikacja", "2026-10-09T22:50:00Z", kontrole=kontrole)]))
        (w,) = h.historia(zdarzenia)["wpisy"]
        self.assertEqual(len(w["przebieg"]["weryfikacja"]["kontrole"]), h.MAKS_KONTROLI_W_WIERSZU)


class TestWpisuPaczkiKosza(unittest.TestCase):
    def test_jeden_wpis_z_liczbami_i_elementami(self) -> None:
        paczka = trash_entries.wpis_dziennika_paczki([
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
        bledy = trash_entries.wpis_dziennika_paczki([{"wpis": "/kosz/a", "status": "blad", "kod": "usuwanie-nieudane"}])
        self.assertEqual((bledy["wynik"], bledy["poziom"], bledy["komunikat"]), ("blad:usuwanie-nieudane", "ostrzezenie", None))
        ok = trash_entries.wpis_dziennika_paczki([{"wpis": "/kosz/a", "status": "usunieto", "zrodlo": "/x/a"}])
        self.assertEqual((ok["wynik"], ok["poziom"], ok["cel"]["udane"]), ("ok", "info", 1))
        self.assertIsNone(trash_entries.wpis_dziennika_paczki([{"wpis": "/kosz/a", "status": "konflikt"}]))
        self.assertIsNone(trash_entries.wpis_dziennika_paczki(None))


if __name__ == "__main__":
    unittest.main()
