# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Hierarchia domen w odwiedzinach: grupy hostów, domena nadrzędna, aliasy doliczane do witryny, zakresy i ustawienia."""

import json
import unittest
from pathlib import Path

from danaco_diagnostic import visits_queries as q
from danaco_diagnostic.domain_visits import (
    GRUPA_ALIASY, GRUPA_TECHNICZNE, GRUPA_TESTOWE, GRUPA_USLUGI, GRUPA_WITRYNY, GRUPA_ZAPARKOWANE, domena_rejestrowa, grupa_witryny, nadrzedna_witryny,
)
from danaco_diagnostic.settings import BladUstawien, Odwiedziny, _odwiedziny

from .visits_help import POCZATEK, PodstawaOdwiedzin, czlowiek, dopisz, linia

KATALOG_KONFIGURACJI = Path(__file__).resolve().parents[2] / "diagnostic-config"
DZIEN = "2026-10-03"
# Znane hosty (stan z 08.10.2026) i ich oczekiwana grupa oraz domena nadrzędna.
OCZEKIWANE = {
    "www.danaco-group.pl": (GRUPA_WITRYNY, None), "e-kancelaria.app": (GRUPA_WITRYNY, None), "danaco-lex.pl": (GRUPA_WITRYNY, None),
    "danaco-nexus.pl": (GRUPA_WITRYNY, None), "nexus.danaco-nexus.pl": (GRUPA_WITRYNY, None),
    "danaco-group.pl": (GRUPA_ALIASY, "www.danaco-group.pl"), "danacogroup.com.pl": (GRUPA_ALIASY, "www.danaco-group.pl"),
    "www.e-kancelaria.app": (GRUPA_ALIASY, "e-kancelaria.app"), "e-kancelaria.online": (GRUPA_ALIASY, "e-kancelaria.app"),
    "www.danaco-lex.pl": (GRUPA_ALIASY, "danaco-lex.pl"), "www.danaco-nexus.pl": (GRUPA_ALIASY, "danaco-nexus.pl"), "www.nexus.mail.pl": (GRUPA_ALIASY, "nexus.mail.pl"),
    "nexus.mail.pl": (GRUPA_USLUGI, "danaco-nexus.pl"), "pobierz.danaco-group.pl": (GRUPA_USLUGI, "www.danaco-group.pl"),
    "app.danaco-nexus.pl": (GRUPA_USLUGI, "danaco-nexus.pl"), "cloud.danaco-nexus.pl": (GRUPA_USLUGI, "danaco-nexus.pl"), "poczta.danaco-nexus.pl": (GRUPA_USLUGI, "danaco-nexus.pl"),
    "login.danaco-group.pl": (GRUPA_USLUGI, "www.danaco-group.pl"), "console2.danaco-group.pl": (GRUPA_USLUGI, "www.danaco-group.pl"),
    "cloud.danaco-core.pl": (GRUPA_USLUGI, "danaco-core.pl"), "hub.danaco-core.pl": (GRUPA_USLUGI, "danaco-core.pl"), "mail.danaco-group.pl": (GRUPA_USLUGI, "www.danaco-group.pl"),
    "test.danaco-nexus.pl": (GRUPA_TESTOWE, "danaco-nexus.pl"), "test-app.danaco-nexus.pl": (GRUPA_TESTOWE, "danaco-nexus.pl"), "test.danaco-lex.pl": (GRUPA_TESTOWE, "danaco-lex.pl"),
    "www.test.danaco-lex.pl": (GRUPA_TESTOWE, "danaco-lex.pl"),
    "api.danaco-nexus.pl": (GRUPA_TECHNICZNE, "danaco-nexus.pl"), "mcp.danaco-core.pl": (GRUPA_TECHNICZNE, "danaco-core.pl"), "diagnostyka.danaco-group.pl": (GRUPA_TECHNICZNE, "www.danaco-group.pl"),
    "autoconfig.danaco-lex.pl": (GRUPA_TECHNICZNE, "danaco-lex.pl"), "autodiscover.danacogroup.com.pl": (GRUPA_TECHNICZNE, "www.danaco-group.pl"), "mta-sts.danacogroup.com.pl": (GRUPA_TECHNICZNE, "www.danaco-group.pl"),
    "mta-sts.nexus.mail.pl": (GRUPA_TECHNICZNE, "danaco-nexus.pl"),
    "naharnowicz.com.pl": (GRUPA_ZAPARKOWANE, None), "www.sip-lex.pl": (GRUPA_ZAPARKOWANE, "sip-lex.pl"), "sip-lex.pl": (GRUPA_ZAPARKOWANE, None),
    "autoconfig.naharnowcz.pl": (GRUPA_ZAPARKOWANE, "naharnowcz.pl"), "autodiscover.naharnowicz.com.pl": (GRUPA_ZAPARKOWANE, "naharnowicz.com.pl"),
}


