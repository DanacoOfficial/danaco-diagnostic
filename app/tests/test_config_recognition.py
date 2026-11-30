# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rozpoznanie uruchomienia Claude z danych procesu: rodzaj binarki i wersja, flagi (także puste wartości), miejsce z rejestru, kategoria, sekrety w środowisku."""

import dataclasses
import unittest
from typing import Any

from danaco_diagnostic import config_recognition as r

MAGAZYN = "/danaco-nexus/danaco-services/code-cli"
ZNACZNIKI = ("danaco-tester.", "danaco-proba-miejsca.")
KATALOG_ASYSTENTA = "/danaco-nexus/danaco-services/danaco-diagnostic/data/asystent/konfiguracja"
MIEJSCE = f"{MAGAZYN}/profiles/diagnostic/asystent"
ARGV_MIEJSCA = [
    f"{MAGAZYN}/bin/danaco-official-engine-production", "-p", "--output-format", "stream-json", "--verbose", "--model", "claude-opus-5-5", "--effort", "medium",
    "--setting-sources", "", "--settings", f"{MIEJSCE}/ustawienia.json", "--tools", "Read,Edit,Bash", "--permission-mode", "bypassPermissions",
    "--mcp-config", f"{MIEJSCE}/mcp.json", "--strict-mcp-config", "--max-turns", "40",
]


def dane(**pola: Any) -> r.DaneProcesu:
    podstawa = r.DaneProcesu(
        pid=4321, ppid=1, start="9000", start_s=1_800_000_000.0, uid=1001, konto="admin", exe=f"{MAGAZYN}/wersje/2.1.296/claude", argv=ARGV_MIEJSCA,
        cwd="/danaco-nexus/danaco-services/danaco-diagnostic", cgroup="/system.slice/danaco-diagnostic.service", zmienne={},
    )
    return dataclasses.replace(podstawa, **pola)


def rozpoznaj(d: r.DaneProcesu) -> dict | None:
    return r.rozpoznaj(d, "danaco-nexus", MAGAZYN, ZNACZNIKI, KATALOG_ASYSTENTA, "boot-1")


class TestRodzajuBinarki(unittest.TestCase):
    def test_rozpoznaje_rodzaje_binarki(self) -> None:
        przypadki = [
            (f"{MAGAZYN}/wersje/2.1.296/claude", [f"{MAGAZYN}/bin/danaco-official-engine-production"], "code-cli"),
            ("/danaco-nexus/danaco-services/claude-code/ccd-cli/2.1.293", ["/danaco-nexus/danaco-users/admin/.claude/remote/ccd-cli/2.1.293", "--model", "x"], "aplikacja-claude"),
            ("/danaco-nexus/danaco-services/claude-code/ccd-cli/2.1.286", ["claude"], "standardowa"),
            ("/usr/local/bin/claude", ["claude", "-p"], "inna"),
            ("/usr/bin/node", ["node", "/srv/app/node_modules/@anthropic-ai/claude-code/cli.js"], "npm"),
            ("/srv/app/node_modules/@anthropic-ai/claude-agent-sdk/vendor/claude", ["claude"], "sdk"),
        ]
        for exe, argv, oczekiwany in przypadki:
            with self.subTest(exe=exe):
                self.assertEqual(r.rodzaj_binarki(exe, argv, MAGAZYN), oczekiwany)

    def test_inne_procesy_nie_sa_uruchomieniem_claude(self) -> None:
        self.assertIsNone(r.rodzaj_binarki("/usr/bin/python3", ["python3", f"{MAGAZYN}/bin/danaco-official-engine-staging", "--version"], MAGAZYN))
        self.assertIsNone(r.rodzaj_binarki("/usr/bin/bash", ["bash", "-c", "echo claude"], MAGAZYN))
        self.assertIsNone(r.rodzaj_binarki(None, [], MAGAZYN))
        self.assertIsNone(r.rodzaj_binarki("/usr/bin/vim", ["vim", "/etc/claude-code/CLAUDE.md"], MAGAZYN))

    def test_narzedzia_wbudowane_w_plik_claude_nie_sa_uruchomieniem_claude(self) -> None:
        """Code CLI uruchamia sam siebie jako `rg`, `ugrep` i `bfs`: /proc/<pid>/exe to plik Claude, ale argv[0] jest nazwą narzędzia."""
        exe = f"{MAGAZYN}/wersje/2.1.296/claude"
        for argv in (["rg", "--files"], ["ugrep", "-G", "doctor"], ["/usr/lib/claude/bfs", "-name", "x"]):
            with self.subTest(argv=argv):
                self.assertIsNone(r.rodzaj_binarki(exe, argv, MAGAZYN))
        self.assertIsNone(r.rodzaj_binarki("/home/admin/.claude/remote/ccd-cli/2.1.295-8b2928c330c4", ["ugrep", "x"], MAGAZYN))
        self.assertEqual(r.rodzaj_binarki(exe, [f"{MAGAZYN}/bin/danaco-official-engine-production", "-p"], MAGAZYN), "code-cli")

    def test_wersja_i_etap(self) -> None:
        self.assertEqual(r.wersja_binarki(f"{MAGAZYN}/wersje/2.1.296/claude", []), "2.1.296")
        self.assertEqual(r.wersja_binarki("/x/ccd-cli/2.1.293-63201613aae3", []), "2.1.293")
        self.assertEqual(r.wersja_binarki("/x/claude-code/versions/2.1.100", []), "2.1.100")
        self.assertIsNone(r.wersja_binarki("/usr/local/bin/claude", ["claude"]))
        self.assertEqual(r.etap_binarki([f"{MAGAZYN}/bin/danaco-official-engine-staging"]), "staging")
        self.assertEqual(r.etap_binarki([f"{MAGAZYN}/bin/danaco-official-engine-production"]), "produkcja")
        self.assertIsNone(r.etap_binarki([f"{MAGAZYN}/bin/claude-produkcja"]))
        self.assertIsNone(r.etap_binarki(["claude"]))

    def test_usuniety_plik_binarki_jest_rozpoznany(self) -> None:
        self.assertEqual(r.rodzaj_binarki(f"{MAGAZYN}/wersje/2.1.296/claude (deleted)", ["claude"], MAGAZYN), "code-cli")


