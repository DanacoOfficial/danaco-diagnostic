# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Raport miejsc serwera: wiersze rejestru i uruchomień spoza rejestru, zgodność, naruszenia, sekcja stanu, alarmy i łączenie raportów serwerów."""

import copy
import json
import shutil
from unittest import mock
from typing import Any

from danaco_diagnostic import alerts, api_direct_switch, config_code, alert_mutes
from danaco_diagnostic import config_report as cr
from danaco_diagnostic.config_launches import RejestrUruchomien

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .config_helpers import MIEJSCE_ASYSTENT, uruchomienie_z_polecenia, zapisz_json, zbuduj_magazyn, zbuduj_repozytorium, zloz_stan
from .test_config_versions import stan as stan_automatu_probny

TERAZ = 1_800_000_000.0
DOBA = 86400.0


class PodstawaRaportu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.magazyn = self.katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.pola = copy.deepcopy(MIEJSCE_ASYSTENT)
        self.pola["tresc"] = {"zrodlo": "repozytorium"}
        self.korzen = zbuduj_repozytorium(self.katalog, {"diagnostic/asystent": self.pola}, {"diagnostic/asystent": {"instrukcja": "Pracuj."}})
        self.projekty = self.katalog / "projekty"
        self.projekty.mkdir()
        self.u = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.korzen), "magazyn": str(self.magazyn), "katalogi_kodu": [str(self.projekty)]})
        self.katalog_zlozony = zloz_stan(self.magazyn, "diagnostic", "asystent", self.pola)
        self.rejestr = RejestrUruchomien(lambda: self.u.katalog_danych_config, lambda: 30, zegar=lambda: TERAZ)
        self.licznik = 0
        stan_bramy = self.katalog / "api-direct-switch-status.json"
        stan_bramy.write_text(json.dumps({"direct_requested": False, "firewall_active": True, "consistent": True, "checked_at": int(TERAZ)}), encoding="utf-8")
        patch = mock.patch.object(api_direct_switch, "STATUS_COPY", stan_bramy)
        patch.start()
        self.addCleanup(patch.stop)

    def dodaj(self, **nadpisania: Any) -> dict[str, Any]:
        self.licznik += 1
        start = nadpisania.pop("start", TERAZ - 600)
        rekord = uruchomienie_z_polecenia(self.katalog_zlozony, self.magazyn, pid=6000 + self.licznik, start=start, **nadpisania)
        rekord["wykryto"] = start
        self.rejestr.dodaj(rekord, "zdarzenie")
        return rekord

    def dodaj_obce(self, start: float = TERAZ - 300, **nadpisania: Any) -> dict[str, Any]:
        domyslne: dict[str, Any] = {"exe": "/usr/local/bin/claude", "argv": ["claude", "-p"], "zmienne": {"CLAUDE_CONFIG_DIR": "/srv/x/konfiguracja"}, "cgroup": "/system.slice/e-kancelaria.service"}
        return self.dodaj(start=start, **{**domyslne, **nadpisania})

    def raport(self, **opcje: Any) -> dict[str, Any]:
        return cr.raport_serwera(self.u, TERAZ, **opcje)

    def wiersz(self, raport: dict[str, Any], identyfikator: str | None, funkcja: str | None = None) -> dict[str, Any]:
        return next(w for w in raport["miejsca"] if w["id"] == identyfikator and (funkcja is None or w["funkcja"] == funkcja))