class TestGrupHostow(unittest.TestCase):
    def test_domyslna_klasyfikacja_znanych_hostow(self) -> None:
        ustawienia = Odwiedziny()
        for host, (grupa, nadrzedna) in OCZEKIWANE.items():
            with self.subTest(host=host):
                wynik = grupa_witryny(host, None, ustawienia)
                self.assertEqual((wynik, nadrzedna_witryny(host, wynik, ustawienia)), (grupa, nadrzedna))

    def test_etap_testowy_ma_pierwszenstwo_przed_pozostalymi_regulami(self) -> None:
        self.assertEqual(grupa_witryny("e-kancelaria.app", "staging", Odwiedziny()), GRUPA_TESTOWE)

    def test_jawne_listy_w_ustawieniach_zmieniaja_klasyfikacje(self) -> None:
        ustawienia = Odwiedziny(witryny=("firma.pl",), aliasy={"stara.pl": "firma.pl"}, uslugi={"poczta.inna.pl": "firma.pl"}, techniczne=("hook.*",), zaparkowane=("parkowana.pl",))
        self.assertEqual(grupa_witryny("firma.pl", None, ustawienia), GRUPA_WITRYNY)
        self.assertEqual(grupa_witryny("stara.pl", None, ustawienia), GRUPA_ALIASY)
        self.assertEqual(nadrzedna_witryny("stara.pl", GRUPA_ALIASY, ustawienia), "firma.pl")
        self.assertEqual(nadrzedna_witryny("poczta.inna.pl", GRUPA_USLUGI, ustawienia), "firma.pl")
        self.assertEqual(grupa_witryny("hook.firma.pl", None, ustawienia), GRUPA_TECHNICZNE)
        self.assertEqual(grupa_witryny("parkowana.pl", None, ustawienia), GRUPA_ZAPARKOWANE)
        self.assertEqual(grupa_witryny("panel.firma.pl", None, ustawienia), GRUPA_USLUGI)
        self.assertEqual(nadrzedna_witryny("panel.firma.pl", GRUPA_USLUGI, ustawienia), "firma.pl")

    def test_domena_rejestrowa(self) -> None:
        self.assertEqual(domena_rejestrowa("cloud.danaco-group.pl"), "danaco-group.pl")
        self.assertEqual(domena_rejestrowa("www.danacogroup.com.pl"), "danacogroup.com.pl")
        self.assertEqual(domena_rejestrowa("e-kancelaria.app"), "e-kancelaria.app")


