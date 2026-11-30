# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Tryb konta usługi (W11 warunek 5, plan P6.5): ssh z konfiguracją usługi i asystent przez nakładkę usług Code CLI na koncie miejsca."""
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Tryb konta usługi: ssh z konfiguracją usługi i asystent przez nakładkę usług Code CLI na koncie miejsca."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import assistant_profile as P
from danaco_diagnostic import service_account as K
from danaco_diagnostic import neighbors


class TestTryb(unittest.TestCase):
    def test_tryb_tylko_na_koncie_uslugi(self):
        with mock.patch.object(K, "konto_procesu", return_value="danaco-diagnostic-service"):
            self.assertTrue(K.tryb_konta_uslugi())
        for konto in ("root", "admin", "danaco-nexus-agent"):
            with self.subTest(konto=konto), mock.patch.object(K, "konto_procesu", return_value=konto):
                self.assertFalse(K.tryb_konta_uslugi())

    def test_ssh_na_koncie_uslugi_przez_sudo_bez_setpriv(self):
        # Konto usługi nie ma CAP_SETUID: ssh do sąsiada idzie przez `sudo -n -u <konto>` (sasiedzi.jako_konto), a sąsiad
        # z `ssh_konfiguracja` dostaje `ssh -F` na koncie usługi (sasiedzi.ssh_do) — dawna ścieżka z -F w ssh_jako zastąpiona na main.
        with mock.patch.object(neighbors, "_dziala_jako_root", return_value=False):
            polecenie = neighbors.ssh_jako("danaco-nexus-agent", "danaco-nexus", "true")
        self.assertEqual(polecenie[:5], ["sudo", "-n", "-u", "danaco-nexus-agent", "ssh"])
        self.assertNotIn("setpriv", polecenie)
        self.assertEqual(polecenie[-2:], ["danaco-nexus", "true"])

    def test_ssh_jako_root_bez_zmian(self):
        with mock.patch.object(neighbors, "_dziala_jako_root", return_value=True):
            polecenie = neighbors.ssh_jako("danaco-nexus-agent", "danaco-nexus", "true")
        self.assertEqual(polecenie[:3], ["setpriv", "--reuid", "danaco-nexus-agent"])

    def test_polecenie_i_srodowisko_nakladki(self):
        polecenie = K.polecenie_nakladki(Path("/danaco-server/danaco-services/code-cli"), "danaco-nexus-agent", ["--output-format", "stream-json"])
        self.assertEqual(polecenie, ["sudo", "-n", "-u", "danaco-nexus-agent", "--", "/danaco-server/danaco-services/code-cli/bin/claude-z-miejsca-produkcja",
                                     "--output-format", "stream-json"])
        srodowisko = K.srodowisko_nakladki({"PATH": "/usr/bin"}, "danaco-official/asystent", "token", "/dane/konfiguracja")
        self.assertEqual(srodowisko["DANACO_PROFILE_SERVICE"], "danaco-official/asystent")
        self.assertEqual(srodowisko["CLAUDE_CONFIG_DIR"], "/dane/konfiguracja")
        self.assertEqual(srodowisko["CLAUDE_CODE_OAUTH_TOKEN"], "token")
        self.assertEqual(srodowisko["PATH"], "/usr/bin")

    def test_launcher_command_and_environment(self):
        command = K.polecenie_nakladki(Path("/danaco-nexus/danaco-services/danaco-code-cli"), "danaco-diagnostic-agent",
                                       ["--profile", "code-cli/danaco-diagnostic-agent", "-p", "--session-id", "s1"])
        self.assertEqual(command, ["/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher",
                                   "--profile", "code-cli/danaco-diagnostic-agent", "-p", "--session-id", "s1"])
        environment = K.srodowisko_nakladki({"PATH": "/usr/bin"}, "code-cli/danaco-diagnostic-agent", "token", "/dane/konfiguracja",
                                            launcher=True)
        self.assertEqual(environment, {"PATH": "/usr/bin"})

    def test_udostepnij(self):
        wywolania = []

        def setfacl(polecenie, **_):
            wywolania.append(polecenie)
            return subprocess.CompletedProcess(polecenie, 0)
        with mock.patch.object(K, "konto_procesu", return_value="danaco-diagnostic-service"):
            self.assertTrue(K.udostepnij(Path("/run/x"), "danaco-nexus-agent", katalog=True, uruchom=setfacl))
        self.assertTrue(K.udostepnij(Path("/run/x/plik"), "danaco-nexus-agent", katalog=False, uruchom=setfacl))
        self.assertEqual(wywolania[0], ["setfacl", "-m", "u:danaco-nexus-agent:rwx,d:u:danaco-nexus-agent:rwx,d:u:danaco-diagnostic-service:rwx", "--", "/run/x"])
        self.assertEqual(wywolania[1], ["setfacl", "-m", "u:danaco-nexus-agent:r", "--", "/run/x/plik"])

        def blad(*_a, **_k):
            raise OSError("brak setfacl")
        self.assertFalse(K.udostepnij(Path("/run/x"), "danaco-nexus-agent", katalog=True, uruchom=blad))


class TestLauncherProfile(unittest.TestCase):
    """Profil launchera: konfiguracja z próby na sucho `--check`, proces `launcher --profile <profil>`."""

    def check_result(self, profile="code-cli/danaco-diagnostic-agent", account="danaco-diagnostic-agent"):
        return {"profile": profile, "account": account, "result": "ok",
                "arguments": ["--model", "claude-opus-5-5", "--effort", "low", "--max-turns", "1000", "--settings", "/x/settings.json"]}

    def test_check_result_becomes_launch_command(self):
        launcher = Path(sys.executable)
        command = P.from_launcher_check(self.check_result(), "code-cli/danaco-diagnostic-agent", launcher)
        self.assertTrue(command.launcher)
        self.assertEqual(command.argumenty, ("--profile", "code-cli/danaco-diagnostic-agent"))
        self.assertEqual(command.konto, "danaco-diagnostic-agent")
        self.assertEqual((command.model, command.wysilek, command.maks_krokow), ("claude-opus-5-5", "low", 1000))
        self.assertIsNone(command.ustawienia)
        self.assertEqual(command.zmienne, ())

    def test_check_result_errors(self):
        launcher = Path(sys.executable)
        for data in ({"result": "blad"}, {**self.check_result(), "profile": "inny/profil"}, {**self.check_result(), "account": ""},
                     {**self.check_result(), "arguments": "x"}):
            with self.subTest(data=data), self.assertRaises(P.BladMiejsca):
                P.from_launcher_check(data, "code-cli/danaco-diagnostic-agent", launcher)

    def test_load_runs_launcher_check(self):
        calls = []

        def run(command, **_):
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, json.dumps(self.check_result()).encode(), b"")
        with mock.patch.object(P.os, "access", return_value=True):
            command = P.wczytaj(P.LAUNCHER, "code-cli/danaco-diagnostic-agent", uruchom=run)
        self.assertEqual(calls, [[str(P.LAUNCHER), "--check", "code-cli/danaco-diagnostic-agent"]])
        self.assertEqual(command.program, str(P.LAUNCHER))


if __name__ == "__main__":
    unittest.main()
