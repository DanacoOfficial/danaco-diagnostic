import base64
import hashlib
import json
import subprocess
import unittest
from unittest import mock

from danaco_diagnostic import sesje, danaco_code_cli_sessions, tokeny_github
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

TOKEN_KLASYCZNY = "ghp_" + "A1b2C3d4E5f6G7h8I9j0" * 2
TOKEN_GH = "gho_" + "Z9y8X7w6V5u4T3s2R1q0" * 2
TOKEN_APLIKACJI = "ghs_" + "Q1w2E3r4T5y6U7i8O9p0" * 2
# Sekret innej usługi w ogólnej zmiennej TOKEN=: nie wolno go wysłać do GitHuba.
SEKRET_INNEJ_USLUGI = "cf" + "0123456789abcdef" * 3
PROGRAM_SESJI = "cl" + "aude"
# Odciski SHA256 kluczy hostów GitHuba z jego dokumentacji („GitHub's SSH key fingerprints”).
ODCISKI_HOSTOW_GITHUB = {
    "ssh-ed25519": "SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU",
    "ecdsa-sha2-nistp256": "SHA256:p2QAMXNIC1TJYWeIOttrVc98/R1BUFWu3/LiyKgUfQM",
    "ssh-rsa": "SHA256:uNiVztksCsDhcc0u9e8BujQXVUpKZIDTMczCvj3tD2s",
}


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
        # Ogólna zmienna TOKEN=: raz z tokenem GitHuba (po budowie), raz z sekretem innej usługi.
        (self.sekrety / "servers" / "danaco-github-runner").write_text(f"TOKEN={TOKEN_APLIKACJI}\n", encoding="utf-8")
        (self.sekrety / "servers" / "danaco-agent-chmura").write_text(f"TOKEN={SEKRET_INNEJ_USLUGI}\n", encoding="utf-8")
        self.dom = self.katalog / "dom"
        (self.dom / ".config" / "gh").mkdir(parents=True)
        (self.dom / ".config" / "gh" / "hosts.yml").write_text(f"github.com:\n    oauth_token: {TOKEN_GH}\n    user: danaco\n", encoding="utf-8")
        self.k = Kontekst(ustawienia_probne(self.katalog))

    def odczyt(self, parametry: dict | None = None) -> dict:
        return tokeny_github.odczytaj(self.k, parametry, katalog=self.sekrety, dom_admina=self.dom)

    def test_lista_bez_wartosci_i_bez_kluczy_serwerow(self) -> None:
        wynik = self.odczyt()
        self.assertEqual([(t["nazwa"], t["rodzaj"]) for t in wynik["tokeny"]], [
            ("github.env", "token klasyczny"), ("servers/danaco-github-runner", "token aplikacji (instalacja)"),
            ("servers/danaco-agent-chmura", tokeny_github.RODZAJ_NIEROZPOZNANY), ("danaco-agent-danaco-lex/id_ed25519", "klucz SSH"),
            ("gh/hosts.yml", "token OAuth gh"),
        ])
        tekst = json.dumps(wynik)
        for sekret in (TOKEN_KLASYCZNY, TOKEN_GH, TOKEN_APLIKACJI, SEKRET_INNEJ_USLUGI):
            self.assertNotIn(sekret, tekst)
        self.assertTrue(tokeny_github.bez_sekretow(tekst))
        self.assertIsNone(wynik["sprawdzono"])

    def test_sprawdzenie_waznosci_token_w_naglowku_klucz_przez_ssh(self) -> None:
        przekazane = []

        def atrapa_sprawdzenia_tokenu(token: str) -> dict:
            przekazane.append(token)
            return {"stan": "niewazny" if token == TOKEN_GH else "wazny", "opis": "x", "login": "danaco-bot"}
        with mock.patch.object(tokeny_github, "sprawdz_token", side_effect=atrapa_sprawdzenia_tokenu), \
                mock.patch.object(tokeny_github, "sprawdz_klucz", return_value={"stan": "wazny", "opis": "Klucz przyjęty.", "login": "DanacoGroup/danaco-lex"}) as klucz:
            wynik = self.odczyt({"test": True})
        self.assertEqual(sorted(przekazane), sorted([TOKEN_KLASYCZNY, TOKEN_GH, TOKEN_APLIKACJI]))
        self.assertEqual(klucz.call_args.args[0].name, "id_ed25519")
        self.assertEqual(wynik["podsumowanie"], {"razem": 5, "wazne": 3, "niewazne": 1})
        self.assertNotIn(TOKEN_GH, json.dumps(wynik))

    def test_sekret_innej_uslugi_nie_jest_wysylany_do_githuba(self) -> None:
        with mock.patch.object(tokeny_github, "sprawdz_token", return_value={"stan": "wazny", "opis": "x"}) as token, \
                mock.patch.object(tokeny_github, "sprawdz_klucz", return_value={"stan": "wazny", "opis": "x"}):
            wynik = self.odczyt({"test": True})
        self.assertNotIn(SEKRET_INNEJ_USLUGI, [w.args[0] for w in token.call_args_list])
        chmura = next(t for t in wynik["tokeny"] if t["nazwa"] == "servers/danaco-agent-chmura")
        self.assertEqual(chmura["test"], {"stan": "nieznany", "opis": "Nie wygląda na klucz GitHub, nie sprawdzono."})
        self.assertNotIn(SEKRET_INNEJ_USLUGI, json.dumps(wynik))

    def test_rozpoznanie_sekretu_wedlug_zmiennej_i_budowy(self) -> None:
        przypadki = [
            (f"GH_TOKEN={TOKEN_KLASYCZNY}\n", ("token klasyczny", True)),
            (f"export GITHUB_TOKEN='{TOKEN_KLASYCZNY}'\n", ("token klasyczny", True)),
            ("GITHUB_PAT=" + "x" * 40 + "\n", ("token", True)),
            (f"TOKEN={TOKEN_APLIKACJI}\n", ("token aplikacji (instalacja)", True)),
            (f"TOKEN={SEKRET_INNEJ_USLUGI}\n", (tokeny_github.RODZAJ_NIEROZPOZNANY, False)),
            ("TOKEN=krotki\n", None),
            (f"# komentarz\n{TOKEN_KLASYCZNY}\n", ("token klasyczny", True)),
            ("-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n", ("klucz SSH", True)),
        ]
        for tresc, oczekiwane in przypadki:
            with self.subTest(tresc=tresc):
                sekret = tokeny_github._sekret(tresc)
                self.assertEqual(None if sekret is None else (sekret.rodzaj, sekret.sprawdzalny), oczekiwane)
                if sekret is not None and not sekret.sprawdzalny:
                    self.assertEqual(sekret.wartosc, "")

    def test_zle_parametry(self) -> None:
        for parametry in ({"test": "tak"}, {"inne": 1}):
            with self.subTest(parametry=parametry), self.assertRaises(BladAkcji):
                self.odczyt(parametry)

    def test_dawne_nazwy_funkcji_sprawdzen_sa_aliasami(self) -> None:
        self.assertIs(tokeny_github.test_tokenu, tokeny_github.sprawdz_token)
        self.assertIs(tokeny_github.test_klucza, tokeny_github.sprawdz_klucz)