class TestUstawienHierarchii(unittest.TestCase):
    def test_pola_z_pliku_i_domyslne(self) -> None:
        ustawienia = _odwiedziny({"witryny": ["a.pl"], "aliasy": {"WWW.a.pl": "A.pl"}, "uslugi": {"x.b.pl": "a.pl"}, "techniczne": ["t.*"], "zaparkowane": ["z.pl"],
                                  "zmiany_zrodla": [{"witryna": "A.pl", "od": "2026-10-07", "opis": "Zmiana."}]})
        self.assertEqual((ustawienia.witryny, ustawienia.aliasy, ustawienia.uslugi, ustawienia.techniczne, ustawienia.zaparkowane),
                         (("a.pl",), {"www.a.pl": "a.pl"}, {"x.b.pl": "a.pl"}, ("t.*",), ("z.pl",)))
        self.assertEqual(ustawienia.zmiany_zrodla, (("a.pl", "2026-10-07", "Zmiana.", False),))
        domyslne = _odwiedziny({})
        self.assertEqual(domyslne.aliasy["www.e-kancelaria.app"], "e-kancelaria.app")
        self.assertEqual(domyslne.zmiany_zrodla[0][:2], ("e-kancelaria.app", "2026-10-07"))
        self.assertTrue(domyslne.zmiany_zrodla[0][3])

    def test_niepoprawne_pola_sa_odrzucane_z_pelna_sciezka_pola(self) -> None:
        przypadki = {
            "odwiedziny.aliasy": [{"aliasy": ["a"]}, {"aliasy": {"a": 5}}, {"aliasy": {"a.pl": "a.pl"}}, {"aliasy": {"a.pl": "b.pl", "b.pl": "c.pl", "c.pl": "a.pl"}}],
            "odwiedziny.uslugi": [{"uslugi": {"": "a"}}],
            "odwiedziny.techniczne": [{"techniczne": "api.*"}],
            "odwiedziny.zaparkowane": [{"zaparkowane": [""]}],
            "odwiedziny.zmiany_zrodla": [{"zmiany_zrodla": {}}],
            "odwiedziny.zmiany_zrodla[0]": [{"zmiany_zrodla": [{"witryna": "e-kancelaria.app"}]}, {"zmiany_zrodla": [{"witryna": "e-kancelaria.app", "od": "2026-10-07", "opis": "x", "inne": 1}]},
                                            {"zmiany_zrodla": [{"witryna": "e-kancelaria.app", "od": "2026-10-07", "opis": "x", "bez_zasobow": "tak"}]}],
            "odwiedziny.zmiany_zrodla[0].od": [{"zmiany_zrodla": [{"witryna": "e-kancelaria.app", "od": "wczoraj", "opis": "x"}]}, {"zmiany_zrodla": [{"witryna": "e-kancelaria.app", "od": "2026-02-30", "opis": "x"}]}],
            "odwiedziny.zmiany_zrodla[0].witryna": [{"zmiany_zrodla": [{"witryna": "inna.pl", "od": "2026-10-07", "opis": "x"}]}],
        }
        for pole, listy in przypadki.items():
            for dane in listy:
                with self.subTest(dane=dane), self.assertRaises(BladUstawien) as kontekst:
                    _odwiedziny(dane)
                self.assertIn(f"„{pole}”", str(kontekst.exception))

    def test_zmiana_zrodla_musi_dotyczyc_witryny_z_listy_ustawien(self) -> None:
        ustawienia = _odwiedziny({"witryny": ["inna.pl"], "zmiany_zrodla": [{"witryna": "inna.pl", "od": "2026-10-07", "opis": "x", "bez_zasobow": True}]})
        self.assertEqual(ustawienia.zmiany_zrodla, (("inna.pl", "2026-10-07", "x", True),))

    def test_pliki_startowe_serwerow_nie_zawieraja_pol_hierarchii_bo_domyslne_sa_w_kodzie(self) -> None:
        # Starsza wersja programu odrzuca nieznane pola, więc pliki startowe ich nie powtarzają; wartości domyślne pilnuje test znanych hostów.
        for plik in ("settings-danaco-nexus.json", "settings-new-server.json"):
            with self.subTest(plik=plik):
                dane = json.loads((KATALOG_KONFIGURACJI / plik).read_text(encoding="utf-8")).get("odwiedziny", {})
                self.assertFalse({"aliasy", "uslugi", "techniczne", "zaparkowane", "zmiany_zrodla", "witryny"} & set(dane))
                self.assertEqual(_odwiedziny(dane).aliasy, Odwiedziny().aliasy)