class TestRaportu(PodstawaRaportu):
    def test_miejsce_z_uruchomieniami_zgodnymi(self) -> None:
        self.dodaj(start=TERAZ - 2 * DOBA)
        self.dodaj(start=TERAZ - 600)
        wiersz = self.wiersz(self.raport(), "diagnostic/asystent")
        self.assertEqual((wiersz["zrodlo"], wiersz["projekt"], wiersz["funkcja"], wiersz["konto"], wiersz["serwer"]), ("rejestr", "diagnostic", "Asystent programu diagnostycznego", "admin", "danaco-nexus"))
        self.assertEqual(wiersz["zgodnosc"]["status"], "zgodne")
        self.assertEqual(len(wiersz["zgodnosc"]["elementy"]), 15)
        self.assertEqual(wiersz["uruchomienia"], {"razem": 2, "doba": 1, "trwajace": 0, "niezgodne": 0})
        self.assertEqual(wiersz["ostatnie_uzycie"], cr.iso(TERAZ - 600))
        self.assertEqual((wiersz["model"], wiersz["wysilek"], wiersz["konta_claude"]), ("claude-opus-5-5", "medium", ["konto-1", "konto-2"]))
        self.assertEqual(wiersz["zgodnosc"]["ocenione_uruchomienie"]["binarka"]["rodzaj"], "code-cli")
        self.assertEqual(wiersz["zlozone"]["wersja_claude"], "2.1.296")

    def test_miejsce_bez_uruchomien_ma_elementy_z_odcisku(self) -> None:
        wiersz = self.wiersz(self.raport(), "diagnostic/asystent")
        self.assertEqual((wiersz["zgodnosc"]["status"], wiersz["ostatnie_uzycie"], wiersz["uruchomienia"]["razem"]), ("bez-uruchomien", None, 0))
        po_elemencie = {e["element"]: e for e in wiersz["zgodnosc"]["elementy"]}
        self.assertEqual(len(po_elemencie), 15)
        self.assertIn("własny: claude-opus-5-5", po_elemencie["model"]["powod"])

    def test_miejsce_bez_konfiguracji_zlozonej(self) -> None:
        shutil.rmtree(self.magazyn / "profiles")
        wiersz = self.wiersz(self.raport(), "diagnostic/asystent")
        self.assertIsNone(wiersz["zlozone"])
        self.assertIn("nie ma konfiguracji złożonej", wiersz["zgodnosc"]["powody"][0])

    def test_niezgodne_uruchomienie_miejsca_i_licznik_niezgodnych(self) -> None:
        self.dodaj(start=TERAZ - 3600)
        self.dodaj(argv=["claude", "-p", "--model", "claude-sonnet-5-5"])
        wiersz = self.wiersz(self.raport(), "diagnostic/asystent")
        self.assertEqual(wiersz["zgodnosc"]["status"], "niezgodne")
        self.assertEqual(wiersz["uruchomienia"]["niezgodne"], 1)

    def test_uruchomienia_spoza_rejestru_sa_grupowane(self) -> None:
        self.dodaj_obce(start=TERAZ - 900)
        self.dodaj_obce(start=TERAZ - 300)
        self.dodaj_obce(start=TERAZ - 100, konto="agent")
        raport = self.raport()
        obce = [w for w in raport["miejsca"] if w["id"] is None]
        self.assertEqual(sorted((w["konto"], w["uruchomienia"]["razem"]) for w in obce), [("admin", 2), ("agent", 1)])
        wiersz = next(w for w in obce if w["konto"] == "admin")
        self.assertEqual((wiersz["zgodnosc"]["status"], wiersz["binarka"]["rodzaj"], wiersz["zrodlo"]), ("poza-rejestrem", "inna", "przechwycone"))
        self.assertIn("e-kancelaria.service", wiersz["funkcja"])

    def test_proby_informacyjne_i_podagenci_nie_tworza_wierszy(self) -> None:
        self.dodaj(zmienne={"CLAUDE_CONFIG_DIR": "/run/danaco-proba-miejsca.x/k"})
        self.dodaj(argv=["claude", "--version"])
        self.dodaj(przodek_claude=True)
        raport = self.raport()
        self.assertEqual([w["id"] for w in raport["miejsca"]], ["diagnostic/asystent"])
        self.assertEqual(raport["uruchomienia"]["pomijane"], {"proba": 1, "informacyjne": 1, "podagent": 1})

    def test_wyjatek_nie_jest_naruszeniem(self) -> None:
        zapisz_json(self.korzen / "danaco-code-cli-config" / "exceptions.json", [
            {"name": "Nexus 2.0", "kind": "silnik", "reason": "Agent SDK", "approved": "2026-10-09", "paths": ["/srv/projekt/*"]},
        ])
        self.dodaj_obce()
        raport = self.raport()
        wiersz = next(w for w in raport["miejsca"] if w["id"] is None)
        self.assertEqual(wiersz["zgodnosc"]["status"], "wyjatek")
        self.assertEqual([n["rodzaj"] for n in raport["naruszenia"]], [])
        self.assertEqual(raport["rejestr"]["wyjatki"][0]["nazwa"], "Nexus 2.0")

    def test_miejsce_z_innego_serwera_pokazuje_sie_tylko_gdy_uruchomione_tutaj(self) -> None:
        self.pola["serwery"] = ["danaco-server"]
        (self.korzen / "danaco-code-cli-config" / "danaco-diagnostic" / "asystent" / "profile.json").write_text(json.dumps(self.pola), encoding="utf-8")
        self.assertEqual(self.raport()["miejsca"], [])
        self.dodaj()
        self.assertEqual(self.wiersz(self.raport(), "diagnostic/asystent")["zgodnosc"]["status"], "niezgodne")

    def test_nieaktualne_zlozenie_tylko_z_git(self) -> None:
        self.assertIsNone(self.wiersz(self.raport(), "diagnostic/asystent")["zlozone"]["nieaktualne"])
        self.assertIn("rewizja", self.wiersz(self.raport(z_git=True), "diagnostic/asystent")["zlozone"])

    def test_dzialajacy_od_dawna_proces_jest_uzyciem_teraz_i_daje_alarm(self) -> None:
        stary = self.dodaj_obce(start=TERAZ - 5 * DOBA)
        self.assertEqual(self.raport()["naruszenia"], [])
        cr.zapisz_statystyki(self.u, {"tryb": "zdarzenia+skan", "zywe": [stary["klucz"]]}, TERAZ - 10)
        raport = self.raport()
        wiersz = next(w for w in raport["miejsca"] if w["id"] is None)
        self.assertEqual((wiersz["uruchomienia"]["trwajace"], wiersz["ostatnie_uzycie"]), (1, cr.iso(TERAZ)))
        self.assertEqual(raport["uruchomienia"]["trwajace"], 1)
        self.assertEqual({n["klucz"] for n in raport["naruszenia"]}, {"poza-rejestrem", "binarka-spoza-code-cli"})
        self.assertNotIn("zywe", raport["przechwytywanie"])

    def test_nieswieze_statystyki_nie_oznaczaja_procesow_jako_dzialajacych(self) -> None:
        stary = self.dodaj_obce(start=TERAZ - 5 * DOBA)
        cr.zapisz_statystyki(self.u, {"tryb": "zdarzenia+skan", "zywe": [stary["klucz"]]}, TERAZ - 600)
        self.assertEqual(cr.klucze_dzialajacych(self.u, TERAZ), set())
        self.assertEqual(self.raport()["naruszenia"], [])

    def test_okno_oceny_ogranicza_ocene_ale_nie_liczniki(self) -> None:
        self.dodaj(start=TERAZ - 10 * DOBA, argv=["claude", "-p"])
        wiersz = self.wiersz(self.raport(), "diagnostic/asystent")
        self.assertEqual(wiersz["uruchomienia"]["razem"], 1)
        self.assertEqual(wiersz["zgodnosc"]["status"], "nieoceniane")


