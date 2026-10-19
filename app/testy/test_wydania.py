"""Wydania: stan, kontrola, podgląd, akcje, opakowanie zadania i polecenia `prepare`, `install-version`, `memory-check`, `push` narzędzia wydań.

Narzędzie wydań i `systemd-run` są atrapami; projekt to tymczasowy układ katalogów z prawdziwym, małym repozytorium git w `repositories/worktrees/main`.
"""

import fcntl
import io
import json
import os
import re
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import akcje, akcje_zarzadzania, releases, releases_actions, skladanie_interfejsu
from danaco_diagnostic.uwierzytelnianie import BladAkcji

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
OPAKOWANIE = KATALOG_APLIKACJI / "danaco-diagnostic-release-job"


def _git(drzewo: Path, *argumenty: str) -> str:
    srodowisko = {"PATH": os.environ["PATH"], "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com", "HOME": str(drzewo)}
    return subprocess.run(["git", "-C", str(drzewo), *argumenty], check=True, capture_output=True, text=True, env=srodowisko).stdout.strip()


def _commit(drzewo: Path, pliki: dict[str, str], temat: str) -> str:
    for nazwa, tresc in pliki.items():
        sciezka = drzewo / nazwa
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        sciezka.write_text(tresc, encoding="utf-8")
    _git(drzewo, "add", "-A")
    _git(drzewo, "commit", "-q", "-m", temat)
    return _git(drzewo, "rev-parse", "HEAD")


def _wydanie(sciezka: Path = KATALOG_APLIKACJI / "danaco-diagnostic-wydanie"):
    loader = SourceFileLoader("danaco_diagnostic_wydanie_f_b4", str(sciezka))
    modul = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(modul)
    return modul


