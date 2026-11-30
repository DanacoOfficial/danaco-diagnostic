# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Katalog pozycji Code CLI w Danaco Config: opisy pól `code-cli:<id>`, wartości bieżące i startowe miejsca oraz zmiany pozycji na obrazie
dziewięciu plików miejsca z poziomem polityki (typy, blokady, wartości zakazane, narzędzia, hooki, usunięcie kluczy, brak katalogu)."""

import copy
import json
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import config_directory as ck
from danaco_diagnostic import config_changes as cz
from danaco_diagnostic.settings import z_slownika
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem
from .config_helpers import zapisz_json, zbuduj_repozytorium

PRAWDZIWE_REPOZYTORIUM = Path("/danaco-server/danaco-config/danaco-code-cli-config")


def poz(identyfikator: str, plik: str, sciezka: str, typ: str, **reszta: Any) -> dict[str, Any]:
    rodzaj, nazwa = identyfikator.split(":", 1)
    wpis = {
        "id": identyfikator, "rodzaj": rodzaj, "nazwa": nazwa, "plik": plik, "sciezka": sciezka, "wyliczana": False, "zabronione": False,
        "powod": "", "zakazane_wartosci": [], "edytowalna": True, "grupa": "grupa-" + rodzaj, "decyzja": "ustawic",
        "co_robi": f"Co robi {nazwa}.", "polecam": "Ustawić", "dlaczego": "Bo tak.", "typ": typ, "domyslna_silnika": "",
        "istnieje_w_wersji": True, "start": {"danaco_official": None, "aplikacje": None}, "zrodlo_startu": {"danaco_official": "zalecenie", "aplikacje": "zalecenie"},
    }
    wpis.update(reszta)
    return wpis


ZABLOKOWANA = {"edytowalna": False}
POZYCJE = [
    poz("zmienna:DISABLE_TELEMETRY", "zmienne.json", "ustaw.DISABLE_TELEMETRY", "tekst", start={"danaco_official": "1", "aplikacje": "1"},
        plik_polityki="polityka.json", sciezka_polityki="env.DISABLE_TELEMETRY"),
    poz("zmienna:API_TIMEOUT_MS", "zmienne.json", "ustaw.API_TIMEOUT_MS", "liczba", min=1, max=600000, start={"danaco_official": None, "aplikacje": "30000"}),
    poz("zmienna_ogolna:AUTOMODE_DECISION_LOG", "zmienne.json", "ustaw.AUTOMODE_DECISION_LOG", "wybor", wartosci=["1", "0"]),
    poz("zmienna:CLAUDE_CODE_EXTRA_BODY", "zmienne.json", "ustaw.CLAUDE_CODE_EXTRA_BODY", "tekst",
        zakazane_wartosci=[{"opis": "Pole „system” zastępuje blok tożsamości.", "wzorzec_json_klucz": "system"}],
        plik_polityki="polityka.json", sciezka_polityki="env.CLAUDE_CODE_EXTRA_BODY"),
    poz("zmienna_ogolna:NODE_TLS_REJECT_UNAUTHORIZED", "zmienne.json", "ustaw.NODE_TLS_REJECT_UNAUTHORIZED", "tekst",
        zakazane_wartosci=[{"opis": "Wartość 0 wyłącza weryfikację TLS.", "rowna": "0"}], plik_polityki="polityka.json", sciezka_polityki="env.NODE_TLS_REJECT_UNAUTHORIZED"),
    poz("zmienna:ANTHROPIC_API_KEY", "zmienne.json", "ustaw.ANTHROPIC_API_KEY", "tekst", zabronione=True, decyzja="zabronione",
        powod="Klucz API przełączyłby sesję na rozliczenie konsoli.", plik_polityki="polityka.json", sciezka_polityki="env.ANTHROPIC_API_KEY", **ZABLOKOWANA),
    poz("zmienna:ANTHROPIC_MODEL", "profile.json", "model", "tekst", wyliczana=True, **ZABLOKOWANA),
    poz("zmienna:CLAUDE_CODE_ENTRYPOINT", "zmienne.json", "ustaw.CLAUDE_CODE_ENTRYPOINT", "tekst", decyzja="ustawia_silnik", **ZABLOKOWANA),
    poz("ustawienie:permissions.defaultMode", "ustawienia.json", "permissions.defaultMode", "wybor",
        wartosci=["default", "plan", "dontAsk", "bypassPermissions"], start={"danaco_official": "bypassPermissions", "aplikacje": None},
        plik_polityki="polityka.json", sciezka_polityki="permissions.defaultMode"),
    poz("ustawienie:alwaysThinkingEnabled", "ustawienia.json", "alwaysThinkingEnabled", "wybor", wartosci=["true", "false"],
        znaczenie={"true": "włączone", "false": "wyłączone"}, decyzja="domyslna", plik_polityki="polityka.json", sciezka_polityki="alwaysThinkingEnabled"),
    poz("ustawienie:autoMode.classifyAllShell", "ustawienia.json", "autoMode.classifyAllShell", "logiczny", decyzja="nie_dotyczy"),
    poz("ustawienie:skillListingBudgetFraction", "ustawienia.json", "skillListingBudgetFraction", "liczba", min=0, max=1),
    poz("ustawienie:availableModels", "ustawienia.json", "availableModels", "json"),
    poz("ustawienie:hooks", "hooki.json", "dodatkowe", "json", wyliczana=True, **ZABLOKOWANA),
    poz("ustawienie:env", "zmienne.json", "ustaw", "json", wyliczana=True, **ZABLOKOWANA),
    poz("pole_miejsca:uprawnienia", "ustawienia.json", "permissions.defaultMode", "wybor", wartosci=["default", "plan"],
        plik_polityki="polityka.json", sciezka_polityki="uprawnienia"),
    poz("ustawienie:cleanupPeriodDays", "profile.json", "pamiec.dni", "liczba", wyliczana=True, min=0, max=1000, **ZABLOKOWANA),
    poz("flaga:--verbose", "flagi.json", "ustaw.--verbose", "logiczny"),
    poz("flaga:--max-turns", "flagi.json", "ustaw.--max-turns", "liczba", min=1, max=1000),
    poz("flaga:--model", "profile.json", "model", "tekst", wyliczana=True, **ZABLOKOWANA),
    poz("narzedzie:Bash", "narzedzia.json", "wbudowane", "logiczny", start={"danaco_official": True, "aplikacje": None}),
    poz("narzedzie:Read", "narzedzia.json", "wbudowane", "logiczny", start={"danaco_official": True, "aplikacje": True}),
    poz("narzedzie:Artifact", "narzedzia.json", "wbudowane", "logiczny", zabronione=True, decyzja="zabronione", powod="Dane opuszczają serwer.", **ZABLOKOWANA),
    poz("narzedzie:EndConversation", "narzedzia.json", "wbudowane", "logiczny", decyzja="ustawia_silnik", **ZABLOKOWANA),
    poz("zdarzenie_hooka:SessionStart", "hooki.json", "dodatkowe.SessionStart", "json", grupa="hooki",
        start={"danaco_official": "danaco-sesja-hook", "aplikacje": None}),
    poz("zdarzenie_hooka:Stop", "hooki.json", "dodatkowe.Stop", "json", grupa="hooki"),
    poz("pole_profilu:zmienne", "zmienne.json", "ustaw", "json"),
    poz("pole_profilu:argumenty", "flagi.json", "ustaw", "json"),
    poz("pole_profilu:ustawienia", "ustawienia.json", "(cały plik)", "json"),
    poz("pole_profilu:narzedzia_wbudowane", "narzedzia.json", "wbudowane", "json"),
    poz("pole_profilu:sklada", "-", "(szablon)", "json", start={"danaco_official": "prosty", "aplikacje": "prosty"}, **ZABLOKOWANA),
    poz("pole_profilu:instrukcja_systemowa", "instrukcja.json", "sposob", "json", start={"danaco_official": "zastap", "aplikacje": "dopisz"}),
    poz("pole_miejsca:agenci", "skille.json", "agenci", "json", start={"danaco_official": None, "aplikacje": "{\"wbudowani\":false,\"rownolegle\":1}"}),
]


def pliki_puste() -> dict[str, dict[str, Any]]:
    return {nazwa: {} for nazwa in ck.PLIKI_MIEJSCA}


class PodstawaCodeCli(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = zbuduj_repozytorium(self.katalog)
        self.repozytorium = self.korzen / "danaco-code-cli-config"
        tokeny = self.katalog / "tokeny"
        tokeny.mkdir()
        self.u = z_slownika({
            "serwer": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"), "danaco_config": {"korzen": str(self.korzen)},
            "asystent": {"tokeny": str(tokeny)}, "sasiedzi": [],
        })

    def zapisz_katalog(self, pozycje: list[dict[str, Any]] | None = None, plik: str = "code-cli.json", **dodatkowe: Any) -> None:
        zapisz_json(self.repozytorium / "options" / plik,
                    {"format": 1, "wersja_silnika": "2.1.296", "pozycje": POZYCJE if pozycje is None else pozycje, **dodatkowe})

    def code_cli(self) -> dict[str, Any]:
        return ck.zbuduj(self.u)["code_cli"]


class TestBrakuKatalogu(PodstawaCodeCli):
    def test_brak_pliku_daje_pusta_sekcje_z_powodem(self) -> None:
        katalog = ck.zbuduj(self.u)
        code_cli = katalog["code_cli"]
        self.assertFalse(code_cli["dostepny"])
        self.assertIn("Brak katalogu Code CLI", code_cli["powod"])
        self.assertIn("code-cli.json", code_cli["powod"])
        self.assertEqual((code_cli["pola"], code_cli["grupy"]), ([], []))
        self.assertTrue(katalog["pola"], "pola pliku miejsca bez zmian")
        self.assertFalse(any(p["pole"].startswith("code-cli:") for p in katalog["pola"]))
        self.assertEqual(ck.pola_code_cli_miejsca(code_cli, {"projekt": "lynx", "uklad": "nowy", "pliki": pliki_puste()}), [])
        with self.assertRaises(BladAkcji) as kontekst:
            cz.zastosuj_code_cli(pliki_puste(), {"code-cli:zmienna:DISABLE_TELEMETRY": "1"}, code_cli)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("Brak katalogu Code CLI", kontekst.exception.komunikat)

    def test_dawny_plik_zapasowy_nie_jest_czytany(self) -> None:
        # „silnik.json” to nazwa dawnego pliku zapasowego katalogu sprzed zmiany nazw; test dowodzi, że nie jest już źródłem.
        self.zapisz_katalog(plik="silnik.json")
        bez_nowego = self.code_cli()
        self.assertFalse(bez_nowego["dostepny"], "dawna nazwa pliku nie jest już zapasem katalogu")
        self.assertTrue(bez_nowego["plik"].endswith("options/code-cli.json"))
        self.zapisz_katalog([POZYCJE[0]])
        nowy = self.code_cli()
        self.assertTrue(nowy["dostepny"])
        self.assertEqual(len(nowy["pola"]), 1)

    def test_bez_katalogu_w_wywolaniu_zmiana_jest_odrzucona(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            cz.zastosuj_code_cli(pliki_puste(), {"code-cli:zmienna:DISABLE_TELEMETRY": "1"})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")

    def test_uszkodzony_i_obcy_format(self) -> None:
        plik = self.repozytorium / "options" / "code-cli.json"
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text("{nie json", encoding="utf-8")
        self.assertIn("nieczytelny", self.code_cli()["powod"])
        zapisz_json(plik, {"format": 2, "pozycje": []})
        self.assertIn("nieznany format", self.code_cli()["powod"])
        zapisz_json(plik, {"format": 1, "pozycje": [{"id": "bez-pliku"}, "tekst"]})
        code_cli = self.code_cli()
        self.assertFalse(code_cli["dostepny"])
        self.assertEqual(code_cli["pominiete"], 1)


class TestOpisowCodeCli(PodstawaCodeCli):
    def setUp(self) -> None:
        super().setUp()
        self.zapisz_katalog()
        self.s = self.code_cli()
        self.po_id = {o["id"]: o for o in self.s["pola"]}

    def test_opis_pola_z_kontraktu(self) -> None:
        self.assertTrue(self.s["dostepny"])
        self.assertEqual(self.s["wersja_code_cli"], "2.1.296")
        opis = self.po_id["ustawienie:alwaysThinkingEnabled"]
        for klucz in ("pole", "plik", "sciezka", "typ", "opcje", "edytowalne", "powod", "co_robi", "polecam", "dlaczego", "grupa", "decyzja", "zakazane_wartosci", "starty"):
            self.assertIn(klucz, opis)
        self.assertEqual(opis["pole"], "code-cli:ustawienie:alwaysThinkingEnabled")
        self.assertEqual(opis["opcje"], [{"wartosc": "true", "etykieta": "włączone"}, {"wartosc": "false", "etykieta": "wyłączone"}])
        self.assertTrue(opis["edytowalne"])
        self.assertIsNone(opis["powod"])
        liczba = self.po_id["ustawienie:skillListingBudgetFraction"]
        self.assertEqual((liczba["min"], liczba["max"]), (0, 1))
        self.assertEqual(self.po_id["zmienna:CLAUDE_CODE_EXTRA_BODY"]["zakazane_wartosci"][0]["wzorzec_json_klucz"], "system")

    def test_powody_blokad(self) -> None:
        self.assertEqual(self.po_id["zmienna:ANTHROPIC_API_KEY"]["powod"], "Klucz API przełączyłby sesję na rozliczenie konsoli.")
        self.assertEqual(self.po_id["flaga:--model"]["powod"], ck.POWOD_WYLICZANA)
        # Pozycja z decyzją `ustawia_silnik` jest ustawialna (składanie z próbą rozstrzyga o przyjęciu wpisu), choć katalog oznacza ją jako nieedytowalną.
        self.assertIsNone(self.po_id["zmienna:CLAUDE_CODE_ENTRYPOINT"]["powod"])
        self.assertTrue(self.po_id["zmienna:CLAUDE_CODE_ENTRYPOINT"]["edytowalne"])
        self.assertEqual(self.po_id["pole_profilu:sklada"]["powod"], ck.POWOD_BEZ_PLIKU)
        for identyfikator in ("zmienna:ANTHROPIC_API_KEY", "flaga:--model", "pole_profilu:sklada", "narzedzie:Artifact"):
            self.assertFalse(self.po_id[identyfikator]["edytowalne"], identyfikator)

    def test_grupy_i_ukryte_domyslnie(self) -> None:
        grupy = {g["grupa"]: g for g in self.s["grupy"]}
        self.assertEqual(list(grupy)[0], "grupa-zmienna")
        self.assertEqual((grupy["hooki"]["liczba"], grupy["hooki"]["edytowalne"]), (2, 2))
        self.assertEqual(sum(g["liczba"] for g in self.s["grupy"]), len(POZYCJE))
        self.assertTrue(self.po_id["ustawienie:autoMode.classifyAllShell"]["ukryta_domyslnie"])
        self.assertTrue(self.po_id["zmienna:CLAUDE_CODE_ENTRYPOINT"]["ukryta_domyslnie"])
        self.assertFalse(self.po_id["narzedzie:Bash"]["ukryta_domyslnie"])

    def test_tytuly_grup_z_pola_grupy_katalogu(self) -> None:
        self.assertNotIn("tytul", self.s["grupy"][0], "katalog bez pola grupy nie daje tytułów")
        self.zapisz_katalog(grupy={"grupa-zmienna": "Zmienne środowiska", "hooki": "Ustawienia: hooki", "grupa-flaga": 7, "grupa-narzedzie": "  ", "nieużywana": "Bez pozycji"})
        grupy = {g["grupa"]: g for g in self.code_cli()["grupy"]}
        self.assertEqual((grupy["grupa-zmienna"]["tytul"], grupy["hooki"]["tytul"]), ("Zmienne środowiska", "Ustawienia: hooki"))
        self.assertNotIn("tytul", grupy["grupa-flaga"], "tytuł niebędący tekstem jest pomijany")
        self.assertNotIn("tytul", grupy["grupa-narzedzie"], "pusty tytuł jest pomijany")
        self.assertNotIn("nieużywana", grupy, "tytuł grupy bez pozycji nie tworzy grupy")
        self.zapisz_katalog(grupy=["to", "nie", "obiekt"])
        self.assertNotIn("tytul", self.code_cli()["grupy"][0])

    def test_tematy_w_kolejnosci_katalogu_i_temat_pozycji(self) -> None:
        """Menu panelu idzie po tematach katalogu w ich kolejności (z góry na dół); pozycja niesie swój `temat`, także w polach miejsca."""
        self.assertEqual(self.code_cli()["tematy"], [], "katalog bez pola tematy daje pustą listę")
        pozycje = [dict(POZYCJE[0], temat="model"), *POZYCJE[1:]]
        self.zapisz_katalog(pozycje, tematy=[{"id": "model", "tytul": " Model, wysiłek i myślenie "}, {"id": "hooki", "tytul": "Hooki"}, {"id": 3, "tytul": "zły"},
                                             {"id": "pusty", "tytul": " "}, "nie obiekt"])
        s = self.code_cli()
        self.assertEqual(s["tematy"], [{"id": "model", "tytul": "Model, wysiłek i myślenie"}, {"id": "hooki", "tytul": "Hooki"}])
        po_id = {p["id"]: p for p in s["pola"]}
        self.assertEqual(po_id[POZYCJE[0]["id"]]["temat"], "model")
        self.assertNotIn("temat", po_id[POZYCJE[1]["id"]])
        pola_miejsca = {p["id"]: p for p in ck.pola_code_cli_miejsca(s, {"projekt": "lynx", "uklad": "nowy", "pliki": pliki_puste()})}
        self.assertEqual(pola_miejsca[POZYCJE[0]["id"]]["temat"], "model")
        self.zapisz_katalog(tematy={"to": "nie lista"})
        self.assertEqual(self.code_cli()["tematy"], [])

    def miejsce(self, projekt: str, pliki: dict[str, Any] | None = None, uklad: str = "nowy") -> dict[str, dict[str, Any]]:
        pola = ck.pola_code_cli_miejsca(self.s, {"projekt": projekt, "uklad": uklad, "pliki": pliki if pliki is not None else pliki_puste()})
        return {p["id"]: p for p in pola}

    def test_start_dla_rodzaju_miejsca(self) -> None:
        danaco_official, aplikacja = self.miejsce("danaco-official"), self.miejsce("lynx")
        self.assertEqual((danaco_official["zmienna:API_TIMEOUT_MS"]["rodzaj_miejsca"], aplikacja["zmienna:API_TIMEOUT_MS"]["rodzaj_miejsca"]), ("danaco_official", "aplikacje"))
        self.assertEqual((danaco_official["zmienna:API_TIMEOUT_MS"]["start"], aplikacja["zmienna:API_TIMEOUT_MS"]["start"]), (None, 30000))
        self.assertEqual(danaco_official["ustawienie:permissions.defaultMode"]["start"], "bypassPermissions")
        self.assertEqual((danaco_official["narzedzie:Bash"]["start"], aplikacja["narzedzie:Bash"]["start"]), (True, None))
        self.assertEqual(aplikacja["pole_miejsca:agenci"]["start"], {"wbudowani": False, "rownolegle": 1})
        self.assertEqual(danaco_official["pole_profilu:instrukcja_systemowa"]["start"], "zastap")
        self.assertNotIn("starty", danaco_official["narzedzie:Bash"])

    def test_start_niepasujacy_do_pliku_ma_uwage(self) -> None:
        hook = self.miejsce("danaco-official")["zdarzenie_hooka:SessionStart"]
        self.assertIsNone(hook["start"])
        self.assertIn("danaco-sesja-hook", hook["start_uwaga"])
        self.assertNotIn("start_uwaga", self.miejsce("lynx")["zdarzenie_hooka:SessionStart"])

    def test_wartosc_biezaca_z_plikow(self) -> None:
        pliki = pliki_puste()
        pliki["zmienne.json"] = {"ustaw": {"API_TIMEOUT_MS": "30000", "DISABLE_TELEMETRY": "1"}, "usun": ["X"]}
        pliki["ustawienia.json"] = {"permissions": {"defaultMode": "plan"}, "alwaysThinkingEnabled": False, "autoMode": {"classifyAllShell": True}}
        pliki["flagi.json"] = {"ustaw": {"--verbose": True, "--max-turns": "40"}}
        pliki["narzedzia.json"] = {"wbudowane": ["Bash"]}
        pliki["hooki.json"] = {"dodatkowe": {"Stop": [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-sesja-hook"}]}}
        pola = self.miejsce("lynx", pliki)
        oczekiwane = {
            "zmienna:API_TIMEOUT_MS": 30000, "zmienna:DISABLE_TELEMETRY": "1", "zmienna_ogolna:AUTOMODE_DECISION_LOG": None,
            "ustawienie:permissions.defaultMode": "plan", "ustawienie:alwaysThinkingEnabled": "false", "ustawienie:autoMode.classifyAllShell": True,
            "flaga:--verbose": True, "flaga:--max-turns": 40, "narzedzie:Bash": True, "narzedzie:Read": False,
            "zdarzenie_hooka:Stop": [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-sesja-hook"}], "zdarzenie_hooka:SessionStart": None,
            "pole_profilu:ustawienia": pliki["ustawienia.json"], "pole_profilu:sklada": None,
        }
        for identyfikator, wartosc in oczekiwane.items():
            self.assertEqual(pola[identyfikator]["wartosc"], wartosc, identyfikator)
        self.assertIsNone(self.miejsce("lynx")["narzedzie:Bash"]["wartosc"], "brak listy wbudowane = domyślna Code CLI")

    def test_poziom_polityki_w_opisie_i_wartosci_biezacej(self) -> None:
        for identyfikator in ("zmienna:DISABLE_TELEMETRY", "ustawienie:permissions.defaultMode", "zmienna:ANTHROPIC_API_KEY"):
            self.assertEqual(self.po_id[identyfikator]["plik_polityki"], "polityka.json", identyfikator)
        self.assertEqual(self.po_id["zmienna:DISABLE_TELEMETRY"]["sciezka_polityki"], "env.DISABLE_TELEMETRY")
        self.assertEqual(self.po_id["ustawienie:permissions.defaultMode"]["sciezka_polityki"], "permissions.defaultMode")
        for identyfikator in ("pole_miejsca:uprawnienia", "flaga:--verbose", "narzedzie:Bash", "zmienna:API_TIMEOUT_MS"):
            self.assertNotIn("sciezka_polityki", self.po_id[identyfikator], f"{identyfikator} nie ma poziomu polityki")
        pliki = pliki_puste()
        pliki["polityka.json"] = {"env": {"DISABLE_TELEMETRY": "1"}, "permissions": {"defaultMode": "plan"}}
        pola = self.miejsce("lynx", pliki)
        self.assertEqual((pola["zmienna:DISABLE_TELEMETRY"]["wartosc"], pola["zmienna:DISABLE_TELEMETRY"]["poziom"]), ("1", "polityka"))
        self.assertEqual((pola["ustawienie:permissions.defaultMode"]["wartosc"], pola["ustawienie:permissions.defaultMode"]["poziom"]), ("plan", "polityka"))
        self.assertEqual(pola["ustawienie:alwaysThinkingEnabled"]["poziom"], "miejsce", "pozycja nieustawiona jest na poziomie miejsca")
        self.assertNotIn("poziom", pola["flaga:--verbose"])
        pliki["zmienne.json"] = {"ustaw": {"DISABLE_TELEMETRY": "0"}}
        oba = self.miejsce("lynx", pliki)["zmienna:DISABLE_TELEMETRY"]
        self.assertEqual((oba["wartosc"], oba["poziom"]), ("0", "oba"), "ta sama pozycja w obu plikach: wartość z pliku podstawowego i ostrzeżenie o poziomie")

    def test_katalog_z_niezgodna_sciezka_polityki_nie_daje_poziomu_polityki(self) -> None:
        niezgodne = [poz("zmienna:A", "zmienne.json", "ustaw.A", "tekst", plik_polityki="polityka.json", sciezka_polityki="env.B"),
                     poz("zmienna:C", "zmienne.json", "ustaw.C", "tekst", plik_polityki="ustawienia.json", sciezka_polityki="env.C"),
                     poz("flaga:--d", "flagi.json", "ustaw.--d", "logiczny", plik_polityki="polityka.json", sciezka_polityki="--d")]
        self.zapisz_katalog(niezgodne)
        for opis in self.code_cli()["pola"]:
            self.assertNotIn("sciezka_polityki", opis, opis["id"])

    def test_miejsce_dawnego_ukladu_tylko_do_odczytu(self) -> None:
        pola = self.miejsce("lynx", uklad="dawny")
        self.assertFalse(any(p["edytowalne"] for p in pola.values()))
        self.assertEqual(pola["zmienna:DISABLE_TELEMETRY"]["powod"], ck.POWOD_DAWNEGO_UKLADU)
        self.assertEqual(pola["zmienna:ANTHROPIC_API_KEY"]["powod"], "Klucz API przełączyłby sesję na rozliczenie konsoli.")


class TestZmianCodeCli(PodstawaCodeCli):
    def setUp(self) -> None:
        super().setUp()
        self.zapisz_katalog()
        self.s = self.code_cli()
        self.pliki = pliki_puste()

    def zastosuj(self, zmiany: dict[str, Any], pliki: dict[str, Any] | None = None, poziomy: dict[str, str] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        return cz.zastosuj_code_cli(self.pliki if pliki is None else pliki, {f"code-cli:{k}": v for k, v in zmiany.items()}, self.s,
                                    poziomy={f"code-cli:{k}": v for k, v in poziomy.items()} if poziomy is not None else None)

    def test_poziom_polityki_przenosi_pozycje_miedzy_plikami(self) -> None:
        nowe, roznice = self.zastosuj({"zmienna:DISABLE_TELEMETRY": "1"}, poziomy={"zmienna:DISABLE_TELEMETRY": "polityka"})
        self.assertEqual((nowe["polityka.json"], nowe["zmienne.json"]), ({"env": {"DISABLE_TELEMETRY": "1"}}, {}))
        self.assertEqual((roznice[0]["plik"], roznice[0]["plik_bylo"], roznice[0]["poziom_bylo"], roznice[0]["poziom_jest"]), ("polityka.json", "zmienne.json", "miejsce", "polityka"))
        # Zmiana wartości bez wskazania poziomu zostaje w polityce, a „miejsce” przenosi pozycję z bieżącą wartością i czyści `env`.
        po_zmianie, _ = self.zastosuj({"zmienna:DISABLE_TELEMETRY": "0"}, nowe)
        self.assertEqual((po_zmianie["polityka.json"], po_zmianie["zmienne.json"]), ({"env": {"DISABLE_TELEMETRY": "0"}}, {}))
        z_powrotem, roznice = self.zastosuj({}, nowe, poziomy={"zmienna:DISABLE_TELEMETRY": "miejsce"})
        self.assertEqual((z_powrotem["polityka.json"], z_powrotem["zmienne.json"]), ({}, {"ustaw": {"DISABLE_TELEMETRY": "1"}}))
        self.assertEqual((roznice[0]["bylo"], roznice[0]["jest"], roznice[0]["poziom_bylo"], roznice[0]["poziom_jest"]), ("1", "1", "polityka", "miejsce"))
        usuniete, _ = self.zastosuj({"zmienna:DISABLE_TELEMETRY": None}, nowe)
        self.assertEqual((usuniete["polityka.json"], usuniete["zmienne.json"]), ({}, {}))
        self.assertEqual(nowe["polityka.json"], {"env": {"DISABLE_TELEMETRY": "1"}}, "wejście nie jest zmieniane")

    def test_poziom_polityki_ustawien_z_zagniezdzonym_kluczem(self) -> None:
        pliki = pliki_puste()
        pliki["ustawienia.json"] = {"permissions": {"defaultMode": "plan", "allow": ["Read"]}}
        nowe, roznice = self.zastosuj({}, pliki, poziomy={"ustawienie:permissions.defaultMode": "polityka"})
        self.assertEqual(nowe["polityka.json"], {"permissions": {"defaultMode": "plan"}})
        self.assertEqual(nowe["ustawienia.json"], {"permissions": {"allow": ["Read"]}})
        self.assertEqual((roznice[0]["bylo"], roznice[0]["jest"]), ("plan", "plan"))
        wybor, _ = self.zastosuj({"ustawienie:alwaysThinkingEnabled": "false"}, poziomy={"ustawienie:alwaysThinkingEnabled": "polityka"})
        self.assertEqual(wybor["polityka.json"], {"alwaysThinkingEnabled": False}, "wybór „false” trafia do pliku jako wartość logiczna")

    def test_poziom_nieustawionej_pozycji_bez_wartosci_niczego_nie_zmienia(self) -> None:
        nowe, roznice = self.zastosuj({}, poziomy={"zmienna:DISABLE_TELEMETRY": "polityka"})
        self.assertEqual((nowe, roznice), (self.pliki, []))

    def test_pozycja_nigdy_w_obu_plikach(self) -> None:
        pliki = pliki_puste()
        pliki["polityka.json"] = {"env": {"DISABLE_TELEMETRY": "1"}}
        # Całe zmienne zapisane jedną pozycją dałyby zmienną i w `zmienne.json`, i w polityce.
        blad = self.odmowa({"pole_profilu:zmienne": {"DISABLE_TELEMETRY": "0"}}, pliki)
        self.assertEqual(blad.kod, "zle-zadanie")
        self.assertIn("jednocześnie", blad.komunikat)
        # Istniejący konflikt nie blokuje innych zmian, a zmiana tej pozycji naprawia go (zostaje na jednym poziomie).
        pliki["zmienne.json"] = {"ustaw": {"DISABLE_TELEMETRY": "0"}}
        nowe, _ = self.zastosuj({"ustawienie:alwaysThinkingEnabled": "true"}, pliki)
        self.assertEqual(nowe["polityka.json"], {"env": {"DISABLE_TELEMETRY": "1"}})
        naprawione, _ = self.zastosuj({"zmienna:DISABLE_TELEMETRY": "1"}, pliki, poziomy={"zmienna:DISABLE_TELEMETRY": "miejsce"})
        self.assertEqual((naprawione["zmienne.json"], naprawione["polityka.json"]), ({"ustaw": {"DISABLE_TELEMETRY": "1"}}, {}))

    def test_polityka_nie_omija_blokad_ani_wartosci_zakazanych(self) -> None:
        polityka = {"poziomy": {"zmienna:ANTHROPIC_API_KEY": "polityka"}}
        self.assertEqual(self.odmowa({"zmienna:ANTHROPIC_API_KEY": "sk"}).kod, "cel-niedozwolony")
        self.assertEqual(self.odmowa({"zmienna:CLAUDE_CODE_EXTRA_BODY": '{"system": "x"}'}).kod, "cel-niedozwolony")
        with self.assertRaises(BladAkcji) as kontekst:
            self.zastosuj({"zmienna:CLAUDE_CODE_EXTRA_BODY": '{"system": "x"}'}, poziomy={"zmienna:CLAUDE_CODE_EXTRA_BODY": "polityka"})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertEqual(polityka["poziomy"]["zmienna:ANTHROPIC_API_KEY"], "polityka")
        # Pozycje zablokowane wpisane wprost do polityki całym obiektem (przez pozycję, która obejmuje inny plik) nie mają jak przejść, ale `env` w polityce jest dozwolony.
        for wpis in ({"env": {"ANTHROPIC_API_KEY": "x"}}, {"env": {"NODE_TLS_REJECT_UNAUTHORIZED": "0"}}, {"hooks": {}}):
            with self.subTest(wpis=wpis):
                przed = copy.deepcopy(self.pliki)
                przed["polityka.json"] = wpis
                with self.assertRaises(BladAkcji):
                    cz._sprawdz_pliki(self.pliki, przed, self.s)

    def test_poziom_polityki_tylko_dla_pozycji_z_odpowiednikiem(self) -> None:
        for zmiana, poziomy in (({"narzedzie:Bash": True}, {"narzedzie:Bash": "polityka"}), ({"flaga:--verbose": True}, {"flaga:--verbose": "polityka"}),
                                ({"zmienna:API_TIMEOUT_MS": 1000}, {"zmienna:API_TIMEOUT_MS": "polityka"}), ({"pole_miejsca:uprawnienia": "plan"}, {"pole_miejsca:uprawnienia": "polityka"})):
            with self.subTest(zmiana=zmiana):
                with self.assertRaises(BladAkcji) as kontekst:
                    self.zastosuj(zmiana, poziomy=poziomy)
                self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        with self.assertRaises(BladAkcji) as kontekst:
            self.zastosuj({"zmienna:DISABLE_TELEMETRY": "1"}, poziomy={"zmienna:DISABLE_TELEMETRY": "inny"})
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        with self.assertRaises(BladAkcji) as kontekst:
            self.zastosuj({}, poziomy={"zmienna:NIE_MA": "polityka"})
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        with self.assertRaises(BladAkcji) as kontekst:
            cz.zastosuj_code_cli(self.pliki, {}, self.s, poziomy=["x"])
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_wartosci_zmiennych_w_polityce_tylko_tekstem(self) -> None:
        przed = copy.deepcopy(self.pliki)
        nowe = copy.deepcopy(self.pliki)
        nowe["polityka.json"] = {"env": {"X": 1}}
        blad = None
        try:
            cz._sprawdz_pliki(przed, nowe, self.s)
        except BladAkcji as wyjatek:
            blad = wyjatek
        self.assertIsNotNone(blad)
        self.assertEqual(blad.kod, "zle-zadanie")

    def odmowa(self, zmiany: dict[str, Any], pliki: dict[str, Any] | None = None) -> BladAkcji:
        przed = copy.deepcopy(self.pliki if pliki is None else pliki)
        with self.assertRaises(BladAkcji) as kontekst:
            self.zastosuj(zmiany, pliki)
        self.assertEqual(self.pliki if pliki is None else pliki, przed, "odrzucenie nie zmienia wejścia")
        return kontekst.exception

    def test_zmienne_zawsze_tekstem(self) -> None:
        nowe, roznice = self.zastosuj({"zmienna:API_TIMEOUT_MS": 45000, "zmienna:DISABLE_TELEMETRY": "1", "zmienna_ogolna:AUTOMODE_DECISION_LOG": "0"})
        self.assertEqual(nowe["zmienne.json"], {"ustaw": {"API_TIMEOUT_MS": "45000", "DISABLE_TELEMETRY": "1", "AUTOMODE_DECISION_LOG": "0"}})
        self.assertEqual(roznice[0], {"pole": "code-cli:zmienna:API_TIMEOUT_MS", "etykieta": "API_TIMEOUT_MS", "plik": "zmienne.json", "sciezka": "ustaw.API_TIMEOUT_MS", "bylo": None, "jest": 45000})
        self.assertEqual(self.pliki, pliki_puste(), "wejście bez zmian")
        nowe, _ = self.zastosuj({"zmienna:API_TIMEOUT_MS": "120"})
        self.assertEqual(nowe["zmienne.json"]["ustaw"]["API_TIMEOUT_MS"], "120")

    def test_usun_w_zmiennych_zostaje(self) -> None:
        self.pliki["zmienne.json"] = {"ustaw": {"DISABLE_TELEMETRY": "1"}, "usun": ["CLAUDE_CODE_OAUTH_TOKEN"]}
        nowe, roznice = self.zastosuj({"zmienna:DISABLE_TELEMETRY": None})
        self.assertEqual(nowe["zmienne.json"], {"ustaw": {}, "usun": ["CLAUDE_CODE_OAUTH_TOKEN"]})
        self.assertEqual((roznice[0]["bylo"], roznice[0]["jest"]), ("1", None))

    def test_ustawienia_sciezka_z_kropkami_wybor_logiczny_liczba_json(self) -> None:
        nowe, roznice = self.zastosuj({
            "ustawienie:permissions.defaultMode": "dontAsk", "ustawienie:alwaysThinkingEnabled": "false", "ustawienie:autoMode.classifyAllShell": True,
            "ustawienie:skillListingBudgetFraction": 0.25, "ustawienie:availableModels": '["opus", "sonnet"]',
        })
        self.assertEqual(nowe["ustawienia.json"], {
            "permissions": {"defaultMode": "dontAsk"}, "alwaysThinkingEnabled": False, "autoMode": {"classifyAllShell": True},
            "skillListingBudgetFraction": 0.25, "availableModels": ["opus", "sonnet"],
        })
        self.assertEqual(len(roznice), 5)
        nowe, _ = self.zastosuj({"ustawienie:availableModels": ["haiku"]})
        self.assertEqual(nowe["ustawienia.json"]["availableModels"], ["haiku"])

    def test_null_usuwa_klucz_zagniezdzony(self) -> None:
        self.pliki["ustawienia.json"] = {"permissions": {"defaultMode": "plan", "deny": ["Agent"]}}
        nowe, roznice = self.zastosuj({"ustawienie:permissions.defaultMode": None, "ustawienie:availableModels": None})
        self.assertEqual(nowe["ustawienia.json"], {"permissions": {"deny": ["Agent"]}})
        self.assertEqual([r["pole"] for r in roznice], ["code-cli:ustawienie:permissions.defaultMode"], "usunięcie nieobecnego klucza nie jest różnicą")

    def test_flagi_logiczna_i_tekst(self) -> None:
        nowe, _ = self.zastosuj({"flaga:--verbose": True, "flaga:--max-turns": 40})
        self.assertEqual(nowe["flagi.json"], {"ustaw": {"--verbose": True, "--max-turns": "40"}})
        nowe, roznice = self.zastosuj({"flaga:--verbose": False}, nowe)
        self.assertEqual(nowe["flagi.json"], {"ustaw": {"--max-turns": "40"}})
        self.assertEqual((roznice[0]["bylo"], roznice[0]["jest"]), (True, None))

    def test_zle_wartosci_wedlug_typu(self) -> None:
        zle = [
            {"ustawienie:autoMode.classifyAllShell": "tak"}, {"ustawienie:permissions.defaultMode": "root"}, {"zmienna:API_TIMEOUT_MS": 0},
            {"zmienna:API_TIMEOUT_MS": "dużo"}, {"zmienna:API_TIMEOUT_MS": True}, {"ustawienie:skillListingBudgetFraction": 1.5},
            {"zmienna:DISABLE_TELEMETRY": 1}, {"zmienna:DISABLE_TELEMETRY": "a\0b"}, {"ustawienie:availableModels": "[\"opus\""},
            {"pole_profilu:ustawienia": "[1]"}, {"pole_profilu:zmienne": {"DISABLE_TELEMETRY": 1}}, {"nie:ma": 1},
        ]
        for zmiany in zle:
            with self.subTest(zmiany=zmiany):
                self.assertEqual(self.odmowa(zmiany).kod, "zle-zadanie")
        with self.assertRaises(BladAkcji):
            cz.zastosuj_code_cli(self.pliki, ["code-cli:zmienna:DISABLE_TELEMETRY"], self.s)

    def test_json_tekstem_niewygladajacy_na_json_jest_napisem(self) -> None:
        nowe, _ = self.zastosuj({"pole_profilu:instrukcja_systemowa": "dopisz"})
        self.assertEqual(nowe["instrukcja.json"], {"sposob": "dopisz"})

    def test_blokady_z_powodem(self) -> None:
        for identyfikator, fragment in (
            ("zmienna:ANTHROPIC_API_KEY", "rozliczenie konsoli"), ("flaga:--model", "z innego pola tego miejsca"),
            ("pole_profilu:sklada", "dawnych szablonów"), ("narzedzie:Artifact", "opuszczają serwer"),
            ("ustawienie:hooks", "z innego pola tego miejsca"),
        ):
            with self.subTest(pozycja=identyfikator):
                blad = self.odmowa({identyfikator: "x" if identyfikator != "narzedzie:Artifact" else True})
                self.assertEqual(blad.kod, "cel-niedozwolony")
                self.assertIn(fragment, blad.komunikat)

    def test_blokady_nie_do_obejscia_calym_obiektem(self) -> None:
        for zmiany, fragment in (
            ({"pole_profilu:zmienne": {"ANTHROPIC_API_KEY": "sk"}}, "ANTHROPIC_API_KEY"),
            ({"pole_profilu:argumenty": {"--model": "opus"}}, "--model"),
            ({"pole_profilu:ustawienia": {"hooks": {}}}, "hooks"),
            ({"pole_profilu:ustawienia": {"cleanupPeriodDays": 5}}, "cleanupPeriodDays"),
            ({"pole_profilu:narzedzia_wbudowane": ["Artifact", "Bash"]}, "Artifact"),
        ):
            with self.subTest(zmiany=zmiany):
                blad = self.odmowa(zmiany)
                self.assertEqual(blad.kod, "cel-niedozwolony")
                self.assertIn(fragment, blad.komunikat)

    def test_istniejaca_wartosc_zablokowana_nie_blokuje_innych_zmian(self) -> None:
        self.pliki["zmienne.json"] = {"ustaw": {"CLAUDE_CODE_ENTRYPOINT": "cli"}}
        nowe, _ = self.zastosuj({"zmienna:DISABLE_TELEMETRY": "1"})
        self.assertEqual(nowe["zmienne.json"]["ustaw"], {"CLAUDE_CODE_ENTRYPOINT": "cli", "DISABLE_TELEMETRY": "1"})

    def test_zakazane_wartosci(self) -> None:
        blad = self.odmowa({"zmienna:CLAUDE_CODE_EXTRA_BODY": json.dumps({"system": "Jesteś…", "metadata": {}})})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("system", blad.komunikat)
        self.assertIn("blok tożsamości", blad.komunikat)
        nowe, _ = self.zastosuj({"zmienna:CLAUDE_CODE_EXTRA_BODY": '{"metadata": {"system": "zagnieżdżony"}}'})
        self.assertIn("metadata", nowe["zmienne.json"]["ustaw"]["CLAUDE_CODE_EXTRA_BODY"])
        self.assertEqual(self.odmowa({"zmienna_ogolna:NODE_TLS_REJECT_UNAUTHORIZED": "0"}).kod, "cel-niedozwolony")
        nowe, _ = self.zastosuj({"zmienna_ogolna:NODE_TLS_REJECT_UNAUTHORIZED": "1"})
        self.assertEqual(nowe["zmienne.json"]["ustaw"]["NODE_TLS_REJECT_UNAUTHORIZED"], "1")
        self.assertEqual(self.odmowa({"pole_profilu:zmienne": {"CLAUDE_CODE_EXTRA_BODY": '{"system": "x"}'}}).kod, "cel-niedozwolony")
        self.assertEqual(self.odmowa({"pole_profilu:zmienne": {"NODE_TLS_REJECT_UNAUTHORIZED": "0"}}).kod, "cel-niedozwolony")

    def test_zakazany_klucz_bez_wzgledu_na_wielkosc_liter(self) -> None:
        self.assertEqual(self.odmowa({"zmienna:CLAUDE_CODE_EXTRA_BODY": '{"System": "x"}'}).kod, "cel-niedozwolony")
        self.assertEqual(self.odmowa({"zmienna:CLAUDE_CODE_EXTRA_BODY": '{"sys\\u0074em": "x"}'}).kod, "cel-niedozwolony")

    def test_zbyt_gleboki_json_to_odmowa_a_nie_wyjatek(self) -> None:
        glebokie = "[" * 100_000
        self.assertEqual(self.odmowa({"ustawienie:availableModels": glebokie}).kod, "zle-zadanie")
        zagniezdzone: list[Any] = []
        for _ in range(cz.MAKS_GLEBOKOSCI_JSON + 1):
            zagniezdzone = [zagniezdzone]
        self.assertEqual(self.odmowa({"ustawienie:availableModels": zagniezdzone}).kod, "zle-zadanie")
        self.zastosuj({"ustawienie:availableModels": [[["claude-opus-5-5"]]]})
        # Zakazany klucz ukryty w tekście zagnieżdżonym tak głęboko, że nie da się go sprawdzić, jest odrzucany (Code CLI czyta taki tekst bez trudu).
        ukryty = '{"system": "x", "a": ' + "[" * 9_000 + "]" * 9_000 + "}"
        self.assertEqual(self.odmowa({"zmienna:CLAUDE_CODE_EXTRA_BODY": ukryty}).kod, "cel-niedozwolony")

    def test_narzedzia_jako_lista_wbudowane(self) -> None:
        self.pliki["narzedzia.json"] = {"wbudowane": ["Read"], "mcp": ["mcp__a__b"]}
        nowe, roznice = self.zastosuj({"narzedzie:Bash": True})
        self.assertEqual(nowe["narzedzia.json"], {"wbudowane": ["Bash", "Read"], "mcp": ["mcp__a__b"]})
        self.assertEqual((roznice[0]["bylo"], roznice[0]["jest"]), (False, True))
        nowe, _ = self.zastosuj({"narzedzie:Read": False, "narzedzie:Bash": None}, nowe)
        self.assertEqual(nowe["narzedzia.json"]["wbudowane"], [])
        nowe, _ = self.zastosuj({"pole_profilu:narzedzia_wbudowane": ["Read", "Bash"]})
        self.assertEqual(nowe["narzedzia.json"]["wbudowane"], ["Bash", "Read"])
        self.assertEqual(self.odmowa({"pole_profilu:narzedzia_wbudowane": ["Read", "Read"]}).kod, "zle-zadanie")

    def test_brak_listy_narzedzi_rozwija_sie_do_edytowalnych(self) -> None:
        nowe, roznice = self.zastosuj({"narzedzie:Bash": False})
        self.assertEqual(nowe["narzedzia.json"]["wbudowane"], ["Read"])
        self.assertEqual((roznice[0]["bylo"], roznice[0]["jest"]), (None, False))
        nowe, _ = self.zastosuj({"narzedzie:Read": True})
        self.assertEqual(nowe["narzedzia.json"]["wbudowane"], ["Bash", "Read"])

    def test_hooki_z_polecenia_w_usr_local_sbin(self) -> None:
        lista = [{"polecenie": "/usr/local/sbin/danaco-sesja-hook  --zdarzenie=start", "limit_s": 10}]
        nowe, roznice = self.zastosuj({"zdarzenie_hooka:SessionStart": json.dumps(lista)})
        oczekiwane = [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-sesja-hook --zdarzenie=start", "limit_s": 10}]
        self.assertEqual(nowe["hooki.json"], {"dodatkowe": {"SessionStart": oczekiwane}})
        self.assertEqual(roznice[0]["jest"], oczekiwane)
        nowe, _ = self.zastosuj({"zdarzenie_hooka:SessionStart": None}, nowe)
        self.assertEqual(nowe["hooki.json"], {"dodatkowe": {}})

    def test_hooki_odrzucone(self) -> None:
        zle_polecenia = [
            "/usr/bin/danaco-hook", "danaco-sesja-hook", "/usr/local/sbin/../bin/sh", "/usr/local/sbin/hook; rm -rf /",
            "/usr/local/sbin/hook $(id)", "/usr/local/sbin/hook | tee x", "/usr/local/sbin/", "",
        ]
        for polecenie in zle_polecenia:
            with self.subTest(polecenie=polecenie):
                blad = self.odmowa({"zdarzenie_hooka:Stop": [{"matcher": "", "polecenie": polecenie}]})
                self.assertEqual(blad.kod, "cel-niedozwolony")
                self.assertIn("/usr/local/sbin/", blad.komunikat)
        for wartosc in ({"polecenie": "/usr/local/sbin/a"}, [{"polecenie": "/usr/local/sbin/a", "limit_s": 0}],
                        [{"polecenie": "/usr/local/sbin/a", "typ": "command"}], [{"polecenie": "/usr/local/sbin/a", "matcher": 5}], "danaco-sesja-hook"):
            with self.subTest(wartosc=wartosc):
                self.assertEqual(self.odmowa({"zdarzenie_hooka:Stop": wartosc}).kod, "zle-zadanie")

    def test_caly_plik_ustawien(self) -> None:
        self.pliki["ustawienia.json"] = {"availableModels": ["opus"]}
        nowe, roznice = self.zastosuj({"pole_profilu:ustawienia": '{"permissions": {"defaultMode": "plan"}}'})
        self.assertEqual(nowe["ustawienia.json"], {"permissions": {"defaultMode": "plan"}})
        self.assertEqual(roznice[0]["bylo"], {"availableModels": ["opus"]})
        nowe, _ = self.zastosuj({"pole_profilu:ustawienia": None}, nowe)
        self.assertEqual(nowe["ustawienia.json"], {})

    def test_ta_sama_wartosc_bez_roznicy_i_dawny_uklad(self) -> None:
        self.pliki["zmienne.json"] = {"ustaw": {"API_TIMEOUT_MS": "30000"}}
        nowe, roznice = self.zastosuj({"zmienna:API_TIMEOUT_MS": 30000})
        self.assertEqual((nowe, roznice), (self.pliki, []))
        with self.assertRaises(BladAkcji) as kontekst:
            cz.zastosuj_code_cli(self.pliki, {"code-cli:zmienna:API_TIMEOUT_MS": 5}, self.s, uklad="dawny")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn(ck.POWOD_DAWNEGO_UKLADU, kontekst.exception.komunikat)

    def test_jedna_zla_zmiana_odrzuca_calosc(self) -> None:
        self.odmowa({"zmienna:DISABLE_TELEMETRY": "1", "zmienna:ANTHROPIC_API_KEY": "sk"})

    def test_rozdzielenie_zmian(self) -> None:
        pola, zmiany_code_cli = cz.rozdziel_zmiany({"model": "x", "code-cli:flaga:--verbose": True})
        self.assertEqual((pola, zmiany_code_cli), ({"model": "x"}, {"code-cli:flaga:--verbose": True}))

    def test_start_przechodzi_zmiane(self) -> None:
        pola = ck.pola_code_cli_miejsca(self.s, {"projekt": "danaco-official", "uklad": "nowy", "pliki": self.pliki})
        zmiany = {p["pole"]: p["start"] for p in pola if p["start"] is not None and p["edytowalne"]}
        self.assertGreaterEqual(len(zmiany), 5)
        nowe, _ = cz.zastosuj_code_cli(self.pliki, zmiany, self.s)
        # Narzędzie z decyzją `ustawia_silnik` (EndConversation) nie wchodzi do listy domyślnej, którą zapis tworzy, gdy pliku z listą nie było.
        self.assertEqual(nowe["narzedzia.json"], {"wbudowane": ["Bash", "Read"]})
        self.assertEqual(nowe["zmienne.json"], {"ustaw": {"DISABLE_TELEMETRY": "1"}})


class TestPolUkladowIZrodel(PodstawaCodeCli):
    def test_pola_ukladow_sa_rozdzielone(self) -> None:
        nowe, dawne = set(ck.pola_ukladu("nowy")), set(ck.pola_ukladu("dawny"))
        self.assertIn("limity.tury", nowe)
        self.assertNotIn("limity.kroki", nowe)
        self.assertIn("limity.kroki", dawne)
        self.assertNotIn("limity.tury", dawne)
        self.assertIn("nazwa", nowe & dawne)

    def test_pole_dawnego_ukladu_jest_odrzucone_w_nowym(self) -> None:
        katalog = ck.zbuduj(self.u)
        with self.assertRaises(BladAkcji) as kontekst:
            cz.zastosuj_pola({"nazwa": "x"}, {"limity.kroki": 5}, katalog["pola"], katalog["opcje"]["modele"], "nowy")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        nowe, _ = cz.zastosuj_pola({"nazwa": "x"}, {"limity.tury": 5}, katalog["pola"], katalog["opcje"]["modele"], "nowy")
        self.assertEqual(nowe["limity"], {"tury": 5})

    def test_pole_uruchomienie_wycofane(self) -> None:
        """17.10.2026: pole `uruchomienie` usunięte z miejsc i z walidatora składania."""
        self.assertNotIn("uruchomienie", [p["pole"] for p in ck.zbuduj(self.u)["pola"]])

    def test_pozycja_wyliczana_wskazuje_pole_zrodlowe(self) -> None:
        self.zapisz_katalog([
            poz("pole_miejsca:limity", "profile.json", "limity", "json"),
            poz("flaga:--max-turns", "profile.json", "limity.tury", "liczba", wyliczana=True, **ZABLOKOWANA),
        ])
        pola = {o["id"]: o for o in self.code_cli()["pola"]}
        wyliczana = pola["flaga:--max-turns"]
        self.assertEqual((wyliczana["zrodlo_id"], wyliczana["zrodlo_nazwa"]), ("pole_miejsca:limity", "limity"))
        self.assertIn("„limity”", wyliczana["powod"])

    def test_zasady_serwera_maja_te_same_blokady_co_miejsce(self) -> None:
        self.zapisz_katalog()
        code_cli = self.code_cli()
        cz.sprawdz_polityke_serwera({"env": {"DISABLE_TELEMETRY": "1"}, "hooks": {}}, code_cli)
        for ustawienia in ({"env": {"ANTHROPIC_API_KEY": "x"}}, {"env": {"CLAUDE_CODE_EXTRA_BODY": json.dumps({"system": "x"})}}):
            with self.subTest(ustawienia=ustawienia), self.assertRaises(BladAkcji) as kontekst:
                cz.sprawdz_polityke_serwera(ustawienia, code_cli)
            self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        cz.sprawdz_polityke_serwera({"env": {"ANTHROPIC_API_KEY": "x"}}, code_cli, {"env": {"ANTHROPIC_API_KEY": "x"}})
        with self.assertRaises(BladAkcji):
            cz.sprawdz_polityke_serwera({}, None)


class TestListWyboruSkilli(PodstawaCodeCli):
    """Pozycje `skille` i `polecenia` są listami wyboru z katalogu `skills/`, a nie surowym JSON."""

    def setUp(self) -> None:
        super().setUp()
        skille = self.repozytorium / "skills"
        for nazwa, naglowek in (
            ("standard-a", 'description: "Wiedza A. Dalszy opis."'),
            ("standard-b", 'description: "Wiedza B."'),
            ("praca-on", 'description: "[Praca] Włącza pracę ciągłą. Reszta."\ndisable-model-invocation: true'),
            ("praca-off", 'description: "[Praca] Wyłącza."\ndisable-model-invocation: true'),
            ("reczne-polecenie", 'description: "Wpisane na liście poleceń miejsca."'),
        ):
            (skille / nazwa).mkdir(parents=True)
            (skille / nazwa / "SKILL.md").write_text(f"---\nname: {nazwa}\n{naglowek}\n---\n\n# {nazwa}\n", encoding="utf-8")
        (skille / "shared").mkdir()
        (skille / "bez-pliku").mkdir()
        self.zapisz_katalog([
            poz("pole_profilu:skille", "skille.json", "skille", "json"),
            poz("pole_profilu:polecenia", "skille.json", "polecenia", "json"),
            poz("pole_profilu:bez_skilli", "skille.json", "bez_skilli", "json"),
        ])

    def test_listy_wyboru_z_katalogu_skilli_i_list_polecen_miejsc(self) -> None:
        katalog = ck.skille_katalogu(self.repozytorium, ["reczne-polecenie", "nie-ma-katalogu"])
        self.assertEqual([o["wartosc"] for o in katalog["skille"]], ["standard-a", "standard-b"])
        self.assertEqual([o["wartosc"] for o in katalog["polecenia"]], ["praca-off", "praca-on", "reczne-polecenie"])
        self.assertEqual(katalog["skille"][0]["opis"], "Wiedza A")
        pola = {o["id"]: o for o in self.code_cli()["pola"]}
        # Bez miejsc w rejestrze nazwa „reczne-polecenie” (skill bez nagłówka polecenia) jest zwykłym skillem wiedzy.
        self.assertEqual([o["wartosc"] for o in pola["pole_profilu:skille"]["opcje"]], ["reczne-polecenie", "standard-a", "standard-b"])
        self.assertEqual(pola["pole_profilu:skille"]["lista_wyboru"], "skille")
        self.assertEqual([o["wartosc"] for o in pola["pole_profilu:polecenia"]["opcje"]], ["praca-off", "praca-on"])
        self.assertTrue(pola["pole_profilu:polecenia"]["edytowalne"])
        self.assertNotIn("lista_wyboru", pola["pole_profilu:bez_skilli"], "zakres tylko skille i polecenia")

    def test_lista_polecen_z_miejsc_trafia_do_katalogu_panelu(self) -> None:
        miejsce = self.repozytorium / "danaco-diagnostic-config" / "probne"
        zapisz_json(miejsce / "profile.json", {"nazwa": "Próbne"})
        zapisz_json(miejsce / "skille.json", {"skille": ["standard-a"], "polecenia": ["reczne-polecenie"]})
        pola = {o["id"]: o for o in self.code_cli()["pola"]}
        self.assertEqual([o["wartosc"] for o in pola["pole_profilu:polecenia"]["opcje"]], ["praca-off", "praca-on", "reczne-polecenie"])

    def test_zapis_listy_wybranych_nazw_zachowuje_kolejnosc_i_odrzuca_obce(self) -> None:
        s = self.code_cli()
        nowe, roznice = cz.zastosuj_code_cli(pliki_puste(), {"code-cli:pole_profilu:skille": ["standard-b", "standard-a"]}, s)
        self.assertEqual(nowe["skille.json"], {"skille": ["standard-b", "standard-a"]})
        self.assertEqual(roznice[0]["jest"], ["standard-b", "standard-a"])
        for zla in (["standard-a", "standard-a"], ["praca-on"], ["nie-ma"], "standard-a", [5], '["standard-a"]x'):
            with self.subTest(zla=str(zla)), self.assertRaises(BladAkcji) as kontekst:
                cz.zastosuj_code_cli(pliki_puste(), {"code-cli:pole_profilu:skille": zla}, s)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        tekst_json, _ = cz.zastosuj_code_cli(pliki_puste(), {"code-cli:pole_profilu:polecenia": '["praca-on"]'}, s)
        self.assertEqual(tekst_json["skille.json"], {"polecenia": ["praca-on"]})
        puste, _ = cz.zastosuj_code_cli({"skille.json": {"polecenia": ["praca-on"]}, **{k: {} for k in ck.PLIKI_MIEJSCA if k != "skille.json"}}, {"code-cli:pole_profilu:polecenia": None}, s)
        self.assertEqual(puste["skille.json"], {})

    def test_pusty_katalog_skilli_blokuje_pozycje_z_powodem(self) -> None:
        for katalog in (self.repozytorium / "skills").iterdir():
            if (katalog / "SKILL.md").is_file() and "praca" in katalog.name:
                (katalog / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
        pola = {o["id"]: o for o in self.code_cli()["pola"]}
        self.assertEqual(len(pola["pole_profilu:polecenia"]["opcje"]) if "opcje" in pola["pole_profilu:polecenia"] else 0, 0)
        self.assertFalse(pola["pole_profilu:polecenia"]["edytowalne"])
        self.assertIn("Lista wyboru tej pozycji jest pusta", pola["pole_profilu:polecenia"]["powod"])


@unittest.skipUnless(ck.plik_katalogu_code_cli(PRAWDZIWE_REPOZYTORIUM).is_file(), "brak katalogu Code CLI na tym serwerze")
class TestPrawdziwegoKatalogu(unittest.TestCase):
    def test_wszystkie_pozycje_czytelne_i_kazda_edytowalna_da_sie_usunac(self) -> None:
        code_cli = ck.opis_code_cli(PRAWDZIWE_REPOZYTORIUM)
        self.assertTrue(code_cli["dostepny"], code_cli["powod"])
        self.assertEqual(code_cli["pominiete"], 0)
        self.assertGreater(len(code_cli["pola"]), 1000)
        pliki = pliki_puste()
        for opis in code_cli["pola"]:
            if opis["edytowalne"]:
                with self.subTest(pozycja=opis["id"]):
                    self.assertEqual(cz.zastosuj_code_cli(pliki, {opis["pole"]: None}, code_cli), (pliki, []))
        for projekt in ("danaco-official", "lynx"):
            pola = ck.pola_code_cli_miejsca(code_cli, {"projekt": projekt, "uklad": "nowy", "pliki": pliki})
            for opis in pola:
                if opis["start"] is not None and opis["edytowalne"]:
                    with self.subTest(projekt=projekt, pozycja=opis["id"]):
                        cz.zastosuj_code_cli(pliki, {opis["pole"]: opis["start"]}, code_cli)
