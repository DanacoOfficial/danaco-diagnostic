"""Edytor reguł hooków: schemat, cele nieblokowalne, różnice, próby na atrapie programu reguł, hasło dla straży krytycznych, wyłącznik awaryjny i autowyłączenie."""

import copy
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import akcje as modul_akcji
from danaco_diagnostic import akcje_zarzadzania, config_akcje, config_hooks, config_hooks_akcje, config_zakres, hook_engine, skladanie_interfejsu, strona
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import HASLO_PROBNE as HASLO
from .pomoce.atrapa_regul import AtrapaRegul
from .test_akcje import PodstawaAkcji

REGULA = {
    "id": "editor-trial", "name": "Próba edytora", "label": "{tool}: reguła próbna zablokowała „{command}”", "event": "PreToolUse", "tool": "Bash",
    "pattern": {"type": "program", "values": ["danaco-test-regula"]}, "release": [{"type": "command", "command": "/blokada-web-on"}],
    "conditions": {"join": "and", "rows": [{"field": "agent", "operator": "equals", "value": "main"}]}, "scope": {"servers": ["danaco-server", "danaco-nexus"], "agents": "all"},
    "action": {"type": "block", "timeout_s": 5}, "state": "enabled", "order": 90, "criticality": "normal",
}
MANAGED = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "/usr/local/sbin/danaco-work-hook narzedzie", "timeout": 15}]}],
                      "Stop": [{"matcher": "", "hooks": [{"type": "command", "command": "/usr/local/sbin/danaco-work-hook stop", "timeout": 15}]}]}}


def regula(**zmiany):
    wynik = copy.deepcopy(REGULA)
    wynik.update(zmiany)
    return wynik


def dokument(*reguly):
    return {"format": 1, "rules": list(reguly)}


class Podstawa(unittest.TestCase):
    """Repozytorium konfiguracji w katalogu tymczasowym, atrapa programu reguł i katalog stanu wykonania."""

    def setUp(self) -> None:
        self._katalog = tempfile.TemporaryDirectory()
        self.addCleanup(self._katalog.cleanup)
        self.korzen = Path(self._katalog.name) / "config"
        self.stan = Path(self._katalog.name) / "stan"
        self.stan.mkdir()
        (self.korzen / config_hooks.KATALOG_HOOKOW).mkdir(parents=True)
        zarzadzane = self.korzen / "danaco-code-cli-config/managed/danaco-server/managed-settings.json"
        zarzadzane.parent.mkdir(parents=True)
        zarzadzane.write_text(json.dumps(MANAGED), encoding="utf-8")
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), serwer="danaco-server")
        self.adapter = AtrapaRegul()
        for zalozenie in (mock.patch.object(config_zakres, "wersja_plikow", return_value="baza-1"), mock.patch.object(config_hooks, "KATALOG_STANU", self.stan),
                          mock.patch.object(config_hooks, "adapter_cli", lambda k, u: self.adapter)):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def zapisz_reguly(self, *reguly) -> None:
        (self.korzen / config_hooks.PLIK_REGUL).write_text(json.dumps(dokument(*reguly)), encoding="utf-8")

    def ocena(self, **zadanie):
        return config_hooks.ocen(None, self.u, {"baza": "baza-1", **zadanie})

    def komunikaty(self, ocena) -> str:
        return " | ".join(b["message"] for b in ocena["bledy"])


class SchematRegul(Podstawa):
    def blad(self, wartosc, przedrostek: str | None = None) -> list[dict[str, str]]:
        schemat = config_hooks.schemat(self.u)
        bledy = config_hooks.sprawdz_schemat(wartosc, schemat, schemat)
        return [b for b in bledy if przedrostek is None or b["path"].startswith(przedrostek)]

    def test_poprawna_regula_z_planu_przechodzi(self) -> None:
        self.assertEqual(self.blad(dokument(REGULA)), [])

    def test_lista_zdarzen_pochodzi_z_pliku_albo_z_rezerwy(self) -> None:
        self.assertEqual([e["nazwa"] for e in config_hooks.zdarzenia(self.u)], list(config_hooks.ZDARZENIA_REZERWOWE))
        self.assertEqual(len(config_hooks.zdarzenia(self.u)), 33)
        plik = self.korzen / config_hooks.PLIK_ZDARZEN
        plik.parent.mkdir(parents=True)
        plik.write_text("zdarzenie\tkiedy\tmatcher\tblokuje_exit2\nPreToolUse\tx\ty\ttak (blokuje)\nInnyHook\tx\ty\tnie\n", encoding="utf-8")
        self.assertEqual(config_hooks.zdarzenia(self.u), [{"nazwa": "PreToolUse", "blokuje": True}, {"nazwa": "InnyHook", "blokuje": False}])
        self.assertEqual(config_hooks.schemat(self.u)["$defs"]["event"]["enum"], ["PreToolUse", "InnyHook"])
        self.assertTrue(self.blad(dokument(regula(event="Stop"))))

    def test_odrzuca_bledy_pol(self) -> None:
        przypadki = {
            "brak pola": {k: v for k, v in REGULA.items() if k != "label"},
            "nieznane pole": regula(sekret="x"),
            "zły identyfikator": regula(id="Zle_Id"),
            "za długa nazwa": regula(name="x" * 81),
            "nieznane zdarzenie": regula(event="NieMaTakiego"),
            "kolejność 0": regula(order=0),
            "kolejność logiczna": regula(order=True),
            "zły stan": regula(state="wlaczona"),
            "zwolnienie bez polecenia": regula(release=[{"type": "command"}]),
            "zwolnienie nieznany typ": regula(release=[{"type": "inne"}]),
            "run bez polecenia": regula(action={"type": "run"}),
            "polecenie spoza sbin": regula(action={"type": "run", "command": "/bin/sh"}),
            "kontekst bez tekstu": regula(action={"type": "add_context"}),
            "limit czasu 61": regula(action={"type": "block", "timeout_s": 61}),
            "pole warunku": regula(conditions={"join": "and", "rows": [{"field": "cos", "operator": "equals", "value": "x"}]}),
            "operator": regula(conditions={"rows": [{"field": "agent", "operator": "podobne", "value": "x"}]}),
            "serwer": regula(scope={"servers": ["inny"]}),
            "miejsce": regula(scope={"places": ["bez-ukosnika"]}),
        }
        for opis, zla in przypadki.items():
            with self.subTest(opis):
                self.assertTrue(self.blad(dokument(zla)), opis)

    def test_dokument_wymaga_formatu_1_i_listy_regul(self) -> None:
        self.assertTrue(self.blad({"format": 2, "rules": []}))
        self.assertTrue(self.blad({"format": 1}))
        self.assertTrue(self.blad({"format": 1, "rules": "x"}))
        self.assertTrue(self.blad({"format": 1, "rules": [], "dodatek": 1}))
        self.assertTrue(self.blad({"format": 1, "rules": [REGULA] * 201}))

    def test_sciezka_bledu_wskazuje_regule_i_pole(self) -> None:
        bledy = self.blad(dokument(REGULA, regula(id="druga", state="zly")))
        self.assertEqual([b["path"] for b in bledy], ["rules[1].state"])

    def test_wartosc_warunku_moze_byc_tekstem_liczba_logiczna_lub_lista(self) -> None:
        for wartosc in ("x", 3, True, ["a", "b"]):
            self.assertEqual(self.blad(dokument(regula(conditions={"rows": [{"field": "hour", "operator": "equals", "value": wartosc}]}))), [], wartosc)
        self.assertTrue(self.blad(dokument(regula(conditions={"rows": [{"field": "hour", "operator": "equals", "value": None}]}))))
        self.assertTrue(self.blad(dokument(regula(conditions={"rows": [{"field": "hour", "operator": "equals", "value": "x" * 301}]}))))

    def test_zgodnosc_z_biblioteka_jsonschema_gdy_jest(self) -> None:
        try:
            import jsonschema
        except ImportError:
            self.skipTest("brak biblioteki jsonschema")
        schemat = config_hooks.schemat(self.u)
        przypadki = [dokument(REGULA), dokument(regula(order=0)), dokument(regula(action={"type": "run"})), dokument(regula(release=[{"type": "inne"}])),
                     dokument(regula(event="Nie")), {"format": 2, "rules": []}, dokument(regula(sekret=1)), dokument(regula(conditions={"rows": [{"field": "hour", "operator": "equals", "value": None}]}))]
        for p in przypadki:
            with self.subTest(p):
                self.assertEqual(not config_hooks.sprawdz_schemat(p, schemat, schemat), jsonschema.Draft202012Validator(schemat).is_valid(p))

    def test_kopia_schematu_w_repozytorium_panelu_jest_zrodlem_gdy_brak_pliku_w_danaco_config(self) -> None:
        self.assertFalse((self.korzen / config_hooks.PLIK_SCHEMATU).exists())
        self.assertEqual(config_hooks.schemat(self.u)["$id"], "https://danaco-group.pl/schemas/hook-rules-1.json")
        wlasny = self.korzen / config_hooks.PLIK_SCHEMATU
        wlasny.write_text(json.dumps({"$id": "wlasny", "$defs": {"event": {}}}), encoding="utf-8")
        self.assertEqual(config_hooks.schemat(self.u)["$id"], "wlasny")


