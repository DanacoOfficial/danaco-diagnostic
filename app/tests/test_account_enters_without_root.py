# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import os
import pwd
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import terminal_directory


class KontoWejdzieBezRoota(unittest.TestCase):
    """Usługa na koncie bez roota (danaco-diagnostic-service) nie zmieni tożsamości: dostęp cudzego konta ocenia według praw katalogów.
    Dawniej przepuszczała każdy katalog cudzego konta, więc terminal startował w katalogu, do którego konto nie wejdzie."""

    def setUp(self) -> None:
        # Katalog próbny pod /tmp: katalogi tymczasowe kont bywają zamknięte (0700) dla innych kont, więc „nobody” nie doszedłby do żadnego.
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.korzen = Path(tmp.name)
        os.chmod(self.korzen, 0o755)
        self.obce = pwd.getpwnam("nobody")

    def test_katalog_zamkniety_dla_innych_blokuje(self) -> None:
        zamkniety = self.korzen / "zamkniety"
        zamkniety.mkdir(mode=0o700)
        with mock.patch.object(os, "geteuid", return_value=os.getuid() or 1000):
            self.assertFalse(terminal_directory._wejdzie_wedlug_praw(str(zamkniety), self.obce))

    def test_katalog_z_prawem_wykonania_dla_innych_przepuszcza(self) -> None:
        otwarty = self.korzen / "otwarty"
        otwarty.mkdir(mode=0o711)
        self.assertTrue(terminal_directory._wejdzie_wedlug_praw(str(otwarty), self.obce))

    def test_zamkniety_przodek_blokuje_otwarty_katalog(self) -> None:
        przodek = self.korzen / "przodek"
        przodek.mkdir(mode=0o711)
        (przodek / "w-srodku").mkdir(mode=0o755)
        os.chmod(przodek, 0o700)
        self.addCleanup(os.chmod, przodek, 0o755)
        self.assertFalse(terminal_directory._wejdzie_wedlug_praw(str(przodek / "w-srodku"), self.obce))

    def test_konto_root_zawsze(self) -> None:
        self.assertTrue(terminal_directory._wejdzie_wedlug_praw("/root", pwd.getpwnam("root")))


if __name__ == "__main__":
    unittest.main()
