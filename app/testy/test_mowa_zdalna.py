"""Mowa na sąsiedzie (`domeny/asystent/mowa_zdalna.py`): wybór sąsiada z ustawień, stałe polecenia SSH dla programów mowy, opisy błędów z kodów wyjścia
i sprawdzenie plików na sąsiedzie. Polecenie SSH i uruchomienie jednorazowe pochodzą z wykonawcy zdalnego (`serwery/zdalne.py`)."""

import dataclasses
import shlex
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import mowa_google, mowa_zdalna
from danaco_diagnostic.domeny.asystent import mowa_zdalna as modul
from danaco_diagnostic.domeny.serwery import zdalne
from danaco_diagnostic.kontekst import SRODOWISKO_POLECEN
from danaco_diagnostic.ustawienia import Ustawienia

from .podstawa import PrzypadekZKatalogiem, ustawienia_probne

MOWA = {"mowa_serwer": "danaco-nexus", "python_rozpoznawania": "/n/python", "model_rozpoznawania": "/n/model", "piper": "/n/piper", "glos": "/n/g y.onnx"}


def sasiad(**pola: object) -> dict[str, object]:
    return {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": "danaco-official", **pola}


class TestWyboruSasiada(PrzypadekZKatalogiem):
    def ustawienia(self, mowa: dict[str, object] | None = None, **pola_sasiada: object) -> Ustawienia:
        return ustawienia_probne(self.katalog, asystent={"mowa": MOWA if mowa is None else mowa}, sasiedzi=[sasiad(**pola_sasiada)])

    def test_sasiad_z_ustawienia_mowa_serwer(self) -> None:
        zdalny = modul.mowa_zdalna(self.ustawienia(ssh_konfiguracja="/etc/danaco/ssh/config"))
        self.assertEqual(zdalny, modul.SasiadMowy("danaco-nexus", "danaco-official", "danaco-nexus", "/etc/danaco/ssh/config"))

    def test_bez_pliku_konfiguracji_ssh_konto_sasiada_ze_swoim_config(self) -> None:
        self.assertEqual(modul.mowa_zdalna(self.ustawienia()), modul.SasiadMowy("danaco-nexus", "danaco-official", "danaco-nexus", None))

    def test_bez_ustawienia_mowa_dziala_lokalnie(self) -> None:
        self.assertIsNone(modul.mowa_zdalna(self.ustawienia({**MOWA, "mowa_serwer": ""})))

    def test_sasiad_wylaczony_bez_ssh_albo_usuniety_po_wczytaniu_to_mowa_lokalna(self) -> None:
        u = self.ustawienia()
        pierwszy = u.sasiedzi[0]
        for opis, zmieniony in (("wyłączony", dataclasses.replace(u, sasiedzi=(dataclasses.replace(pierwszy, wylaczony=True),))),
                                ("bez ssh", dataclasses.replace(u, sasiedzi=(dataclasses.replace(pierwszy, ssh=""),))),
                                ("usunięty", dataclasses.replace(u, sasiedzi=()))):
            with self.subTest(sasiad=opis):
                self.assertIsNone(modul.mowa_zdalna(zmieniony))


class TestPolecenSsh(unittest.TestCase):
    ZDALNY = modul.SasiadMowy("danaco-nexus", "danaco-official", "danaco-nexus")
    Z_PLIKIEM = modul.SasiadMowy("danaco-nexus", "danaco-official", "danaco-nexus", "/etc/danaco/ssh/config")

    def test_sasiad_mowy_jest_tym_samym_sasiadem_dla_wykonawcy(self) -> None:
        sasiad_wykonawcy = self.Z_PLIKIEM.jako_sasiad()
        self.assertEqual((sasiad_wykonawcy.serwer, sasiad_wykonawcy.ssh, sasiad_wykonawcy.ssh_konto, sasiad_wykonawcy.ssh_konfiguracja),
                         ("danaco-nexus", "danaco-nexus", "danaco-official", "/etc/danaco/ssh/config"))
        self.assertEqual(sasiad_wykonawcy.adresy, ())

    def test_polecenie_ssh_to_polecenie_wykonawcy_dla_tego_sasiada(self) -> None:
        for zdalny in (self.ZDALNY, self.Z_PLIKIEM):
            with self.subTest(konfiguracja=zdalny.konfiguracja):
                self.assertEqual(modul.polecenie_ssh(zdalny, "echo x"), zdalne.polecenie_ssh(zdalny.jako_sasiad(), "echo x"))

    def test_ssh_z_plikiem_konfiguracji_idzie_na_koncie_uslugi(self) -> None:
        polecenie = modul.polecenie_ssh(self.Z_PLIKIEM, "echo x")
        self.assertEqual(polecenie, ["ssh", "-F", "/etc/danaco/ssh/config", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "danaco-nexus", "echo x"])

    def test_ssh_bez_pliku_konfiguracji_zmienia_konto_na_konto_sasiada(self) -> None:
        polecenie = modul.polecenie_ssh(self.ZDALNY, "echo x")
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", "danaco-official", "--regid", "danaco-official", "--init-groups", "ssh"])
        self.assertEqual(polecenie[-2:], ["danaco-nexus", "echo x"])

    def test_stale_polecenia_rozpoznawania_i_syntezy(self) -> None:
        m = dataclasses.replace(ustawienia_probne(Path("/x"), asystent={"mowa": MOWA}, sasiedzi=[sasiad()]).asystent.mowa, limit_czasu_s=90)
        self.assertEqual(shlex.split(modul.polecenie_rozpoznawania(m, "print(1)")), ["timeout", "-k", "5", "90", "/n/python", "-I", "-c", "print(1)"])
        piper = modul.polecenie_piper(m, 1.25)
        self.assertEqual(piper[:5], ["/n/piper", "-q", "-m", "/n/g y.onnx", "--sentence_silence"])
        self.assertIn("0.800", piper)
        self.assertEqual(shlex.split(modul.polecenie_syntezy(m, 1.25)), ["timeout", "-k", "5", "90", *piper])

    def test_opis_bledu_z_kodu_wyjscia_ssh_i_timeout(self) -> None:
        self.assertEqual(modul.opis_bledu(self.ZDALNY, 255), "brak połączenia SSH z serwerem danaco-nexus")
        self.assertEqual(modul.opis_bledu(self.ZDALNY, 127), "na serwerze danaco-nexus nie ma programu mowy albo środowiska Pythona")
        self.assertEqual(modul.opis_bledu(self.ZDALNY, 124), "program mowy na serwerze danaco-nexus przekroczył limit czasu")
        self.assertIsNone(modul.opis_bledu(self.ZDALNY, 1))
        self.assertIsNone(modul.opis_bledu(self.ZDALNY, 0))


class TestBrakujacychPlikow(unittest.TestCase):
    ZDALNY = modul.SasiadMowy("danaco-nexus", "danaco-official", "danaco-nexus")
    SCIEZKI = [Path("/n/python"), Path("/n/model"), Path("/n/g y.onnx")]

    def sprawdz(self, **opcje: object) -> tuple[list[Path] | None, mock.Mock]:
        with mock.patch.object(subprocess, "run", **opcje) as uruchom:
            return modul.brakujace_pliki(self.ZDALNY, self.SCIEZKI), uruchom

    def test_wynik_to_sciezki_wypisane_przez_sasiada(self) -> None:
        brak, _ = self.sprawdz(return_value=subprocess.CompletedProcess([], 0, stdout=b"/n/model\n/n/g y.onnx\n", stderr=b""))
        self.assertEqual(brak, [Path("/n/model"), Path("/n/g y.onnx")])

    def test_wszystko_jest_gdy_sasiad_nic_nie_wypisal(self) -> None:
        brak, _ = self.sprawdz(return_value=subprocess.CompletedProcess([], 0, stdout=b"", stderr=b""))
        self.assertEqual(brak, [])

    def test_jedno_krotkie_polaczenie_ze_stalym_poleceniem_i_opcjami_uruchomienia(self) -> None:
        _, uruchom = self.sprawdz(return_value=subprocess.CompletedProcess([], 0, stdout=b"", stderr=b""))
        uruchom.assert_called_once()
        polecenie, opcje = uruchom.call_args.args[0], uruchom.call_args.kwargs
        self.assertEqual(polecenie[-1], "for p in /n/python /n/model '/n/g y.onnx'; do [ -e \"$p\" ] || echo \"$p\"; done")
        self.assertEqual(polecenie[-2], "danaco-nexus")
        self.assertEqual(opcje, {"capture_output": True, "timeout": modul.LIMIT_SPRAWDZENIA_S, "env": SRODOWISKO_POLECEN, "check": False, "stdin": subprocess.DEVNULL})

    def test_nie_udalo_sie_sprawdzic_to_none(self) -> None:
        for opcje in ({"return_value": subprocess.CompletedProcess([], 255, stdout=b"/n/model\n", stderr=b"")}, {"side_effect": subprocess.TimeoutExpired("ssh", 15)},
                      {"side_effect": FileNotFoundError(2, "brak")}, {"side_effect": OSError("brak")}):
            with self.subTest(opcje=opcje):
                self.assertIsNone(self.sprawdz(**opcje)[0])


class TestJednegoZrodlaKoduSsh(unittest.TestCase):
    def test_kod_bledu_ssh_pochodzi_z_wykonawcy_zdalnego(self) -> None:
        self.assertEqual((modul.KOD_BLEDU_SSH, zdalne.KOD_BLEDU_SSH), (255, 255))
        self.assertEqual((mowa_google.KOD_BLEDU_SSH, mowa_google.KOD_BRAKU_POLECENIA), (modul.KOD_BLEDU_SSH, modul.KOD_BRAKU_POLECENIA))

    def test_dawna_sciezka_to_ten_sam_modul(self) -> None:
        self.assertIs(mowa_zdalna, modul)

    def test_modul_nie_buduje_polecen_ssh_sam(self) -> None:
        zrodlo = Path(modul.__file__).read_text(encoding="utf-8")
        self.assertNotIn("ssh_do", zrodlo)
        self.assertNotIn("sasiedzi", zrodlo)


if __name__ == "__main__":
    unittest.main()