class WalidacjaPanelu(Podstawa):
    def test_powtorzony_identyfikator(self) -> None:
        o = self.ocena(rules=[REGULA, regula(name="inna")])
        self.assertIn("powtarza się", self.komunikaty(o))

    def test_macierz_akcji_dla_zdarzenia(self) -> None:
        for zdarzenie, akcja, ok in (("UserPromptSubmit", "block", False), ("UserPromptSubmit", "ask", False), ("UserPromptSubmit", "add_context", True), ("PreToolUse", "ask", True),
                                     ("Stop", "ask", False), ("Stop", "block", True), ("PostToolUse", "block", True), ("SessionStart", "block", False)):
            with self.subTest((zdarzenie, akcja)):
                reguly = regula(event=zdarzenie, tool=None, pattern={"type": "regex_text", "regex": "tylko-cos-unikalnego"}, action={"type": akcja, "text": "x", "timeout_s": 5})
                self.assertEqual(not self.ocena(rules=[reguly])["bledy"], ok, self.komunikaty(self.ocena(rules=[reguly])))

    def test_nieznana_zmienna_w_etykiecie(self) -> None:
        self.assertIn("{nieznana}", self.komunikaty(self.ocena(rules=[regula(label="x {nieznana}")])))
        self.assertEqual(self.ocena(rules=[regula(label="{tool} {path} {command} {rule} {account}")])["bledy"], [])

    def test_limit_czasu_akcji_nie_przekracza_limitu_hooka_minus_3_s(self) -> None:
        self.assertEqual(self.ocena(rules=[regula(action={"type": "block", "timeout_s": 12})])["bledy"], [])
        o = self.ocena(rules=[regula(action={"type": "block", "timeout_s": 13})])
        self.assertIn("przekracza limit hooka", self.komunikaty(o))

    def test_rejestracje_czytaja_dotychczasowa_nazwe_programu_hooka(self) -> None:
        """Polityka na serwerach ma dziś `danaco-praca-hook`, a planowana nazwa to `danaco-work-hook`: oba brzmienia rejestrują zdarzenia (D-25)."""
        plik = self.korzen / "danaco-code-cli-config/managed/danaco-server/managed-settings.json"
        plik.write_text(json.dumps(MANAGED).replace("danaco-work-hook", "danaco-praca-hook"), encoding="utf-8")
        self.assertEqual(config_hooks.rejestracje(self.u), {"PreToolUse": 15, "Stop": 15})
        o = self.ocena(rules=[REGULA])
        self.assertEqual((o["ostrzezenia"], o["potrzeby"]), ([], {"events": {}}))
        plik.write_text(json.dumps(MANAGED).replace("danaco-work-hook", "inny-hook"), encoding="utf-8")
        self.assertEqual(config_hooks.rejestracje(self.u), {})
        self.assertTrue(any("nie jest zarejestrowane" in w for w in self.ocena(rules=[REGULA])["ostrzezenia"]))

    def test_zdarzenie_niezarejestrowane_daje_ostrzezenie_i_plik_potrzeb(self) -> None:
        o = self.ocena(rules=[regula(event="PostToolUse", action={"type": "log", "timeout_s": 9})])
        self.assertEqual(o["bledy"], [])
        self.assertTrue(any("PostToolUse" in w for w in o["ostrzezenia"]))
        self.assertEqual(o["potrzeby"], {"events": {"PostToolUse": {"mode": "reguly", "min_timeout_s": 12}}})

    def test_plik_potrzeb_pomija_wylaczone_i_zarejestrowane(self) -> None:
        reguly = [regula(), regula(id="a", event="PostToolUse", state="disabled"), regula(id="b", event="SubagentStop", state="log_only", action={"type": "notify"})]
        self.assertEqual(config_hooks.potrzeby(dokument(*reguly), {"PreToolUse": 15}), {"events": {"SubagentStop": {"mode": "reguly", "min_timeout_s": 10}}})

    def test_program_regul_dodaje_swoje_bledy_i_ostrzezenia(self) -> None:
        self.adapter.bledy_walidacji = [{"rule": "editor-trial", "path": "rules[0].pattern", "message": "Wyrażenie jest zbyt kosztowne."}]
        self.adapter.ostrzezenia = ["Uwaga programu reguł."]
        o = self.ocena(rules=[REGULA])
        self.assertEqual(self.komunikaty(o), "Wyrażenie jest zbyt kosztowne.")
        self.assertIn("Uwaga programu reguł.", o["ostrzezenia"])
        self.assertEqual(self.adapter.wywolania[0][0], "validate")

    def test_brak_programu_regul_nie_blokuje_podgladu_ale_blokuje_zapis(self) -> None:
        self.adapter.nie_dziala = True
        o = self.ocena(rules=[REGULA])
        self.assertFalse(o["engine"]["dostepny"])
        self.assertEqual(o["bledy"], [])
        with self.assertRaises(BladAkcji) as k:
            config_hooks.zbuduj_zmiane(None, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertEqual(k.exception.kod, "walidator-niedostepny")

    def test_zla_baza_to_cel_zmienil_sie(self) -> None:
        with self.assertRaises(BladAkcji) as k:
            config_hooks.ocen(None, self.u, {"baza": "stara", "rules": [REGULA]})
        self.assertEqual(k.exception.kod, "cel-zmienil-sie")

    def test_zle_zadanie(self) -> None:
        for zadanie in ({}, {"rules": "x"}, {"rules": [1]}, {"rules": [REGULA] * 201}, {"operations": "x"}, {"operations": [{"op": "delete", "id": "nie-ma"}]}):
            with self.subTest(zadanie), self.assertRaises(BladAkcji) as k:
                config_hooks.ocen(None, self.u, {"baza": "baza-1", **zadanie})
            self.assertEqual(k.exception.kod, "zle-zadanie")


class NieblokowalneCele(Podstawa):
    def blokada(self, **zmiany) -> dict:
        return self.ocena(rules=[regula(**zmiany)])

    def test_wzorzec_wymieniajacy_cel_chroniony_jest_odrzucony(self) -> None:
        for wartosci in (["danaco-diagnostic-wydanie"], ["danaco-config-deploy"], ["danaco-code-cli"], ["danaco-managed-deploy"], ["danaco-haslo"], ["/usr/local/sbin/x", "danaco-diagnostic"]):
            with self.subTest(wartosci):
                self.assertIn("nieblokowalny", self.komunikaty(self.blokada(pattern={"type": "program", "values": wartosci})))

    def test_sciezka_pliku_regul_i_adres_panelu(self) -> None:
        for typ, wartosc in (("target_path", "**/hook-rules.json"), ("target_path", "/danaco-server/danaco-cache/system/hook-rules/*"), ("regex_text", "127.0.0.1:9180"), ("regex_text", "/haslo")):
            with self.subTest(wartosc):
                wzorzec = {"type": typ, "values": [wartosc]} if typ == "target_path" else {"type": typ, "regex": wartosc}
                self.assertIn("nieblokowalny", self.komunikaty(self.blokada(pattern=wzorzec)), wartosc)

    def test_blokada_bez_zawezenia_obejmuje_chronione_cele(self) -> None:
        bez_wzorca = {k: v for k, v in REGULA.items() if k not in ("pattern", "tool")}
        szeroka_regex = regula(pattern={"type": "regex_text", "regex": ".*"})
        for opis, zla in (("bez narzędzia i wzorca", bez_wzorca), ("regex .*", szeroka_regex)):
            with self.subTest(opis):
                self.assertIn("celów nieblokowalnych", self.komunikaty(self.ocena(rules=[zla])))

    def test_zawezona_regula_przechodzi(self) -> None:
        self.assertEqual(self.ocena(rules=[REGULA])["bledy"], [])
        curl = regula(pattern={"type": "program", "values": ["curl", "wget"]})
        self.assertEqual(self.ocena(rules=[curl])["bledy"], [])
        edycja = regula(tool="Edit|Write", pattern={"type": "target_path", "values": ["/etc/**"]})
        self.assertEqual(self.ocena(rules=[edycja])["bledy"], [])

    def test_akcje_nieblokujace_moga_dotyczyc_chronionych_celow(self) -> None:
        for akcja in ({"type": "log"}, {"type": "notify"}, {"type": "add_context", "text": "x"}):
            with self.subTest(akcja):
                self.assertEqual(self.blokada(pattern={"type": "program", "values": ["danaco-diagnostic-wydanie"]}, action=akcja)["bledy"], [])

    def test_ask_tez_podlega_liscie(self) -> None:
        self.assertTrue(self.blokada(pattern={"type": "program", "values": ["danaco-code-cli"]}, action={"type": "ask"})["bledy"])

    def test_dwanascie_zdarzen_syntetycznych(self) -> None:
        self.assertEqual(len(config_hooks.ZDARZENIA_CHRONIONE), 12)
        self.assertIn("/haslo", {z.get("prompt") for z in config_hooks.ZDARZENIA_CHRONIONE})

    def test_prompt_haslo_nie_moze_byc_blokowany_przez_macierz_akcji(self) -> None:
        o = self.ocena(rules=[regula(event="UserPromptSubmit", tool=None, pattern={"type": "regex_text", "regex": "^/haslo"})])
        self.assertIn("nie jest dozwolona dla zdarzenia UserPromptSubmit", self.komunikaty(o))


class RoznicePodgladZapis(Podstawa):
    def test_nowa_regula_daje_roznice_i_dwa_pliki(self) -> None:
        zm = config_hooks.zbuduj_zmiane(None, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertEqual(zm.rodzaj, "hook-rules")
        self.assertEqual(sorted(zm.pliki), sorted([config_hooks.PLIK_REGUL, config_hooks.PLIK_POTRZEB]))
        self.assertEqual(json.loads(zm.pliki[config_hooks.PLIK_REGUL]), dokument(REGULA))
        self.assertEqual(json.loads(zm.pliki[config_hooks.PLIK_POTRZEB]), {"events": {}})
        self.assertEqual(zm.roznice[0]["etykieta"], "Nowa reguła editor-trial")
        self.assertEqual(zm.miejsca, [])
        self.assertEqual(zm.ryzyko["poziom"], "srednie")
        for sciezka in zm.pliki:
            config_zakres.sprawdz_sciezke("hook-rules", sciezka)

    def test_zmiana_pola_i_usuniecie(self) -> None:
        self.zapisz_reguly(REGULA, regula(id="druga", name="Druga"))
        zm = config_hooks.zbuduj_zmiane(None, self.u, {"baza": "baza-1", "rules": [regula(state="log_only")]})
        etykiety = {r["etykieta"]: (r["bylo"], r["jest"]) for r in zm.roznice}
        self.assertEqual(etykiety["Próba edytora: state"], ("enabled", "log_only"))
        self.assertEqual(etykiety["Usunięta reguła druga"][1], None)

    def test_operacje_zmieniaja_tylko_wskazane_reguly(self) -> None:
        self.zapisz_reguly(REGULA, regula(id="druga", name="Druga"))
        o = self.ocena(operations=[{"op": "state", "id": "druga", "state": "disabled"}, {"op": "upsert", "rule": regula(id="trzecia")}, {"op": "delete", "id": "editor-trial"}])
        self.assertEqual([r["id"] for r in o["dokument"]["rules"]], ["druga", "trzecia"])
        self.assertEqual(o["dokument"]["rules"][0]["state"], "disabled")

    def test_bez_zmian_nie_ma_plikow(self) -> None:
        self.zapisz_reguly(REGULA)
        (self.korzen / config_hooks.PLIK_REGUL).write_text(config_zakres.serializuj(dokument(REGULA)), encoding="utf-8")
        (self.korzen / config_hooks.PLIK_POTRZEB).write_text(config_zakres.serializuj({"events": {}}), encoding="utf-8")
        zm = config_hooks.zbuduj_zmiane(None, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertEqual(zm.pliki, {})
        self.assertEqual(zm.roznice, [])

    def test_roznice_tekstowe_pokazuja_dodane_i_usuniete_wiersze(self) -> None:
        (self.korzen / config_hooks.PLIK_REGUL).write_text(config_zakres.serializuj(dokument(REGULA)), encoding="utf-8")
        o = self.ocena(rules=[regula(state="log_only")])
        tekst = o["diff"]["hook-rules.json"]
        self.assertIn('-      "state": "enabled"', tekst)
        self.assertIn('+      "state": "log_only"', tekst)
        self.assertTrue(tekst.startswith("--- a/hook-rules.json"))
        self.assertEqual(config_hooks.roznice_tekstu("a\n", "a\n", "x"), "")

    def test_ryzyko(self) -> None:
        self.assertEqual(config_hooks.ryzyko(regula(action={"type": "log"})), "niskie")
        self.assertEqual(config_hooks.ryzyko(REGULA), "srednie")
        self.assertEqual(config_hooks.ryzyko(regula(tool=None)), "wysokie")
        self.assertEqual(config_hooks.ryzyko(regula(criticality="guard", action={"type": "log"})), "wysokie")
        o = self.ocena(rules=[regula(pattern={"type": "program", "values": ["curl"]}, criticality="guard")])
        self.assertEqual(o["ryzyko"]["poziom"], "wysokie")

    def test_usuniecie_reguly_blokujacej_to_ryzyko_co_najmniej_srednie(self) -> None:
        """Usunięcie `block`/`ask` zdejmuje ochronę, więc nie może uchodzić za zmianę „niskiego” ryzyka; usunięcie reguły tylko piszącej w dzienniku zostaje niskie."""
        self.zapisz_reguly(REGULA, regula(id="dziennik", action={"type": "log"}), regula(id="szeroka", tool=None, pattern={"type": "program", "values": ["curl"]}))
        o = self.ocena(operations=[{"op": "delete", "id": "editor-trial"}])
        self.assertEqual((o["ryzyko"]["poziom"], o["usuniete"], o["zmienione"]), ("srednie", ["editor-trial"], []))
        self.assertIn("usunięcie reguły", o["ryzyko"]["powod"])
        self.assertEqual(self.ocena(operations=[{"op": "delete", "id": "dziennik"}])["ryzyko"]["poziom"], "niskie")
        o = self.ocena(operations=[{"op": "delete", "id": "szeroka"}])
        self.assertEqual(o["ryzyko"]["poziom"], "wysokie")
        self.assertIn("bez zawężenia", o["ryzyko"]["powod"])
        o = self.ocena(operations=[{"op": "delete", "id": "editor-trial"}, {"op": "upsert", "rule": regula(id="nowa", action={"type": "ask", "timeout_s": 5})}])
        self.assertEqual((o["ryzyko"]["poziom"], o["ryzyko"]["powod"]), ("srednie", config_hooks.POWODY_RYZYKA["srednie"]))

    def test_normalizacja_kolejnosci_kluczy(self) -> None:
        przetasowana = dict(reversed(list(REGULA.items())))
        self.assertEqual(list(config_hooks.znormalizuj_regule(przetasowana)), [k for k in config_hooks.KOLEJNOSC_KLUCZY if k in REGULA])

    def test_bledy_blokuja_podglad_z_komunikatem(self) -> None:
        with self.assertRaises(BladAkcji) as k:
            config_hooks.zbuduj_zmiane(None, self.u, {"baza": "baza-1", "rules": [regula(state="zly")]})
        self.assertEqual(k.exception.kod, "walidacja-nieudana")
        self.assertIn("Wartość spoza dozwolonej listy", k.exception.komunikat)

    def test_odczyt_hookow(self) -> None:
        self.zapisz_reguly(REGULA)
        dane = config_hooks.wczytaj_hooki(self.u)
        self.assertEqual(dane["baza"], "baza-1")
        self.assertEqual(dane["dokument"], dokument(REGULA))
        rejestracje = {z["nazwa"]: z["zarejestrowane"] for z in dane["zdarzenia"]}
        self.assertTrue(rejestracje["PreToolUse"] and rejestracje["Stop"])
        self.assertFalse(rejestracje["PostToolUse"])
        self.assertEqual(dane["ryzyko"], {"editor-trial": "srednie"})
        self.assertFalse(dane["engine"]["dostepny"])
        self.assertEqual(len(dane["stale"]), 5)
        self.assertEqual(dane["stan"]["kill_switch"], {"active": False, "since": None, "by": None})

    def test_uszkodzony_plik_regul_to_odmowa(self) -> None:
        (self.korzen / config_hooks.PLIK_REGUL).write_text("{nie json", encoding="utf-8")
        with self.assertRaises(BladAkcji):
            config_hooks.wczytaj_hooki(self.u)

    def test_zasieg_liczy_miejsca_na_serwerach(self) -> None:
        miejsca = {"a/b": {"profile.json": {"serwery": ["danaco-nexus"]}}, "a/c": {"profile.json": {}}}
        with mock.patch.object(config_zakres, "miejsca_nowego_ukladu", return_value=miejsca):
            self.assertEqual(config_hooks.zasieg(self.u)["serwery"], {"danaco-server": 1, "danaco-nexus": 2})


class ProbyNaAtrapie(Podstawa):
    ZDARZENIE = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-test-regula --wersja"}}

    def test_proba_reguly_z_formularza_dopasowuje_i_renderuje_etykiete(self) -> None:
        wynik = config_hooks.proba(None, self.u, {"rule": REGULA, "event": self.ZDARZENIE})
        self.assertTrue(wynik["matches"])
        self.assertEqual(wynik["decision"], "deny")
        self.assertEqual(wynik["label"], "Bash: reguła próbna zablokowała „danaco-test-regula --wersja”")
        self.assertEqual(wynik["uncertain"], ["release", "conditions", "scope"])
        self.assertEqual(self.adapter.wywolania[-1][1]["rule"]["id"], "editor-trial")

    def test_proba_nie_dopasowuje_innego_polecenia_ani_narzedzia(self) -> None:
        inne = {**self.ZDARZENIE, "tool_input": {"command": "ls"}}
        self.assertFalse(config_hooks.proba(None, self.u, {"rule": REGULA, "event": inne})["matches"])
        self.assertFalse(config_hooks.proba(None, self.u, {"rule": REGULA, "event": {**self.ZDARZENIE, "tool_name": "Edit"}})["matches"])

    def test_tryb_tylko_dziennik_nie_zwraca_decyzji(self) -> None:
        wynik = config_hooks.proba(None, self.u, {"rule": regula(state="log_only"), "event": self.ZDARZENIE})
        self.assertTrue(wynik["matches"])
        self.assertEqual(wynik["decision"], "none")

    def test_proba_zapisanej_reguly_po_identyfikatorze(self) -> None:
        self.zapisz_reguly(REGULA)
        self.assertTrue(config_hooks.proba(None, self.u, {"rule_id": "editor-trial", "event": self.ZDARZENIE})["matches"])
        with self.assertRaises(BladAkcji):
            config_hooks.proba(None, self.u, {"rule_id": "nie-ma", "event": self.ZDARZENIE})

    def test_zle_zdarzenie_lub_regula(self) -> None:
        for zadanie in ({"rule": REGULA, "event": {"hook_event_name": "Nie"}}, {"rule": REGULA, "event": "x"}, {"rule": REGULA, "event": {"hook_event_name": "PreToolUse", "agent": "inny"}},
                        {"rule": REGULA, "event": {"hook_event_name": "PreToolUse", "tool_input": "x"}}, {"event": self.ZDARZENIE}, {"rule": "x", "event": self.ZDARZENIE}):
            with self.subTest(zadanie), self.assertRaises(BladAkcji):
                config_hooks.proba(None, self.u, zadanie)

    def test_regula_niezgodna_ze_schematem_nie_idzie_do_programu_regul(self) -> None:
        with self.assertRaises(BladAkcji) as k:
            config_hooks.proba(None, self.u, {"rule": regula(state="zly"), "event": self.ZDARZENIE})
        self.assertEqual(k.exception.kod, "walidacja-nieudana")
        self.assertEqual(self.adapter.wywolania, [])

    def test_proba_24h_start_i_wynik_z_redakcja_sekretow(self) -> None:
        identyfikator = config_hooks.proba_24h(None, self.u, {"rule": REGULA})["id"]
        self.assertEqual(self.adapter.proby_24h[0]["id"], "editor-trial")
        self.adapter.wyniki_24h[identyfikator]["items"] = [{"time": "2026-10-14T01:00:00Z", "session": "09ee9d16", "fragment": "export TOKEN=ghp_" + "a" * 30 + " " + "x" * 300}]
        wynik = config_hooks.wynik_proby_24h(None, self.u, identyfikator)
        self.assertTrue(wynik["done"])
        self.assertNotIn("ghp_", wynik["items"][0]["fragment"])
        self.assertLessEqual(len(wynik["items"][0]["fragment"]), config_hooks.MAKS_FRAGMENTU)
        with self.assertRaises(BladAkcji):
            config_hooks.wynik_proby_24h(None, self.u, "0" * 16)

    def test_proba_24h_zapisanej_reguly(self) -> None:
        self.zapisz_reguly(REGULA)
        config_hooks.proba_24h(None, self.u, {"rule_id": "editor-trial"})
        self.assertEqual(self.adapter.proby_24h[0]["name"], "Próba edytora")


class AdapterCli(Podstawa):
    def test_brak_programu_regul_to_walidator_niedostepny(self) -> None:
        u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), katalog_danych_config=Path(self._katalog.name) / "dane")
        adapter = hook_engine.AdapterRegulCli(SimpleNamespace(), u)
        for wywolanie in (lambda: adapter.validate({}), lambda: adapter.trial({}, None, "x", {}), lambda: adapter.trial_24h_start({})):
            with self.assertRaises(BladAkcji) as k:
                wywolanie()
            self.assertEqual(k.exception.kod, "walidator-niedostepny")

    def test_wywolanie_cli_przekazuje_tryb_i_plik_wejscia_i_czyta_json(self) -> None:
        plik_programu = self.korzen / hook_engine.SCIEZKA_PROGRAMU_REGUL
        plik_programu.parent.mkdir(parents=True)
        plik_programu.write_text("# program próbny\n", encoding="utf-8")
        wywolania = []

        def uruchom(argv, czas):
            wywolania.append((argv, json.loads(Path(argv[-1]).read_text(encoding="utf-8")), czas))
            return 0, json.dumps({"ok": True, "errors": [], "warnings": [], "protected": {"events": 12, "blocked": 0}})

        k = SimpleNamespace(uruchom=uruchom)
        u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), katalog_danych_config=Path(self._katalog.name) / "dane")
        adapter = hook_engine.AdapterRegulCli(k, u)
        self.assertTrue(adapter.validate(dokument(REGULA))["ok"])
        argv, wejscie, czas = wywolania[0]
        self.assertEqual(argv[:3], ["python3", "-I", str(plik_programu)])
        self.assertEqual(argv[3], "validate")
        self.assertEqual(argv[4], "--input")
        self.assertEqual(wejscie, {"document": dokument(REGULA)})
        self.assertFalse(Path(argv[-1]).exists())
        self.assertEqual(oct(adapter.katalog_prob.stat().st_mode & 0o777), "0o700")

    def test_zla_odpowiedz_programu_regul(self) -> None:
        plik_programu = self.korzen / hook_engine.SCIEZKA_PROGRAMU_REGUL
        plik_programu.parent.mkdir(parents=True)
        plik_programu.write_text("#\n", encoding="utf-8")
        u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), katalog_danych_config=Path(self._katalog.name) / "dane")
        for kod, wyjscie in ((0, "nie json"), (7, "{}")):
            with self.subTest(kod):
                adapter = hook_engine.AdapterRegulCli(SimpleNamespace(uruchom=lambda argv, czas, kod=kod, wyjscie=wyjscie: (kod, wyjscie)), u)
                with self.assertRaises(BladAkcji) as blad:
                    adapter.validate({})
                self.assertEqual(blad.exception.kod, "blad-wykonania")

    def test_proba_24h_uruchamia_jednostke_z_limitem_pamieci_i_czyta_wynik(self) -> None:
        plik_programu = self.korzen / hook_engine.SCIEZKA_PROGRAMU_REGUL
        plik_programu.parent.mkdir(parents=True)
        plik_programu.write_text("#\n", encoding="utf-8")
        argumenty = []
        k = SimpleNamespace(uruchom=lambda argv, czas: (argumenty.append(argv), (0, ""))[1])
        u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), katalog_danych_config=Path(self._katalog.name) / "dane")
        adapter = hook_engine.AdapterRegulCli(k, u)
        identyfikator = adapter.trial_24h_start(REGULA)
        argv = argumenty[0]
        self.assertEqual(argv[0], "systemd-run")
        self.assertIn("--property=MemoryMax=150M", argv)
        self.assertIn(f"--unit=danaco-hook-proba-{identyfikator}", argv)
        self.assertEqual(json.loads(Path(argv[-2]).read_text(encoding="utf-8"))["rule"]["id"], "editor-trial")
        self.assertEqual(adapter.trial_24h_result(identyfikator), {"done": False})
        Path(argv[-1]).write_text(json.dumps({"files": 2, "calls": 5, "hits": 1, "items": []}), encoding="utf-8")
        self.assertEqual(adapter.trial_24h_result(identyfikator)["hits"], 1)
        self.assertFalse(Path(argv[-2]).exists())
        for zly in ("../x", "abc", 5):
            with self.assertRaises(BladAkcji):
                adapter.trial_24h_result(zly)

    def test_proba_24h_bez_wyniku_konczy_sie_po_limicie_czasu_jednostki(self) -> None:
        """Jednostka próby padła albo przekroczyła `RuntimeMaxSec`: po limicie z marginesem odpowiedź ma `done` z błędem, a plik wejścia znika; nieznana próba też kończy odpytywanie."""
        plik_programu = self.korzen / hook_engine.SCIEZKA_PROGRAMU_REGUL
        plik_programu.parent.mkdir(parents=True)
        plik_programu.write_text("#\n", encoding="utf-8")
        u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), katalog_danych_config=Path(self._katalog.name) / "dane")
        adapter = hook_engine.AdapterRegulCli(SimpleNamespace(uruchom=lambda argv, czas: (0, "")), u)
        identyfikator = adapter.trial_24h_start(REGULA)
        wejscie = adapter.katalog_prob / f"wejscie-{identyfikator}.json"
        self.assertEqual(adapter.trial_24h_result(identyfikator), {"done": False})
        stary = time.time() - hook_engine.LIMIT_PROBY_24H_S - hook_engine.MARGINES_PROBY_24H_S - 1
        os.utime(wejscie, (stary, stary))
        wynik = adapter.trial_24h_result(identyfikator)
        self.assertTrue(wynik["done"])
        self.assertIn(str(hook_engine.LIMIT_PROBY_24H_S), wynik["blad"])
        self.assertFalse(wejscie.exists())
        nieznana = adapter.trial_24h_result("0" * 16)
        self.assertTrue(nieznana["done"])
        self.assertIn("Nie ma zapisu", nieznana["blad"])

    def test_sprzatanie_usuwa_tylko_stare_pliki_prob(self) -> None:
        u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=self.korzen), katalog_danych_config=Path(self._katalog.name) / "dane")
        adapter = hook_engine.AdapterRegulCli(SimpleNamespace(), u)
        self.assertEqual(adapter.sprzatnij(), 0)
        adapter.katalog_prob.mkdir(parents=True)
        for nazwa, wiek_s in (("a" * 16 + ".json", 2 * 86400), ("wejscie-" + "a" * 16 + ".json", 2 * 86400), ("b" * 16 + ".json", 60)):
            plik = adapter.katalog_prob / nazwa
            plik.write_text("{}", encoding="utf-8")
            os.utime(plik, (time.time() - wiek_s, time.time() - wiek_s))
        self.assertEqual(config_hooks.sprzatnij_proby(None, u, adapter), 2)
        self.assertEqual(sorted(p.name for p in adapter.katalog_prob.glob("*.json")), ["b" * 16 + ".json"])
        self.assertEqual(config_hooks.sprzatnij_proby(None, self.u, self.adapter), 0)
        self.assertEqual(self.adapter.wywolania[-1][0], "sprzatnij")