class TestKluczyHostowGithub(PrzypadekZKatalogiem):
    def wywolaj_ssh(self, stderr: bytes, kod: int = 1) -> tuple[dict, list[str]]:
        wynik = subprocess.CompletedProcess([], kod, stdout=b"", stderr=stderr)
        with mock.patch.object(tokeny_github.subprocess, "run", return_value=wynik) as run:
            odpowiedz = tokeny_github.sprawdz_klucz(self.katalog / "id_ed25519", self.katalog / "stan")
        return odpowiedz, run.call_args.args[0]

    def test_opublikowane_klucze_hostow_maja_znane_odciski(self) -> None:
        """Odcisk SHA256 z klucza w module musi zgadzać się z odciskiem publikowanym przez GitHub (zabezpiecza przed literówką w kluczu)."""
        self.assertEqual(len(tokeny_github.KLUCZE_HOSTOW_GITHUB), len(ODCISKI_HOSTOW_GITHUB))
        for wiersz in tokeny_github.KLUCZE_HOSTOW_GITHUB:
            host, typ, klucz = wiersz.split()
            with self.subTest(typ=typ):
                self.assertEqual(host, "github.com")
                odcisk = base64.b64encode(hashlib.sha256(base64.b64decode(klucz)).digest()).rstrip(b"=").decode()
                self.assertEqual("SHA256:" + odcisk, ODCISKI_HOSTOW_GITHUB[typ])

    def test_ssh_ufa_tylko_opublikowanym_kluczom_hostow(self) -> None:
        odpowiedz, argv = self.wywolaj_ssh(b"Hi DanacoGroup/danaco-lex! You've successfully authenticated, but GitHub does not provide shell access.\n")
        self.assertEqual((odpowiedz["stan"], odpowiedz["login"]), ("wazny", "DanacoGroup/danaco-lex"))
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertNotIn("StrictHostKeyChecking=accept-new", argv)
        plik = self.katalog / "stan" / "github-known-hosts"
        self.assertIn(f"UserKnownHostsFile={plik}", argv)
        self.assertEqual(plik.read_text(encoding="utf-8").splitlines(), list(tokeny_github.KLUCZE_HOSTOW_GITHUB))

    def test_plik_kluczy_hostow_jest_odtwarzany_po_zmianie_i_nie_przepisywany_bez_potrzeby(self) -> None:
        plik = tokeny_github.plik_znanych_hostow(self.katalog / "stan")
        plik.write_text("github.com ssh-rsa PODSTAWIONY\n", encoding="utf-8")
        tokeny_github.plik_znanych_hostow(self.katalog / "stan")
        self.assertEqual(plik.read_text(encoding="utf-8").splitlines(), list(tokeny_github.KLUCZE_HOSTOW_GITHUB))
        with mock.patch.object(tokeny_github, "zapisz_atomowo") as zapis:
            tokeny_github.plik_znanych_hostow(self.katalog / "stan")
        zapis.assert_not_called()

    def test_inny_klucz_hosta_to_blad_bez_logowania(self) -> None:
        odpowiedz, _ = self.wywolaj_ssh(b"@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@\nHost key verification failed.\n", kod=255)
        self.assertEqual(odpowiedz["stan"], "blad")
        self.assertIn("inny klucz hosta", odpowiedz["opis"])

    def test_odrzucony_klucz(self) -> None:
        odpowiedz, _ = self.wywolaj_ssh(b"git@github.com: Permission denied (publickey).\n", kod=255)
        self.assertEqual(odpowiedz["stan"], "niewazny")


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
        self.assertTrue(sesje.osierocona(P(100, 1, [PROGRAM_SESJI]), {}, "wlasciciel-terminal"))
        self.assertFalse(sesje.osierocona(P(100, 1, [PROGRAM_SESJI]), {}, "podagent"))
        self.assertFalse(sesje.osierocona(P(100, 50, [PROGRAM_SESJI]), {50: P(50, 1, ["sshd"])}, "wlasciciel-aplikacja"))
        self.assertTrue(sesje.osierocona(P(100, 60, [PROGRAM_SESJI]), {60: P(60, 1, ["/usr/lib/systemd/systemd"])}, "wlasciciel-aplikacja"))


if __name__ == "__main__":
    unittest.main()