class TestFlag(unittest.TestCase):
    def test_flagi_miejsca_z_pusta_wartoscia_setting_sources(self) -> None:
        flagi = r.parsuj_flagi(ARGV_MIEJSCA)
        self.assertEqual(flagi["tryb"], "print")
        self.assertEqual((flagi["model"], flagi["wysilek"], flagi["tryb_uprawnien"]), ("claude-opus-5-5", "medium", "bypassPermissions"))
        self.assertEqual(flagi["setting_sources"], "")
        self.assertEqual(flagi["ustawienia"], f"{MIEJSCE}/ustawienia.json")
        self.assertEqual(flagi["narzedzia"], ["Bash", "Edit", "Read"])
        self.assertEqual(flagi["mcp_config"], [f"{MIEJSCE}/mcp.json"])
        self.assertTrue(flagi["strict_mcp"])
        self.assertEqual(flagi["limit_krokow"], 40)

    def test_brak_flagi_to_none_a_pusta_wartosc_to_pusty_tekst(self) -> None:
        self.assertIsNone(r.parsuj_flagi(["claude", "-p"])["setting_sources"])
        self.assertEqual(r.parsuj_flagi(["claude", "--setting-sources", "", "-p"])["setting_sources"], "")
        self.assertEqual(r.parsuj_flagi(["claude", "--setting-sources", "--strict-mcp-config"])["setting_sources"], "")

    def test_forma_z_znakiem_rownosci_i_instrukcja(self) -> None:
        flagi = r.parsuj_flagi(["claude", "--model=claude-sonnet-5-5", "--system-prompt-file=/x/instrukcja.txt"])
        self.assertEqual(flagi["model"], "claude-sonnet-5-5")
        self.assertEqual(flagi["instrukcja"], {"rodzaj": "plik", "sciezka": "/x/instrukcja.txt"})
        self.assertEqual(r.parsuj_flagi(["claude", "--system-prompt", "Jesteś…"])["instrukcja"], {"rodzaj": "tekst", "sciezka": None})
        self.assertEqual(r.parsuj_flagi(["claude", "--append-system-prompt", "x"])["instrukcja"]["rodzaj"], "dopisana")

    def test_wywolania_bez_modelu(self) -> None:
        self.assertTrue(r.parsuj_flagi(["claude", "--version"])["bez_modelu"])
        self.assertTrue(r.parsuj_flagi(["claude", "doctor"])["bez_modelu"])
        self.assertFalse(r.parsuj_flagi(["claude", "-p"]).get("bez_modelu"))

    def test_ustawienia_jako_tresc_json_nie_sa_sciezka(self) -> None:
        self.assertEqual(r.parsuj_flagi(["claude", "--settings", '{"a":1}'])["ustawienia"], "(treść JSON)")