class TestNaruszen(PodstawaRaportu):
    def naruszenia(self) -> dict[str, dict[str, Any]]:
        return {n["klucz"]: n for n in self.raport()["naruszenia"]}

    def test_poza_rejestrem_i_binarka_to_dwa_zbiorcze_ostrzezenia(self) -> None:
        for i in range(3):
            self.dodaj_obce(start=TERAZ - 100 - i, konto=f"konto{i}")
        wynik = self.naruszenia()
        self.assertEqual(set(wynik), {"poza-rejestrem", "binarka-spoza-code-cli"})
        self.assertEqual(wynik["poza-rejestrem"]["poziom"], "ostrzezenie")
        self.assertIn("3 miejsca, 3 uruchomień", wynik["poza-rejestrem"]["tekst"])
        self.assertIn("3 miejsca", wynik["binarka-spoza-code-cli"]["tekst"])

    def test_miejsce_dzialajace_inaczej_ma_wlasny_alarm(self) -> None:
        self.dodaj(argv=["claude", "-p", "--model", "claude-sonnet-5-5"])
        wynik = self.naruszenia()
        self.assertEqual(list(wynik), ["inaczej:diagnostic/asystent"])
        self.assertIn("działa inaczej niż jego konfiguracja", wynik["inaczej:diagnostic/asystent"]["tekst"])

    def test_odrzucone_przez_limit_dziennika_daja_ostrzezenie_a_brak_odrzucen_nie(self) -> None:
        stan = {"tryb": "zdarzenia+skan", "powod": None, "od": TERAZ - 600.0}
        self.assertEqual(cr._naruszenia_przechwytywania({**stan, "odrzucone_przez_limit": 0}), [])
        wynik = cr._naruszenia_przechwytywania({**stan, "odrzucone_przez_limit": 7})
        self.assertEqual([(n["klucz"], n["poziom"], n["liczba"]) for n in wynik], [("dziennik-uruchomien-limit", "ostrzezenie", 7)])
        self.assertIn("7 uruchomień nie zapisano", wynik[0]["tekst"])

    def test_stare_uruchomienia_nie_daja_alarmu(self) -> None:
        self.dodaj_obce(start=TERAZ - 3 * DOBA)
        self.dodaj(start=TERAZ - 3 * DOBA, argv=["claude", "-p"])
        self.assertEqual(self.naruszenia(), {})

    def test_poziom_alarmow_z_ustawien(self) -> None:
        self.dodaj_obce()
        for poziom, oczekiwany in (("krytyczny", "krytyczny"), ("informacja", "informacja"), ("wylaczone", None)):
            with self.subTest(poziom=poziom):
                self.u = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.korzen), "magazyn": str(self.magazyn), "poziom_alarmow": poziom, "katalogi_kodu": [str(self.projekty)]})
                self.assertEqual(self.naruszenia().get("poza-rejestrem", {}).get("poziom"), oczekiwany)

    def test_kod_tresc_i_wywolania(self) -> None:
        (self.projekty / "obcy").mkdir()
        (self.projekty / "obcy" / "a.py").write_text('SYSTEM_PROMPT = """x"""\nimport anthropic\n', encoding="utf-8")
        config_code.SkanerKodu(lambda: self.u, list).skanuj()
        wynik = self.naruszenia()
        self.assertIn("obcy (1)", wynik["kod-tresc"]["tekst"])
        self.assertEqual(wynik["kod-wywolania"]["poziom"], "informacja")

    def test_przechwytywanie_w_trybie_skanu(self) -> None:
        cr.zapisz_statystyki(self.u, {"tryb": "skan", "powod": "brak gniazda", "od": TERAZ - 100}, TERAZ)
        wynik = self.naruszenia()
        self.assertEqual(wynik["przechwytywanie"]["poziom"], "informacja")
        cr.zapisz_statystyki(self.u, {"tryb": "przerwane", "powod": "błąd"}, TERAZ)
        self.assertEqual(self.naruszenia()["przechwytywanie"]["poziom"], "ostrzezenie")
        cr.zapisz_statystyki(self.u, {"tryb": "zdarzenia+skan", "powod": None}, TERAZ)
        self.assertNotIn("przechwytywanie", self.naruszenia())

    def test_naruszenia_wersji_maja_przedrostek_i_krytyczny_poziom(self) -> None:
        dane = stan_automatu_probny()
        dane["ocena"] = {**dane["ocena"], "kod": "blad-automatu", "alarm": True}
        dane["zapisano"] = cr.iso(TERAZ - 60)
        dane["automat"] = {"czas": cr.iso(TERAZ - 60), "wynik": "blad", "przyczyny": ["brak sieci"]}
        zapisz_json(self.magazyn / "stan-automatu.json", dane)
        n = self.naruszenia()["wersje:blad-automatu"]
        self.assertEqual((n["rodzaj"], n["poziom"]), ("wersje", "krytyczny"))

    def test_kolejnosc_wedlug_wagi(self) -> None:
        dane = stan_automatu_probny()
        dane["ocena"] = {**dane["ocena"], "kod": "niezaliczona", "alarm": True, "wersja": "2.1.299"}
        dane["zapisano"] = cr.iso(TERAZ - 60)
        zapisz_json(self.magazyn / "stan-automatu.json", dane)
        self.dodaj_obce()
        self.assertEqual([n["poziom"] for n in self.raport()["naruszenia"]], ["krytyczny", "ostrzezenie", "ostrzezenie"])