class TestHierarchiiWZapytaniach(PodstawaOdwiedzin):
    def setUp(self) -> None:
        super().setUp()
        self.caddyfile.write_text(self.caddyfile.read_text(encoding="utf-8") + "\nstara.example.pl {\n\tredir https://example.pl{uri}\n}\n"
                                  "autoconfig.example.pl {\n\trespond 404\n}\napi.example.pl {\n\trespond 404\n}\n", encoding="utf-8")
        dopisz(self.dziennik,
               *czlowiek(POCZATEK, ip="91.201.1.1", host="example.pl"), *czlowiek(POCZATEK + 5, ip="91.201.1.2", host="stara.example.pl"),
               *czlowiek(POCZATEK + 9, ip="91.201.1.3", host="panel.example.pl"), *czlowiek(POCZATEK + 12, ip="91.201.1.4", host="test.example.pl"),
               linia(POCZATEK + 15, ip="91.201.1.5", host="api.example.pl", uri="/x", status=404, typ=""))
        self.baza_wiz = self.baza()
        self.zbieracz(
            self.baza_wiz, witryny=("example.pl",), aliasy={"www.example.pl": "example.pl", "stara.example.pl": "example.pl"}, uslugi={}, techniczne=("api.*", "autoconfig.*"),
        ).cykl()
        self.zegar.teraz = float(POCZATEK + 3600)

    def przeglad(self, **parametry) -> dict:
        normalne = q.normalizuj({"okres": "dzis", **parametry}, self.zegar.teraz)
        return q.przeglad(self.baza_wiz.polaczenie, normalne, self.zegar.teraz, 90)

    def test_grupy_i_domeny_nadrzedne_zapisane_przy_zbieraniu(self) -> None:
        wiersze = {w["host"]: (w["grupa"], w["nadrzedna"]) for w in self.baza_wiz.polaczenie.execute("SELECT host, grupa, nadrzedna FROM witryny")}
        self.assertEqual(wiersze["example.pl"], (GRUPA_WITRYNY, None))
        self.assertEqual(wiersze["stara.example.pl"], (GRUPA_ALIASY, "example.pl"))
        self.assertEqual(wiersze["www.example.pl"], (GRUPA_ALIASY, "example.pl"))
        self.assertEqual(wiersze["panel.example.pl"], (GRUPA_USLUGI, "example.pl"))
        self.assertEqual(wiersze["test.example.pl"], (GRUPA_TESTOWE, "example.pl"))
        self.assertEqual(wiersze["autoconfig.example.pl"][0], GRUPA_TECHNICZNE)

    def test_zakres_witryn_obejmuje_aliasy_ale_nie_uslugi_ani_techniczne(self) -> None:
        wynik = self.przeglad()
        self.assertEqual(wynik["witryny"], ["example.pl", "stara.example.pl", "www.example.pl"])
        self.assertEqual(wynik["ludzie"]["wizyty"], 2)
        self.assertEqual(self.przeglad(grupa="uslugi")["witryny"], ["panel.example.pl"])
        self.assertEqual(self.przeglad(grupa="techniczne")["witryny"], ["api.example.pl", "autoconfig.example.pl"])
        self.assertEqual(self.przeglad(grupa="wszystkie")["ludzie"]["wizyty"], 3)

    def test_wybrana_witryna_obejmuje_swoje_aliasy(self) -> None:
        wynik = self.przeglad(witryna="example.pl")
        self.assertEqual(wynik["witryny"], ["example.pl", "stara.example.pl", "www.example.pl"])
        self.assertEqual(wynik["ludzie"]["wizyty"], 2)

    def test_hierarchia_doliczy_alias_do_witryny_i_ukrywa_go(self) -> None:
        wiersze = {w["host"]: w for w in self.przeglad()["hierarchia"]}
        self.assertNotIn("stara.example.pl", wiersze)
        self.assertNotIn("www.example.pl", wiersze)
        self.assertEqual((wiersze["example.pl"]["wizyty"], wiersze["example.pl"]["dolaczone"]), (2, ["stara.example.pl"]))
        self.assertEqual((wiersze["panel.example.pl"]["grupa"], wiersze["panel.example.pl"]["nadrzedna"], wiersze["panel.example.pl"]["wizyty"]), (GRUPA_USLUGI, "example.pl", 1))
        self.assertFalse(wiersze["autoconfig.example.pl"]["ma_dane"])
        self.assertTrue(wiersze["api.example.pl"]["ma_dane"])

    def test_hierarchia_nie_zalezy_od_wybranego_zakresu(self) -> None:
        self.assertEqual([w["host"] for w in self.przeglad(grupa="testowe")["hierarchia"]], [w["host"] for w in self.przeglad()["hierarchia"]])
        self.assertEqual({w["host"] for w in self.przeglad(grupa="testowe")["po_witrynach"]}, {"test.example.pl"})

    def test_zmiana_list_w_ustawieniach_przelicza_grupy_bez_nowych_danych(self) -> None:
        self.zbieracz(self.baza_wiz, witryny=("example.pl", "panel.example.pl"), aliasy={}).cykl()
        grupy = {w["host"]: w["grupa"] for w in self.baza_wiz.polaczenie.execute("SELECT host, grupa FROM witryny")}
        self.assertEqual((grupy["panel.example.pl"], grupy["stara.example.pl"]), (GRUPA_WITRYNY, GRUPA_USLUGI))

    def test_zmiany_zrodla_tylko_dla_okresow_obejmujacych_date_i_hostow_zapytania(self) -> None:
        zmiany = (("example.pl", "2026-10-02", "Opis."), ("inny.pl", "2026-10-02", "Obca."), ("example.pl", "2026-09-01", "Za stara."))
        lista = ["example.pl", "www.example.pl"]
        self.assertEqual(q.zmiany_zrodla_okresu(zmiany, lista, "2026-09-26", "2026-10-02"), [{"witryna": "example.pl", "od": "2026-10-02", "opis": "Opis."}])
        self.assertEqual(q.zmiany_zrodla_okresu(zmiany, lista, "2026-09-26", "2026-10-01"), [])
        # Okres zaczynający się w dniu zmiany nie przekracza jej: poprzedni jest wcześniej.
        self.assertEqual(len(q.zmiany_zrodla_okresu(zmiany, lista, "2026-10-01", "2026-10-03")), 1)
        self.assertEqual(q.zmiany_zrodla_okresu(zmiany, lista, "2026-10-02", "2026-10-03"), [])
        wynik = q.przeglad(self.baza_wiz.polaczenie, q.normalizuj({"okres": "7"}, self.zegar.teraz), self.zegar.teraz, 90, zmiany)
        self.assertEqual([z["opis"] for z in wynik["zmiany_zrodla"]], ["Opis."])

    def test_scalanie_przegladow_dwoch_serwerow_sumuje_hierarchie_i_znosi_starszy_serwer(self) -> None:
        a = self.przeglad()
        b = {k: v for k, v in self.przeglad().items() if k not in ("niepewni", "hierarchia", "listy_niepewni")}
        scalone = q.scal_przeglad([a, b])
        self.assertEqual(scalone["ludzie"]["wizyty"], 4)
        example = {w["host"]: w for w in scalone["hierarchia"]}["example.pl"]
        self.assertEqual((example["wizyty"], example["dolaczone"]), (2, ["stara.example.pl"]))
        self.assertEqual(scalone["niepewni"]["wizyty"], 0)