class TestMiejsca(unittest.TestCase):
    def test_miejsce_ze_sciezek_plikow_i_ze_zmiennej(self) -> None:
        flagi = r.parsuj_flagi(ARGV_MIEJSCA)
        self.assertEqual(r.miejsce_z_uruchomienia(flagi, {}, ARGV_MIEJSCA)["id"], "diagnostic/asystent")
        wynik = r.miejsce_z_uruchomienia(r.parsuj_flagi(["claude", "-p"]), {"DANACO_PROFILE": "nexus/czat"}, [])
        self.assertEqual((wynik["id"], wynik["z_plikow"], wynik["ze_zmiennej"]), ("nexus/czat", None, "nexus/czat"))

    def test_sprzecznosc_pliku_i_zmiennej_jest_oznaczona(self) -> None:
        flagi = r.parsuj_flagi(ARGV_MIEJSCA)
        wynik = r.miejsce_z_uruchomienia(flagi, {"DANACO_PROFILE": "nexus/czat"}, [])
        self.assertTrue(wynik["sprzeczne"])
        self.assertEqual(wynik["id"], "diagnostic/asystent")

    def test_niepoprawna_zmienna_miejsca_jest_ignorowana(self) -> None:
        self.assertIsNone(r.miejsce_z_uruchomienia(r.parsuj_flagi(["claude"]), {"DANACO_PROFILE": "../../etc"}, [])["id"])


class TestRozpoznaj(unittest.TestCase):
    def test_pelny_rekord_miejsca(self) -> None:
        rekord = rozpoznaj(dane(zmienne={"CLAUDE_CONFIG_DIR": "/x/konfiguracja", "DANACO_PROFILE": "diagnostic/asystent"}))
        assert rekord is not None
        self.assertEqual(rekord["klucz"], "boot-1:4321:9000")
        self.assertEqual((rekord["konto"], rekord["tryb"], rekord["model"], rekord["wysilek"]), ("admin", "print", "claude-opus-5-5", "medium"))
        self.assertEqual(rekord["binarka"], {"sciezka": f"{MAGAZYN}/wersje/2.1.296/claude", "rodzaj": "code-cli", "wersja": "2.1.296", "etap": "produkcja"})
        self.assertEqual(rekord["kategoria"], "miejsce")
        self.assertEqual(rekord["jednostka"], "danaco-diagnostic.service")
        self.assertEqual(rekord["miejsce"]["id"], "diagnostic/asystent")

    def test_nie_claude_to_none(self) -> None:
        self.assertIsNone(rozpoznaj(dane(exe="/usr/bin/python3", argv=["python3", "x.py"])))

    def test_kategorie(self) -> None:
        przypadki = [
            ("informacyjne", dict(argv=[f"{MAGAZYN}/bin/danaco-official-engine-production", "--version"])),
            ("proba", dict(zmienne={"CLAUDE_CONFIG_DIR": "/run/danaco-proba-miejsca.abc/konfiguracja"}, argv=["claude", "-p"])),
            ("proba", dict(zmienne={"CLAUDE_CONFIG_DIR": "/run/danaco-tester.x/dom/konfiguracja"}, argv=["claude", "-p"])),
            ("podagent", dict(przodek_claude=True, argv=["claude", "-p"])),
            ("asystent", dict(zmienne={"CLAUDE_CONFIG_DIR": KATALOG_ASYSTENTA}, argv=["claude", "-p"])),
            ("wlasciciel-aplikacja", dict(exe="/danaco-nexus/danaco-services/claude-code/ccd-cli/2.1.293", argv=["/danaco-nexus/danaco-users/admin/.claude/remote/ccd-cli/2.1.293"])),
            ("wlasciciel-terminal", dict(exe="/usr/local/bin/claude", argv=["claude"], cgroup="/user.slice/user-1001.slice/session-3.scope", konto_z_logowaniem=True)),
            ("aplikacja", dict(exe="/usr/local/bin/claude", argv=["claude", "-p"], cgroup="/system.slice/e-kancelaria.service")),
            ("inne", dict(exe="/usr/local/bin/claude", argv=["claude", "-p"], cgroup="/user.slice/user-1001.slice/session-3.scope")),
        ]
        for oczekiwana, pola in przypadki:
            with self.subTest(oczekiwana=oczekiwana, pola=list(pola)):
                rekord = rozpoznaj(dane(**pola))
                assert rekord is not None
                self.assertEqual(rekord["kategoria"], oczekiwana)

    def test_polecenie_jest_zamaskowane(self) -> None:
        rekord = rozpoznaj(dane(argv=["claude", "-p", "--api-key", "sk-ant-" + "a" * 40, "--model", "x"]))
        assert rekord is not None
        self.assertNotIn("sk-ant-", rekord["polecenie"])


class TestFlagZTrescia(unittest.TestCase):
    def test_tresc_json_mcp_nie_trafia_do_flag(self) -> None:
        wstawka = '{"mcpServers":{"a":{"headers":{"Authorization":"Bearer sekretnytokenwstawki"}}}}'
        flagi = r.parsuj_flagi(["claude", "--mcp-config", wstawka, "/srv/mcp.json"])
        self.assertEqual(flagi["mcp_config"], ["(treść JSON)", "/srv/mcp.json"])
        self.assertEqual(r.parsuj_flagi(["claude", f"--mcp-config={wstawka}"])["mcp_config"], ["(treść JSON)"])


