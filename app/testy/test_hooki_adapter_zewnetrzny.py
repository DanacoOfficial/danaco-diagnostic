"""Test kontraktowy edytora hooków z prawdziwym programem reguł (`hook_rules.py` z `danaco-config`, PB §B1.13 „Kontraktowe”).

Panel woła CLI programu reguł przez `hook_engine.AdapterRegulCli`; ten test sprawdza, że kształt odpowiedzi `validate` i `trial` jest taki, jakiego oczekują
`config_hooks.ocen`, `zbuduj_zmiane` i `proba`, oraz że schemat w repozytorium panelu jest kopią schematu z `danaco-config`. Korzeń repozytorium
konfiguracji: zmienna `DANACO_HOOK_RULES_CONFIG_ROOT`, domyślnie `/danaco-server/danaco-config`; bez programu reguł test jest pomijany."""

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_hooks, config_zakres, costs, hook_engine
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.uwierzytelnianie import BladAkcji

KORZEN = Path(os.environ.get("DANACO_HOOK_RULES_CONFIG_ROOT") or "/danaco-server/danaco-config")
PROGRAM_REGUL = KORZEN / hook_engine.SCIEZKA_PROGRAMU_REGUL
REGULA = {
    "id": "editor-trial", "name": "Próba edytora", "label": "{tool}: reguła próbna zablokowała „{command}”", "event": "PreToolUse", "tool": "Bash",
    "pattern": {"type": "program", "values": ["danaco-test-regula"]}, "release": [{"type": "command", "command": "/blokada-web-on"}],
    "conditions": {"join": "and", "rows": [{"field": "agent", "operator": "equals", "value": "main"}]}, "scope": {"servers": ["danaco-server", "danaco-nexus"], "agents": "all"},
    "action": {"type": "block", "timeout_s": 5}, "state": "log_only", "order": 90, "criticality": "normal",
}
ZDARZENIE = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-test-regula --wersja"}, "agent": "main"}


@unittest.skipUnless(PROGRAM_REGUL.is_file(), f"brak programu reguł {PROGRAM_REGUL}")
class KontraktProgramuRegul(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.stan = Path(katalog.name)
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=KORZEN), serwer="danaco-server", katalog_danych_config=self.stan / "dane")
        self.k = Kontekst(ustawienia=self.u)
        for zalozenie in (mock.patch.object(config_zakres, "wersja_plikow", return_value="baza-1"), mock.patch.object(config_hooks, "KATALOG_STANU", self.stan),
                          mock.patch.object(config_hooks, "wczytaj_dokument", return_value={"format": 1, "rules": []}),
                          mock.patch.object(config_zakres, "czytaj_tekst", return_value="")):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def test_odczyt_widzi_program_regul_i_schemat_z_repozytorium_konfiguracji(self) -> None:
        odczyt = config_hooks.wczytaj_hooki(self.u)
        self.assertEqual(odczyt["engine"], {"dostepny": True, "powod": None})
        z_konfiguracji = json.loads((KORZEN / config_hooks.PLIK_SCHEMATU).read_text(encoding="utf-8"))
        kopia = json.loads(costs.plik_startowy(config_hooks.KOPIA_SCHEMATU).read_text(encoding="utf-8"))
        for schemat in (z_konfiguracji, kopia):
            schemat.pop("$comment", None)
        self.assertEqual(z_konfiguracji, kopia, "schemat panelu musi być kopią schematu z danaco-config (poza $comment)")

    def test_sprawdzenie_programem_regul_przepuszcza_poprawna_i_zatrzymuje_bledna_regule(self) -> None:
        wynik = config_hooks.sprawdz(self.k, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertEqual(wynik["engine"], {"dostepny": True, "powod": None})
        self.assertTrue(wynik["ok"], wynik["bledy"])
        zla = copy.deepcopy(REGULA)
        zla["pattern"] = {"type": "regex_text", "regex": "("}
        wynik = config_hooks.sprawdz(self.k, self.u, {"baza": "baza-1", "rules": [zla]})
        self.assertFalse(wynik["ok"])
        self.assertTrue(any(b["rule"] == "editor-trial" and b["path"] == "rules[0].pattern.regex" for b in wynik["bledy"]), wynik["bledy"])

    def test_podglad_zapisu_nie_jest_juz_zablokowany(self) -> None:
        zmiana = config_hooks.zbuduj_zmiane(self.k, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertIn(config_hooks.PLIK_REGUL, zmiana.pliki)

    def test_proba_na_zdarzeniu(self) -> None:
        wynik = config_hooks.proba(self.k, self.u, {"rule": REGULA, "event": ZDARZENIE})
        self.assertTrue({"ok", "matches", "decision", "label", "context", "reasons", "uncertain"} <= set(wynik))
        self.assertTrue(wynik["matches"])
        self.assertEqual(wynik["decision"], "none", "log_only: trafienie bez skutku")
        self.assertIn("danaco-test-regula --wersja", wynik["label"])
        wynik = config_hooks.proba(self.k, self.u, {"rule": {**REGULA, "state": "enabled"}, "event": ZDARZENIE})
        self.assertEqual(wynik["decision"], "deny")

    def test_blad_programu_regul_to_blad_wykonania(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            hook_engine.AdapterRegulCli(self.k, self.u, self.stan / "proby").trial(None, None, "nie-ma-takiej", ZDARZENIE)
        self.assertEqual(blad.exception.kod, "blad-wykonania")


if __name__ == "__main__":
    unittest.main()
