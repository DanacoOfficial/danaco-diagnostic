# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Narzędzie wydań na serwerze innym niż serwer testów: testy i staging idą przez SSH na danaco-nexus (tam jest Chromium)."""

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


def _wydanie(sciezka: Path = KATALOG_APLIKACJI / "danaco-diagnostic-release"):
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
        if "tests.parallel" in skrypt:
            return subprocess.CompletedProcess(polecenie, self.kod_testow, stdout="Podsumowanie: wszystko\n")
        if "run.sh" in skrypt:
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
        self.assertIn(f"cd {KATALOG_ZDALNY}/app && PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m tests.parallel jednostkowe", " ".join(skrypty).replace("bash -lc ", ""))
        wysylka = next(w for w in self.serwer.wywolania if "tar -x" in w["polecenie"][-1])
        self.assertIn(b"WERSJA.szablon", wysylka["input"])
        self.assertIn("83e5f3c", wysylka["polecenie"][-1])

    def test_katalog_roboczy_trafia_do_kosza_takze_po_niezaliczonych_testach(self) -> None:
        self.serwer.kod_testow = 1
        ok, _ = self.wydanie.testy("przegladarkowe")
        self.assertFalse(ok)
        self.assertIn(KATALOG_ZDALNY, self.serwer.skrypty()[-1])
        self.assertIn("rm -r --", self.serwer.skrypty()[-1])

    def test_staging_zbiera_dziennik_i_zrzuty_ekranu_z_serwera_testow(self) -> None:
        with TemporaryDirectory() as katalog:
            wynik = Path(katalog)
            with (wynik / "dziennik.txt").open("w", encoding="utf-8") as dziennik:
                kod = self.wydanie.uruchom_staging(Path(katalog) / "83e5f3c", wynik, dziennik)
            self.assertEqual(kod, 0)
            self.assertEqual((wynik / "dziennik.txt").read_text(encoding="utf-8"), "OK logowanie\n")
            self.assertEqual((wynik / "e2e-pulpit.png").read_bytes(), b"PNG")
        uruchomienie = next(s for s in self.serwer.skrypty() if "run.sh" in s)
        self.assertIn(f"DANACO_E2E_APLIKACJA={KATALOG_ZDALNY}/app", uruchomienie)
        self.assertIn(f"{KATALOG_ZDALNY}/app/tests/e2e/run.sh {KATALOG_ZDALNY}/ostatni-test", uruchomienie)

    def test_lekka_kontrola_staging_ustawia_zmienna_na_serwerze_testow(self) -> None:
        with TemporaryDirectory() as katalog:
            wynik = Path(katalog)
            with (wynik / "dziennik.txt").open("w", encoding="utf-8") as dziennik:
                self.wydanie.uruchom_staging(Path(katalog) / "83e5f3c", wynik, dziennik, lekki=True)
        uruchomienie = next(s for s in self.serwer.skrypty() if "run.sh" in s)
        self.assertIn("DANACO_E2E_LEKKI=1 DANACO_E2E_APLIKACJA=", uruchomienie)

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
    def test_poza_drzewem_projektu_katalog_jest_zawsze_projektem_na_danaco_nexus(self) -> None:
        """Projekt (repozytorium, wydania, staging) leży na danaco-nexus, także gdy narzędzie uruchomiono na innym serwerze."""
        with TemporaryDirectory() as katalog:
            kopia = Path(katalog) / "app" / "danaco-diagnostic-release"
            kopia.parent.mkdir()
            shutil.copy(KATALOG_APLIKACJI / "danaco-diagnostic-release", kopia)
            with mock.patch("socket.gethostname", return_value="danaco-kvm-gra2"):
                wydanie = _wydanie(kopia)
        self.assertEqual(wydanie.NAZWA_SERWERA, "danaco-kvm-gra2")
        self.assertEqual(wydanie.PROJEKT, Path("/danaco-nexus/danaco-projects/danaco-diagnostic"))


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


