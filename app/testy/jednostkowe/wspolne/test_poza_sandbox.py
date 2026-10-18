"""Polecenia poza sandboxem usługi (`wspolne/poza_sandbox.py`): wykonawca systemowy dostaje polecenie bez powłoki, podstawiony — w opakowaniu."""

import sys
import unittest
from unittest import mock

from danaco_diagnostic.rdzen import kontekst
from danaco_diagnostic.rdzen.kontekst import Kontekst
from danaco_diagnostic.wspolne import poza_sandbox

from ...pomoce.podstawa import PrzypadekZKatalogiem, ustawienia_probne


class TestUruchomieniaPozaSandboxem(PrzypadekZKatalogiem):
    def kontekst_podstawiony(self, wykonawca, **pola) -> Kontekst:
        return Kontekst(ustawienia_probne(self.katalog), wykonawca=wykonawca, **pola)

    def test_wykonawca_systemowy_dostaje_polecenie_bez_powloki_i_laczy_strumienie(self) -> None:
        k = Kontekst(ustawienia_probne(self.katalog))
        with mock.patch.object(kontekst, "polecenie_systemowe_z_bledami", return_value=(1, "odmowa")) as z_bledami:
            wynik = poza_sandbox.uruchom(k, ["ufw", "status", "numbered"], 12.0)
        self.assertEqual(wynik, (1, "odmowa"))
        z_bledami.assert_called_once_with([*poza_sandbox.POLECENIE_POZA_SANDBOX, "ufw", "status", "numbered"], 12.0)
        self.assertNotIn("sh", z_bledami.call_args.args[0][:1])

    def test_polecenie_poza_sandboxem_idzie_przez_systemd_run_z_stalym_opisem_jednostki(self) -> None:
        self.assertEqual(poza_sandbox.POLECENIE_POZA_SANDBOX[0], "systemd-run")
        opis = [a for a in poza_sandbox.POLECENIE_POZA_SANDBOX if a.startswith("--description=")]
        self.assertEqual(opis, ["--description=danaco-diagnostic: zarzadzanie serwerem"])
        self.assertIn("--pipe", poza_sandbox.POLECENIE_POZA_SANDBOX)
        self.assertIn("--wait", poza_sandbox.POLECENIE_POZA_SANDBOX)

    def test_osobny_wykonawca_z_bledami_dostaje_polecenie_wprost(self) -> None:
        zwykle: list[list[str]] = []
        z_bledami: list[list[str]] = []
        k = self.kontekst_podstawiony(lambda argv, czas_s: zwykle.append(argv) or (0, ""),
                                      wykonawca_z_bledami=lambda argv, czas_s: z_bledami.append(argv) or (0, "ok"))
        self.assertEqual(poza_sandbox.uruchom(k, ["userdel", "ktos"]), (0, "ok"))
        self.assertEqual((zwykle, z_bledami), ([], [[*poza_sandbox.POLECENIE_POZA_SANDBOX, "userdel", "ktos"]]))

    def test_podstawiony_wykonawca_bez_wariantu_z_bledami_dostaje_opakowanie(self) -> None:
        """Atrapy testów innych modułów rozpakowują `sh -c 'exec "$@" 2>&1'`, więc ten kształt zostaje dla podstawionych wykonawców."""
        wywolania: list[tuple[list[str], float]] = []
        postepy: list[int] = []
        k = self.kontekst_podstawiony(lambda argv, czas_s: wywolania.append((argv, czas_s)) or (3, "wyjscie"), postep=lambda: postepy.append(1))
        self.assertEqual(poza_sandbox.uruchom(k, ["chpasswd"]), (3, "wyjscie"))
        self.assertEqual(wywolania, [(["sh", "-c", 'exec "$@" 2>&1', "sh", *poza_sandbox.POLECENIE_POZA_SANDBOX, "chpasswd"], poza_sandbox.LIMIT_DOMYSLNY_S)])
        self.assertEqual(len(postepy), 1)

    def test_prawdziwe_polecenie_laczy_stderr_ze_stdout_bez_powloki(self) -> None:
        """Ten sam wykonawca systemowy, co w usłudze, na programie, który pisze na oba strumienie (bez `systemd-run`)."""
        k = Kontekst(ustawienia_probne(self.katalog))
        program = [sys.executable, "-c", "import sys; print('wyjscie'); print('blad', file=sys.stderr); sys.exit(2)"]
        with mock.patch.object(poza_sandbox, "POLECENIE_POZA_SANDBOX", ()):
            kod, tekst = poza_sandbox.uruchom(k, program, 10.0)
        self.assertEqual(kod, 2)
        self.assertEqual(sorted(tekst.split()), ["blad", "wyjscie"])


class TestOstatniegoWiersza(unittest.TestCase):
    def test_ostatni_niepusty_wiersz_wyjscia_jest_przyczyna_odmowy(self) -> None:
        self.assertEqual(poza_sandbox.ostatni_wiersz("pierwszy\n  przyczyna odmowy  \n\n"), "przyczyna odmowy")

    def test_pusty_tekst_daje_domyslny_opis(self) -> None:
        self.assertEqual(poza_sandbox.ostatni_wiersz(""), "brak opisu błędu")
        self.assertEqual(poza_sandbox.ostatni_wiersz("  \n \n", "nic"), "nic")


if __name__ == "__main__":
    unittest.main()