class HasloDlaStrazy(Podstawa):
    STRAZ = regula(id="straz-hasla", criticality="guard", pattern={"type": "program", "values": ["curl"]})

    def test_wymaganie_hasla_dla_dodania_zmiany_i_usuniecia_strazy(self) -> None:
        self.assertTrue(config_hooks.wymaga_hasla([], [self.STRAZ]))
        self.assertTrue(config_hooks.wymaga_hasla([self.STRAZ], []))
        self.assertTrue(config_hooks.wymaga_hasla([self.STRAZ], [{**self.STRAZ, "state": "log_only"}]))
        self.assertTrue(config_hooks.wymaga_hasla([REGULA], [{**REGULA, "criticality": "guard"}]))
        self.assertFalse(config_hooks.wymaga_hasla([self.STRAZ], [self.STRAZ, REGULA]))
        self.assertFalse(config_hooks.wymaga_hasla([REGULA], [{**REGULA, "state": "disabled"}]))

    def test_ocena_i_propozycja_niosa_wymaganie_hasla(self) -> None:
        self.assertFalse(self.ocena(rules=[REGULA])["wymaga_hasla"])
        o = self.ocena(rules=[REGULA, self.STRAZ])
        self.assertTrue(o["wymaga_hasla"])
        zm = config_hooks.zbuduj_zmiane(None, self.u, {"baza": "baza-1", "rules": [REGULA, self.STRAZ]})
        self.assertTrue(any("ponownego podania hasła" in u for u in zm.uwagi))
        propozycja = {"rodzaj": "hook-rules", "pliki": zm.pliki}
        self.assertTrue(config_hooks.propozycja_wymaga_hasla(self.u, propozycja))
        self.assertFalse(config_hooks.propozycja_wymaga_hasla(self.u, {"rodzaj": "podagenci", "pliki": zm.pliki}))
        self.zapisz_reguly(REGULA, self.STRAZ)
        self.assertFalse(config_hooks.propozycja_wymaga_hasla(self.u, {"rodzaj": "hook-rules", "pliki": {config_hooks.PLIK_REGUL: json.dumps(dokument(REGULA, self.STRAZ, regula(id="inna")))}}))

    def test_akcja_zapisu_i_cofniecia_pytaja_o_haslo_tylko_dla_hookow(self) -> None:
        cel = {"zakres": "hook-rules/hooki", "propozycja": "p" * 32}
        with mock.patch.object(config_akcje.config_zasoby, "wczytaj_propozycje", return_value={"rodzaj": "hook-rules", "pliki": {}}), \
                mock.patch.object(config_hooks, "proposal_requires_password", return_value=True):
            self.assertTrue(config_akcje.wymaga_hasla(self.u, config_akcje.ZAPISZ_ZASOB, cel))
        self.assertFalse(config_akcje.wymaga_hasla(self.u, config_akcje.ZAPISZ_ZASOB, {"zakres": "podagenci/agenci", "propozycja": "p" * 32}))
        with mock.patch.object(config_akcje.config_zasoby, "zakres_zatwierdzenia", return_value="hook-rules/hooki"), mock.patch.object(config_hooks, "commit_requires_password", return_value=True):
            self.assertTrue(config_akcje.wymaga_hasla(self.u, config_akcje.COFNIJ, {"commit": "abcdef1"}))
        with mock.patch.object(config_akcje.config_zasoby, "zakres_zatwierdzenia", return_value="podagenci/agenci"):
            self.assertFalse(config_akcje.wymaga_hasla(self.u, config_akcje.COFNIJ, {"commit": "abcdef1"}))
        self.assertFalse(akcje_zarzadzania.wymaga_hasla(self.u, "rules-kill-switch", {"stan": "on"}))


