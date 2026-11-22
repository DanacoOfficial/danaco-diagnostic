# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przeszukiwanie kodu projektów: wywołania CLI, SDK i API, treść zaszyta w kodzie, pomijanie katalogów, wyjątki i naruszenia."""

import json
from pathlib import Path
from unittest import mock

from danaco_diagnostic import config_code as ck

from .base import PrzypadekZKatalogiem, ustawienia_probne


class PodstawaKodu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.projekty = self.katalog / "projekty"
        self.u = ustawienia_probne(self.katalog, danaco_config={"katalogi_kodu": [str(self.projekty)]})
        self.wyjatki: list[dict] = []
        self.skaner = ck.SkanerKodu(lambda: self.u, lambda: self.wyjatki)

    def plik(self, sciezka: str, tresc: str) -> Path:
        plik = self.projekty / sciezka
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")
        return plik

    def projekt(self, wynik: dict, nazwa: str) -> dict:
        return next(p for p in wynik["projekty"] if p["projekt"] == nazwa)


class TestPrzegladuPliku(PodstawaKodu):
    def test_wzorce(self) -> None:
        przypadki = {
            "cli": ('subprocess.run(["claude", "-p", "--output-format", "json"])', ".py"),
            "cli ": ('exec claude -p --model x "$@"', ".sh"),
            "sdk": ("from claude_agent_sdk import query", ".py"),
            "api": ("import anthropic", ".py"),
            "prompt": ('SYSTEM_PROMPT = """Jesteś asystentem', ".py"),
            "model": ('args = ["--model", "claude-opus-5-5"]', ".py"),
        }
        for kategoria, (linia, rozszerzenie) in przypadki.items():
            with self.subTest(kategoria=kategoria):
                znaleziska = ck.przejrzyj_plik(self.plik(f"p/{kategoria.strip()}{rozszerzenie}", linia + "\n"))
                self.assertEqual([k for _, k, _ in znaleziska], [kategoria.strip()])

    def test_nazwa_flagi_instrukcji_bez_dosłownej_tresci_nie_jest_trescia(self) -> None:
        """Lista nazw flag, flaga ze zmienną (treść z konfiguracji) i opis flagi w HTML to nie instrukcja zaszyta w kodzie."""
        przypadki = {
            "lista.py": 'FLAGI = {"--system-prompt", "--append-system-prompt", "--agents"}\n',
            "nakladka.go": 'return "--system-prompt", prompt, true\n',
            "licencja.js": "const t = `<li>buduje argumenty (<code>--system-prompt</code> albo <code>--append-system-prompt</code>)</li>`\n",
            "warunek.py": 'elif "--append-system-prompt-file" in wartosci or "--append-system-prompt" in wartosci:\n',
        }
        for nazwa, tresc in przypadki.items():
            with self.subTest(plik=nazwa):
                self.assertEqual(ck.przejrzyj_plik(self.plik(f"p/{nazwa}", "# system_prompt\n" + tresc)), [])

    def test_flaga_z_dosłowną_trescia_i_stala_system_to_tresc(self) -> None:
        tresc = '# system_prompt\nargs += ["--append-system-prompt", "Jesteś asystentem prawnym, odpowiadaj krótko"]\n'
        self.assertEqual([k for _, k, _ in ck.przejrzyj_plik(self.plik("p/a.py", tresc))], ["prompt"])
        tresc = '# system_prompt\ncmd = [BIN, "-p", q, "--append-system-prompt", SYSTEM]\nSYSTEM = (\n    "Jesteś Asystentem Danaco LEX"\n)\n'
        self.assertEqual([(n, k) for n, k, _ in ck.przejrzyj_plik(self.plik("p/b.py", tresc))], [(3, "prompt")])

    def test_opis_claude_p_w_napisie_pythona_nie_jest_wywolaniem(self) -> None:
        self.assertEqual(ck.przejrzyj_plik(self.plik("p/a.py", '"""Odpowiedź z claude -p --output-format json."""\n')), [])

    def test_wywolanie_przez_danaco_code_cli_jest_zgodne(self) -> None:
        tresc = 'subprocess.run(["danaco-code-cli", "command", "x/y"])\nsubprocess.run(["claude", "-p"])\n'
        self.assertEqual(ck.przejrzyj_plik(self.plik("p/a.py", tresc)), [])

    def test_komentarze_i_pliki_bez_claude_sa_pomijane(self) -> None:
        self.assertEqual(ck.przejrzyj_plik(self.plik("p/a.py", "# import anthropic\nprint(1)\n")), [])
        self.assertEqual(ck.przejrzyj_plik(self.plik("p/b.py", "import os\n")), [])

    def test_binarny_i_zbyt_duzy_plik(self) -> None:
        binarny = self.projekty / "p" / "c.py"
        binarny.parent.mkdir(parents=True, exist_ok=True)
        binarny.write_bytes(b"import anthropic\0\0")
        self.assertEqual(ck.przejrzyj_plik(binarny), [])
        self.assertEqual(ck.przejrzyj_plik(self.plik("p/d.py", "import anthropic\n" + "#" * ck.MAKS_ROZMIAR_PLIKU_B)), [])


