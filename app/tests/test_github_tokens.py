# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from unittest import mock

from danaco_diagnostic import session_processes, danaco_code_cli_sessions, github_tokens
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne

TOKEN_KLASYCZNY = "ghp_" + "A1b2C3d4E5f6G7h8I9j0" * 2
TOKEN_GH = "gho_" + "Z9y8X7w6V5u4T3s2R1q0" * 2
PROGRAM_SESJI = "cl" + "aude"


class TestTokenowGithub(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.sekrety = self.katalog / "secrets"
        (self.sekrety / "api").mkdir(parents=True)
        (self.sekrety / "api" / "github.env").write_text(f"GH_TOKEN={TOKEN_KLASYCZNY}\n", encoding="utf-8")
        agent = self.sekrety / "servers" / "danaco-agent-danaco-lex"
        agent.mkdir(parents=True)
        (agent / "id_ed25519").write_text("-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n", encoding="utf-8")
        (agent / "id_ed25519.pub").write_text("ssh-ed25519 AAAA x\n", encoding="utf-8")
        # Klucz SSH do serwera (nie do GitHuba) i plik bez sekretu nie trafiają na listę.
        (self.sekrety / "servers" / "admin-danaco-nexus").write_text("-----BEGIN OPENSSH PRIVATE KEY-----\n", encoding="utf-8")
        (self.sekrety / "servers" / "danaco-agent-pusty").write_text("nic\n", encoding="utf-8")
        self.dom = self.katalog / "dom"
        (self.dom / ".config" / "gh").mkdir(parents=True)
        (self.dom / ".config" / "gh" / "hosts.yml").write_text(f"github.com:\n    oauth_token: {TOKEN_GH}\n    user: danaco\n", encoding="utf-8")
        self.k = Kontekst(ustawienia_probne(self.katalog))

    def odczyt(self, parametry: dict | None = None) -> dict:
        return github_tokens.odczytaj(self.k, parametry, katalog=self.sekrety, dom_wlasciciela=self.dom)

    def test_lista_bez_wartosci_i_bez_kluczy_serwerow(self) -> None:
        wynik = self.odczyt()
        self.assertEqual([(t["nazwa"], t["rodzaj"]) for t in wynik["tokeny"]],
                         [("github.env", "token klasyczny"), ("danaco-agent-danaco-lex/id_ed25519", "klucz SSH"), ("gh/hosts.yml", "token OAuth gh")])
        tekst = json.dumps(wynik)
        self.assertNotIn(TOKEN_KLASYCZNY, tekst)
        self.assertNotIn(TOKEN_GH, tekst)
        self.assertTrue(github_tokens.bez_sekretow(tekst))
        self.assertIsNone(wynik["sprawdzono"])

    def test_test_waznosci_token_w_naglowku_klucz_przez_ssh(self) -> None:
        przekazane = []

        def test_tokenu(token: str) -> dict:
            przekazane.append(token)
            return {"stan": "niewazny" if token == TOKEN_GH else "wazny", "opis": "x", "login": "danaco-bot"}
        with mock.patch.object(github_tokens, "test_tokenu", side_effect=test_tokenu), \
                mock.patch.object(github_tokens, "test_klucza", return_value={"stan": "wazny", "opis": "Klucz przyjęty.", "login": "DanacoGroup/danaco-lex"}) as klucz:
            wynik = self.odczyt({"test": True})
        self.assertEqual(sorted(przekazane), sorted([TOKEN_KLASYCZNY, TOKEN_GH]))
        self.assertEqual(klucz.call_args.args[0].name, "id_ed25519")
        self.assertEqual(wynik["podsumowanie"], {"razem": 3, "wazne": 2, "niewazne": 1})
        self.assertNotIn(TOKEN_GH, json.dumps(wynik))

    def test_zle_parametry(self) -> None:
        for parametry in ({"test": "tak"}, {"inne": 1}):
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji):
                self.odczyt(parametry)


class TestPrzerwaniaSesji(PrzypadekZKatalogiem):
    def transkrypt(self, *rekordy: dict) -> str:
        sciezka = self.katalog / ("t%d.jsonl" % len(list(self.katalog.glob("t*.jsonl"))))
        sciezka.write_text("".join(json.dumps(r) + "\n" for r in rekordy), encoding="utf-8")
        return str(sciezka)

    def test_limit_uwierzytelnienie_i_wznowienie(self) -> None:
        pytanie = {"type": "user", "message": {"content": "zrób"}, "timestamp": "2026-10-14T10:00:00Z"}
        limit = {"type": "assistant", "isApiErrorMessage": True, "apiErrorStatus": 429, "message": {"content": [{"type": "text", "text": "Limit reached"}]}, "timestamp": "2026-10-14T10:01:00Z"}
        token = {"type": "assistant", "isApiErrorMessage": True, "apiErrorStatus": 403, "apiErrorCode": "oauth_not_allowed_for_organization", "message": {}, "timestamp": "2026-10-14T10:02:00Z"}
        dobra = {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}, "timestamp": "2026-10-14T10:03:00Z"}
        self.assertEqual(danaco_code_cli_sessions.metadane_transkryptu(self.transkrypt(pytanie, limit))["przerwanie"]["rodzaj"], "limit")
        wynik = danaco_code_cli_sessions.metadane_transkryptu(self.transkrypt(pytanie, token))["przerwanie"]
        self.assertEqual((wynik["rodzaj"], wynik["status"], wynik["kod"]), ("uwierzytelnienie", 403, "oauth_not_allowed_for_organization"))
        self.assertIsNone(danaco_code_cli_sessions.metadane_transkryptu(self.transkrypt(pytanie, limit, dobra))["przerwanie"])
        self.assertEqual(danaco_code_cli_sessions.przerwanie_rekordu({"isApiErrorMessage": True, "apiErrorStatus": 500})["rodzaj"], "blad-api")


class TestOsieroconejSesji(unittest.TestCase):
    class P:
        def __init__(self, pid: int, ppid: int, argv: list[str]) -> None:
            self.pid, self.ppid, self.argv, self.comm = pid, ppid, argv, argv[0]

    def test_rodzic_init_albo_systemd(self) -> None:
        P = self.P
        self.assertTrue(session_processes.osierocona(P(100, 1, [PROGRAM_SESJI]), {}, "wlasciciel-terminal"))
        self.assertFalse(session_processes.osierocona(P(100, 1, [PROGRAM_SESJI]), {}, "podagent"))
        self.assertFalse(session_processes.osierocona(P(100, 50, [PROGRAM_SESJI]), {50: P(50, 1, ["sshd"])}, "wlasciciel-aplikacja"))
        self.assertTrue(session_processes.osierocona(P(100, 60, [PROGRAM_SESJI]), {60: P(60, 1, ["/usr/lib/systemd/systemd"])}, "wlasciciel-aplikacja"))


if __name__ == "__main__":
    unittest.main()