class ProjektProbny(unittest.TestCase):
    """Układ projektu: repozytorium z dwoma commitami od produkcji, rejestr wydań i wynik staging."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.korzen = Path(self._tmp.name) / "projekt"
        self.drzewo = releases.drzewo(self.korzen)
        self.drzewo.mkdir(parents=True)
        (self.korzen / "releases" / "rollback").mkdir(parents=True)
        _git(self.drzewo, "init", "-q", "-b", "main")
        self.baza = _commit(self.drzewo, {"app/a.py": "a\n"}, "start")
        self.glowny = _commit(self.drzewo, {"app/b.py": "b\n"}, "dodaj b")
        self.rejestr = [
            {"wersja": self.baza[:7], "produkcja_od": "2026-10-13T10:00:00Z", "commit": self.baza, "test": "ok", "kontrola_produkcji": "ok", "produkcja_do": "2026-10-13T11:00:00Z"},
            {"wersja": "1111111", "produkcja_od": "2026-10-13T11:00:00Z", "commit": "1" * 40, "test": "ok", "kontrola_produkcji": "ok", "produkcja_do": "2026-10-13T12:00:00Z"},
            {"wersja": "2222222", "produkcja_od": "2026-10-13T12:00:00Z", "commit": self.baza, "test": "ok", "kontrola_produkcji": "ok"},
        ]
        self.zapisz_rejestr(self.rejestr)

    def zapisz_rejestr(self, wpisy: list) -> None:
        (self.korzen / "releases" / "rollback" / "wydania.json").write_text(json.dumps(wpisy), encoding="utf-8")

    def staging(self, wersja: str, udane: int = 3, nieudane: int = 0, zrzuty: tuple[str, ...] = ("e2e-pulpit.png", "e2e-kosz.png")) -> Path:
        katalog = self.korzen / "environments" / "staging" / "ostatni-test"
        katalog.mkdir(parents=True, exist_ok=True)
        (katalog / "dziennik.txt").write_text("OK a\n" * udane + "BŁĄD b\n" * nieudane, encoding="utf-8")
        (katalog / "README.md").write_text(f"Wynik testu od początku do końca wersji {wersja}: dziennik sprawdzeń i zrzuty ekranu.\n", encoding="utf-8")
        for nazwa in zrzuty:
            (katalog / nazwa).write_bytes(b"\x89PNG\r\n")
        return katalog

    def gotowa(self, wersja: str | None = None) -> str:
        wersja = wersja or self.glowny[:7]
        self.zapisz_rejestr([*self.rejestr, {"wersja": wersja, "commit": self.glowny, "test": "ok", "czas": "2026-10-14T09:00:00Z", "gotowa": True}])
        return wersja


class Rejestr(ProjektProbny):
    def test_projekt_dostepny_tylko_z_repozytorium_i_wersjami(self) -> None:
        self.assertTrue(releases.dostepny(self.korzen))
        with TemporaryDirectory() as pusty:
            self.assertFalse(releases.dostepny(Path(pusty)))
            self.assertEqual(releases.stan(Path(pusty))["dostepne"], False)

    def test_produkcja_i_poprzednia_wersja(self) -> None:
        wpisy = releases.rejestr(self.korzen)
        self.assertEqual(releases.na_produkcji(wpisy)["wersja"], "2222222")
        self.assertEqual(releases.poprzednia_wersja(wpisy), "1111111")

    def test_brak_poprzedniej_gdy_jedyna_wersja(self) -> None:
        self.assertIsNone(releases.poprzednia_wersja([self.rejestr[2]]))

    def test_uszkodzony_rejestr_to_pusta_lista(self) -> None:
        (self.korzen / "releases" / "rollback" / "wydania.json").write_text("{nie json", encoding="utf-8")
        self.assertEqual(releases.rejestr(self.korzen), [])

    def test_historia_pomija_gotowe_i_podaje_czas_trwania(self) -> None:
        self.gotowa()
        h = releases.historia(releases.rejestr(self.korzen))
        self.assertEqual([w["wersja"] for w in h], ["2222222", "1111111", self.baza[:7]])
        self.assertTrue(h[0]["na_produkcji"])
        self.assertEqual(h[1]["czas_s"], 3600.0)

    def test_historia_nieudana_proba_nie_byla_na_produkcji(self) -> None:
        self.zapisz_rejestr([*self.rejestr, {"wersja": "3333333", "commit": "3" * 40, "test": "nieudany", "czas": "2026-10-14T08:00:00Z"}])
        pierwsza = releases.historia(releases.rejestr(self.korzen))[0]
        self.assertEqual((pierwsza["wersja"], pierwsza["byla_na_produkcji"], pierwsza["test"]), ("3333333", False, "nieudany"))


class UkladRegulaminu(unittest.TestCase):
    """Układ katalogu projektu z regulaminu 12.2.1 (pakiet luki-g4): repository/ i environments/production/releases."""

    def test_uklad_12_2_1_wskazuje_repository_i_wersje_produkcji(self) -> None:
        with TemporaryDirectory() as t:
            korzen = Path(t)
            (korzen / "repository").mkdir()
            (korzen / "environments" / "production" / "releases" / "rollback").mkdir(parents=True)
            self.assertTrue(releases.dostepny(korzen))
            self.assertEqual(releases.drzewo(korzen), korzen / "repository")
            self.assertEqual(releases.wersje(korzen), korzen / "environments" / "production" / "releases")
            self.assertEqual(releases.katalog_zadan(korzen), korzen / "environments" / "production" / "releases" / "rollback" / "zadania")

    def test_uklad_przejsciowy_bez_zmian(self) -> None:
        with TemporaryDirectory() as t:
            korzen = Path(t)
            (korzen / "repositories" / "worktrees" / "main").mkdir(parents=True)
            (korzen / "releases").mkdir()
            self.assertTrue(releases.dostepny(korzen))
            self.assertEqual(releases.drzewo(korzen), korzen / "repositories" / "worktrees" / "main")
            self.assertEqual(releases.wersje(korzen), korzen / "releases")

    def test_narzedzie_wydan_rozpoznaje_oba_uklady(self) -> None:
        narzedzie = SourceFileLoader("wydanie_uklad", str(KATALOG_APLIKACJI / "danaco-diagnostic-wydanie"))
        modul = module_from_spec(spec_from_loader("wydanie_uklad", narzedzie))
        narzedzie.exec_module(modul)
        with TemporaryDirectory() as t:
            nowy = Path(t) / "nowy"
            (nowy / "repository").mkdir(parents=True)
            (nowy / "environments").mkdir()
            self.assertEqual(modul._uklad_projektu(nowy / "repository"), (nowy, nowy / "environments" / "production" / "releases"))
            stary = Path(t) / "stary"
            (stary / "repositories" / "worktrees" / "main").mkdir(parents=True)
            (stary / "releases").mkdir()
            self.assertEqual(modul._uklad_projektu(stary / "repositories" / "worktrees" / "main"), (stary, stary / "releases"))


class StanEkranu(ProjektProbny):
    def test_stan_bez_gotowej_wersji_zaczyna_od_kontroli(self) -> None:
        wynik = releases.stan(self.korzen)
        self.assertTrue(wynik["dostepne"])
        self.assertEqual(wynik["produkcja"]["wersja"], "2222222")
        self.assertIsNone(wynik["gotowa"])
        self.assertEqual([k["stan"] for k in wynik["kroki"]], ["biezacy", "czeka", "czeka", "czeka", "czeka"])
        self.assertEqual(wynik["poprzednia"], "1111111")

    def test_gotowa_wersja_przesuwa_na_podglad(self) -> None:
        self.gotowa()
        wynik = releases.stan(self.korzen)
        self.assertEqual(wynik["gotowa"]["wersja"], self.glowny[:7])
        self.assertEqual([k["stan"] for k in wynik["kroki"]], ["gotowy", "gotowy", "biezacy", "czeka", "czeka"])

    def test_zapisana_kontrola_bez_bledow_przesuwa_na_przygotowanie(self) -> None:
        with TemporaryDirectory() as dane:
            releases.zapisz_json_atomowo(Path(dane) / "releases" / "kontrola.json", {"ok": True, "pozycje": [{"stan": "ok"}]})
            self.assertEqual(releases.stan(self.korzen, Path(dane))["kroki"][1]["stan"], "biezacy")
            releases.zapisz_json_atomowo(Path(dane) / "releases" / "kontrola.json", {"ok": False, "pozycje": [{"stan": "blad"}]})
            self.assertEqual(releases.stan(self.korzen, Path(dane))["kroki"][0]["stan"], "biezacy")

    def test_licznik_przed_githubem_bez_zdalnego_to_none(self) -> None:
        self.assertIsNone(releases.przed_githubem(self.korzen))

    def test_licznik_przed_githubem_liczy_commity(self) -> None:
        _git(self.drzewo, "update-ref", "refs/remotes/origin/main", self.baza)
        self.assertEqual(releases.przed_githubem(self.korzen), 1)


class Blokada(ProjektProbny):
    def test_wolna_bez_pliku_i_po_zwolnieniu(self) -> None:
        self.assertFalse(releases.blokada_zajeta(self.korzen))
        plik = releases.plik_blokady(self.korzen)
        deskryptor = os.open(plik, os.O_RDWR | os.O_CREAT, 0o664)
        try:
            fcntl.flock(deskryptor, fcntl.LOCK_EX)
            self.assertTrue(releases.blokada_zajeta(self.korzen))
        finally:
            os.close(deskryptor)
        self.assertFalse(releases.blokada_zajeta(self.korzen))


class Podglad(ProjektProbny):
    def test_commity_od_produkcji_i_ryzyko_niskie(self) -> None:
        wynik = releases.podglad(self.korzen, None)
        self.assertEqual(wynik["commit"], self.glowny)
        self.assertEqual([c["temat"] for c in wynik["commity"]], ["dodaj b"])
        self.assertEqual((wynik["liczba_commitow"], wynik["pliki"], wynik["dodane"], wynik["usuniete"]), (1, 1, 1, 0))
        self.assertEqual(wynik["ryzyko"]["poziom"], "niskie")

    def test_zmiana_akcji_i_tras_to_ryzyko_wysokie(self) -> None:
        _commit(self.drzewo, {"app/danaco_diagnostic/akcje.py": "x\n", "app/danaco_diagnostic/serwer.py": "y\n"}, "akcje")
        wynik = releases.podglad(self.korzen, None)
        self.assertEqual(wynik["ryzyko"]["poziom"], "wysokie")
        self.assertIn("akcje.py", wynik["ryzyko"]["powod"])
        self.assertIn("serwer.py", wynik["ryzyko"]["powod"])

    def test_zmiana_tras_w_pakiecie_http_to_ryzyko_wysokie(self) -> None:
        _commit(self.drzewo, {"app/danaco_diagnostic/http/trasy/pliki.py": "x\n"}, "trasy")
        wynik = releases.podglad(self.korzen, None)
        self.assertEqual(wynik["ryzyko"]["poziom"], "wysokie")
        self.assertIn("pliki.py", wynik["ryzyko"]["powod"])

    def test_duza_zmiana_to_ryzyko_srednie(self) -> None:
        _commit(self.drzewo, {f"app/m{i}.py": "x\n" for i in range(31)}, "dużo plików")
        self.assertEqual(releases.podglad(self.korzen, None)["ryzyko"]["poziom"], "srednie")

    def test_staging_tej_wersji_jest_zgodny_a_cudzy_nie(self) -> None:
        self.staging(self.glowny[:7], udane=5, nieudane=1)
        wynik = releases.podglad(self.korzen, self.glowny[:7])
        self.assertTrue(wynik["staging"]["zgodny"])
        self.assertEqual((wynik["staging"]["udane"], wynik["staging"]["nieudane"]), (5, 1))
        self.assertEqual([z["podpis"] for z in wynik["staging"]["zrzuty"]], ["kosz", "pulpit"])
        self.staging("abcdef1")
        self.assertFalse(releases.podglad(self.korzen, self.glowny[:7])["staging"]["zgodny"])

    def test_domyslnie_gotowa_wersja(self) -> None:
        self.gotowa()
        self.assertEqual(releases.podglad(self.korzen)["wersja"], self.glowny[:7])

    def test_zla_wersja_to_odmowa(self) -> None:
        for zla in ("../x", "ZZZ", "abc"):
            with self.assertRaises(releases.BladWydania, msg=zla):
                releases.podglad(self.korzen, zla)
        with self.assertRaises(releases.BladWydania):
            releases.podglad(self.korzen, "deadbee")


class ZrzutyEkranu(ProjektProbny):
    def test_zrzut_tej_wersji(self) -> None:
        self.staging(self.glowny[:7])
        self.assertEqual(releases.zrzut(self.korzen, self.glowny[:7], "e2e-pulpit.png"), b"\x89PNG\r\n")

    def test_zrzut_cudzej_wersji_albo_nieistniejacy_to_odmowa(self) -> None:
        katalog = self.staging(self.glowny[:7])
        for wersja, nazwa in (("abcdef1", "e2e-pulpit.png"), (self.glowny[:7], "e2e-brak.png")):
            with self.assertRaises(releases.BladWydania):
                releases.zrzut(self.korzen, wersja, nazwa)
        (katalog / "tajne.png").symlink_to("/etc/passwd")
        with self.assertRaises(releases.BladWydania):
            releases.zrzut(self.korzen, self.glowny[:7], "tajne.png")

    def test_nazwa_ze_sciezka_to_odmowa(self) -> None:
        for nazwa in ("../../etc/passwd", "a/b.png", "x.txt", ".png"):
            with self.assertRaises(releases.BladWydania, msg=nazwa):
                releases.zrzut(self.korzen, self.glowny[:7], nazwa)


class PostepZadania(ProjektProbny):
    def zadanie(self, identyfikator: str, stan: dict, log: str = "") -> None:
        katalog = releases.katalog_zadan(self.korzen)
        katalog.mkdir(parents=True, exist_ok=True)
        (katalog / f"{identyfikator}.json").write_text(json.dumps({"id": identyfikator, **stan}), encoding="utf-8")
        (katalog / f"{identyfikator}.log").write_text(log, encoding="utf-8")

    def test_nieznane_zadanie(self) -> None:
        self.assertEqual(releases.postep(self.korzen, "20261014T100000Z-release-run")["stan"], "nieznane")

    def test_zly_identyfikator_to_odmowa(self) -> None:
        for zly in ("../x", "x", "20261014T100000Z-RELEASE", "20261014T100000Z-"):
            with self.assertRaises(releases.BladWydania, msg=zly):
                releases.postep(self.korzen, zly)

    def test_postep_z_dziennika_narzedzia_i_pamiec(self) -> None:
        log = ("-- Walidator interfejsu…\n-- Testy jednostkowe…\n-- Produkcja: wersja abc1234 na danaco-server i danaco-nexus…\n"
               "-- Kontrola pamięci usług po wydaniu…\n-- Pamięć danaco-server: 22.0 % limitu (pomiar 1/3)\n-- Pamięć danaco-nexus: 87.4 % limitu (pomiar 1/3)\n")
        self.zadanie("20261014T100000Z-release-run", {"akcja": "release-run", "stan": "w-toku", "start": "2026-10-14T10:00:00Z", "etap": "Pamięć"}, log)
        wynik = releases.postep(self.korzen, "20261014T100000Z-release-run")
        self.assertEqual(wynik["procent"], 90)
        self.assertEqual(wynik["pamiec"], {"danaco-server": 0.22, "danaco-nexus": 0.874})
        self.assertEqual(len(wynik["ogon"]), 6)

    def test_procent_z_pliku_zadania_ma_pierwszenstwo_przed_dziennikiem(self) -> None:
        """Opakowanie zapisuje `etap` i `procent` w pliku zadania; rozpoznawanie polskich wierszy dziennika jest tylko zapasem dla zadań bez tego pola."""
        log = "-- Walidator interfejsu…\n-- Pamięć danaco-server: 22.0 % limitu (pomiar 1/3)\n"
        start = releases.teraz_iso()  # świeże zadanie: starsze niż 3 h bez blokady liczy się jako przerwane
        self.zadanie("20261014T100000Z-release-run", {"akcja": "release-run", "stan": "w-toku", "start": start, "etap": "Testy przeglądarkowe", "procent": 42}, log)
        wynik = releases.postep(self.korzen, "20261014T100000Z-release-run")
        self.assertEqual((wynik["procent"], wynik["etap"]), (42, "Testy przeglądarkowe"))
        for zly in ("42", True, -1, 101, None):
            self.zadanie("20261014T100000Z-release-run", {"akcja": "release-run", "stan": "w-toku", "start": start, "procent": zly}, log)
            self.assertEqual(releases.postep(self.korzen, "20261014T100000Z-release-run")["procent"], 90, repr(zly))
        self.zadanie("20261014T100000Z-release-run", {"akcja": "release-run", "stan": "ok", "start": start, "procent": 42}, log)
        self.assertEqual(releases.postep(self.korzen, "20261014T100000Z-release-run")["procent"], 100)

    def test_zakonczone_zadanie_ma_sto_procent_i_wpis_rejestru(self) -> None:
        self.zadanie("20261014T100000Z-release-run", {"akcja": "release-run", "stan": "ok", "start": "2026-10-14T10:00:00Z", "koniec": "2026-10-14T10:03:00Z"}, "-- Walidator interfejsu…\n")
        wynik = releases.postep(self.korzen, "20261014T100000Z-release-run")
        self.assertEqual(wynik["procent"], 100)
        self.assertEqual(wynik["rejestr"]["wersja"], "2222222")

    def test_pamiec_bez_limitu(self) -> None:
        self.assertEqual(releases.pamiec_z_logu(["-- Pamięć danaco-server: bez limitu (pomiar 2/3)"]), {"danaco-server": None})

    def test_ostatnie_zadanie_to_najnowsze_w_kolejnosci_identyfikatorow(self) -> None:
        self.zadanie("20261014T100000Z-release-prepare", {"akcja": "release-prepare", "stan": "ok"})
        self.zadanie("20261014T110000Z-release-run", {"akcja": "release-run", "stan": "w-toku", "start": "2026-10-14T11:00:00Z"})
        self.assertEqual(releases.ostatnie_zadanie(self.korzen)["akcja"], "release-run")
        self.assertEqual(releases.stan(self.korzen)["kroki"][3]["stan"], "biezacy")

    def test_przerwane_zadanie_bez_blokady_to_blad(self) -> None:
        self.zadanie("20261014T100000Z-release-run", {"akcja": "release-run", "stan": "w-toku", "start": "2026-10-14T01:00:00Z"})
        self.assertEqual(releases.postep(self.korzen, "20261014T100000Z-release-run")["stan"], "blad")


class UruchomieniePrzezSystemd(ProjektProbny):
    def setUp(self) -> None:
        super().setUp()
        for nazwa in ("danaco-diagnostic-wydanie", "danaco-diagnostic-release-job"):
            (self.drzewo / "app").mkdir(exist_ok=True)
            (self.drzewo / "app" / nazwa).write_text("#!/usr/bin/python3\n", encoding="utf-8")

    def test_systemd_run_na_koncie_wydan_z_jednostka_poza_cgroupem_uslugi(self) -> None:
        wywolania: list[list[str]] = []
        with mock.patch.object(releases, "uruchom", side_effect=lambda argv, czas=20.0, srodowisko=None: wywolania.append(argv) or (0, "", "")):
            wynik = releases.uruchom_zadanie(self.korzen, "release-run", ["install-version", "abc1234", "--require-main"])
        argv = wywolania[0]
        self.assertEqual(argv[0], "systemd-run")
        self.assertIn("--uid=danaco-official", argv)
        self.assertIn("--collect", argv)
        self.assertIn(f"--unit={wynik['jednostka']}", argv)
        self.assertTrue(wynik["jednostka"].startswith("danaco-diagnostic-release-"))
        sep = argv.index("--")
        self.assertEqual(argv[sep + 1:], ["/usr/bin/python3", str(self.drzewo / "app" / "danaco-diagnostic-wydanie"), "install-version", "abc1234", "--require-main"])
        self.assertEqual(argv[sep - 1], str(releases.plik_blokady(self.korzen)))
        self.assertTrue(wynik["id"].endswith("-release-run"))

    def test_odmowa_przy_zajetej_blokadzie(self) -> None:
        deskryptor = os.open(releases.plik_blokady(self.korzen), os.O_RDWR | os.O_CREAT, 0o664)
        self.addCleanup(os.close, deskryptor)
        fcntl.flock(deskryptor, fcntl.LOCK_EX)
        with mock.patch.object(releases, "uruchom") as uruchom, self.assertRaises(releases.BladWydania) as ctx:
            releases.uruchom_zadanie(self.korzen, "release-run", ["install-version", "abc1234"])
        self.assertEqual(ctx.exception.kod, "cel-niedozwolony")
        uruchom.assert_not_called()

    def test_brak_narzedzia_w_drzewie_main(self) -> None:
        (self.drzewo / "app" / "danaco-diagnostic-wydanie").unlink()
        with self.assertRaises(releases.BladWydania) as ctx:
            releases.uruchom_zadanie(self.korzen, "release-prepare", ["prepare"])
        self.assertIn("danaco-diagnostic-wydanie", ctx.exception.komunikat)

    def test_blad_systemd_run_to_blad_wykonania(self) -> None:
        with mock.patch.object(releases, "uruchom", return_value=(1, "", "Failed to connect to bus")), self.assertRaises(releases.BladWydania) as ctx:
            releases.uruchom_zadanie(self.korzen, "push-main", ["push"])
        self.assertEqual(ctx.exception.kod, "blad-wykonania")

    def test_nieznane_zadanie_i_brak_projektu(self) -> None:
        with self.assertRaises(releases.BladWydania):
            releases.uruchom_zadanie(self.korzen, "restart", ["x"])
        with TemporaryDirectory() as pusty, self.assertRaises(releases.BladWydania):
            releases.uruchom_zadanie(Path(pusty), "release-run", ["x"])


class KontrolaPrzedWydaniem(ProjektProbny):
    def kontrola(self, ssh_ok: bool = True, pamiec: tuple[int, int] = (200, 1000)):
        def uruchom(argv, czas=20.0, srodowisko=None):
            if argv[0] == "git":
                wynik = subprocess.run(argv, capture_output=True, text=True)
                return wynik.returncode, wynik.stdout, wynik.stderr
            if "systemctl" in argv:
                return 0, f"MemoryCurrent={pamiec[0]}\nMemoryMax={pamiec[1]}\n", ""
            if argv[0] == "ssh" and argv[-1] == "true":
                return (0 if ssh_ok else 255), "", ""
            return 0, "", ""
        with mock.patch.object(releases, "uruchom", side_effect=uruchom):
            return releases.kontrola(self.korzen, None, rozmiar_strony=2_000_000)

    @staticmethod
    def stany(wynik: dict) -> dict[str, str]:
        return {p["klucz"]: p["stan"] for p in wynik["pozycje"]}

    def test_wszystko_w_porzadku(self) -> None:
        stany = self.stany(self.kontrola())
        for klucz in ("drzewo", "galaz", "miejsce", "blokada", "nexus", "strona", "pamiec-danaco-server", "pamiec-danaco-nexus", "commity", "ryzyko"):
            self.assertEqual(stany[klucz], "ok", klucz)

    def test_brudne_drzewo_i_zla_galaz_blokuja(self) -> None:
        (self.drzewo / "app" / "a.py").write_text("zmiana\n", encoding="utf-8")
        _git(self.drzewo, "checkout", "-q", "-b", "inna")
        wynik = self.kontrola()
        self.assertEqual(self.stany(wynik)["drzewo"], "blad")
        self.assertEqual(self.stany(wynik)["galaz"], "blad")
        self.assertFalse(wynik["ok"])

    def test_nexus_nieosiagalny_i_pamiec_powyzej_progu(self) -> None:
        wynik = self.kontrola(ssh_ok=False, pamiec=(990, 1000))
        stany = self.stany(wynik)
        self.assertEqual(stany["nexus"], "blad")
        self.assertEqual(stany["pamiec-danaco-server"], "blad")

    def test_pamiec_87_procent_to_uwaga(self) -> None:
        self.assertEqual(self.stany(self.kontrola(pamiec=(874, 1000)))["pamiec-danaco-nexus"], "uwaga")

    def test_rozmiar_strony_ponad_limit_blokuje(self) -> None:
        with mock.patch.object(releases, "uruchom", return_value=(0, "", "")):
            wynik = releases.kontrola(self.korzen, None, rozmiar_strony=releases.LIMIT_STRONY_B + 1)
        self.assertEqual(self.stany(wynik)["strona"], "blad")

    def test_wynik_zapisany_w_katalogu_danych(self) -> None:
        with TemporaryDirectory() as dane, mock.patch.object(releases, "uruchom", return_value=(0, "", "")):
            releases.kontrola(self.korzen, Path(dane), rozmiar_strony=1)
            zapisany = json.loads((Path(dane) / "releases" / "kontrola.json").read_text(encoding="utf-8"))
        self.assertIn("pozycje", zapisany)


class OpakowanieZadania(unittest.TestCase):
    """Prawdziwe uruchomienie opakowania z atrapą narzędzia: stan, dziennik, blokada, kody wyjścia."""

    def uruchom(self, katalog: Path, polecenie: list[str], identyfikator: str = "20261014T120000Z-release-run") -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(OPAKOWANIE), identyfikator, "release-run", str(katalog / "zadania"), str(katalog / ".release.lock"), "--", *polecenie], capture_output=True, text=True)

    def test_udane_zadanie_zapisuje_stan_etap_i_dziennik(self) -> None:
        with TemporaryDirectory() as t:
            wynik = self.uruchom(Path(t), [sys.executable, "-c", "print('-- Walidator interfejsu…'); print('-- Wydanie abc na produkcji.')"])
            stan = json.loads((Path(t) / "zadania" / "20261014T120000Z-release-run.json").read_text(encoding="utf-8"))
            log = (Path(t) / "zadania" / "20261014T120000Z-release-run.log").read_text(encoding="utf-8")
        self.assertEqual(wynik.returncode, 0)
        self.assertEqual((stan["stan"], stan["kod"], stan["etap"]), ("ok", 0, "Wydanie abc na produkcji."))
        self.assertIn("Walidator interfejsu", log)
        self.assertTrue(stan["koniec"])

    def test_nieudane_zadanie_ma_blad_z_wiersza_narzedzia(self) -> None:
        with TemporaryDirectory() as t:
            wynik = self.uruchom(Path(t), [sys.executable, "-c", "import sys; print('-- Staging'); print('BŁĄD: testy nie przeszły'); sys.exit(1)"])
            stan = json.loads((Path(t) / "zadania" / "20261014T120000Z-release-run.json").read_text(encoding="utf-8"))
        self.assertEqual(wynik.returncode, 1)
        self.assertEqual((stan["stan"], stan["kod"], stan["blad"]), ("blad", 1, "BŁĄD: testy nie przeszły"))

    def test_zajeta_blokada_odrzuca_zadanie_kodem_75(self) -> None:
        with TemporaryDirectory() as t:
            deskryptor = os.open(Path(t) / ".release.lock", os.O_RDWR | os.O_CREAT, 0o664)
            try:
                fcntl.flock(deskryptor, fcntl.LOCK_EX)
                wynik = self.uruchom(Path(t), [sys.executable, "-c", "print('nie powinno się wykonać')"])
            finally:
                os.close(deskryptor)
            stan = json.loads((Path(t) / "zadania" / "20261014T120000Z-release-run.json").read_text(encoding="utf-8"))
        self.assertEqual(wynik.returncode, 75)
        self.assertEqual(stan["stan"], "odrzucone")

    def test_zle_uzycie_i_zly_identyfikator(self) -> None:
        with TemporaryDirectory() as t:
            self.assertEqual(self.uruchom(Path(t), ["true"], "../zly").returncode, 2)
            self.assertEqual(subprocess.run([sys.executable, str(OPAKOWANIE)], capture_output=True).returncode, 2)

    def test_blokada_zwolniona_po_zakonczeniu(self) -> None:
        with TemporaryDirectory() as t:
            self.uruchom(Path(t), ["true"])
            deskryptor = os.open(Path(t) / ".release.lock", os.O_RDWR)
            try:
                fcntl.flock(deskryptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(deskryptor)


class AkcjeWydan(ProjektProbny):
    def setUp(self) -> None:
        super().setUp()
        for nazwa in ("danaco-diagnostic-wydanie", "danaco-diagnostic-release-job"):
            (self.drzewo / "app").mkdir(exist_ok=True)
            (self.drzewo / "app" / nazwa).write_text("#!/usr/bin/python3\n", encoding="utf-8")
        self.addCleanup(mock.patch.dict(os.environ, {"DANACO_DIAGNOSTIC_PROJEKT": str(self.korzen)}).stop)
        mock.patch.dict(os.environ, {"DANACO_DIAGNOSTIC_PROJEKT": str(self.korzen)}).start()
        self.addCleanup(mock.patch.stopall)

    def test_akcje_sa_zarejestrowane_w_programie(self) -> None:
        for akcja in ("release-prepare", "release-run", "release-rollback", "push-main"):
            self.assertIn(akcja, akcje.AKCJE)
            self.assertIn(akcja, akcje_zarzadzania.WALIDATORY)
        self.assertEqual(len(akcje.AKCJE), len(set(akcje.AKCJE)))

    def test_walidacja_celu(self) -> None:
        w = releases_actions.waliduj_cel
        self.assertEqual(w("release-prepare", {}), {})
        self.assertEqual(w("push-main", None), {})
        self.assertEqual(w("release-run", {"wersja": "abc1234"}), {"wersja": "abc1234"})
        self.assertEqual(w("release-rollback", {}), {})
        self.assertEqual(w("release-rollback", {"wersja": "abc1234"}), {"wersja": "abc1234"})
        for akcja, zly in (("release-prepare", {"x": 1}), ("release-run", {}), ("release-run", {"wersja": "../x"}), ("release-run", {"wersja": "abc1234", "x": 1}),
                           ("release-rollback", {"wersja": 5}), ("push-main", {"wersja": "abc1234"})):
            with self.assertRaises(BladAkcji, msg=f"{akcja} {zly}"):
                w(akcja, zly)

    def test_okno_wydania_pokazuje_wersje_serwery_czas_kontrole_powrot_i_cofniecie(self) -> None:
        wersja = self.gotowa()
        opis = releases_actions.przygotuj(None, None, "release-run", {"wersja": wersja})
        szczegoly = dict(opis.szczegoly)
        self.assertEqual(szczegoly["Wersja"], wersja)
        self.assertIn("danaco-nexus", szczegoly["Serwery"])
        self.assertIn("1 min", szczegoly["Czas"])
        self.assertIn("pamięć", szczegoly["Kontrola po wydaniu"])
        self.assertIn("95", szczegoly["Powrót automatyczny"])
        self.assertIn("Cofnij", opis.cofniecie)
        self.assertEqual(opis.ryzyko, "niskie")

    def test_ryzyko_wysokie_gdy_zmiany_dotykaja_akcji(self) -> None:
        _commit(self.drzewo, {"app/danaco_diagnostic/akcje.py": "x\n"}, "akcje")
        self.zapisz_rejestr([*self.rejestr, {"wersja": "abcdef0", "commit": _git(self.drzewo, "rev-parse", "HEAD"), "test": "ok", "czas": "x", "gotowa": True}])
        self.assertEqual(releases_actions.przygotuj(None, None, "release-run", {"wersja": "abcdef0"}).ryzyko, "wysokie")

    def test_wydanie_nieprzygotowanej_wersji_to_zmiana_celu(self) -> None:
        with self.assertRaises(BladAkcji) as ctx:
            releases_actions.przygotuj(None, None, "release-run", {"wersja": "abcdef0"})
        self.assertEqual(ctx.exception.kod, "cel-zmienil-sie")

    def test_okno_cofniecia_wskazuje_poprzednia_wersje(self) -> None:
        (self.korzen / "releases" / "1111111").mkdir()
        opis = releases_actions.przygotuj(None, None, "release-rollback", {})
        self.assertEqual(dict(opis.szczegoly)["Do wersji"], "1111111")
        self.assertEqual(opis.ryzyko, "srednie")

    def test_cofniecie_do_usunietej_wersji_to_odmowa(self) -> None:
        with self.assertRaises(BladAkcji):
            releases_actions.przygotuj(None, None, "release-rollback", {})

    def test_cofniecie_do_biezacej_wersji_to_odmowa(self) -> None:
        (self.korzen / "releases" / "2222222").mkdir()
        with self.assertRaises(BladAkcji):
            releases_actions.przygotuj(None, None, "release-rollback", {"wersja": "2222222"})

    def test_okno_push_liczy_zatwierdzenia(self) -> None:
        _git(self.drzewo, "update-ref", "refs/remotes/origin/main", self.baza)
        opis = releases_actions.przygotuj(None, None, "push-main", {})
        self.assertEqual(dict(opis.szczegoly)["Zatwierdzenia do wysłania"], "1")
        self.assertEqual(opis.odwracalne, "nie")

    def test_zajeta_blokada_blokuje_okno(self) -> None:
        deskryptor = os.open(releases.plik_blokady(self.korzen), os.O_RDWR | os.O_CREAT, 0o664)
        self.addCleanup(os.close, deskryptor)
        fcntl.flock(deskryptor, fcntl.LOCK_EX)
        with self.assertRaises(BladAkcji):
            releases_actions.przygotuj(None, None, "release-prepare", {})

    def test_wykonanie_przekazuje_narzedziu_wlasciwe_polecenia(self) -> None:
        wersja = self.gotowa()
        zlecenia: list[tuple[str, list[str]]] = []
        with mock.patch.object(releases, "uruchom_zadanie", side_effect=lambda korzen, akcja, polecenie, teraz=None: zlecenia.append((akcja, polecenie)) or {"id": "20261014T100000Z-" + akcja, "jednostka": "j"}):
            releases_actions.wykonaj(None, None, "release-prepare", {})
            wynik = releases_actions.wykonaj(None, None, "release-run", {"wersja": wersja})
            releases_actions.wykonaj(None, None, "release-rollback", {})
            releases_actions.wykonaj(None, None, "push-main", {})
        self.assertEqual(zlecenia, [("release-prepare", ["prepare", "--require-main"]), ("release-run", ["install-version", wersja, "--require-main"]),
                                    ("release-rollback", ["cofnij", "1111111"]), ("push-main", ["push", "--require-main"])])
        self.assertTrue(wynik["szczegoly"]["id"].endswith("release-run"))

    def test_na_serwerze_bez_projektu_akcje_sa_odrzucane(self) -> None:
        with TemporaryDirectory() as pusty, mock.patch.dict(os.environ, {"DANACO_DIAGNOSTIC_PROJEKT": pusty}):
            for akcja in releases_actions.AKCJE:
                with self.assertRaises(BladAkcji, msg=akcja):
                    releases_actions.przygotuj(None, None, akcja, {"wersja": "abc1234"} if akcja == "release-run" else {})


class PakietNaZadanie(unittest.TestCase):
    """Widok Wydania nie wchodzi do strony głównej (budżet bajtów): usługa składa go jako pakiet na żądanie, a strona dostaje tylko potrzebne nazwy."""

    @classmethod
    def setUpClass(cls) -> None:
        index = KATALOG_APLIKACJI / "szablon" / "index.html"
        cls.strona = skladanie_interfejsu.zloz_szablon(index)
        cls.pakiet = skladanie_interfejsu.zloz_pakiet(index, "narzedzia")

    def test_widok_wydan_jest_w_pakiecie_a_nie_w_stronie_glownej(self) -> None:
        self.assertIn("function widokWydania(", self.pakiet)
        self.assertNotIn("function widokWydania(", self.strona)
        self.assertNotIn("stanWydan", self.strona)
        self.assertIn("function widokZPakietuNaZadanie(", self.strona)

    def test_pakiet_jest_funkcja_z_rejestrem_nazw_i_eksportami_widokow(self) -> None:
        self.assertTrue(self.pakiet.startswith('(globalThis.DanacoPakiety = globalThis.DanacoPakiety || {})["narzedzia"] = function (S) {'))
        self.assertRegex(self.pakiet, r"\nreturn \{[^}]*\bwidokWydania\b[^}]*\};\n\};\n$")
        self.assertRegex(self.pakiet, r"const \{ [^}]*\bblok\b[^}]*\} = S;")

    def test_pakiet_nie_powtarza_modulow_programu_glownego(self) -> None:
        for deklaracja in ("function blok(", "function plakietka(", "function przyciskAkcji(", "function otworzOknoAkcji(", "const app = "):
            self.assertNotIn(deklaracja, self.pakiet, deklaracja)

    def test_rejestr_w_programie_glownym_zawiera_nazwy_z_pakietu(self) -> None:
        rejestr = re.search(r"Object\.assign\(SYMBOLE_PAKIETOW, \{ ([^}]*) \}\);", self.strona)
        self.assertIsNotNone(rejestr)
        potrzebne = re.search(r"const \{ ([^}]*) \} = S;", self.pakiet).group(1).split(", ")
        self.assertEqual(sorted(set(potrzebne) - set(rejestr.group(1).split(", "))), [])

    def test_nazwy_pobrane_z_programu_nie_koliduja_z_deklaracjami_pakietu(self) -> None:
        potrzebne = set(re.search(r"const \{ ([^}]*) \} = S;", self.pakiet).group(1).split(", "))
        wlasne = set(re.findall(r"^(?:async\s+)?(?:function|const|let)\s+([A-Za-z_$][\w$]*)", self.pakiet, re.M)) - {"S"}
        self.assertEqual(sorted(potrzebne & wlasne), [])

    def test_nazwy_najwyzszego_poziomu_strony_i_pakietu_sa_unikalne(self) -> None:
        deklaracje = re.compile(r"^(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", re.M)
        glowne = set(deklaracje.findall(self.strona))
        w_pakiecie = set(deklaracje.findall(self.pakiet))
        self.assertEqual(sorted(glowne & w_pakiecie), [])

    def test_nieznany_pakiet_to_blad(self) -> None:
        with self.assertRaises(KeyError):
            skladanie_interfejsu.zloz_pakiet(KATALOG_APLIKACJI / "szablon" / "index.html", "nie-ma")

    def test_pakiet_jest_pamietany_do_zmiany_plikow(self) -> None:
        index = KATALOG_APLIKACJI / "szablon" / "index.html"
        self.assertIs(skladanie_interfejsu.zloz_pakiet(index, "narzedzia"), skladanie_interfejsu.zloz_pakiet(index, "narzedzia"))

    def test_strona_glowna_nie_rosnie_o_widoki_z_pakietu(self) -> None:
        self.assertLess(len(self.strona.encode("utf-8")), 2_000_000 - 250_000, "strona z pustym stanem ma zapas na stan próbny z testu rozmiaru")


class NarzedzieWydan(unittest.TestCase):
    """`prepare`, `install-version`, `memory-check`, `push`, `--require-main` w narzędziu wydań (atrapy git, serwerów i testów)."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.w = _wydanie()
        # Komunikaty `info` narzędzia idą na standardowe wyjście; testy nie zaśmiecają nim wyniku (testy z `uruchom` przechwytują je same).
        wyciszenie = redirect_stdout(io.StringIO())
        wyciszenie.__enter__()
        self.addCleanup(wyciszenie.__exit__, None, None, None)
        korzen = Path(self._tmp.name)
        (korzen / "releases" / "rollback").mkdir(parents=True)
        for atrybut, wartosc in (("WERSJE", korzen / "releases"), ("PRZYWRACANIE", korzen / "releases" / "rollback"), ("REJESTR", korzen / "releases" / "rollback" / "wydania.json"), ("PROJEKT", korzen)):
            setattr(self.w, atrybut, wartosc)
        self.korzen = korzen
        self.w.zapisz_rejestr([{"wersja": "old0001", "produkcja_od": "2026-10-13T10:00:00Z", "commit": "0" * 40, "test": "ok", "kontrola_produkcji": "ok"}])
        for nazwa in ("opisz_wersje", "zdejmij_alarm_wydania", "usun_stare_wersje"):
            mock.patch.object(self.w, nazwa).start()
        self.addCleanup(mock.patch.stopall)

    def uruchom(self, *argv: str) -> tuple[int, str, str]:
        wyjscie, bledy = io.StringIO(), io.StringIO()
        kod = 0
        with mock.patch.object(sys, "argv", ["danaco-diagnostic-wydanie", *argv]), mock.patch.object(self.w.os, "geteuid", return_value=1001), redirect_stdout(wyjscie), redirect_stderr(bledy):
            try:
                self.w.main()
            except SystemExit as wyjatek:
                kod = wyjatek.code if isinstance(wyjatek.code, int) else 1
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def test_polecenie_prepare_zostawia_wersje_jako_gotowa_i_nie_dotyka_produkcji(self) -> None:
        with mock.patch.object(self.w, "przygotuj_wersje", return_value=(self.korzen / "releases" / "abc1234", "abc1234", "a" * 40)):
            kod, _, _ = self.uruchom("prepare", "--require-main")
        wpisy = self.w.rejestr()
        self.assertEqual(kod, 0)
        self.assertEqual(wpisy[-1]["wersja"], "abc1234")
        self.assertTrue(wpisy[-1]["gotowa"])
        self.assertEqual(self.w.na_produkcji(wpisy)["wersja"], "old0001")

    def test_ponowne_prepare_tej_samej_wersji_nie_dubluje_wpisu(self) -> None:
        with mock.patch.object(self.w, "przygotuj_wersje", return_value=(self.korzen, "abc1234", "a" * 40)):
            self.uruchom("prepare")
            self.uruchom("prepare")
        self.assertEqual(sum(1 for w in self.w.rejestr() if w["wersja"] == "abc1234"), 1)

    def test_install_version_wymaga_przygotowanej_wersji(self) -> None:
        kod, _, bledy = self.uruchom("install-version", "abc1234")
        self.assertEqual(kod, 1)
        self.assertIn("nie jest przygotowana", bledy)

    def test_install_version_instaluje_przygotowana_z_kontrola_pamieci_i_zdejmuje_flage(self) -> None:
        (self.korzen / "releases" / "abc1234").mkdir()
        self.w.zapisz_rejestr([*self.w.rejestr(), {"wersja": "abc1234", "commit": "a" * 40, "test": "ok", "czas": "x", "gotowa": True}])
        with mock.patch.object(self.w, "zainstaluj", return_value=True), mock.patch.object(self.w, "kontrola_produkcji", return_value=[]), \
                mock.patch.object(self.w, "kontrola_pamieci_produkcji", return_value=[]) as pamiec:
            kod, _, _ = self.uruchom("install-version", "abc1234")
        wpisy = self.w.rejestr()
        self.assertEqual(kod, 0)
        pamiec.assert_called_once()
        biezaca = self.w.na_produkcji(wpisy)
        self.assertEqual((biezaca["wersja"], biezaca["kontrola_pamieci"], biezaca["kontrola_produkcji"]), ("abc1234", "ok", "ok"))
        self.assertFalse(any(w.get("gotowa") for w in wpisy))

    def test_pamiec_ponad_progiem_wraca_do_poprzedniej_wersji(self) -> None:
        (self.korzen / "releases" / "abc1234").mkdir()
        self.w.zapisz_rejestr([*self.w.rejestr(), {"wersja": "abc1234", "commit": "a" * 40, "test": "ok", "czas": "x", "gotowa": True}])
        with mock.patch.object(self.w, "zainstaluj", return_value=True), mock.patch.object(self.w, "kontrola_produkcji", return_value=[]), \
                mock.patch.object(self.w, "kontrola_pamieci_produkcji", return_value=["danaco-nexus: pamięć 97.0 % limitu (próg 95 %)"]), \
                mock.patch.object(self.w, "powrot_do_poprzedniej", return_value=True) as powrot, mock.patch.object(self.w, "odrzuc_wersje"):
            kod, _, bledy = self.uruchom("install-version", "abc1234")
        self.assertEqual(kod, 1)
        powrot.assert_called_once()
        self.assertIn("97.0", powrot.call_args.args[2][0])
        self.assertEqual(self.w.rejestr()[-1]["test"], "kontrola produkcji nieudana")
        self.assertIn("Produkcja wróciła do wersji old0001", bledy)

    def test_zwykle_wydanie_nie_robi_kontroli_pamieci(self) -> None:
        (self.korzen / "releases" / "abc1234").mkdir()
        with mock.patch.object(self.w, "zainstaluj", return_value=True), mock.patch.object(self.w, "kontrola_produkcji", return_value=[]), \
                mock.patch.object(self.w, "kontrola_pamieci_produkcji") as pamiec:
            self.w.wdroz_na_produkcje(self.korzen / "releases" / "abc1234", "abc1234", "a" * 40, None, "ok", False)
        pamiec.assert_not_called()

    def test_flaga_require_main_odmawia_na_innej_galezi(self) -> None:
        with mock.patch.object(self.w, "git", return_value="funkcja"):
            kod, _, bledy = self.uruchom("prepare", "--require-main")
        self.assertEqual(kod, 1)
        self.assertIn("wymaga gałęzi main", bledy)

    def test_flaga_require_main_przepuszcza_main(self) -> None:
        with mock.patch.object(self.w, "git", return_value="main"):
            self.w.wymagaj_main()

    def test_ocena_pomiaru_pamieci(self) -> None:
        ocena = self.w.ocen_pomiar_pamieci
        zdrowy = {"aktywna": True, "zdrowie": True, "pamiec_b": 500, "limit_b": 1000}
        self.assertEqual(ocena(zdrowy), (0.5, None))
        self.assertIn("96.0 %", ocena({**zdrowy, "pamiec_b": 960})[1])
        self.assertEqual(ocena({**zdrowy, "pamiec_b": 950})[1], None)
        self.assertIn("nie jest aktywna", ocena({**zdrowy, "aktywna": False})[1])
        self.assertIn("zdrowie", ocena({**zdrowy, "zdrowie": False})[1])
        self.assertEqual(ocena({**zdrowy, "limit_b": 1 << 64}), (None, None))
        self.assertEqual(ocena({**zdrowy, "limit_b": None}), (None, None))

    def pomiary(self, kolejne: list[dict[str, dict]]):
        wywolania = iter(kolejne)

        def na_serwerach(kod, *argumenty, limit_s=120):
            return {serwer: subprocess.CompletedProcess([], 0, stdout=json.dumps(dane) + "\n", stderr="") for serwer, dane in next(wywolania).items()}
        return na_serwerach

    def test_trzy_pomiary_co_odstep_i_brak_problemow(self) -> None:
        zdrowy = {"aktywna": True, "zdrowie": True, "pamiec_b": 220, "limit_b": 1000}
        kolejne = [{"danaco-server": zdrowy, "danaco-nexus": zdrowy}] * 3
        with mock.patch.object(self.w, "na_serwerach_produkcji", side_effect=self.pomiary(kolejne)), mock.patch.object(self.w.time, "sleep") as sleep:
            zebrane, problemy = self.w.zbierz_pomiary_pamieci(3, 60)
        self.assertEqual(problemy, [])
        self.assertEqual(len(zebrane), 6)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [60, 60])

    def test_pomiary_przerwane_po_pierwszym_problemie(self) -> None:
        zdrowy = {"aktywna": True, "zdrowie": True, "pamiec_b": 220, "limit_b": 1000}
        za_duzo = {**zdrowy, "pamiec_b": 990}
        with mock.patch.object(self.w, "na_serwerach_produkcji", side_effect=self.pomiary([{"danaco-server": zdrowy, "danaco-nexus": za_duzo}])), mock.patch.object(self.w.time, "sleep") as sleep:
            zebrane, problemy = self.w.zbierz_pomiary_pamieci(3, 60)
        self.assertEqual(len(zebrane), 2)
        self.assertIn("danaco-nexus", problemy[0])
        sleep.assert_not_called()

    def test_polecenie_memory_check_zwraca_kod_1_i_json(self) -> None:
        za_duzo = {"aktywna": True, "zdrowie": True, "pamiec_b": 990, "limit_b": 1000}
        with mock.patch.object(self.w, "na_serwerach_produkcji", side_effect=self.pomiary([{"danaco-server": za_duzo}])):
            kod, wyjscie, _ = self.uruchom("memory-check", "--json")
        wynik = json.loads(wyjscie.splitlines()[-1])
        self.assertEqual(kod, 1)
        self.assertEqual(wynik["pomiary"][0]["udzial"], 0.99)
        self.assertEqual(len(wynik["problemy"]), 1)

    def test_brak_odpowiedzi_serwera_to_problem(self) -> None:
        def na_serwerach(kod, *argumenty, limit_s=120):
            return {"danaco-server": subprocess.CompletedProcess([], 255, stdout="", stderr="ssh")}
        with mock.patch.object(self.w, "na_serwerach_produkcji", side_effect=na_serwerach):
            _, problemy = self.w.zbierz_pomiary_pamieci(1, 0)
        self.assertEqual(problemy, ["danaco-server: brak pomiaru pamięci"])

    def test_polecenie_push_uzywa_poswiadczen_gh_bez_wymuszenia(self) -> None:
        wywolania: list[list[str]] = []

        def run(polecenie, **opcje):
            wywolania.append(polecenie)
            return subprocess.CompletedProcess(polecenie, 0, stdout="17\n", stderr="")
        with mock.patch.object(self.w, "git", return_value="main"), mock.patch.object(self.w.subprocess, "run", side_effect=run):
            kod, wyjscie, _ = self.uruchom("push", "--require-main")
        push = next(w for w in wywolania if "push" in w)
        self.assertEqual(kod, 0)
        self.assertIn("credential.helper=!gh auth git-credential", push)
        self.assertEqual(push[-3:], ["push", "origin", "main"])
        self.assertNotIn("--force", " ".join(push))
        self.assertIn("17 commitów", wyjscie)

    def test_polecenie_push_odmawia_poza_main(self) -> None:
        with mock.patch.object(self.w, "git", return_value="funkcja"), mock.patch.object(self.w.subprocess, "run") as run:
            kod, _, bledy = self.uruchom("push")
        self.assertEqual(kod, 1)
        run.assert_not_called()
        self.assertIn("tylko gałąź main", bledy)

    def test_nieudane_push_to_blad(self) -> None:
        def run(polecenie, **opcje):
            return subprocess.CompletedProcess(polecenie, 1 if "push" in polecenie else 0, stdout="3\n", stderr="rejected")
        with mock.patch.object(self.w, "git", return_value="main"), mock.patch.object(self.w.subprocess, "run", side_effect=run):
            kod, _, bledy = self.uruchom("push")
        self.assertEqual(kod, 1)
        self.assertIn("Push main nie powiódł się", bledy)

    def test_przygotowana_wersja_nie_jest_usuwana_ze_starych(self) -> None:
        w = _wydanie()
        korzen = Path(self._tmp.name) / "inny"
        (korzen / "rollback").mkdir(parents=True)
        for nazwa in ("old0001", "gotowa1", "obca999"):
            (korzen / nazwa).mkdir()
        w.WERSJE, w.PRZYWRACANIE, w.REJESTR = korzen, korzen / "rollback", korzen / "rollback" / "wydania.json"
        w.zapisz_rejestr([{"wersja": "old0001", "produkcja_od": "x", "commit": "0" * 40}, {"wersja": "gotowa1", "commit": "1" * 40, "gotowa": True}])
        usuniete: list[str] = []
        with mock.patch.object(w, "ustaw_zapis_katalogow"), mock.patch.object(w.subprocess, "run", side_effect=lambda polecenie, **o: usuniete.append(polecenie[-1])):
            w.usun_stare_wersje()
        self.assertEqual([Path(u).name for u in usuniete], ["obca999"])

    def test_podglad_przez_modul_wydan_z_tego_samego_drzewa(self) -> None:
        with mock.patch("danaco_diagnostic.releases.podglad", return_value={"wersja": "abc1234"}) as podglad:
            kod, wyjscie, _ = self.uruchom("preview", "--version", "abc1234", "--json")
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wyjscie), {"wersja": "abc1234"})
        self.assertEqual(podglad.call_args.args[1], "abc1234")

    def test_wydaj_nadal_dziala_jak_dotad_przez_wspolne_funkcje(self) -> None:
        katalog = self.korzen / "releases" / "abc1234"
        katalog.mkdir()
        with mock.patch.object(self.w, "przygotuj_wersje", return_value=(katalog, "abc1234", "a" * 40)), mock.patch.object(self.w, "zainstaluj", return_value=True), \
                mock.patch.object(self.w, "kontrola_produkcji", return_value=[]), mock.patch.object(self.w, "kontrola_pamieci_produkcji") as pamiec:
            kod, _, _ = self.uruchom("wydaj", "--bez-testow")
        pamiec.assert_not_called()
        biezaca = self.w.na_produkcji(self.w.rejestr())
        self.assertEqual((kod, biezaca["wersja"], biezaca["test"]), (0, "abc1234", "bez-testow"))


class KodyBledowDomeny(unittest.TestCase):
    def test_kody_bledow_domeny_zgadzaja_sie_z_tabela_serwera(self) -> None:
        """`KODY_BLEDOW` domeny to dokładnie kody odmów, które ma w tabeli serwera (ten sam status), i każdy rzucany w niej kod z tabeli jest wpisany."""
        import importlib
        import re
        from pathlib import Path

        from danaco_diagnostic import serwer

        domena = importlib.import_module("danaco_diagnostic.domeny.wydania")
        for kod, status in domena.KODY_BLEDOW.items():
            self.assertEqual(int(status), serwer.STATUSY_BLEDOW[kod], kod)
        rzucane = {kod for plik in Path(domena.__file__).parent.glob("*.py") for kod in re.findall(r'\bBlad[A-Za-z]*\("([a-z][a-z0-9-]*)"', plik.read_text(encoding="utf-8"))}
        self.assertEqual((rzucane & set(serwer.STATUSY_BLEDOW)) - set(domena.KODY_BLEDOW), set(), "kod rzucany w domenie, a nieobecny w KODY_BLEDOW")


if __name__ == "__main__":
    unittest.main()
