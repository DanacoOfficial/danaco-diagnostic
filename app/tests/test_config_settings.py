# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Ustawienia zakładki Danaco Config (`danaco_config`): wartości domyślne, ścieżki pochodne i odrzucanie niepoprawnych pól."""

import unittest
from unittest import mock
from pathlib import Path

from danaco_diagnostic.settings import BladUstawien, z_slownika

PODSTAWA = {"serwer": "danaco-nexus", "wyjscie": "/danaco-nexus/danaco-services/danaco-diagnostic"}


def ustawienia(**config: object):
    return z_slownika({**PODSTAWA, "danaco_config": config})


class TestUstawienConfig(unittest.TestCase):
    def test_wartosci_domyslne(self) -> None:
        u = z_slownika(PODSTAWA)
        c = u.danaco_config
        self.assertTrue(c.przechwytywanie)
        self.assertEqual((c.poziom_alarmow, c.retencja_dni, c.co_ile_skanu_kodu_s), ("ostrzezenie", 30, 6 * 3600))
        self.assertEqual(c.znaczniki_prob, ("danaco-tester.", "danaco-proba-miejsca."))
        self.assertFalse(c.publikacja.wlaczona)
        self.assertEqual((c.publikacja.zdalne, c.publikacja.galaz, c.publikacja.gh_config_dir), ("origin", "main", None))
        self.assertEqual(c.repozytorium, c.korzen / "danaco-code-cli-config")
        self.assertEqual(c.program, Path("/usr/local/sbin/danaco-code-cli"))
        self.assertEqual(u.katalog_danych_config, Path("/danaco-nexus/danaco-services/danaco-diagnostic/data/danaco-config"))

    def test_nadpisania(self) -> None:
        c = ustawienia(
            korzen="/x/danaco-config", magazyn="/x/code-cli", katalogi_kodu=["/x/projekty", "/y"], przechwytywanie=False, retencja_dni=7, poziom_alarmow="informacja",
            publikacja={"wlaczona": True, "zdalne": "github", "galaz": "main", "gh_config_dir": "/x/gh"},
        ).danaco_config
        self.assertEqual((c.korzen, c.magazyn, c.katalogi_kodu), (Path("/x/danaco-config"), Path("/x/code-cli"), (Path("/x/projekty"), Path("/y"))))
        self.assertEqual((c.przechwytywanie, c.retencja_dni, c.poziom_alarmow), (False, 7, "informacja"))
        self.assertEqual((c.publikacja.wlaczona, c.publikacja.zdalne, c.publikacja.gh_config_dir), (True, "github", Path("/x/gh")))

    def test_klucz_ssh_publikacji_to_poswiadczenia_i_git_ssh_command(self) -> None:
        u = ustawienia(publikacja={"wlaczona": True, "klucz_ssh": "/etc/danaco/secrets/klucz repo"})
        c = u.danaco_config
        self.assertEqual((c.publikacja.klucz_ssh, c.publikacja.poswiadczenia), (Path("/etc/danaco/secrets/klucz repo"), True))
        self.assertFalse(ustawienia(publikacja={"wlaczona": True}).danaco_config.publikacja.poswiadczenia)
        with self.assertRaises(BladUstawien):
            ustawienia(publikacja={"klucz_ssh": "wzgledny"})
        from danaco_diagnostic import config_git
        wywolania = []
        with mock.patch.object(config_git.git_repozytorium, "otworz_repozytorium", return_value=object()), mock.patch.object(config_git.git_repozytorium, "uruchom", side_effect=lambda *a, **k: wywolania.append(k) or mock.Mock(returncode=0, stdout=b"", stderr=b"")):
            config_git.git(u, "push", "origin", "HEAD:refs/heads/main", siec=True)
        self.assertEqual(wywolania[0]["srodowisko"]["GIT_SSH_COMMAND"],
                         "ssh -i '/etc/danaco/secrets/klucz repo' -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes")
        self.assertIn("core.sshCommand=ssh", wywolania[0]["ustawienia"], "core.sshCommand z repozytorium nadal pominięte (środowisko ma pierwszeństwo)")

    def test_niepoprawne_wartosci_sa_odrzucone(self) -> None:
        zle = [
            {"nieznane": 1}, {"przechwytywanie": "tak"}, {"poziom_alarmow": "glosny"}, {"katalogi_kodu": ["wzgledna"]}, {"katalogi_kodu": "x"}, {"korzen": "wzgledna"},
            {"retencja_dni": 0}, {"retencja_dni": 400}, {"co_ile_skanu_kodu_s": 5}, {"publikacja": {"wlaczona": "tak"}}, {"publikacja": {"zdalne": "-zle"}},
            {"publikacja": {"galaz": "a b"}}, {"publikacja": {"x": 1}}, {"publikacja": {"gh_config_dir": "wzgledna"}}, {"publikacja": []},
        ]
        for config in zle:
            with self.subTest(config=config), self.assertRaises(BladUstawien):
                ustawienia(**config)

    def test_danaco_config_nie_jest_nieznanym_polem_najwyzszego_poziomu(self) -> None:
        self.assertIsNotNone(z_slownika({**PODSTAWA, "danaco_config": {}}))
        with self.assertRaises(BladUstawien):
            z_slownika({**PODSTAWA, "danaco_konfig": {}})


if __name__ == "__main__":
    unittest.main()
