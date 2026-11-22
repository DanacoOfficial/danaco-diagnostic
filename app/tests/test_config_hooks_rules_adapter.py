# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Test kontraktowy edytora hooków z prawdziwym silnikiem reguł (`hook_rules.py` z `danaco-config`, specyfikacja planu etapu 2 (część B) §B1.13 „Kontraktowe”).
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Test kontraktowy edytora hooków z prawdziwym silnikiem reguł (`hook_rules.py` z `danaco-config`, wymaganie testów kontraktowych ze specyfikacji reguł hooków).

Panel woła CLI silnika przez `hook_engine.CliHookEngine`; ten test sprawdza, że kształt odpowiedzi `validate` i `trial` jest taki, jakiego oczekują
`config_hooks.evaluate`, `build_hooks` i `trial`, oraz że schemat w repozytorium panelu jest kopią schematu z `danaco-config`. Korzeń repozytorium
konfiguracji: zmienna `DANACO_HOOK_RULES_CONFIG_ROOT`, domyślnie `/danaco-server/danaco-config`; bez silnika test jest pomijany."""

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_hooks, config_scope, hook_rules_adapter
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

KORZEN = Path(os.environ.get("DANACO_HOOK_RULES_CONFIG_ROOT") or "/danaco-server/danaco-config")
SILNIK = KORZEN / hook_rules_adapter.SCIEZKA_SILNIKA
REGULA = {
    "id": "editor-trial", "name": "Próba edytora", "label": "{tool}: reguła próbna zablokowała „{command}”", "event": "PreToolUse", "tool": "Bash",
    "pattern": {"type": "program", "values": ["danaco-test-regula"]}, "release": [{"type": "command", "command": "/blokada-web-on"}],
    "conditions": {"join": "and", "rows": [{"field": "agent", "operator": "equals", "value": "main"}]}, "scope": {"servers": ["danaco-server", "danaco-nexus"], "agents": "all"},
    "action": {"type": "block", "timeout_s": 5}, "state": "log_only", "order": 90, "criticality": "normal",
}
ZDARZENIE = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "danaco-test-regula --wersja"}, "agent": "main"}


@unittest.skipUnless(SILNIK.is_file(), f"brak silnika reguł {SILNIK}")
class KontraktSilnika(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.stan = Path(katalog.name)
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=KORZEN), serwer="danaco-server", katalog_danych_config=self.stan / "dane")
        self.k = Kontekst(ustawienia=self.u)
        for zalozenie in (mock.patch.object(config_scope, "wersja_plikow", return_value="baza-1"), mock.patch.object(config_hooks, "KATALOG_STANU", self.stan),
                          mock.patch.object(config_hooks, "read_document", return_value={"format": 1, "rules": []}),
                          mock.patch.object(config_scope, "czytaj_tekst", return_value="")):
            zalozenie.start()
            self.addCleanup(zalozenie.stop)

    def test_odczyt_widzi_silnik_i_schemat_z_repozytorium_konfiguracji(self) -> None:
        odczyt = config_hooks.read_hooks(self.u)
        self.assertEqual(odczyt["engine"], {"dostepny": True, "powod": None})
        z_konfiguracji = json.loads((KORZEN / config_hooks.PLIK_SCHEMATU).read_text(encoding="utf-8"))
        kopia = json.loads((Path(config_hooks.__file__).resolve().parent.parent.parent / "diagnostic-config" / config_hooks.KOPIA_SCHEMATU).read_text(encoding="utf-8"))
        for schemat in (z_konfiguracji, kopia):
            schemat.pop("$comment", None)
        self.assertEqual(z_konfiguracji, kopia, "schemat panelu musi być kopią schematu z danaco-config (poza $comment)")

    def test_walidacja_silnikiem_przepuszcza_poprawna_i_zatrzymuje_bledna_regule(self) -> None:
        wynik = config_hooks.validate(self.k, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertEqual(wynik["engine"], {"dostepny": True, "powod": None})
        self.assertTrue(wynik["ok"], wynik["bledy"])
        zla = copy.deepcopy(REGULA)
        zla["pattern"] = {"type": "regex_text", "regex": "("}
        wynik = config_hooks.validate(self.k, self.u, {"baza": "baza-1", "rules": [zla]})
        self.assertFalse(wynik["ok"])
        self.assertTrue(any(b["rule"] == "editor-trial" and b["path"] == "rules[0].pattern.regex" for b in wynik["bledy"]), wynik["bledy"])

    def test_podglad_zapisu_nie_jest_juz_zablokowany(self) -> None:
        zmiana = config_hooks.build_hooks(self.k, self.u, {"baza": "baza-1", "rules": [REGULA]})
        self.assertIn(config_hooks.PLIK_REGUL, zmiana.pliki)

    def test_proba_na_zdarzeniu(self) -> None:
        wynik = config_hooks.trial(self.k, self.u, {"rule": REGULA, "event": ZDARZENIE})
        self.assertTrue({"ok", "matches", "decision", "label", "context", "reasons", "uncertain"} <= set(wynik))
        self.assertTrue(wynik["matches"])
        self.assertEqual(wynik["decision"], "none", "log_only: trafienie bez skutku")
        self.assertIn("danaco-test-regula --wersja", wynik["label"])
        wynik = config_hooks.trial(self.k, self.u, {"rule": {**REGULA, "state": "enabled"}, "event": ZDARZENIE})
        self.assertEqual(wynik["decision"], "deny")

    def test_blad_silnika_to_blad_wykonania(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            hook_rules_adapter.CliHookEngine(self.k, self.u, self.stan / "proby").trial(None, None, "nie-ma-takiej", ZDARZENIE)
        self.assertEqual(blad.exception.kod, "blad-wykonania")


if __name__ == "__main__":
    unittest.main()
