# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Zapis konfiguracji miejsca z panelu: propozycja i podgląd, zapis w git ze złożeniem i próbą, publikacja, cofnięcie, historia i wdrożenie na drugim serwerze."""

import copy
import json
import os
import shutil
import stat
import subprocess
import time
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import config_git, config_history, config_write as zapis
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.settings import Ustawienia, z_slownika
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem
from .config_helpers import MIEJSCE_ASYSTENT, git, zaufany_katalog_testu, wykonawca_lokalny, wywolania, zapisz_mock, zbuduj_magazyn, zbuduj_repozytorium

ID = "diagnostic/asystent"
SCIEZKA_MIEJSCA = "danaco-code-cli-config/danaco-diagnostic/asystent"


class Serwer:
    """Jeden serwer próbny: repozytorium `danaco-config`, magazyn Code CLI, mock programu i ustawienia."""

    def __init__(self, katalog: Path, nazwa: str, repozytorium: Path | None = None, sasiedzi: list[dict[str, Any]] | None = None, publikacja: bool = True) -> None:
        self.katalog = katalog
        self.magazyn = katalog / "code-cli"
        zbuduj_magazyn(self.magazyn)
        self.korzen = repozytorium or zbuduj_repozytorium(
            katalog, {ID: self.pola_poczatkowe()}, {ID: {"instrukcja": "Pracuj po polsku.", "zasady": "Nie ujawniaj sekretów."}},
        )
        self.program = zapisz_mock(katalog / "danaco-code-cli", self.magazyn, self.korzen / "danaco-code-cli-config")
        self.u: Ustawienia = z_slownika({
            "serwer": nazwa, "serwer_akcji": "danaco-nexus", "wyjscie": str(katalog / "wyjscie"), "sasiedzi": sasiedzi or [], "email_wlasciciela": "wlasciciel@example.org",
            "danaco_config": {
                "korzen": str(self.korzen), "magazyn": str(self.magazyn), "program": str(self.program), "przechwytywanie": False,
                "publikacja": {"wlaczona": publikacja, "zdalne": "origin", "galaz": "main"},
            },
        })
        self.k = Kontekst(self.u, wykonawca=wykonawca_lokalny)

    @staticmethod
    def pola_poczatkowe() -> dict[str, Any]:
        pola = copy.deepcopy(MIEJSCE_ASYSTENT)
        pola["tresc"] = {"zrodlo": "repozytorium"}
        return pola

    def sterowanie(self, nazwa: str, wlaczone: bool = True) -> None:
        plik = self.magazyn / "sterowanie" / nazwa
        if wlaczone:
            plik.write_text("", encoding="utf-8")
        else:
            plik.unlink(missing_ok=True)

    def zloz(self) -> None:
        kod, wyjscie = wykonawca_lokalny([str(self.program), "render", ID], 30)
        assert kod == 0, wyjscie

    def plik_miejsca(self) -> dict[str, Any]:
        return json.loads((self.korzen / SCIEZKA_MIEJSCA / "profile.json").read_text(encoding="utf-8"))

    def head(self) -> str:
        return git(self.korzen, "rev-parse", "HEAD").strip()

    def zloz_zlozone(self, nazwa: str) -> str:
        return (self.magazyn / "profiles" / "diagnostic" / "asystent" / nazwa).read_text(encoding="utf-8")


class PodstawaZapisu(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        zaufany_katalog_testu(self)
        self.s = Serwer(self.katalog, "danaco-nexus", sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "admin"}])
        self.zdalne = self.katalog / "zdalne.git"
        subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(self.zdalne)], check=True)
        git(self.s.korzen, "remote", "add", "origin", str(self.zdalne))
        git(self.s.korzen, "push", "--quiet", "origin", "main")
        self.s.zloz()

    def podglad(self, pola: dict | None = None, tresc: dict | None = None, **dodatkowe: Any) -> dict[str, Any]:
        return zapis.przygotuj_propozycje(self.s.k, self.s.u, {"miejsce": ID, "pola": pola or {}, "tresc": tresc or {}, **dodatkowe})

    def zapisz(self, propozycja: dict[str, Any]) -> dict[str, Any]:
        return zapis.zapisz(self.s.k, self.s.u, {"miejsce": ID, "propozycja": propozycja["propozycja"]})

    def odmowa(self, funkcja: Any, *argumenty: Any, **nazwane: Any) -> BladAkcji:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception

    def stan_git(self) -> str:
        return git(self.s.korzen, "status", "--porcelain")