class TestPoleceniaBezTresci(unittest.TestCase):
    def test_tresc_pytania_i_instrukcji_nie_trafia_do_polecenia(self) -> None:
        rekord = rozpoznaj(dane(argv=[
            "claude", "-p", "Napisz raport o koncie klienta Jan Kowalski, hasło do bazy to abc", "--model", "x", "--system-prompt", "Tajna instrukcja produktu",
            "--append-system-prompt=Dopisek z danymi", "--mcp-config", "/srv/mcp.json",
        ]))
        assert rekord is not None
        self.assertEqual(rekord["polecenie"], "claude -p (treść) --model x --system-prompt (treść) --append-system-prompt=(treść) --mcp-config /srv/mcp.json")

    def test_krotkie_argumenty_pozycyjne_i_podpolecenia_zostaja(self) -> None:
        self.assertEqual(r.polecenie_bez_tresci(["claude", "mcp", "list"]), ["claude", "mcp", "list"])
        self.assertEqual(r.polecenie_bez_tresci(["claude", "--resume", "id sesji z odstepem"]), ["claude", "--resume", "id sesji z odstepem"])


class TestZmiennych(unittest.TestCase):
    def test_zmienne_bez_sekretow_i_sposob_uwierzytelnienia(self) -> None:
        surowe = b"\0".join([
            b"PATH=/usr/bin", b"CLAUDE_CONFIG_DIR=/x", b"DANACO_PROFILE=a/b", b"CLAUDE_CODE_OAUTH_TOKEN=sekret-tokenu", b"MCP_TIMEOUT=60000", b"HOME=/root",
        ])
        zmienne, uwierzytelnienie = r.zmienne_z_environ(surowe)
        self.assertEqual(zmienne, {"CLAUDE_CONFIG_DIR": "/x", "DANACO_PROFILE": "a/b", "MCP_TIMEOUT": "60000"})
        self.assertEqual(uwierzytelnienie, "token-oauth")
        self.assertNotIn("sekret-tokenu", str(zmienne))

    def test_nazwy_i_wartosci_sekretow_nie_trafiaja_do_rekordu(self) -> None:
        surowe = b"\0".join([
            b"ANTHROPIC_CUSTOM_HEADERS=Authorization: Bearer abcdef123456", b"CLAUDE_CODE_CLIENT_KEY_PASSPHRASE=haslo-do-klucza",
            b"ANTHROPIC_BASE_URL=https://uzytkownik:haslo-w-adresie@proxy.example/v1", b"CLAUDE_CONFIG_DIR=/x",
        ])
        zmienne, _ = r.zmienne_z_environ(surowe)
        self.assertEqual(list(zmienne), ["ANTHROPIC_BASE_URL", "CLAUDE_CONFIG_DIR"])
        self.assertNotIn("haslo-w-adresie", str(zmienne))
        self.assertEqual(zmienne["CLAUDE_CONFIG_DIR"], "/x")

    def test_zmienne_rozpoznania_miejsca_ponad_limitem_sa_zapisane(self) -> None:
        """Sesja admin-desktop ma ok. 80 zmiennych z przedrostków; zmienna miejsca leży za limitem i nie może zginąć z rekordu."""
        wypelniacze = [f"CLAUDE_CODE_X{i:03d}=1".encode() for i in range(r.MAKS_ZMIENNYCH + 20)]
        surowe = b"\0".join([*wypelniacze, b"DANACO_PROFILE=danaco-official/admin-desktop", b"CLAUDE_CONFIG_DIR=/x", b"CLAUDE_CODE_ENTRYPOINT=sdk-ts"])
        zmienne, _ = r.zmienne_z_environ(surowe)
        self.assertEqual(zmienne["DANACO_PROFILE"], "danaco-official/admin-desktop")
        self.assertEqual((zmienne["CLAUDE_CONFIG_DIR"], zmienne["CLAUDE_CODE_ENTRYPOINT"]), ("/x", "sdk-ts"))
        self.assertEqual(len(zmienne), r.MAKS_ZMIENNYCH + 3)
        self.assertGreaterEqual(r.MAKS_ZMIENNYCH, 100)

    def test_klucz_api(self) -> None:
        zmienne, uwierzytelnienie = r.zmienne_z_environ(b"ANTHROPIC_API_KEY=sk-x\0CLAUDE_CONFIG_DIR=/y")
        self.assertEqual((uwierzytelnienie, zmienne), ("klucz-api", {"CLAUDE_CONFIG_DIR": "/y"}))

    def test_nieznane_uwierzytelnienie(self) -> None:
        self.assertEqual(r.zmienne_z_environ(b"PATH=/x")[1], "nieznane")


if __name__ == "__main__":
    unittest.main()