class AkcjeZHaslem(PodstawaAkcji):
    """Prawdziwy pomocnik hasła z limitem prób (kopia skrótu w katalogu testu): zalogowana sesja musi podać hasło, gdy akcja go wymaga."""

    def setUp(self) -> None:
        super().setUp()
        self.stan = Path(self.katalog) / "stan-hooki"
        self.stan.mkdir()
        zalozenie = mock.patch.object(config_hooks, "KATALOG_STANU", self.stan)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def wymagaj(self, wartosc: bool):
        return mock.patch.object(akcje_zarzadzania, "wymaga_hasla", return_value=wartosc)

    def test_zalogowany_bez_wymagania_nie_podaje_hasla(self) -> None:
        token = self.przygotuj("rules-kill-switch", {"stan": "on"})["token"]
        with self.wymagaj(False):
            wynik = self.akcje.wykonaj({"token": token}, "10.0.0.1", zalogowany=True)
        self.assertTrue(wynik["ok"])
        self.assertTrue(config_hooks.stan_wykonania(self.u)["kill_switch"]["active"])

    def test_zalogowany_z_wymaganiem_musi_podac_haslo(self) -> None:
        odpowiedz = self.przygotuj("rules-kill-switch", {"stan": "on"})
        self.assertFalse(odpowiedz["wymaga_hasla"])
        with self.wymagaj(True):
            self.assertEqual(self.kod_bledu(self.akcje.wykonaj, {"token": odpowiedz["token"]}, "10.0.0.1", zalogowany=True), "haslo-wymagane")
            token = self.przygotuj("rules-kill-switch", {"stan": "on"})["token"]
            self.assertEqual(self.kod_bledu(self.akcje.wykonaj, {"token": token, "haslo": "zle-haslo"}, "10.0.0.1", zalogowany=True), "zle-haslo")
            self.assertFalse(config_hooks.stan_wykonania(self.u)["kill_switch"]["active"])
            token = self.przygotuj("rules-kill-switch", {"stan": "on"})["token"]
            self.assertTrue(self.akcje.wykonaj({"token": token, "haslo": HASLO}, "10.0.0.1", zalogowany=True)["ok"])
        self.assertTrue(config_hooks.stan_wykonania(self.u)["kill_switch"]["active"])
        wpisy = [w for _, w in self.wpisy]
        self.assertFalse(any(HASLO in w for w in wpisy))

    def test_pieciokrotnie_zle_haslo_blokuje_dalsze_proby(self) -> None:
        self.uw.po_zablokowaniu = lambda bilet, adresy: None
        with self.wymagaj(True):
            for _ in range(5):
                token = self.przygotuj("rules-kill-switch", {"stan": "off"})["token"]
                self.kod_bledu(self.akcje.wykonaj, {"token": token, "haslo": "zle"}, "10.0.0.1", zalogowany=True)
            token = self.przygotuj("rules-kill-switch", {"stan": "off"})["token"]
            self.assertEqual(self.kod_bledu(self.akcje.wykonaj, {"token": token, "haslo": HASLO}, "10.0.0.1", zalogowany=True), "haslo-zablokowane")

    def test_lista_akcji_programu_ma_85_unikalnych_nazw(self) -> None:
        # Liczba nazw akcji to część kontraktu listy akcji: jej zmiana ma być świadoma (nowa akcja = nowy wpis w kontrakcie), a nazwy nie mogą się powtarzać.
        self.assertEqual(len(modul_akcji.AKCJE), 85)
        self.assertEqual(len(set(modul_akcji.AKCJE)), 85)
        self.assertIn("rules-kill-switch", modul_akcji.AKCJE)
        self.assertIn("rule-resume", modul_akcji.AKCJE)


