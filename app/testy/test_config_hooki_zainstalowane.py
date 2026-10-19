"""Zainstalowane hooki według serwera i miejsca (polityka zarządzana, `hooki.json` miejsc) i wywołania hooków z transkryptów 24 godzin."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from danaco_diagnostic import config_hooki_zainstalowane as hz
from danaco_diagnostic import danaco_code_cli_sessions

POLITYKA = {"hooks": {
    "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "/usr/local/sbin/danaco-guard-hook narzedzie", "timeout": 15}]}],
    "SessionStart": [{"matcher": "", "hooks": [{"type": "command", "command": "/usr/local/sbin/danaco-secrets-hook", "timeout": 10},
                                               {"type": "command", "command": "/usr/local/sbin/danaco-language-hook", "timeout": 10}]}],
}}


def zapisz(sciezka: Path, dane) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(dane), encoding="utf-8")


class TestZainstalowanych(unittest.TestCase):
    def setUp(self) -> None:
        self._katalog = tempfile.TemporaryDirectory(prefix="diag-test-")
        korzen = Path(self._katalog.name)
        zapisz(korzen / "danaco-code-cli-config/managed/danaco-server/managed-settings.json", POLITYKA)
        miejsce = korzen / "danaco-code-cli-config/danaco-official-config/admin-terminal"
        zapisz(miejsce / "profile.json", {"serwery": ["danaco-server"]})
        zapisz(miejsce / "hooki.json", {"z_polityki_serwera": True, "pomijane": ["danaco-language-hook", "danaco-secrets-hook:zasada"],
                                        "dodatkowe": {"CwdChanged": [{"matcher": "", "polecenie": "/usr/local/sbin/danaco-directory-hook", "limit_s": 5}]}})
        wlasne = korzen / "danaco-code-cli-config/danaco-lex-config/wlasne"
        zapisz(wlasne / "profile.json", {})
        zapisz(wlasne / "hooki.json", {"dodatkowe": {"Stop": [{"matcher": "", "polecenie": "/usr/local/sbin/inny-hook", "limit_s": 3}]}})
        self.u = SimpleNamespace(danaco_config=SimpleNamespace(korzen=korzen, repozytorium=korzen / "danaco-code-cli-config"))

    def tearDown(self) -> None:
        self._katalog.cleanup()

    def test_polityka_i_miejsca_ze_zrodlem_limitem_opisem_i_pominieciem(self) -> None:
        dane = hz.zainstalowane(self.u)
        serwer = dane["serwery"]["danaco-server"]
        self.assertEqual([(h["zdarzenie"], h["program"], h["limit_s"]) for h in serwer["polityka"]],
                         [("PreToolUse", "danaco-guard-hook", 15), ("SessionStart", "danaco-secrets-hook", 10), ("SessionStart", "danaco-language-hook", 10)])
        self.assertIn("Straż serwera", serwer["polityka"][0]["opis"])
        miejsca = {m["id"]: m for m in serwer["miejsca"]}
        terminal = {h["program"]: h for h in miejsca["danaco-official/admin-terminal"]["hooki"]}
        self.assertEqual((terminal["danaco-language-hook"]["pominiety"], terminal["danaco-secrets-hook"]["pominiety"], terminal["danaco-guard-hook"]["pominiety"]),
                         ("pelny", "czesciowy", None))
        self.assertEqual((terminal["danaco-directory-hook"]["zrodlo"], terminal["danaco-directory-hook"]["zdarzenie_opis"]), ("miejsce", "Zmiana katalogu"))
        self.assertEqual([h["program"] for h in miejsca["lex/wlasne"]["hooki"]], ["inny-hook"])
        self.assertIn("bez opisu", miejsca["lex/wlasne"]["hooki"][0]["opis"])

    def test_dotychczasowe_nazwy_programow_maja_opis_i_pominiecie(self) -> None:
        """Serwery mają dziś `danaco-straze-hook`, `danaco-jezyk-hook`…: opis i pomijanie działają jak dla nazw planowanych (D-25), a nazwa programu zostaje z polityki."""
        korzen = Path(self._katalog.name)
        polityka = json.loads(json.dumps(POLITYKA).replace("danaco-guard-hook", "danaco-straze-hook").replace("danaco-language-hook", "danaco-jezyk-hook"))
        zapisz(korzen / "danaco-code-cli-config/managed/danaco-server/managed-settings.json", polityka)
        serwer = hz.zainstalowane(self.u)["serwery"]["danaco-server"]
        self.assertEqual([h["program"] for h in serwer["polityka"]], ["danaco-straze-hook", "danaco-secrets-hook", "danaco-jezyk-hook"])
        self.assertIn("Straż serwera", serwer["polityka"][0]["opis"])
        terminal = {h["program"]: h for h in {m["id"]: m for m in serwer["miejsca"]}["danaco-official/admin-terminal"]["hooki"]}
        self.assertEqual(terminal["danaco-jezyk-hook"]["pominiety"], "pelny")  # `hooki.json` miejsca pomija `danaco-language-hook`
        self.assertEqual((hz.kanoniczna_nazwa_programu("danaco-praca-hook"), hz.kanoniczna_nazwa_programu("inny-hook")), ("danaco-work-hook", "inny-hook"))
        self.assertTrue(hz.ten_sam_program("danaco-sesja-hook", "danaco-session-hook"))
        # programy obowiązku przeglądu i studia mają dziś polskie nazwy, a zasady miejsca nie mają planowanego odpowiednika (tylko opis)
        self.assertTrue(hz.ten_sam_program("danaco-obowiazek-przegladu-hook", "danaco-required-review-hook"))
        self.assertTrue(hz.ten_sam_program("danaco-obowiazek-studia-hook", "danaco-required-studio-hook"))
        self.assertEqual(hz.kanoniczna_nazwa_programu("danaco-zasady-miejsca-hook"), "danaco-zasady-miejsca-hook")
        self.assertIn("Zasady miejsca", hz.OPISY_PROGRAMOW[hz.kanoniczna_nazwa_programu("danaco-zasady-miejsca-hook")])
        self.assertIn("Przegląd wzorców", hz.OPISY_PROGRAMOW[hz.kanoniczna_nazwa_programu("danaco-obowiazek-przegladu-hook")])

    def test_miejsce_tylko_na_jednym_serwerze_i_brak_polityki_drugiego(self) -> None:
        nexus = hz.zainstalowane(self.u)["serwery"]["danaco-nexus"]
        self.assertEqual(nexus["polityka"], [])
        self.assertEqual([m["id"] for m in nexus["miejsca"]], ["lex/wlasne"])


class TestStatystyk(unittest.TestCase):
    def setUp(self) -> None:
        hz.wyczysc_pamiec()
        self._katalog = tempfile.TemporaryDirectory(prefix="diag-test-")
        self.korzen = Path(self._katalog.name)
        self.teraz = time.time()

    def tearDown(self) -> None:
        hz.wyczysc_pamiec()
        self._katalog.cleanup()

    def wpis(self, typ: str, polecenie: str, zdarzenie: str, wiek_s: float, kod: int = 0, czas_ms: int = 20) -> str:
        znacznik = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(self.teraz - wiek_s))
        return json.dumps({"type": "attachment", "timestamp": znacznik, "attachment": {"type": typ, "hookName": zdarzenie + ":Bash", "hookEvent": zdarzenie,
                                                                                        "command": polecenie, "exitCode": kod, "durationMs": czas_ms}})

    def test_liczy_wywolania_blokady_i_bledy_z_24_godzin(self) -> None:
        projekt = self.korzen / "projects" / "p"
        projekt.mkdir(parents=True)
        wiersze = [
            self.wpis("hook_success", "/usr/local/sbin/danaco-guard-hook narzedzie", "PreToolUse", 60, czas_ms=10),
            self.wpis("hook_blocking_error", "/usr/local/sbin/danaco-guard-hook narzedzie", "PreToolUse", 120, kod=2, czas_ms=30),
            self.wpis("hook_non_blocking_error", "/usr/local/sbin/danaco-post-write-hook", "PostToolUse", 300, kod=1),
            self.wpis("hook_success", "/usr/local/sbin/danaco-guard-hook narzedzie", "PreToolUse", 2 * 86400),
            json.dumps({"type": "attachment", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(self.teraz - 30)), "attachment": {
                "type": "hook_blocking_error", "hookEvent": "PostToolUse", "blockingError": {"blockingError": "[/usr/local/sbin/danaco-post-write-hook]: [ostrzezenie] x"}}}),
            json.dumps({"type": "attachment", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(self.teraz - 30)), "attachment": {
                "type": "hook_additional_context", "hookEvent": "SessionStart", "content": ["zbiorczy"]}}),
            '{"type": "user", "message": "hook_ w treści bez załącznika"}', "nie-json \"hook_",
        ]
        (projekt / "11111111-2222-3333-4444-555555555555.jsonl").write_text("\n".join(wiersze) + "\n", encoding="utf-8")
        stary = projekt / "66666666-2222-3333-4444-555555555555.jsonl"
        stary.write_text(self.wpis("hook_success", "/usr/local/sbin/danaco-work-hook stop", "Stop", 10) + "\n", encoding="utf-8")
        os.utime(stary, (self.teraz - 3 * 86400, self.teraz - 3 * 86400))
        k = SimpleNamespace(ustawienia=SimpleNamespace(serwer="danaco-server"))
        with mock.patch.object(danaco_code_cli_sessions, "korzenie_konfiguracji", return_value=[danaco_code_cli_sessions.Korzen(str(self.korzen), "danaco-agent", "dom")]):
            wynik = hz.statystyki(k, None, self.teraz)
        grupy = {(g["program"], g["zdarzenie"]): g for g in wynik["grupy"]}
        self.assertEqual(set(grupy), {("danaco-guard-hook", "PreToolUse"), ("danaco-post-write-hook", "PostToolUse")})
        straz = grupy[("danaco-guard-hook", "PreToolUse")]
        self.assertEqual((straz["wywolania"], straz["ok"], straz["blokady"], straz["bledy"], straz["czas_ms_sredni"], straz["czas_ms_maks"]), (2, 1, 1, 0, 20, 30))
        self.assertEqual((grupy[("danaco-post-write-hook", "PostToolUse")]["bledy"], grupy[("danaco-post-write-hook", "PostToolUse")]["blokady"]), (1, 1))
        self.assertEqual((wynik["pliki"], wynik["czesciowe"], wynik["serwer"]), (1, False, "danaco-server"))
        with mock.patch.object(danaco_code_cli_sessions, "korzenie_konfiguracji", side_effect=AssertionError("drugi odczyt bez pamięci")):
            self.assertIs(hz.statystyki(k, None, self.teraz + 10), wynik)


if __name__ == "__main__":
    unittest.main()
