# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Polecenie miejsc Code CLI podane jako dowiązanie do launchera (/usr/local/sbin/danaco-code-cli) używa flagi launchera."""

import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import assistant_profile


class TestLauncherSymlink(unittest.TestCase):
    def _command(self, code_cli: Path) -> list[str]:
        captured = []

        def run(command, **_):
            captured.append(command)
            raise FileNotFoundError(command[0])

        with self.assertRaises(assistant_profile.BladMiejsca):
            assistant_profile.wczytaj(code_cli, "code-cli/danaco-diagnostic-agent", uruchom=run)
        return captured[0]

    def test_symlink_to_launcher_runs_launcher_file_with_check_flag(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / assistant_profile.LAUNCHER.name
            target.write_text("")
            link = Path(root) / "danaco-code-cli"
            link.symlink_to(target)
            self.assertEqual(self._command(link), [str(target.resolve()), assistant_profile.CHECK_FLAG, "code-cli/danaco-diagnostic-agent"])

    def test_other_program_uses_command_subcommand(self):
        with tempfile.TemporaryDirectory() as root:
            program = Path(root) / "danaco-code-cli"
            program.write_text("")
            self.assertEqual(self._command(program), [str(program), "command", "code-cli/danaco-diagnostic-agent"])


if __name__ == "__main__":
    unittest.main()