SZABLON_STRONY = Path(__file__).resolve().parents[1] / "szablon"


class PakietKarty(unittest.TestCase):
    """Kod karty „Hooki” nie jest w stronie głównej: usługa składa go w pakiet ładowany na żądanie (budżet bajtów strony), a strona dostarcza mu funkcje w obiekcie `api`."""

    def test_karta_uzywa_jedynego_mechanizmu_pakietow_na_zadanie(self) -> None:
        self.assertIn("hooki", skladanie_interfejsu.PAKIETY_NA_ZADANIE)
        ladowanie = (SZABLON_STRONY / "komponenty/config-hooks/config-hooks-ladowanie.js").read_text(encoding="utf-8")
        self.assertIn('zaladujPakietNaZadanie("hooki")', ladowanie)
        self.assertNotIn("fetch(", ladowanie)
        self.assertFalse(hasattr(skladanie_interfejsu, "PAKIET_HOOKOW"))

    def test_kod_karty_jest_w_pakiecie_a_nie_w_stronie_glownej(self) -> None:
        strona = skladanie_interfejsu.zloz_szablon(SZABLON_STRONY / "index.html")
        pakiet = skladanie_interfejsu.zloz_pakiet(SZABLON_STRONY / "index.html", "hooki")
        for fragment in ("const stanRegul", "function regulyOczysc", "regulySprawdz"):
            self.assertNotIn(fragment, strona)
            self.assertIn(fragment, pakiet)
        pakiet_config = skladanie_interfejsu.zloz_pakiet(SZABLON_STRONY / "index.html", "config")
        self.assertIn("function trescKartyRegul", pakiet_config)
        self.assertIn("function hooksCardContent", pakiet_config)  # dawna nazwa, dopóki zakladka-config.js (W07) importuje ją pod starą nazwą

    def test_pakiet_jest_jedna_fabryka_z_arkuszem_i_bez_eval_ani_elementu_style(self) -> None:
        pakiet = skladanie_interfejsu.zloz_pakiet(SZABLON_STRONY / "index.html", "hooki")
        self.assertTrue(pakiet.startswith('(globalThis.DanacoPakiety = globalThis.DanacoPakiety || {})["hooki"] = function (S) {'))
        self.assertIn("trescRegul", pakiet.rsplit("return {", 1)[1])
        self.assertNotIn("import ", pakiet)
        self.assertNotRegex(pakiet, r"(?m)^export ")
        for zakazane in ('createElement("style")', 'setAttribute("style"', "eval(", "new Function", "!important"):
            self.assertNotIn(zakazane, pakiet)
        self.assertLess(len(pakiet.encode("utf-8")), 80_000)

    def test_polityka_tresci_nie_ma_osobnego_skrotu_pakietu_hookow(self) -> None:
        self.assertFalse(hasattr(strona, "skrot_hookow"))
        self.assertNotIn("sha256-hook", strona.zbuduj_polityke(["http://127.0.0.1:9180"], "'sha256-a'", "'sha256-b'", None, None))

    def test_okno_potwierdzenia_ma_pole_hasla_dla_strazy_krytycznych(self) -> None:
        strona_glowna = skladanie_interfejsu.zloz_szablon(SZABLON_STRONY / "index.html")
        self.assertIn("odp.wymaga_hasla === true", strona_glowna)
        self.assertIn("haslo ? { token, haslo } : { token }", strona_glowna)