class TestPrzeszukania(PodstawaKodu):
    def test_liczniki_przyklady_i_plik_wyniku(self) -> None:
        self.plik("lynx/app/ai.py", 'import anthropic\nSYSTEM_PROMPT = "Jesteś"\nklient = anthropic.Anthropic()\n')
        self.plik("lynx/app/cli.js", 'spawn("claude", ["-p"])\n')
        self.plik("czysty/main.py", "print(1)\n")
        wynik = self.skaner.skanuj()
        lynx = self.projekt(wynik, "lynx")
        self.assertEqual({k: lynx[k] for k in ("cli", "sdk", "api", "prompt", "model", "pliki")}, {"cli": 1, "sdk": 0, "api": 2, "prompt": 1, "model": 0, "pliki": 2})
        self.assertNotIn("czysty", [p["projekt"] for p in wynik["projekty"]])
        self.assertEqual(self.skaner.odczytaj()["projekty"], wynik["projekty"])
        self.assertEqual(oct(self.skaner.plik_wyniku().stat().st_mode & 0o777), "0o600")

    def test_pomijane_katalogi_i_dowiazania(self) -> None:
        for nazwa in ("node_modules", ".git", "klony", "galezie", "worktrees", "testy", "docs"):
            self.plik(f"p/{nazwa}/x.py", "import anthropic\n")
        (self.projekty / "p" / "dowiazanie").symlink_to(self.projekty / "p" / "klony")
        self.plik("p/dobry.py", "import anthropic\n")
        self.assertEqual(self.projekt(self.skaner.skanuj(), "p")["pliki"], 1)

    def test_testy_obok_kodu_dane_srodowisk_i_moduly_detektora_sa_pomijane(self) -> None:
        for sciezka in (
            "p/src/ai.test.ts", "p/src/audit.service.spec.js", "p/app/test_ai.py", "p/app/ai_test.go",
            "p/environments/production/data/console/profile/u/skills/synced/x/evaluation.py",
            "danaco-diagnostic/repositories/danaco-diagnostic/app/danaco_diagnostic/config_code.py",
        ):
            self.plik(sciezka, "import anthropic\n")
        self.plik("p/src/claude.service.ts", "const URL = 'https://api.anthropic.com/v1/messages'\n")
        self.plik("p/environments/production/current/app.py", "import anthropic\n")
        wynik = self.skaner.skanuj()
        self.assertEqual(self.projekt(wynik, "p")["pliki"], 2)
        self.assertNotIn("danaco-diagnostic", [p["projekt"] for p in wynik["projekty"]])

    def test_wyjatek_projektu_po_sciezce(self) -> None:
        self.plik("nexus-2/app/sdk.py", "from claude_agent_sdk import query\n")
        self.wyjatki = [{"nazwa": "Nexus 2.0", "rodzaj": "silnik", "powod": "Agent SDK", "zatwierdzono": "2026-10-09", "sciezki": [f"{self.projekty}/nexus-2/*"]}]
        wynik = self.skaner.skanuj()
        self.assertEqual(self.projekt(wynik, "nexus-2")["wyjatek"]["nazwa"], "Nexus 2.0")
        self.assertEqual(ck.naruszenia_kodu(wynik, set()), {"dostepne": True, "zakonczono": wynik["zakonczono"], "ograniczony": False, "tresc": [], "wywolania": []})

    def test_brak_katalogu_kodu(self) -> None:
        wynik = self.skaner.skanuj()
        self.assertEqual((wynik["projekty"], wynik["przejrzane_pliki"]), ([], 0))

    def test_limit_plikow_oznacza_wynik_jako_ograniczony(self) -> None:
        for i in range(5):
            self.plik(f"p/a{i}.py", "import anthropic\n")
        with mock.patch.object(ck, "MAKS_PLIKOW", 2):
            self.assertTrue(self.skaner.skanuj()["ograniczony"])

    def test_sekrety_w_przykladach_sa_zamaskowane(self) -> None:
        self.plik("p/a.py", 'SYSTEM_PROMPT = "klucz sk-ant-' + "a" * 40 + '"\n')
        przyklad = self.projekt(self.skaner.skanuj(), "p")["przyklady"][0]["tekst"]
        self.assertNotIn("sk-ant-" + "a" * 40, przyklad)


class TestNaruszen(PodstawaKodu):
    def test_podzial_na_tresc_i_wywolania_oraz_obecnosc_w_rejestrze(self) -> None:
        self.plik("danaco-diagnostic/x.py", 'SYSTEM_PROMPT = """a"""\nimport anthropic\n')
        self.plik("obcy/y.py", "import anthropic\n")
        wynik = ck.naruszenia_kodu(self.skaner.skanuj(), {"diagnostic"})
        self.assertEqual([p["projekt"] for p in wynik["tresc"]], ["danaco-diagnostic"])
        self.assertEqual({p["projekt"]: p["w_rejestrze"] for p in wynik["wywolania"]}, {"danaco-diagnostic": True, "obcy": False})

    def test_bez_wyniku_przeszukania(self) -> None:
        self.assertEqual(ck.naruszenia_kodu(None, set()), {"dostepne": False, "tresc": [], "wywolania": []})
        self.assertIsNone(self.skaner.odczytaj())
        self.skaner.plik_wyniku().parent.mkdir(parents=True, exist_ok=True)
        self.skaner.plik_wyniku().write_text(json.dumps({"format": 2}), encoding="utf-8")
        self.assertIsNone(self.skaner.odczytaj())