class TestPodgladu(PodstawaZapisu):
    def test_podglad_sklada_kandydata_i_niczego_nie_zmienia(self) -> None:
        glowa = self.s.head()
        wynik = self.podglad({"model": "claude-sonnet-5-5", "uprawnienia.tryb": "plan"}, {"styl": "Krótko i rzeczowo."})
        self.assertEqual(self.s.head(), glowa)
        self.assertEqual(self.stan_git(), "")
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-opus-5-5")
        self.assertEqual([r["pole"] for r in wynik["roznice_pol"]], ["model", "uprawnienia.tryb"])
        self.assertEqual(wynik["roznice_tresci"], [{"sekcja": "styl", "etykieta": "Styl", "znaki_bylo": 0, "znaki_jest": 18}])
        self.assertIn("claude-sonnet-5-5", wynik["zlozone"]["ustawienia.json"])
        self.assertIn("Krótko i rzeczowo.", wynik["zlozone"]["instructions.txt"])
        self.assertNotIn("/nakladka.", json.dumps(wynik["zlozone"]))
        self.assertIn(str(self.s.magazyn), wynik["zlozone"]["polecenie.json"])
        self.assertEqual({r["plik"] for r in wynik["roznice_zlozone"]}, {"ustawienia.json", "polecenie.json", "instructions.txt"})
        self.assertEqual(wynik["ryzyko"]["poziom"], "srednie")
        self.assertEqual(wynik["autor"], "danaco_official")

    def test_propozycja_jest_zapisana_prywatnie_i_wygasa(self) -> None:
        wynik = self.podglad({"model": "claude-sonnet-5-5"}, {"styl": "Treść poufna instrukcji."})
        plik = self.s.u.katalog_danych_config / "propozycje" / f"{wynik['propozycja']}.json"
        self.assertEqual(stat.S_IMODE(plik.stat().st_mode), 0o600)
        zapisana = zapis.wczytaj_propozycje(self.s.u, wynik["propozycja"])
        self.assertEqual(set(zapisana["pliki"]), {"profile.json", "tresc/styl.md"})
        blad = self.odmowa(zapis.wczytaj_propozycje, self.s.u, wynik["propozycja"], time.time() + zapis.WAZNOSC_PROPOZYCJI_S + 5)
        self.assertEqual(blad.kod, "cel-zmienil-sie")
        self.assertEqual(self.odmowa(zapis.wczytaj_propozycje, self.s.u, "../../etc/passwd").kod, "zle-zadanie")

    def test_stare_propozycje_sa_sprzatane(self) -> None:
        pierwsza = self.podglad({"model": "claude-sonnet-5-5"})
        zapis._sprzatnij_propozycje(self.s.u, time.time() + zapis.WAZNOSC_PROPOZYCJI_S + 100)
        self.assertEqual(self.odmowa(zapis.wczytaj_propozycje, self.s.u, pierwsza["propozycja"]).kod, "cel-zmienil-sie")

    def test_odmowy_podgladu(self) -> None:
        self.assertEqual(self.odmowa(self.podglad, {"model": "claude-opus-5-5"}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {"model": "nieznany"}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {"model": "claude-sonnet-5-5"}, None, autor="ktos").kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {"model": "claude-sonnet-5-5"}, {"nie-ma": "x"}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(zapis.przygotuj_propozycje, self.s.k, self.s.u, {"miejsce": "diagnostic/brak", "pola": {"nazwa": "x"}}).kod, "cel-zmienil-sie")
        self.assertEqual(self.odmowa(zapis.przygotuj_propozycje, self.s.k, self.s.u, {"miejsce": "../x", "pola": {}}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(self.podglad, {"model": "claude-sonnet-5-5"}, baza="zla").kod, "cel-zmienil-sie")

    def test_kontrola_skladania_odrzuca_konfiguracje_bez_instrukcji(self) -> None:
        blad = self.odmowa(self.podglad, None, {"instrukcja": "", "zasady": ""})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("nie przeszła kontroli", blad.komunikat)
        self.assertIn("instrukcja pusta", blad.komunikat)
        self.assertEqual(self.stan_git(), "")

    def test_podglad_nie_dotyka_skladanej_konfiguracji_serwera(self) -> None:
        przed = self.s.zloz_zlozone("ustawienia.json")
        self.podglad({"model": "claude-sonnet-5-5"})
        self.assertEqual(self.s.zloz_zlozone("ustawienia.json"), przed)
        self.assertFalse(any(self.s.u.katalog_danych_config.joinpath("tmp").glob("nakladka.*")))


class TestZapisu(PodstawaZapisu):
    def test_zapis_zatwierdza_sklada_i_publikuje(self) -> None:
        wynik = self.zapisz(self.podglad({"model": "claude-sonnet-5-5", "uprawnienia.tryb": "plan"}, {"styl": "Krótko."}))
        szczegoly = wynik["szczegoly"]
        self.assertTrue(szczegoly["zlozono"])
        self.assertTrue(szczegoly["opublikowano"])
        self.assertEqual(szczegoly["commit"], git(self.s.korzen, "rev-parse", "--short", "HEAD").strip())
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-sonnet-5-5")
        self.assertIn("Krótko.", (self.s.korzen / SCIEZKA_MIEJSCA / "tresc" / "styl.md").read_text(encoding="utf-8"))
        self.assertIn("claude-sonnet-5-5", self.s.zloz_zlozone("ustawienia.json"))
        self.assertEqual(self.stan_git(), "")
        self.assertEqual(git(self.zdalne, "rev-parse", "main").strip(), self.s.head())
        komunikat = git(self.s.korzen, "log", "-1", "--format=%B").strip().splitlines()
        self.assertEqual(komunikat[0], "Danaco Config: diagnostic/asystent — model, uprawnienia.tryb; treść: styl")
        self.assertIn("Zmienil: danaco_official", komunikat)
        self.assertIn("Zatwierdzil: danaco_official", komunikat)
        self.assertEqual(git(self.s.korzen, "log", "-1", "--format=%an <%ae>").strip(), "Danaco Config (Danaco Official) <wlasciciel@example.org>")
        self.assertEqual(git(self.s.korzen, "show", "--name-only", "--format=").split(), [f"{SCIEZKA_MIEJSCA}/profile.json", f"{SCIEZKA_MIEJSCA}/tresc/styl.md"])

    def test_autor_agent_w_stopce_i_w_tozsamosci(self) -> None:
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}, autor="agent"))
        self.assertIn("Zmienil: agent", git(self.s.korzen, "log", "-1", "--format=%B"))
        self.assertIn("Danaco Config (agent)", git(self.s.korzen, "log", "-1", "--format=%an"))

    def test_nastepny_krok_dla_drugiego_serwera_tylko_po_publikacji(self) -> None:
        wynik = self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        self.assertEqual(wynik["szczegoly"]["nastepne"], [{"akcja": "wdroz-konfiguracje-miejsca", "serwer": "danaco-server", "cel": {"miejsce": ID}}])
        wylaczona = Serwer(self.katalog / "inny", "danaco-nexus", publikacja=False)
        (self.katalog / "inny").mkdir(exist_ok=True)
        wynik = zapis.zapisz(wylaczona.k, wylaczona.u, {"miejsce": ID, "propozycja": zapis.przygotuj_propozycje(wylaczona.k, wylaczona.u, {"miejsce": ID, "pola": {"model": "claude-sonnet-5-5"}})["propozycja"]})
        self.assertFalse(wynik["szczegoly"]["opublikowano"])
        self.assertEqual(wynik["szczegoly"]["nastepne"], [])
        self.assertIn("Publikacja jest wyłączona", wynik["szczegoly"]["powod"])

    def test_nieudana_publikacja_nie_cofa_zmiany(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        git(self.s.korzen, "remote", "set-url", "origin", str(self.katalog / "nie-ma.git"))
        wynik = self.zapisz(propozycja)
        self.assertFalse(wynik["szczegoly"]["opublikowano"])
        self.assertTrue(wynik["szczegoly"]["zlozono"])
        self.assertIn("Nie wysłano", wynik["komunikat"])
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-sonnet-5-5")

    def test_haki_monitor_i_programy_roznic_z_repozytorium_nie_sa_uruchamiane(self) -> None:
        znacznik = self.katalog / "uruchomiono"
        skrypt = self.katalog / "obcy.sh"
        skrypt.write_text(f"#!/bin/sh\ntouch {znacznik}\nexit 1\n", encoding="utf-8")
        skrypt.chmod(0o755)
        for hak in ("pre-commit", "commit-msg", "post-commit", "reference-transaction"):
            plik = self.s.korzen / ".git" / "hooks" / hak
            plik.write_text(f"#!/bin/sh\ntouch {znacznik}\nexit 1\n", encoding="utf-8")
            plik.chmod(0o755)
        git(self.s.korzen, "config", "core.fsmonitor", str(skrypt))
        git(self.s.korzen, "config", "diff.external", str(skrypt))
        git(self.s.korzen, "config", "core.sshCommand", str(skrypt))
        skrot = self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))["szczegoly"]["commit"]
        zapis.cofnij(self.s.k, self.s.u, {"commit": skrot})
        config_history.zmiana(self.s.u, skrot)
        self.assertFalse(znacznik.exists())

    def test_repozytorium_z_filtrem_w_konfiguracji_jest_odrzucane_przed_zapisem(self) -> None:
        znacznik = self.katalog / "filtr-uruchomiony"
        git(self.s.korzen, "config", "filter.x.clean", f"touch {znacznik}")
        with self.assertRaises(BladAkcji) as kontekst:
            config_git.wersja_sciezki(self.s.u, SCIEZKA_MIEJSCA)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("filter.x.clean", kontekst.exception.komunikat)
        self.assertFalse(znacznik.exists())

    def test_polecenia_sieciowe_zastepuja_pomocnika_poswiadczen_i_program_hasel_z_repozytorium(self) -> None:
        git(self.s.korzen, "config", "credential.helper", "!touch /nie-powinno-byc")
        git(self.s.korzen, "config", "core.askPass", "/nie-powinno-byc")
        git(self.s.korzen, "config", "core.sshCommand", "/nie-powinno-byc")
        wartosci = config_git.git_lub_blad(self.s.u, "config", "--get-all", "credential.helper", siec=True).splitlines()
        self.assertEqual(wartosci[-1], "")
        self.assertEqual(config_git.git_lub_blad(self.s.u, "config", "--get", "core.askPass", siec=True).strip(), "")
        self.assertEqual(config_git.git_lub_blad(self.s.u, "config", "--get", "core.sshCommand", siec=True).strip(), "ssh")
        self.assertEqual(config_git.git_lub_blad(self.s.u, "config", "--get", "core.askPass").strip(), "/nie-powinno-byc")

    def test_pomocnik_gh_tylko_z_wyznaczonym_katalogiem_konfiguracji(self) -> None:
        u = z_slownika({
            "serwer": "danaco-nexus", "serwer_akcji": "danaco-nexus", "wyjscie": str(self.katalog / "wyjscie"),
            "danaco_config": {"korzen": str(self.s.korzen), "publikacja": {"wlaczona": True, "gh_config_dir": str(self.katalog / "gh")}},
        })
        wartosci = config_git.git_lub_blad(u, "config", "--get-all", "credential.helper", siec=True).splitlines()
        self.assertEqual(wartosci[-1], config_git.POMOCNIK_POSWIADCZEN_GH)

    def test_identyfikatory_z_znakiem_nowego_wiersza_sa_odrzucane(self) -> None:
        for wartosc in ("diagnostic/asystent\n", "diagnostic/asystent "):
            with self.subTest(wartosc=wartosc):
                self.assertEqual(self.odmowa(zapis.rozbierz_miejsce, wartosc).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(zapis.sprawdz_identyfikator_propozycji, "a" * 32 + "\n").kod, "zle-zadanie")
        self.assertEqual(self.odmowa(config_history.historia, self.s.u, {"miejsce": "diagnostic/asystent\n"}).kod, "zle-zadanie")

    def test_propozycja_jest_jednorazowa(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        self.zapisz(propozycja)
        self.assertEqual(self.odmowa(self.zapisz, propozycja).kod, "cel-zmienil-sie")

    def test_zmiana_miejsca_od_podgladu_blokuje_zapis(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        plik = self.s.korzen / SCIEZKA_MIEJSCA / "tresc" / "styl.md"
        plik.write_text(plik.read_text(encoding="utf-8") + "\nCudza zmiana.\n", encoding="utf-8")
        git(self.s.korzen, "commit", "--quiet", "-am", "Cudza zmiana stylu")
        blad = self.odmowa(self.zapisz, propozycja)
        self.assertEqual(blad.kod, "cel-zmienil-sie")
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-opus-5-5")

    def test_reczne_zmiany_w_katalogu_miejsca_blokuja_zapis(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        plik = self.s.korzen / SCIEZKA_MIEJSCA / "tresc" / "styl.md"
        plik.write_text("Niezatwierdzone.\n", encoding="utf-8")
        blad = self.odmowa(self.zapisz, propozycja)
        self.assertIn("zmienione poza panelem", blad.komunikat)
        self.assertIn(f"{SCIEZKA_MIEJSCA}/tresc/styl.md (zmieniony)", blad.komunikat)
        self.assertEqual(plik.read_text(encoding="utf-8"), "Niezatwierdzone.\n")

    def test_zmiany_poza_katalogiem_miejsca_nie_blokuja_i_nie_trafiaja_do_zatwierdzenia(self) -> None:
        (self.s.korzen / "danaco-code-cli-config" / "README.md").write_text("# roboczy\n", encoding="utf-8")
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        self.assertEqual(self.stan_git().strip(), "M danaco-code-cli-config/README.md")

    def test_inna_galaz_trwajaca_operacja_i_zamek_indeksu(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        git(self.s.korzen, "checkout", "--quiet", "-b", "robocza")
        self.assertIn("gałęzi robocza", self.odmowa(self.zapisz, propozycja).komunikat)
        git(self.s.korzen, "checkout", "--quiet", "main")
        (self.s.korzen / ".git" / "MERGE_HEAD").write_text(self.s.head() + "\n", encoding="utf-8")
        # Komunikaty nie odsyłają do terminala ani nie podają nazw plików git: jeden opis dla trwającej operacji i zamka indeksu.
        self.assertIn("trwa inna operacja", self.odmowa(self.zapisz, propozycja).komunikat)
        (self.s.korzen / ".git" / "MERGE_HEAD").unlink()
        (self.s.korzen / ".git" / "index.lock").write_text("", encoding="utf-8")
        self.assertIn("trwa inna operacja", self.odmowa(self.zapisz, propozycja).komunikat)
        (self.s.korzen / ".git" / "index.lock").unlink()
        self.zapisz(propozycja)

    def test_drugi_zapis_rownoczesnie_dostaje_odmowe(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        with config_git.blokada_zapisu(self.s.u):
            blad = self.odmowa(self.zapisz, propozycja)
        self.assertIn("Inny zapis konfiguracji", blad.komunikat)
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-opus-5-5")

    def test_nieudana_proba_code_cli_cofa_zmiane_i_zostawia_poprzednia_konfiguracje(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        przed_zlozone = self.s.zloz_zlozone("ustawienia.json")
        liczba_przed = int(git(self.s.korzen, "rev-list", "--count", "HEAD").strip())
        self.s.sterowanie("proba-niezgodna")
        blad = self.odmowa(self.zapisz, propozycja)
        self.assertEqual(blad.kod, "blad-wykonania")
        self.assertIn("nie przeszła próby uruchomienia Code CLI", blad.komunikat)
        self.assertIn("została cofnięta", blad.komunikat)
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-opus-5-5")
        self.assertEqual(self.s.zloz_zlozone("ustawienia.json"), przed_zlozone)
        self.assertEqual(int(git(self.s.korzen, "rev-list", "--count", "HEAD").strip()), liczba_przed + 2)
        self.assertEqual(self.stan_git(), "")
        self.assertEqual(git(self.zdalne, "rev-parse", "main").strip(), git(self.s.korzen, "rev-parse", "origin/main").strip())

    def test_git_ktory_nie_odpowiada_przy_cofaniu_nie_zastepuje_komunikatu_wyjatkiem(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})
        self.s.sterowanie("proba-niezgodna")
        prawdziwy_git = zapis.git

        def git_bez_odpowiedzi(u: Any, *argumenty: str, **nazwane: Any) -> tuple[int, str]:
            if argumenty and argumenty[0] == "revert":
                raise zapis.BladZrodla("Git nie odpowiedział w wyznaczonym czasie")
            return prawdziwy_git(u, *argumenty, **nazwane)

        with mock.patch.object(zapis, "git", git_bez_odpowiedzi):
            blad = self.odmowa(self.zapisz, propozycja)
        self.assertEqual(blad.kod, "blad-wykonania")
        self.assertIn("nie przeszła próby uruchomienia Code CLI", blad.komunikat)
        self.assertIn("Nie udało się automatycznie cofnąć zmiany", blad.komunikat)

    def test_cofniecie_po_nieudanej_probie_dotyczy_wlasnego_zatwierdzenia(self) -> None:
        propozycja = self.podglad({"model": "claude-sonnet-5-5"})

        def proba_z_cudzym_zatwierdzeniem(k: Any, argv: list[str], limit_s: float) -> tuple[int, str]:
            (self.s.korzen / "danaco-code-cli-config" / "README.md").write_text("# cudza zmiana w trakcie próby\n", encoding="utf-8")
            git(self.s.korzen, "commit", "--quiet", "-am", "Cudze zatwierdzenie w trakcie próby")
            return 1, "próba niezgodna"

        with mock.patch.object(zapis, "uruchom_poza_sandbox", proba_z_cudzym_zatwierdzeniem):
            blad = self.odmowa(self.zapisz, propozycja)
        self.assertIn("została cofnięta", blad.komunikat)
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-opus-5-5")
        self.assertEqual((self.s.korzen / "danaco-code-cli-config" / "README.md").read_text(encoding="utf-8"), "# cudza zmiana w trakcie próby\n")

    def test_zapis_pliku_tylko_z_dozwolonej_listy(self) -> None:
        blad = self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {"README.md": "x"})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertEqual(self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {"../profile.json": "x"}).kod, "cel-niedozwolony")

    def test_zapis_nie_idzie_przez_dowiazanie_w_miejscu_pliku_miejsca(self) -> None:
        obcy = self.katalog / "obcy.json"
        obcy.write_text("cudzy", encoding="utf-8")
        plik = self.s.korzen / SCIEZKA_MIEJSCA / "profile.json"
        plik.unlink()
        os.symlink(obcy, plik)
        blad = self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {"profile.json": "{}"})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertEqual(obcy.read_text(encoding="utf-8"), "cudzy")

    def test_zapis_nie_idzie_przez_dowiazanie_w_katalogu_tresci(self) -> None:
        obca_tresc = self.katalog / "obca-tresc"
        obca_tresc.mkdir()
        (obca_tresc / "styl.md").write_text("cudzy", encoding="utf-8")
        tresc = self.s.korzen / SCIEZKA_MIEJSCA / "tresc"
        shutil.rmtree(tresc)
        os.symlink(obca_tresc, tresc)
        blad = self.odmowa(zapis._zapisz_pliki, self.s.u, "diagnostic", "asystent", {"tresc/styl.md": "moja treść"})
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertEqual((obca_tresc / "styl.md").read_text(encoding="utf-8"), "cudzy")

    def test_zapis_zachowuje_prawa_istniejacego_pliku_i_tworzy_nowy_plik_tresci(self) -> None:
        plik = self.s.korzen / SCIEZKA_MIEJSCA / "profile.json"
        os.chmod(plik, 0o640)
        zapisane = zapis._zapisz_pliki(self.s.u, "diagnostic", "asystent", {"profile.json": "{}\n", "tresc/styl.md": "Krótko."})
        self.assertEqual(len(zapisane), 2)
        self.assertEqual((plik.read_text(encoding="utf-8"), stat.S_IMODE(plik.stat().st_mode)), ("{}\n", 0o640))
        self.assertEqual((self.s.korzen / SCIEZKA_MIEJSCA / "tresc" / "styl.md").read_text(encoding="utf-8"), "Krótko.")

    def test_plik_miejsca_zachowuje_uklad_repozytorium(self) -> None:
        przed = (self.s.korzen / SCIEZKA_MIEJSCA / "profile.json").read_text(encoding="utf-8")
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        po = (self.s.korzen / SCIEZKA_MIEJSCA / "profile.json").read_text(encoding="utf-8")
        roznica = git(self.s.korzen, "diff", "HEAD~1", "HEAD", "--numstat", "--", f"{SCIEZKA_MIEJSCA}/profile.json").split()
        self.assertEqual(roznica[:2], ["1", "1"])
        self.assertEqual(przed.replace("claude-opus-5-5", "claude-sonnet-5-5"), po)


class TestCofniecia(PodstawaZapisu):
    def zapisz_zmiane(self, pola: dict, tresc: dict | None = None) -> str:
        return self.zapisz(self.podglad(pola, tresc))["szczegoly"]["commit"]

    def test_cofniecie_przywraca_pliki_i_sklada_konfiguracje(self) -> None:
        skrot = self.zapisz_zmiane({"model": "claude-sonnet-5-5"}, {"styl": "Krótko."})
        wynik = zapis.cofnij(self.s.k, self.s.u, {"commit": skrot})
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-opus-5-5")
        self.assertEqual(config_history.autor_zmiany(git(self.s.korzen, "log", "-1", "--format=%B")), "danaco_official")
        self.assertIn(f"Cofnieto: {git(self.s.korzen, 'rev-parse', skrot).strip()}", git(self.s.korzen, "log", "-1", "--format=%B"))
        self.assertIn("claude-opus-5-5", self.s.zloz_zlozone("ustawienia.json"))
        self.assertTrue(wynik["szczegoly"]["opublikowano"])
        self.assertEqual(self.stan_git(), "")

    def test_cofniecie_zachowuje_pozniejsze_zmiany_innych_pol(self) -> None:
        pierwsza = self.zapisz_zmiane({"model": "claude-sonnet-5-5"})
        self.zapisz_zmiane({"pamiec.dni": 10})
        zapis.cofnij(self.s.k, self.s.u, {"commit": pierwsza})
        pola = self.s.plik_miejsca()
        self.assertEqual((pola["model"], pola["pamiec"]["dni"]), ("claude-opus-5-5", 10))

    def test_cofniecie_zmiany_ktorej_wiersz_zmieniono_pozniej_jest_odrzucone(self) -> None:
        pierwsza = self.zapisz_zmiane({"model": "claude-sonnet-5-5"})
        self.zapisz_zmiane({"model": "claude-haiku-5-5", "wysilek": "low"})
        blad = self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": pierwsza})
        self.assertIn("późniejsze zmiany zmieniły te same wiersze", blad.komunikat)
        self.assertEqual(self.s.plik_miejsca()["model"], "claude-haiku-5-5")
        self.assertEqual(self.stan_git(), "")

    def test_nie_cofa_dwa_razy_ani_cofniecia_ani_zmian_spoza_miejsca(self) -> None:
        skrot = self.zapisz_zmiane({"model": "claude-sonnet-5-5"})
        zapis.cofnij(self.s.k, self.s.u, {"commit": skrot})
        self.assertIn("już cofnięta", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": skrot}).komunikat)
        self.assertIn("samo cofa", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": git(self.s.korzen, "rev-parse", "--short", "HEAD").strip()}).komunikat)
        (self.s.korzen / "danaco-code-cli-config" / "README.md").write_text("# zmiana\n", encoding="utf-8")
        git(self.s.korzen, "commit", "--quiet", "-am", "README")
        self.assertIn("tylko zmianę plików jednego miejsca", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": git(self.s.korzen, "rev-parse", "--short", "HEAD").strip()}).komunikat)

    def test_niepoprawne_i_nieistniejace_zatwierdzenie(self) -> None:
        self.assertEqual(self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": "xyz"}).kod, "zle-zadanie")
        self.assertEqual(self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": "deadbeef"}).kod, "blad-wykonania")

    def test_pierwsze_zatwierdzenie_historii_nie_jest_cofalne(self) -> None:
        pierwsze = git(self.s.korzen, "rev-list", "--max-parents=0", "HEAD").strip()
        self.assertIn("nie pierwsze", self.odmowa(zapis.cofnij, self.s.k, self.s.u, {"commit": pierwsze}).komunikat)


class TestHistorii(PodstawaZapisu):
    def test_autor_zmiany_z_stopki_i_spoza_panelu(self) -> None:
        self.assertEqual(config_history.autor_zmiany("Temat\n\nZmienil: agent\n"), "agent")
        self.assertEqual(config_history.autor_zmiany("Temat\n\nZmienil: danaco_official\n"), "danaco_official")
        self.assertEqual(config_history.autor_zmiany("Temat\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>\n"), "agent")
        self.assertEqual(config_history.autor_zmiany("Temat\n\nZmienil: ktos\n"), "poza-panelem")

    def test_lista_z_autorem_cofnieciem_i_mozliwoscia_cofniecia(self) -> None:
        pierwsza = self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}, autor="agent"))["szczegoly"]["commit"]
        self.zapisz(self.podglad({"pamiec.dni": 10}))
        zapis.cofnij(self.s.k, self.s.u, {"commit": pierwsza})
        lista = config_history.historia(self.s.u, {"miejsce": ID})["zmiany"]
        self.assertEqual([z["autor"] for z in lista], ["danaco_official", "danaco_official", "agent", "poza-panelem"])
        cofniecie, druga, pierwsza_zmiana, poczatkowa = lista
        self.assertEqual((cofniecie["mozna_cofnac"], cofniecie["z_panelu"]), (False, True))
        self.assertTrue(druga["mozna_cofnac"])
        self.assertEqual((pierwsza_zmiana["cofniete"], pierwsza_zmiana["mozna_cofnac"], pierwsza_zmiana["powod_blokady"]), (True, False, "zmiana została już cofnięta"))
        self.assertEqual(poczatkowa["miejsca"], [ID])
        self.assertEqual(pierwsza_zmiana["miejsca"], [ID])
        self.assertEqual(druga["pliki"], [f"{SCIEZKA_MIEJSCA}/profile.json"])

    def test_filtr_miejsca_limit_i_stronicowanie(self) -> None:
        for dni in (10, 11, 12):
            self.zapisz(self.podglad({"pamiec.dni": dni}))
        pierwsza = config_history.historia(self.s.u, {"limit": 2})
        self.assertEqual(len(pierwsza["zmiany"]), 2)
        self.assertIsNotNone(pierwsza["dalej"])
        reszta = config_history.historia(self.s.u, {"limit": 5, "po": pierwsza["dalej"]})
        self.assertEqual(len(reszta["zmiany"]), 2)
        self.assertIsNone(reszta["dalej"])
        self.assertEqual(config_history.historia(self.s.u, {"miejsce": "diagnostic/inne"})["zmiany"], [])

    def test_niepoprawne_parametry(self) -> None:
        for parametry in ({"limit": 0}, {"limit": 500}, {"limit": "5"}, {"miejsce": "../x"}, {"po": "nie-skrot"}):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.odmowa(config_history.historia, self.s.u, parametry).kod, "zle-zadanie")

    def test_szczegoly_zmiany_z_roznicami(self) -> None:
        skrot = self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))["szczegoly"]["commit"]
        zmiana = config_history.zmiana(self.s.u, skrot)
        self.assertIn('-  "model": "claude-opus-5-5"', zmiana["roznice"])
        self.assertIn('+  "model": "claude-sonnet-5-5"', zmiana["roznice"])
        self.assertFalse(zmiana["przyciete"])
        (self.s.korzen / "danaco-code-cli-config" / "README.md").write_text("# zmiana\n", encoding="utf-8")
        git(self.s.korzen, "commit", "--quiet", "-am", "README")
        self.assertEqual(self.odmowa(config_history.zmiana, self.s.u, git(self.s.korzen, "rev-parse", "--short", "HEAD").strip()).kod, "cel-zmienil-sie")
        self.assertEqual(self.odmowa(config_history.zmiana, self.s.u, "xyz").kod, "zle-zadanie")

    def test_brak_repozytorium_daje_pusta_historie(self) -> None:
        u = z_slownika({"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "w"), "danaco_config": {"korzen": str(self.katalog / "brak")}})
        self.assertEqual(config_history.historia(u, None), {"zmiany": [], "dalej": None})


class TestSzczegolowMiejsca(PodstawaZapisu):
    def test_miejsce_z_trescia_wersja_i_historia(self) -> None:
        dane = zapis.szczegoly_miejsca(self.s.u, ID)
        self.assertEqual(dane["pola"]["model"], "claude-opus-5-5")
        instrukcja = next(s for s in dane["sekcje"] if s["sekcja"] == "instrukcja")
        self.assertEqual((instrukcja["tresc"], instrukcja["wypelniona"], instrukcja["etykieta"]), ("Pracuj po polsku.", True, "Instrukcja"))
        self.assertFalse(next(s for s in dane["sekcje"] if s["sekcja"] == "styl")["wypelniona"])
        self.assertEqual(dane["wersja"], git(self.s.korzen, "log", "-1", "--format=%H", "--", SCIEZKA_MIEJSCA).strip())
        self.assertEqual(dane["zlozone"]["wersja_claude"], "2.1.296")
        self.assertEqual(len(dane["historia"]), 1)

    def test_nowa_wersja_po_zapisie_i_brak_miejsca(self) -> None:
        przed = zapis.szczegoly_miejsca(self.s.u, ID)["wersja"]
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        self.assertNotEqual(zapis.szczegoly_miejsca(self.s.u, ID)["wersja"], przed)
        self.assertEqual(self.odmowa(zapis.szczegoly_miejsca, self.s.u, "diagnostic/brak").kod, "cel-zmienil-sie")
        self.assertEqual(self.odmowa(zapis.szczegoly_miejsca, self.s.u, 5).kod, "zle-zadanie")


class TestWdrozeniaNaDrugimSerwerze(PodstawaZapisu):
    def drugi(self) -> Serwer:
        katalog = self.katalog / "serwer-2"
        katalog.mkdir()
        klon = katalog / "danaco-config"
        subprocess.run(["git", "clone", "--quiet", str(self.zdalne), str(klon)], check=True)
        return Serwer(katalog, "danaco-server", repozytorium=klon)

    def test_pobranie_i_zlozenie_na_drugim_serwerze(self) -> None:
        drugi = self.drugi()
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        wynik = zapis.wdroz(drugi.k, drugi.u, {"miejsce": ID})
        self.assertIn("Pobrano konfigurację", wynik["komunikat"])
        self.assertEqual(drugi.plik_miejsca()["model"], "claude-sonnet-5-5")
        self.assertEqual(drugi.head(), self.s.head())
        self.assertIn("claude-sonnet-5-5", drugi.zloz_zlozone("ustawienia.json"))
        self.assertIn("render", " ".join(wywolania(drugi.magazyn)))

    def test_nieudana_proba_na_drugim_serwerze_zostawia_poprzednia_konfiguracje_zlozona(self) -> None:
        drugi = self.drugi()
        drugi.zloz()
        przed = drugi.zloz_zlozone("ustawienia.json")
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        drugi.sterowanie("proba-niezgodna")
        blad = self.odmowa(zapis.wdroz, drugi.k, drugi.u, {"miejsce": ID})
        self.assertIn("poprzednia działająca konfiguracja zostaje", blad.komunikat)
        self.assertEqual(drugi.zloz_zlozone("ustawienia.json"), przed)

    def test_brak_dostepu_do_repozytorium_zdalnego(self) -> None:
        drugi = self.drugi()
        git(drugi.korzen, "remote", "set-url", "origin", str(self.katalog / "nie-ma.git"))
        blad = self.odmowa(zapis.wdroz, drugi.k, drugi.u, {"miejsce": ID})
        self.assertIn("Nie udało się pobrać konfiguracji", blad.komunikat)

    def test_pobranie_odmawia_przy_rozjechanej_historii(self) -> None:
        drugi = self.drugi()
        (drugi.korzen / "danaco-code-cli-config" / "README.md").write_text("# lokalna\n", encoding="utf-8")
        git(drugi.korzen, "commit", "--quiet", "-am", "Lokalna zmiana drugiego serwera")
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        blad = self.odmowa(zapis.wdroz, drugi.k, drugi.u, {"miejsce": ID})
        self.assertIn("własne zatwierdzenia konfiguracji", blad.komunikat)

    def test_opublikowanie_zalegajacych_zatwierdzen(self) -> None:
        git(self.s.korzen, "remote", "set-url", "origin", str(self.katalog / "nie-ma.git"))
        self.zapisz(self.podglad({"model": "claude-sonnet-5-5"}))
        git(self.s.korzen, "remote", "set-url", "origin", str(self.zdalne))
        with config_git.blokada_zapisu(self.s.u):
            pass
        wynik = zapis.opublikuj_akcja(self.s.u)
        self.assertTrue(wynik["szczegoly"]["opublikowano"])
        self.assertEqual(git(self.zdalne, "rev-parse", "main").strip(), self.s.head())