class WylacznikAutowylaczenie(Podstawa):
    def test_wylacznik_zapisuje_stan_i_czytamy_go_z_powrotem(self) -> None:
        dane = config_hooks.wlacz_wylacznik_awaryjny(True, "panel", 1_700_000_000.0)
        self.assertEqual(dane, {"active": True, "since": "2023-11-14T22:13:20Z", "by": "panel"})
        self.assertEqual(config_hooks.stan_wykonania(self.u)["kill_switch"], {"active": True, "since": "2023-11-14T22:13:20Z", "by": "panel"})
        config_hooks.wlacz_wylacznik_awaryjny(False, "panel", 1_700_000_100.0)
        self.assertFalse(config_hooks.stan_wykonania(self.u)["kill_switch"]["active"])
        self.assertEqual(oct((self.stan / "kill-switch.json").stat().st_mode & 0o777), "0o644")

    def test_stan_wykonania_toleruje_brak_i_uszkodzenie_plikow(self) -> None:
        self.assertEqual(config_hooks.stan_wykonania(self.u), {"counters": {}, "auto_disabled": {}, "kill_switch": {"active": False, "since": None, "by": None}})
        (self.stan / "counters.json").write_text("{zepsute", encoding="utf-8")
        (self.stan / "auto-disabled.json").write_text(json.dumps(["a", "b"]), encoding="utf-8")
        stan = config_hooks.stan_wykonania(self.u)
        self.assertEqual(stan["counters"], {})
        self.assertEqual(sorted(stan["auto_disabled"]), ["a", "b"])

    def test_wznowienie_czysci_wpis_autowylaczenia_bez_ruszania_innych(self) -> None:
        plik = self.stan / "auto-disabled.json"
        plik.write_text(json.dumps({"editor-trial": {"since": "2026-10-14T01:00:00Z", "reason": "timeouts"}, "inna": {}}), encoding="utf-8")
        self.assertTrue(config_hooks.wznow_regule("editor-trial"))
        self.assertEqual(sorted(json.loads(plik.read_text(encoding="utf-8"))), ["inna"])
        self.assertFalse(config_hooks.wznow_regule("editor-trial"))
        self.assertFalse(config_hooks.wznow_regule("nie-ma"))

    def test_wznowienie_przy_uszkodzonym_pliku_to_blad(self) -> None:
        (self.stan / "auto-disabled.json").write_text("{zepsute", encoding="utf-8")
        with self.assertRaises(BladAkcji):
            config_hooks.wznow_regule("x")

    def test_akcje_waliduja_cel(self) -> None:
        self.assertEqual(config_hooks_akcje.waliduj_cel("rules-kill-switch", {"stan": "on"}), {"stan": "on"})
        self.assertEqual(config_hooks_akcje.waliduj_cel("rule-resume", {"regula": "editor-trial"}), {"regula": "editor-trial"})
        for akcja, cel in (("rules-kill-switch", {"stan": "x"}), ("rules-kill-switch", {}), ("rules-kill-switch", None), ("rule-resume", {"regula": "Zle Id"}), ("rule-resume", {"regula": "a" * 49}),
                           ("rule-resume", {"regula": "a", "inne": 1}), ("rule-resume", {})):
            with self.subTest((akcja, cel)), self.assertRaises(BladAkcji):
                config_hooks_akcje.waliduj_cel(akcja, cel)

    def test_akcja_wznowienia_odmawia_gdy_regula_nie_byla_wylaczona(self) -> None:
        k = SimpleNamespace(teraz_unix=lambda: 1_700_000_000.0)
        with self.assertRaises(BladAkcji) as blad:
            config_hooks_akcje.wykonaj(k, self.u, "rule-resume", {"regula": "editor-trial"})
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")
        (self.stan / "auto-disabled.json").write_text(json.dumps({"editor-trial": {}}), encoding="utf-8")
        wynik = config_hooks_akcje.wykonaj(k, self.u, "rule-resume", {"regula": "editor-trial"})
        self.assertIn("wznowiona", wynik["komunikat"])

    def test_opis_okna_wylacznika(self) -> None:
        opis = config_hooks_akcje.przygotuj(None, self.u, "rules-kill-switch", {"stan": "on"})
        self.assertEqual(opis.ryzyko, "srednie")
        self.assertFalse(opis.wymaga_hasla)
        self.assertIn("Stałe zabezpieczenia", " ".join(opis.ostrzezenia))

    def test_dziennik_i_powiadomienia_z_redakcja_sekretow(self) -> None:
        (self.stan / "journal-danaco-agent.jsonl").write_text("\n".join(json.dumps(w) for w in (
            {"time": "2026-10-14T01:00:00Z", "rule": "editor-trial", "result": "would_block", "command": "TOKEN=ghp_" + "b" * 30},
            {"time": "2026-10-14T02:00:00Z", "rule": "inna", "result": "hit"})) + "\nnie json\n", encoding="utf-8")
        wpisy = config_hooks.dziennik_wykonan(self.u, "editor-trial", None)["wpisy"]
        self.assertEqual(len(wpisy), 1)
        self.assertEqual(wpisy[0]["account"], "danaco-agent")
        self.assertNotIn("ghp_", wpisy[0]["command"])
        self.assertEqual(len(config_hooks.dziennik_wykonan(self.u, None, "2026-10-14T01:30:00Z")["wpisy"]), 1)
        with self.assertRaises(BladAkcji):
            config_hooks.dziennik_wykonan(self.u, "../x", None)
        (self.stan / "notifications.jsonl").write_text(json.dumps({"id": "001", "text": "a"}) + "\n" + json.dumps({"id": "002", "text": "b"}) + "\n", encoding="utf-8")
        self.assertEqual([w["id"] for w in config_hooks.powiadomienia(self.u, "001")["wpisy"]], ["002"])
        self.assertEqual(config_hooks.powiadomienia(SimpleNamespace(), None)["wpisy"][0]["id"], "001")

    def test_autowylaczone_reguly_sa_widoczne_w_odczycie(self) -> None:
        (self.stan / "auto-disabled.json").write_text(json.dumps({"editor-trial": {"reason": "timeouts"}}), encoding="utf-8")
        self.zapisz_reguly(REGULA)
        self.assertEqual(config_hooks.wczytaj_hooki(self.u)["stan"]["auto_disabled"], {"editor-trial": {"reason": "timeouts"}})

    def test_progi_autowylaczenia_to_pola_schematu_z_domyslnymi_5_3_60(self) -> None:
        schemat = config_hooks.schemat(self.u)["$defs"]["rule"]["properties"]["auto_disable"]["properties"]
        self.assertEqual((schemat["errors"]["default"], schemat["timeouts"]["default"], schemat["window_min"]["default"]), (5, 3, 60))
        self.assertEqual(self.ocena(rules=[regula(auto_disable={"errors": 2, "timeouts": 1, "window_min": 10})])["bledy"], [])
        self.assertTrue(self.ocena(rules=[regula(auto_disable={"errors": 0})])["bledy"])


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        from danaco_diagnostic import serwer

        domena = importlib.import_module("danaco_diagnostic.domeny.konfiguracja_code_cli.hooki")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), serwer.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(serwer.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")


if __name__ == "__main__":
    unittest.main()
