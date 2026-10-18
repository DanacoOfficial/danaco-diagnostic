import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic.rdzen import uprawnienia_uslugi

# Zbiór efektywny uprawnień z jednostki: CAP_CHOWN (0), CAP_DAC_OVERRIDE (1), CAP_DAC_READ_SEARCH (2), CAP_FOWNER (3), CAP_KILL (5) i dalsze.
ZBIOR_Z_CAP_CHOWN = "00000020a080102f"
ZBIOR_BEZ_CAP_CHOWN = "0000000000000006"


class TestUprawnienUslugi(unittest.TestCase):
    """Konto usługi bez roota z CAP_CHOWN (jednostka danaco-diagnostic na danaco-server) ma przekazywać katalog asystenta kontu miejsca."""

    def status(self, cap_eff: str) -> str:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        plik = Path(katalog.name) / "status"
        plik.write_text(f"Name:\tpython3\nUid:\t999\t999\t999\t999\nCapInh:\t0000000000000000\nCapEff:\t{cap_eff}\n", encoding="ascii")
        return str(plik)

    def test_konto_uslugi_z_cap_chown_moze_zmieniac_wlasciciela(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            self.assertTrue(uprawnienia_uslugi.moze_zmieniac_wlasciciela(self.status(ZBIOR_Z_CAP_CHOWN)))

    def test_konto_bez_cap_chown_nie_moze(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            self.assertFalse(uprawnienia_uslugi.moze_zmieniac_wlasciciela(self.status(ZBIOR_BEZ_CAP_CHOWN)))

    def test_root_zawsze_moze(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=0):
            self.assertTrue(uprawnienia_uslugi.moze_zmieniac_wlasciciela("/nie/ma/takiego/pliku"))

    def test_nieczytelny_status_to_brak_uprawnienia(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            self.assertFalse(uprawnienia_uslugi.moze_zmieniac_wlasciciela("/nie/ma/takiego/pliku"))
            self.assertFalse(uprawnienia_uslugi.moze_zmieniac_wlasciciela(self.status("zle")))

    def test_inne_uprawnienie_jest_sprawdzane_po_numerze_bitu(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=999):
            plik = self.status(ZBIOR_BEZ_CAP_CHOWN)
            self.assertTrue(uprawnienia_uslugi.ma_uprawnienie(1, plik))
            self.assertFalse(uprawnienia_uslugi.ma_uprawnienie(0, plik))

    def test_bez_sciezki_czyta_status_biezacego_procesu(self) -> None:
        """Wywołanie bez argumentu otwiera `/proc/self/status` (tu podstawiony) i ocenia wiersz `CapEff`."""
        for zbior, oczekiwane in ((ZBIOR_Z_CAP_CHOWN, True), (ZBIOR_BEZ_CAP_CHOWN, False)):
            with self.subTest(zbior), mock.patch.object(os, "geteuid", return_value=999):
                podstawiony = mock.mock_open(read_data=f"Name:\tpython3\nCapEff:\t{zbior}\n")
                with mock.patch("builtins.open", podstawiony):
                    self.assertIs(uprawnienia_uslugi.moze_zmieniac_wlasciciela(), oczekiwane)
                podstawiony.assert_called_once_with("/proc/self/status", encoding="ascii")


if __name__ == "__main__":
    unittest.main()