class TestSekcjiStanuIAlarmow(PodstawaRaportu):
    def test_sekcja_stanu_jest_krotka_i_zawiera_naruszenia(self) -> None:
        self.dodaj_obce()
        k = self.kontekst(self.u)
        # Sekcja liczy wiek stanu automatu od zegara kontekstu, więc stan jest zapisany względem niego (stały dzień w fiksturze starzeje się i daje „stan-nieswiezy”).
        zapisz_json(self.magazyn / "stan-automatu.json", stan_automatu_probny(zapisano=cr.iso(k.teraz_unix() - 60)))
        sekcja = cr.sekcja_stanu(k)
        self.assertTrue(sekcja["dostepne"])
        self.assertEqual(sekcja["rejestr"], {"miejsc": 1, "blad": None})
        self.assertEqual({n["klucz"] for n in sekcja["naruszenia"]}, {"poza-rejestrem", "binarka-spoza-code-cli"})
        self.assertEqual(sekcja["wersje"]["produkcja"], "2.1.296")
        self.assertNotIn("miejsca", sekcja)

    def test_sekcja_jest_odswiezana_najwyzej_raz_na_minute(self) -> None:
        k = self.kontekst(self.u)
        pierwsza = cr.sekcja_stanu(k)
        self.dodaj_obce()
        self.assertIs(cr.sekcja_stanu(k), pierwsza)
        k.poprzednia["danaco_config"].pobrano -= cr.ODSWIEZANIE_SEKCJI_S + 1
        self.assertEqual(len(cr.sekcja_stanu(k)["naruszenia"]), 2)

    def test_sekcja_stanu_bez_wersji(self) -> None:
        sekcja = cr.sekcja_stanu(self.kontekst(self.u))
        self.assertFalse(sekcja["wersje"]["dostepne"])

    def test_alarmy_z_naruszen(self) -> None:
        self.dodaj_obce()
        stan = {"danaco_config": cr.sekcja_stanu(self.kontekst(self.u))}
        k = self.kontekst(self.u)
        lista = alerts.zbierz(k, stan)
        config = {a["id"]: a for a in lista if a["obszar"] == "config"}
        self.assertEqual(set(config), {"config:poza-rejestrem:ostrzezenie", "config:binarka-spoza-code-cli:ostrzezenie"})
        alarm = config["config:poza-rejestrem:ostrzezenie"]
        self.assertEqual(alarm["poziom"], "ostrzezenie")
        self.assertIn("poza rejestrem miejsc", alarm["tekst"])
        self.assertTrue(alarm["rada"])

    def test_niedostepna_sekcja_nie_daje_alarmow(self) -> None:
        for sekcja in ({"dostepne": False, "powod": "x"}, None, {}):
            with self.subTest(sekcja=sekcja):
                lista = alerts.zbierz(self.kontekst(self.u), {"danaco_config": sekcja})
                self.assertEqual([a for a in lista if a["obszar"] == "config"], [])

    def test_alarm_krytyczny_wersji_ma_identyfikator_wyciszalny(self) -> None:
        stan = {"danaco_config": {"dostepne": True, "naruszenia": [{"klucz": "wersje:blad-automatu", "poziom": "krytyczny", "tekst": "t", "rada": "r", "od": cr.iso(TERAZ)}]}}
        alarm = next(a for a in alerts.zbierz(self.kontekst(self.u), stan) if a["obszar"] == "config")
        self.assertTrue(alert_mutes.WZOR_IDENTYFIKATORA.match(alarm["id"]))


