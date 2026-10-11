"""Narzędzie wydań na serwerze innym niż serwer testów: testy i przedsionek idą przez SSH na danaco-nexus (tam jest Chromium)."""

import contextlib
import io
import shutil
import subprocess
import tarfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
KATALOG_ZDALNY = "/danaco-nexus/danaco-cache/konta/admin/tmp/danaco-wydanie.AbC123"


def _wydanie(sciezka: Path = KATALOG_APLIKACJI / "danaco-diagnostic-wydanie"):
    loader = SourceFileLoader("danaco_diagnostic_wydanie", str(sciezka))
    modul = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(modul)
    return modul


def _tar(**pliki: bytes) -> bytes:
    bufor = io.BytesIO()
    with tarfile.open(fileobj=bufor, mode="w") as tar:
        for nazwa, tresc in pliki.items():
            wpis = tarfile.TarInfo(nazwa)
            wpis.size = len(tresc)
            tar.addfile(wpis, io.BytesIO(tresc))
    return bufor.getvalue()


class SerwerTestowPodrobiony:
    """Zamiennik `subprocess.run`: zapisuje wywołania i odpowiada tak, jak odpowiedziałby serwer testów."""

    def __init__(self, kod_testow: int = 0, katalog: str = KATALOG_ZDALNY) -> None:
        self.wywolania: list[dict] = []
        self.kod_testow = kod_testow
        self.katalog = katalog

    def __call__(self, polecenie, **opcje):
        self.wywolania.append({"polecenie": polecenie, **opcje})
        skrypt = polecenie[-1] if polecenie[0] == "ssh" else ""
        if polecenie[0] == "git":
            return subprocess.CompletedProcess(polecenie, 0, stdout=_tar(**{"app/WERSJA.szablon": b"x"}))
        if "mktemp" in skrypt:
            return subprocess.CompletedProcess(polecenie, 0, stdout=self.katalog + "\n")
        if "testy.rownolegle" in skrypt:
            return subprocess.CompletedProcess(polecenie, self.kod_testow, stdout="Podsumowanie: wszystko\n")
        if "uruchom.sh" in skrypt:
            opcje["stdout"].write("OK logowanie\n")
            return subprocess.CompletedProcess(polecenie, self.kod_testow)
        if "tar -C" in skrypt:
            return subprocess.CompletedProcess(polecenie, 0, stdout=_tar(**{"e2e-pulpit.png": b"PNG"}))
        return subprocess.CompletedProcess(polecenie, 0, stdout="")

    def skrypty(self) -> list[str]:
        return [w["polecenie"][-1] for w in self.wywolania if w["polecenie"][0] == "ssh"]


class TestNaInnymSerwerzeNizTestowy(unittest.TestCase):
    def setUp(self) -> None:
        self.wydanie = _wydanie()
        self.wydanie.NAZWA_SERWERA = "danaco-server"
        self.serwer = SerwerTestowPodrobiony()
        self.git = mock.patch.object(self.wydanie, "git", return_value="83e5f3c")
        self.git.start()
        self.addCleanup(self.git.stop)
        self.run = mock.patch.object(self.wydanie.subprocess, "run", self.serwer)
        self.run.start()
        self.addCleanup(self.run.stop)

    def test_testy_ida_przez_ssh_na_serwer_testow_z_kodem_commita(self) -> None:
        ok, wyjscie = self.wydanie.testy("jednostkowe")
        self.assertTrue(ok)
        self.assertEqual(wyjscie, "Podsumowanie: wszystko")
        ssh = [w["polecenie"] for w in self.serwer.wywolania if w["polecenie"][0] == "ssh"]
        self.assertTrue(all("danaco-nexus" in polecenie and "BatchMode=yes" in polecenie for polecenie in ssh))
        skrypty = self.serwer.skrypty()
        self.assertIn(f"cd {KATALOG_ZDALNY}/app && PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m testy.rownolegle jednostkowe", " ".join(skrypty).replace("bash -lc ", ""))
        wysylka = next(w for w in self.serwer.wywolania if "tar -x" in w["polecenie"][-1])
        self.assertIn(b"WERSJA.szablon", wysylka["input"])
        self.assertIn("83e5f3c", wysylka["polecenie"][-1])

    def test_katalog_roboczy_trafia_do_kosza_takze_po_niezaliczonych_testach(self) -> None:
        self.serwer.kod_testow = 1
        ok, _ = self.wydanie.testy("przegladarkowe")
        self.assertFalse(ok)
        self.assertIn(KATALOG_ZDALNY, self.serwer.skrypty()[-1])
        self.assertIn("rm -r --", self.serwer.skrypty()[-1])

    def test_przedsionek_zbiera_dziennik_i_zrzuty_ekranu_z_serwera_testow(self) -> None:
        with TemporaryDirectory() as katalog:
            wynik = Path(katalog)
            with (wynik / "dziennik.txt").open("w", encoding="utf-8") as dziennik:
                kod = self.wydanie.uruchom_przedsionek(Path(katalog) / "83e5f3c", wynik, dziennik)
            self.assertEqual(kod, 0)
            self.assertEqual((wynik / "dziennik.txt").read_text(encoding="utf-8"), "OK logowanie\n")
            self.assertEqual((wynik / "e2e-pulpit.png").read_bytes(), b"PNG")
        uruchomienie = next(s for s in self.serwer.skrypty() if "uruchom.sh" in s)
        self.assertIn(f"DANACO_E2E_APLIKACJA={KATALOG_ZDALNY}/app", uruchomienie)
        self.assertIn(f"{KATALOG_ZDALNY}/app/testy/e2e/uruchom.sh {KATALOG_ZDALNY}/ostatni-test", uruchomienie)

    def test_odrzuca_katalog_roboczy_spoza_wzorca(self) -> None:
        self.serwer.katalog = "/tmp/cokolwiek"
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()), self.wydanie.kopia_na_serwerze_testow("83e5f3c"):
            self.fail("kopia nie powinna powstać")
        self.assertFalse([s for s in self.serwer.skrypty() if "rm -r" in s])