class TestKontroliProdukcjiIPowrotu(unittest.TestCase):
    """Kontrola produkcji po instalacji, rollback i alarm oraz opcja `--bez-testow`."""

    def setUp(self) -> None:
        self.wydanie = _wydanie()
        self.wydanie.NAZWA_SERWERA = "danaco-server"

    @staticmethod
    def _wyniki(kody: dict[str, int]) -> dict[str, subprocess.CompletedProcess]:
        return {serwer: subprocess.CompletedProcess([], kod, stdout="działa wersja stara zamiast nowa" if kod else "", stderr="") for serwer, kod in kody.items()}

    def test_kontrola_zglasza_serwer_na_ktorym_usluga_nie_dziala_w_nowej_wersji(self) -> None:
        wyniki = self._wyniki({"danaco-server": 0, "danaco-nexus": 1})
        with mock.patch.object(self.wydanie, "na_serwerach_produkcji", return_value=wyniki), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.wydanie.kontrola_produkcji("abc1234"), ["danaco-nexus: działa wersja stara zamiast nowa"])
            wyniki_dobre = self._wyniki({"danaco-server": 0, "danaco-nexus": 0})
            with mock.patch.object(self.wydanie, "na_serwerach_produkcji", return_value=wyniki_dobre):
                self.assertEqual(self.wydanie.kontrola_produkcji("abc1234"), [])

    def _powrot(self, problemy_kontroli: list[str]) -> tuple[bool, list[str], mock.MagicMock]:
        zainstalowane: list[str] = []
        with TemporaryDirectory() as katalog:
            (Path(katalog) / "aaaaaaa").mkdir()
            self.wydanie.WERSJE = Path(katalog)
            with mock.patch.object(self.wydanie, "przytnij_ustawienia"), \
                    mock.patch.object(self.wydanie, "zainstaluj", side_effect=lambda cel, wyjscie=None, przerwij=True: zainstalowane.append(cel.name) or True), \
                    mock.patch.object(self.wydanie, "kontrola_produkcji", return_value=problemy_kontroli), \
                    mock.patch.object(self.wydanie, "zglos_alarm_wydania") as alarm, contextlib.redirect_stdout(io.StringIO()):
                udany = self.wydanie.powrot_do_poprzedniej({"wersja": "aaaaaaa"}, "bbbbbbb", ["strona zwraca 503"])
        return udany, zainstalowane, alarm

    def test_powrot_instaluje_poprzednia_wersje_i_zapisuje_alarm(self) -> None:
        udany, zainstalowane, alarm = self._powrot([])
        self.assertEqual((udany, zainstalowane), (True, ["aaaaaaa"]))
        self.assertIn("Produkcja wróciła do wersji aaaaaaa", alarm.call_args.args[0])

    def test_nieudany_powrot_jest_zgloszony_jako_wymagajacy_recznej_interwencji(self) -> None:
        udany, _, alarm = self._powrot(["danaco-server: strona zwraca 503"])
        self.assertFalse(udany)
        self.assertIn("się nie udał", alarm.call_args.args[0])

    def test_wydaj_bez_testow_pomija_testy_ma_lekki_staging_i_przy_bledzie_kontroli_wraca(self) -> None:
        w = self.wydanie
        argumenty = argparse_przestrzen(bez_testow=True, bez_przegladarki=False, wyjscie=None)
        with TemporaryDirectory() as katalog:
            w.WERSJE = Path(katalog)
            odpowiedzi_git = {"status": "", "rev-parse": "abc1234"}
            with mock.patch.object(w, "git", side_effect=lambda *a: odpowiedzi_git.get(a[0], "")), mock.patch.object(w, "kontrola_interfejsu"), \
                    mock.patch.object(w, "testy_jednostkowe") as jednostkowe, mock.patch.object(w, "testy") as przegladarkowe, \
                    mock.patch.object(w, "utworz_wersje", return_value=Path(katalog) / "abc1234"), mock.patch.object(w, "staging", return_value=True) as staging, \
                    mock.patch.object(w, "rejestr", return_value=[{"wersja": "aaaaaaa", "produkcja_od": "2026-10-11T00:00:00Z"}]), mock.patch.object(w, "zapisz_rejestr") as zapis, \
                    mock.patch.object(w, "zainstaluj", return_value=True), mock.patch.object(w, "kontrola_produkcji", return_value=["danaco-nexus: strona zwraca 503"]), \
                    mock.patch.object(w, "powrot_do_poprzedniej", return_value=True) as powrot, mock.patch.object(w, "odrzuc_wersje"), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    w.wydaj(argumenty)
        jednostkowe.assert_not_called()
        przegladarkowe.assert_not_called()
        staging.assert_called_once()
        self.assertTrue(staging.call_args.kwargs["lekki"])
        powrot.assert_called_once()
        self.assertEqual(zapis.call_args.args[0][-1]["test"], "kontrola produkcji nieudana")


def argparse_przestrzen(**pola):
    import argparse
    return argparse.Namespace(**pola)


if __name__ == "__main__":
    unittest.main()


class TestAlarmuWydania(unittest.TestCase):
    def test_alarm_wydania_jest_plikiem_kontroli_w_wersji_2_w_katalogu_checks(self) -> None:
        """Alarm nieudanego wydania trafia do `data/checks/wydanie.json` w formacie, który czyta `external_checks` (wersja 2), więc daje alarm krytyczny, a nie błąd pliku."""
        import json
        import time

        from danaco_diagnostic import external_checks

        wydanie = _wydanie()
        self.assertIn("'data', 'checks'", wydanie.ZAPIS_ALARMU)
        zapisane: list[str] = []
        with mock.patch.object(wydanie, "na_serwerach_produkcji", side_effect=lambda kod, tresc: zapisane.append(tresc) or {}):
            wydanie.zglos_alarm_wydania("kontrola produkcji nieudana", "Sprawdź dziennik wydania.")
        with TemporaryDirectory() as katalog:
            plik = Path(katalog) / "wydanie.json"
            plik.write_text(zapisane[0], encoding="utf-8")
            plik.chmod(0o644)
            wynik = external_checks.wczytaj(plik, time.time())
        self.assertIsNone(wynik["blad"], wynik)
        self.assertEqual([k["stan"] for k in wynik["kontrole"]], ["blad"])
        self.assertEqual(json.loads(zapisane[0])["version"], 2)