class TestLaczeniaRaportow(PodstawaRaportu):
    def test_polaczenie_serwerow_podsumowanie_i_niedostepny_serwer(self) -> None:
        self.dodaj()
        self.dodaj_obce()
        lokalny = self.raport()
        drugi = copy.deepcopy(lokalny)
        drugi["serwer"] = "danaco-server"
        for wiersz in drugi["miejsca"]:
            wiersz["serwer"] = "danaco-server"
        wynik = cr.polacz({"danaco-nexus": lokalny, "danaco-server": drugi, "danaco-trzeci": None}, {"danaco-trzeci": "Brak połączenia"})
        self.assertEqual(len(wynik["miejsca"]), 4)
        self.assertEqual(wynik["podsumowanie"], {"miejsc": 4, "zgodnych": 2, "niezgodnych": 0, "poza_rejestrem": 2, "wyjatkow": 0})
        self.assertEqual(wynik["niedostepne"], {"danaco-trzeci": "Brak połączenia"})
        self.assertEqual(sorted(wynik["wersje"]), ["danaco-nexus", "danaco-server"])
        self.assertEqual({n["serwer"] for n in wynik["naruszenia"]}, {"danaco-nexus", "danaco-server"})
        self.assertIsNone(wynik["serwery"]["danaco-trzeci"])

    def test_raport_jest_serializowalny_do_json(self) -> None:
        self.dodaj()
        self.dodaj_obce()
        json.dumps(self.raport(z_git=True))
        json.dumps(cr.polacz({"danaco-nexus": self.raport()}, {}))