class TestNaSerwerzeTestowym(unittest.TestCase):
    def test_testy_ida_lokalnie_bez_ssh(self) -> None:
        wydanie = _wydanie()
        wydanie.NAZWA_SERWERA = wydanie.SERWER_TESTOW
        serwer = SerwerTestowPodrobiony()
        serwer_run = mock.patch.object(wydanie.subprocess, "run", lambda polecenie, **opcje: subprocess.CompletedProcess(polecenie, 0, stdout="Ran 1 test\n"))
        with serwer_run:
            ok, wyjscie = wydanie.testy("jednostkowe")
        self.assertEqual((ok, wyjscie), (True, "Ran 1 test"))
        self.assertEqual(serwer.wywolania, [])


class TestKatalogProjektu(unittest.TestCase):
    def test_poza_drzewem_projektu_katalog_jest_zawsze_projektem_na_danaco_server(self) -> None:
        """Projekt (repozytorium, wydania, przedsionek) leży tylko na danaco-server, także gdy narzędzie uruchomiono na innym serwerze."""
        with TemporaryDirectory() as katalog:
            kopia = Path(katalog) / "app" / "danaco-diagnostic-wydanie"
            kopia.parent.mkdir()
            shutil.copy(KATALOG_APLIKACJI / "danaco-diagnostic-wydanie", kopia)
            with mock.patch("socket.gethostname", return_value="danaco-nexus"):
                wydanie = _wydanie(kopia)
        self.assertEqual(wydanie.NAZWA_SERWERA, "danaco-nexus")
        self.assertEqual(wydanie.PROJEKT, Path("/danaco-server/danaco-projects/danaco-diagnostic"))


class TestInstalacjiProdukcji(unittest.TestCase):
    def test_komunikaty_o_przeniesieniu_ukladu_trafiaja_na_ekran_wydania(self) -> None:
        wydanie = _wydanie()
        wynik = subprocess.CompletedProcess([], 0, stdout="-- Katalog wyjścia przeniesiony: /a → /b.\n-- Dziennik akcji przeniesiony: /c → /d.\n"
                                             "-- Program wdrożony w /b (wersja x).\n-- Pliki systemowe: /e\n", stderr="")
        with mock.patch.object(wydanie, "serwery_produkcji", return_value=[]), mock.patch.object(wydanie.subprocess, "run", return_value=wynik), \
                contextlib.redirect_stdout(io.StringIO()) as ekran:
            wydanie.zainstaluj(Path("/releases/x"))
        wyjscie = ekran.getvalue()
        self.assertIn("Katalog wyjścia przeniesiony: /a → /b", wyjscie)
        self.assertIn("Dziennik akcji przeniesiony: /c → /d", wyjscie)
        self.assertNotIn("Pliki systemowe", wyjscie)


if __name__ == "__main__":
    unittest.main()