class TestLancuchowAliasow(unittest.TestCase):
    def wiersze(self, kolejnosc: list[str]) -> list[dict]:
        baza = {
            "a": {"host": "a", "grupa": GRUPA_ALIASY, "nadrzedna": "b"}, "b": {"host": "b", "grupa": GRUPA_ALIASY, "nadrzedna": "c"},
            "c": {"host": "c", "grupa": GRUPA_WITRYNY, "nadrzedna": None}, "d": {"host": "d", "grupa": GRUPA_ALIASY, "nadrzedna": "e"}, "e": {"host": "e", "grupa": GRUPA_ALIASY, "nadrzedna": "d"},
        }
        return [{**baza[h], "wizyty": 1, "goscie": 1, "odslony": 1, "roboty": 0, "niepewni": 0, "ma_dane": True} for h in kolejnosc]

    def test_lancuch_aliasow_jest_doliczany_do_celu_ostatecznego_w_kazdej_kolejnosci(self) -> None:
        for kolejnosc in (["a", "b", "c"], ["c", "b", "a"], ["b", "c", "a"]):
            with self.subTest(kolejnosc=kolejnosc):
                wynik = {w["host"]: w for w in q.hierarchia(self.wiersze(kolejnosc))}
                self.assertEqual(set(wynik), {"c"})
                self.assertEqual((wynik["c"]["wizyty"], sorted(wynik["c"]["dolaczone"])), (3, ["a", "b"]))

    def test_cykl_aliasow_w_danych_nie_zapetla_i_zostawia_wiersze(self) -> None:
        self.assertEqual({w["host"] for w in q.hierarchia(self.wiersze(["d", "e"]))}, {"d", "e"})
