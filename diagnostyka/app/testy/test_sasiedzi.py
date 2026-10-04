import json
import subprocess
import unittest
from unittest import mock

from diagnostyka import sasiedzi as modul
from diagnostyka.sasiedzi import Sasiedzi, ssh_jako
from diagnostyka.uwierzytelnianie import BladAkcji, Uwierzytelnianie

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne, zapisz_klucz

STAN_SASIADA = {"serwer": "danaco-server", "osiagalny": True, "zebrano": "2026-10-04T08:00:00Z"}


def proces(returncode: int = 0, stdout: bytes = b"") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=b"")


class PodstawaSasiadow(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        zapisz_klucz(self.katalog)
        self.u = ustawienia_probne(
            self.katalog,
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server"}],
        )
        self.uw = Uwierzytelnianie(self.u)
        self.sasiedzi = Sasiedzi(self.u, self.uw)
        self.sasiad = self.u.sasiedzi[0]

    def patch_run(self, side_effect=None, return_value=None) -> mock.Mock:
        zalozenie = mock.patch("diagnostyka.sasiedzi.subprocess.run", side_effect=side_effect, return_value=return_value)
        podmiana = zalozenie.start()
        self.addCleanup(zalozenie.stop)
        return podmiana

    def patch_http(self, wynik) -> None:
        zalozenie = mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=wynik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)


class TestBudowyPoleceniaSsh(unittest.TestCase):
    def test_setpriv_zamiast_runuser(self) -> None:
        polecenie = ssh_jako("admin", "danaco-server", "cat /run/danaco-diagnostyka/stan.json")
        self.assertEqual(
            polecenie,
            ["setpriv", "--reuid", "admin", "--regid", "admin", "--init-groups", "ssh",
             "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "danaco-server", "cat /run/danaco-diagnostyka/stan.json"],
        )
        self.assertNotIn("runuser", polecenie)

    def test_konto_i_polecenie_przechodza(self) -> None:
        polecenie = ssh_jako("obce-konto", "alias", "sudo -n /usr/local/sbin/danaco-diagnostyka wykonaj-podpisane")
        self.assertEqual(polecenie[:6], ["setpriv", "--reuid", "obce-konto", "--regid", "obce-konto", "--init-groups"])
        self.assertEqual(polecenie[-2:], ["alias", "sudo -n /usr/local/sbin/danaco-diagnostyka wykonaj-podpisane"])


class TestStanuSasiada(PodstawaSasiadow):
    def test_http_dziala_bez_siegania_po_ssh(self) -> None:
        self.patch_http((dict(STAN_SASIADA), 2.4))
        run = self.patch_run(side_effect=AssertionError("ssh nie powinno być użyte, gdy HTTP działa"))
        self.sasiedzi.odswiez(self.sasiad)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertEqual((stan.osiagalny, stan.droga, stan.opoznienie_ms), (True, "wireguard", 2.4))
        self.assertIsNone(stan.powod)
        run.assert_not_called()

    def test_spadek_na_ssh_uzywa_setpriv(self) -> None:
        self.patch_http(None)
        run = self.patch_run(return_value=proces(stdout=json.dumps(STAN_SASIADA).encode("utf-8")))
        self.sasiedzi.odswiez(self.sasiad)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertEqual((stan.osiagalny, stan.droga), (True, "ssh"))
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "setpriv")
        self.assertNotIn("runuser", argv)
        self.assertIn("danaco-server", argv)
        self.assertEqual(argv[-1], modul.POLECENIE_STANU_SSH)

    def test_obie_drogi_zawodza(self) -> None:
        self.patch_http(None)
        self.patch_run(return_value=proces(returncode=255))
        self.sasiedzi.odswiez(self.sasiad)
        stan = self.sasiedzi.stan("danaco-server")
        self.assertFalse(stan.osiagalny)
        self.assertEqual(stan.droga, "brak")
        self.assertIn("Brak połączenia z serwerem danaco-server", stan.powod)

    def test_ssh_z_niepasujacym_serwerem_jest_odrzucone(self) -> None:
        self.patch_http(None)
        self.patch_run(return_value=proces(stdout=json.dumps({"serwer": "ktos-inny"}).encode("utf-8")))
        self.sasiedzi.odswiez(self.sasiad)
        self.assertFalse(self.sasiedzi.stan("danaco-server").osiagalny)

    def test_ssh_pomijane_gdy_sasiad_bez_aliasu(self) -> None:
        bez_ssh = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        sasiedzi = Sasiedzi(bez_ssh, self.uw)
        with mock.patch.object(Sasiedzi, "_stan_przez_http", return_value=None):
            run = self.patch_run(side_effect=AssertionError("bez aliasu ssh nie wolno uruchamiać ssh"))
            sasiedzi.odswiez(bez_ssh.sasiedzi[0])
        run.assert_not_called()
        self.assertFalse(sasiedzi.stan("danaco-server").osiagalny)

    def test_odswiez_wszystkich_przezywa_blad(self) -> None:
        self.patch_http(None)
        self.patch_run(side_effect=OSError("brak setpriv"))
        self.sasiedzi.odswiez_wszystkich()
        self.assertFalse(self.sasiedzi.stan("danaco-server").osiagalny)


class TestPrzekazaniaPolecenia(PodstawaSasiadow):
    def tresc(self) -> dict:
        return {"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"}

    def test_droga_ssh_uzywa_setpriv_i_zwraca_odpowiedz(self) -> None:
        zalozenie = mock.patch.object(modul, "_port_otwarty", return_value=False)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        run = self.patch_run(return_value=proces(stdout=json.dumps({"ok": True, "komunikat": "zrobione"}).encode("utf-8")))
        odpowiedz = self.sasiedzi.wyslij_polecenie("danaco-server", self.tresc(), 30.0)
        self.assertEqual(odpowiedz, {"ok": True, "komunikat": "zrobione"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], "setpriv")
        self.assertNotIn("runuser", argv)
        self.assertEqual(argv[-1], modul.POLECENIE_AKCJI_SSH)
        wejscie = json.loads(run.call_args.kwargs["input"].decode("utf-8"))
        self.assertEqual(set(wejscie), {"tresc", "podpis"})

    def test_ssh_przekroczyl_czas(self) -> None:
        zalozenie = mock.patch.object(modul, "_port_otwarty", return_value=False)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.patch_run(side_effect=subprocess.TimeoutExpired(cmd="ssh", timeout=30.0))
        with self.assertRaises(BladAkcji) as kontekst:
            self.sasiedzi.wyslij_polecenie("danaco-server", self.tresc(), 30.0)
        self.assertEqual(kontekst.exception.kod, "serwer-niedostepny")

    def test_nieznany_serwer(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.sasiedzi.wyslij_polecenie("danaco-system", self.tresc(), 30.0)
        self.assertEqual(kontekst.exception.kod, "serwer-nieznany")


if __name__ == "__main__":
    unittest.main()
