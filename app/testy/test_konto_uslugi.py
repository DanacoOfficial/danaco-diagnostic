"""Tryb konta usługi (W11 warunek 5, plan P6.5): ssh z konfiguracją usługi i asystent przez nakładkę usług Code CLI na koncie miejsca."""

import subprocess
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import konto_uslugi as K
from danaco_diagnostic import sasiedzi


class TestTryb(unittest.TestCase):
    def test_tryb_tylko_na_koncie_uslugi(self):
        with mock.patch.object(K, "konto_procesu", return_value="danaco-diagnostic-service"):
            self.assertTrue(K.tryb_konta_uslugi())
        for konto in ("root", "admin", "danaco-agent"):
            with self.subTest(konto=konto), mock.patch.object(K, "konto_procesu", return_value=konto):
                self.assertFalse(K.tryb_konta_uslugi())

    def test_ssh_na_koncie_uslugi_przez_sudo_bez_setpriv(self):
        # Konto usługi nie ma CAP_SETUID: ssh do sąsiada idzie przez `sudo -n -u <konto>` (sasiedzi.jako_konto), a sąsiad
        # z `ssh_konfiguracja` dostaje `ssh -F` na koncie usługi (sasiedzi.ssh_do) — ścieżka P6.5 z -F w ssh_jako zastąpiona na main.
        with mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=False):
            polecenie = sasiedzi.ssh_jako("danaco-agent", "danaco-nexus", "true")
        self.assertEqual(polecenie[:5], ["sudo", "-n", "-u", "danaco-agent", "ssh"])
        self.assertNotIn("setpriv", polecenie)
        self.assertEqual(polecenie[-2:], ["danaco-nexus", "true"])

    def test_ssh_jako_root_bez_zmian(self):
        with mock.patch.object(sasiedzi, "_dziala_jako_root", return_value=True):
            polecenie = sasiedzi.ssh_jako("danaco-agent", "danaco-nexus", "true")
        self.assertEqual(polecenie[:3], ["setpriv", "--reuid", "danaco-agent"])

    def test_polecenie_i_srodowisko_nakladki(self):
        polecenie = K.polecenie_nakladki(Path("/danaco-server/danaco-services/code-cli"), "danaco-agent", ["--output-format", "stream-json"])
        self.assertEqual(polecenie, ["sudo", "-n", "-u", "danaco-agent", "--", "/danaco-server/danaco-services/code-cli/bin/claude-z-miejsca-produkcja",
                                     "--output-format", "stream-json"])
        srodowisko = K.srodowisko_nakladki({"PATH": "/usr/bin"}, "danaco-official/asystent", "token", "/dane/konfiguracja")
        self.assertEqual(srodowisko["DANACO_PROFILE_SERVICE"], "danaco-official/asystent")
        self.assertEqual(srodowisko["CLAUDE_CONFIG_DIR"], "/dane/konfiguracja")
        self.assertEqual(srodowisko["CLAUDE_CODE_OAUTH_TOKEN"], "token")
        self.assertEqual(srodowisko["PATH"], "/usr/bin")

    def test_udostepnij(self):
        wywolania = []

        def setfacl(polecenie, **_):
            wywolania.append(polecenie)
            return subprocess.CompletedProcess(polecenie, 0)
        with mock.patch.object(K, "konto_procesu", return_value="danaco-diagnostic-service"):
            self.assertTrue(K.udostepnij(Path("/run/x"), "danaco-agent", katalog=True, uruchom=setfacl))
        self.assertTrue(K.udostepnij(Path("/run/x/plik"), "danaco-agent", katalog=False, uruchom=setfacl))
        self.assertEqual(wywolania[0], ["setfacl", "-m", "u:danaco-agent:rwx,d:u:danaco-agent:rwx,d:u:danaco-diagnostic-service:rwx", "--", "/run/x"])
        self.assertEqual(wywolania[1], ["setfacl", "-m", "u:danaco-agent:r", "--", "/run/x/plik"])

        def blad(*_a, **_k):
            raise OSError("brak setfacl")
        self.assertFalse(K.udostepnij(Path("/run/x"), "danaco-agent", katalog=True, uruchom=blad))


if __name__ == "__main__":
    unittest.main()
