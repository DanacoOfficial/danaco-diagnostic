# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import service_permissions


class UprawnieniaUslugi(unittest.TestCase):
    """Konto usługi bez roota z CAP_CHOWN (jednostka danaco-diagnostic na danaco-server od 14.10) ma przekazywać katalog asystenta kontu miejsca."""

    def status(self, cap_eff: str) -> str:
        katalog = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, katalog, ignore_errors=True)
        self.addCleanup(lambda: [p.unlink() for p in katalog.iterdir()] and None)
        plik = katalog / "status"
        plik.write_text(f"Name:\tpython3\nUid:\t999\t999\t999\t999\nCapInh:\t0000000000000000\nCapEff:\t{cap_eff}\n", encoding="ascii")
        return str(plik)

    def test_konto_usługi_z_cap_chown_może_zmieniać_właściciela(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            # Uprawnienia z jednostki: CAP_CHOWN (0), CAP_DAC_OVERRIDE (1), CAP_DAC_READ_SEARCH (2), CAP_FOWNER (3), CAP_KILL (5) …
            self.assertTrue(service_permissions.moze_zmieniac_wlasciciela(self.status("00000020a080102f")))

    def test_konto_bez_cap_chown_nie_może(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            self.assertFalse(service_permissions.moze_zmieniac_wlasciciela(self.status("0000000000000006")))

    def test_root_zawsze_może(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=0):
            self.assertTrue(service_permissions.moze_zmieniac_wlasciciela("/nie/ma/takiego/pliku"))

    def test_nieczytelny_status_to_brak_uprawnienia(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            self.assertFalse(service_permissions.moze_zmieniac_wlasciciela("/nie/ma/takiego/pliku"))
            self.assertFalse(service_permissions.moze_zmieniac_wlasciciela(self.status("zle")))

    def test_bieżący_proces_odczytuje_własny_status(self) -> None:
        # Na serwerze testów: wynik zgodny z tym, czy proces jest rootem albo ma CAP_CHOWN — wywołanie nie zgłasza wyjątku.
        self.assertIsInstance(service_permissions.moze_zmieniac_wlasciciela(), bool)


if __name__ == "__main__":
    unittest.main()
