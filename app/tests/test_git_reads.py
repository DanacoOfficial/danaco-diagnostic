# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Git”: ustawienia, wykrywanie klonów, wykonawca poleceń i odczyty (stan, różnice, historia, gałęzie, porównanie, kolejka) na tymczasowych repozytoriach."""

import os
import subprocess
import unittest
from pathlib import Path

from danaco_diagnostic import git_api, git_clones, git_queue, git_reads, git_settings
from danaco_diagnostic.git_journal import MAX_ENTRIES, Journal
from danaco_diagnostic.git_reads import Repo
from danaco_diagnostic.git_runner import GitError, Runner, repo_name_from_url
from danaco_diagnostic.git_services import services
from danaco_diagnostic.authentication import BladAkcji

from .git_helpers import ENV, PrzypadekGit, git, konto_biezace, zapisz, zatwierdz
from .base import PrzypadekZKatalogiem, ustawienia_probne


class TestUstawien(unittest.TestCase):
    def test_wartosci_domyslne(self) -> None:
        ustawienia = git_settings.from_dict(None)
        self.assertEqual(ustawienia.owner, "danaco-official")
        self.assertEqual(ustawienia.projects_root_for("danaco-server"), Path("/danaco-server/danaco-projects"))
        self.assertEqual(ustawienia.key_prefix_for("danaco-server"), "danaco-official-danaco-server-github-")
        self.assertEqual(ustawienia.protected_branches, ("main", "master"))

    def test_niepoprawne_pola(self) -> None:
        for dane in ({"nieznane": 1}, {"owner": "Zły Użytkownik"}, {"repositories": ["wzgledna"]}, {"protected_branches": []}, {"author_email": "bez-malpy"},
                     {"max_repositories": 0}, {"detect": "tak"}, {"ssh_key_prefix": "../x"}, "tekst"):
            with self.subTest(dane=dane), self.assertRaises(git_settings.GitSettingsError):
                git_settings.from_dict(dane)

    def test_sekcja_w_ustawieniach_uslugi(self) -> None:
        with self.assertRaises(Exception):
            ustawienia_probne(Path("/tmp/x-git"), git_repositories={"zle": 1})
        u = ustawienia_probne(Path("/tmp/x-git"), git_repositories={"owner": "danaco-official", "detect": False})
        self.assertFalse(u.git_repositories.detect)


class TestWykrywania(PrzypadekZKatalogiem):
    def test_projekty_klony_robocze_i_jawne(self) -> None:
        for sciezka in ("projekty/danaco-a/repository/.git", "projekty/danaco-b/repository/.git", "konta/agent/tmp/git-repo/r/.git", "konta/agent/tmp/inna-repo/r/.git",
                        "konta/agent/tmp/bez-repo/r", "konta/agent/tmp/nie-klon/r/.git", "jawne/x/.git"):
            (self.katalog / sciezka).mkdir(parents=True, exist_ok=True)
        (self.katalog / "konta/agent/tmp/nie-klon/r/.git").rmdir()
        ustawienia = git_settings.from_dict({"projects_root": str(self.katalog / "projekty"), "work_roots": [str(self.katalog / "konta/agent/tmp")],
                                             "repositories": [str(self.katalog / "jawne/x")]})
        wynik = git_clones.discover(ustawienia, "danaco-server")
        self.assertEqual([c.id for c in wynik], ["jawne-jawne-x", "projekt-danaco-a", "projekt-danaco-b", "robocze-git", "robocze-inna"])
        self.assertEqual([c.kind for c in wynik], ["explicit", "project", "project", "work", "work"])
        self.assertEqual(git_clones.find(ustawienia, "danaco-server", "robocze-git").path, self.katalog / "konta/agent/tmp/git-repo/r")

    def test_ten_sam_klon_roboczy_na_dwoch_kontach_ma_rozne_identyfikatory(self) -> None:
        for konto in ("a", "b"):
            (self.katalog / f"konta/{konto}/tmp/x-repo/r/.git").mkdir(parents=True)
        ustawienia = git_settings.from_dict({"projects_root": str(self.katalog / "brak"), "work_roots": [str(self.katalog / "konta/a/tmp"), str(self.katalog / "konta/b/tmp")]})
        self.assertEqual([c.id for c in git_clones.discover(ustawienia, "danaco-server")], ["robocze-x", "robocze-x-2"])

    def test_domyslny_katalog_kont_serwera(self) -> None:
        self.assertEqual(git_settings.GitSettings().accounts_root_for("serwer"), Path("/serwer/danaco-cache/accounts"))

    def test_nieznany_i_niepoprawny_identyfikator(self) -> None:
        ustawienia = git_settings.from_dict({"detect": False})
        for wartosc, kod in (("nie-ma", "repo-nieznane"), ("../etc", "repo-niepoprawne"), (5, "repo-niepoprawne")):
            with self.subTest(wartosc=wartosc), self.assertRaises(GitError) as blad:
                git_clones.find(ustawienia, "danaco-server", wartosc)
            self.assertEqual(blad.exception.code, kod)

    def test_limit_repozytoriow(self) -> None:
        for numer in range(5):
            (self.katalog / f"p/danaco-{numer}/repository/.git").mkdir(parents=True)
        ustawienia = git_settings.from_dict({"projects_root": str(self.katalog / "p"), "max_repositories": 3})
        self.assertEqual(len(git_clones.discover(ustawienia, "danaco-server")), 3)


class TestWykonawcy(PrzypadekGit):
    def test_komenda_bezposrednia_gdy_wlascicielem_jest_biezace_konto(self) -> None:
        argv, env = self.runner().command(self.klon, ["status"])
        self.assertEqual(argv[:3], ["git", "-C", str(self.klon)])
        self.assertIn("core.hooksPath=/dev/null", argv)
        self.assertEqual(env["GIT_CONFIG_VALUE_0"], "*")
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")

    def test_komenda_przez_sudo_dla_innego_konta(self) -> None:
        ustawienia = self.ustawienia_git(owner="root")
        runner = Runner(ustawienia, "danaco-nexus", euid=lambda: 12345)
        argv, env = runner.command(self.klon, ["status"], network_url=None)
        self.assertEqual(argv[:5], ["sudo", "-n", "-u", "root", "env"])
        self.assertIn("git", argv)
        self.assertNotIn("GIT_SSH_COMMAND", " ".join(argv))
        self.assertEqual(set(env), {"PATH", "LC_ALL"})

    def test_klucz_ssh_tylko_dla_adresow_ssh(self) -> None:
        runner = self.runner()
        self.assertIsNone(runner.ssh_key(str(self.zdalne)))
        with self.assertRaises(GitError) as blad:
            runner.ssh_key("git@github.com:DanacoGroup/danaco-diagnostic.git")
        self.assertEqual(blad.exception.code, "klucz-brak")
        self.assertNotIn(str(self.katalog / "klucze"), blad.exception.message)
        klucze = self.katalog / "klucze"
        klucze.mkdir()
        (klucze / "danaco-agent-danaco-nexus-github-danaco-diagnostic").write_text("klucz", encoding="utf-8")
        ustawienia = self.ustawienia_git(ssh_key_prefix="danaco-agent-danaco-nexus-github-")
        argv, env = Runner(ustawienia, "danaco-nexus").command(self.klon, ["push"], network_url="git@github.com:DanacoGroup/danaco-diagnostic.git")
        self.assertIn("IdentitiesOnly=yes", env["GIT_SSH_COMMAND"])
        self.assertNotIn("klucz", " ".join(argv))

    def test_nazwa_repozytorium_z_adresu(self) -> None:
        self.assertEqual(repo_name_from_url("git@github.com:DanacoGroup/danaco-diagnostic.git"), "danaco-diagnostic")
        self.assertEqual(repo_name_from_url("ssh://git@github.com/Org/nazwa"), "nazwa")
        self.assertIsNone(repo_name_from_url("https://github.com/Org/nazwa.git"))
        self.assertIsNone(repo_name_from_url("/tmp/zdalne.git"))

    def test_blad_gita_ma_kod_i_komunikat(self) -> None:
        with self.assertRaises(GitError) as blad:
            self.runner().git(self.klon, ["rev-parse", "--verify", "nie-ma-takiej"])
        self.assertEqual(blad.exception.code, "git-blad")

    def test_limit_czasu(self) -> None:
        def wolno(*_a: object, **_k: object) -> None:
            raise subprocess.TimeoutExpired("git", 1)
        with self.assertRaises(GitError) as blad:
            Runner(self.ustawienia_git(), "x", run=wolno).git(self.klon, ["status"], timeout=1)
        self.assertEqual(blad.exception.code, "limit-czasu")


class PodstawaOdczytow(PrzypadekGit):
    def repo(self) -> Repo:
        clone = git_clones.discover(self.ustawienia_git(), "danaco-nexus")[0]
        return Repo(self.runner(), self.ustawienia_git(), clone)


class TestStanu(PodstawaOdczytow):
    def test_czysty_klon(self) -> None:
        widok = git_reads.status_view(self.repo())
        self.assertEqual(widok["zmiany"], [])
        self.assertEqual(widok["galaz"], "main")
        self.assertEqual((widok["przed_upstream"], widok["za_upstream"]), (0, 0))
        self.assertEqual(widok["baza"], "origin/main")
        self.assertEqual(widok["glowa"]["temat"], "Drugi")

    def test_rodzaje_zmian(self) -> None:
        zapisz(self.klon, "app/a.py", "x = 1\nprint(x)\nprint('nowy')\n")
        (self.klon / "app/b.py").unlink()
        zapisz(self.klon, "nowy.txt", "nowy plik\n")
        git(self.klon, "mv", "README.md", "CZYTAJ.md")
        widok = git_reads.status_view(self.repo())
        rodzaje = {z["sciezka"]: z["rodzaj"] for z in widok["zmiany"]}
        self.assertEqual(rodzaje, {"app/a.py": "zmieniony", "app/b.py": "usuniety", "nowy.txt": "nowy", "CZYTAJ.md": "przeniesiony"})
        przeniesiony = next(z for z in widok["zmiany"] if z["sciezka"] == "CZYTAJ.md")
        self.assertEqual(przeniesiony["poprzednia"], "README.md")
        self.assertTrue(przeniesiony["w_indeksie"])
        self.assertTrue(next(z for z in widok["zmiany"] if z["sciezka"] == "nowy.txt")["nieslezony"])
        zmieniony = next(z for z in widok["zmiany"] if z["sciezka"] == "app/a.py")
        self.assertEqual((zmieniony["dodane"], zmieniony["usuniete"]), (1, 0))
        self.assertEqual(widok["liczby"], {"zmienione": 1, "nowe": 1, "usuniete": 1, "przeniesione": 1, "konflikty": 0, "razem": 4})

    def test_konflikt_scalania(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "inna", "HEAD~1")
        zatwierdz(self.klon, "Zmiana na innej", **{"app__b.py": "y = 3\n"})
        git(self.klon, "checkout", "-q", "main")
        subprocess.run(["git", "-C", str(self.klon), "merge", "inna"], capture_output=True, env=ENV, check=False)
        widok = git_reads.status_view(self.repo())
        self.assertEqual(widok["liczby"]["konflikty"], 1)
        self.assertEqual(widok["operacja"], "scalanie")
        self.assertEqual(widok["zmiany"][0]["rodzaj"], "konflikt")

    def test_klon_bez_commitow(self) -> None:
        pusty = self.katalog / "pusty"
        subprocess.run(["git", "init", "-q", "-b", "main", str(pusty)], check=True, env=ENV)
        zapisz(pusty, "a.txt", "a\n")
        ustawienia = self.ustawienia_git(repositories=[str(pusty)])
        repo = Repo(Runner(ustawienia, "x"), ustawienia, git_clones.discover(ustawienia, "x")[0])
        widok = git_reads.status_view(repo)
        self.assertEqual(widok["glowa"], None)
        self.assertEqual(widok["zmiany"][0]["rodzaj"], "nowy")
        self.assertEqual(git_reads.diff_view(repo, {"sciezka": "a.txt"})["dodane"], 1)

    def test_lista_klonow_z_liczbami(self) -> None:
        zapisz(self.klon, "x.txt", "x\n")
        s = services(self.ustawienia())
        wynik = git_queue.list_repositories(s.runner, s.settings, s.clones(), s.journal)
        wiersz = wynik["repozytoria"][0]
        self.assertEqual(wiersz["id"], "jawne-funkcja-repo-r")
        self.assertEqual(wiersz["zmiany"]["nowe"], 1)
        self.assertFalse(wiersz["czysto"])
        self.assertEqual(wiersz["oczekuje"], 1)
        self.assertEqual((wynik["razem"], wynik["ze_zmianami"], wynik["oczekuje"]), (1, 1, 1))
        self.assertIsNone(wiersz["blad"])

    def test_zepsuty_klon_nie_psuje_listy(self) -> None:
        zly = self.katalog / "zly" / "x"
        (zly / ".git").mkdir(parents=True)
        s = services(self.ustawienia(repositories=[str(self.klon), str(zly)]))
        wynik = git_queue.list_repositories(s.runner, s.settings, s.clones(), s.journal)
        self.assertEqual(len(wynik["repozytoria"]), 2)
        self.assertIsNone(wynik["repozytoria"][0]["blad"])
        self.assertIsNotNone(wynik["repozytoria"][1]["blad"])


class TestRoznic(PodstawaOdczytow):
    def test_zmieniony_plik_ma_wiersze_i_bloki(self) -> None:
        zapisz(self.klon, "app/a.py", "x = 1\nprint(x)\nprint('nowy')\nz = 3\n")
        roznica = git_reads.diff_view(self.repo(), {"sciezka": "app/a.py"})
        self.assertEqual(roznica["rodzaj"], "zmieniony")
        self.assertEqual((roznica["dodane"], roznica["usuniete"]), (2, 0))
        self.assertEqual([w["t"] for w in roznica["wiersze"]], ["=", "=", "+", "+"])
        self.assertEqual(roznica["bloki"], [2])
        self.assertEqual(roznica["wiersze"][2], {"t": "+", "s": None, "n": 3, "x": "print('nowy')"})

    def test_nowy_i_usuniety_plik(self) -> None:
        zapisz(self.klon, "nowy.txt", "a\nb\n")
        (self.klon / "app/b.py").unlink()
        nowy = git_reads.diff_view(self.repo(), {"sciezka": "nowy.txt"})
        self.assertEqual((nowy["rodzaj"], nowy["dodane"], nowy["usuniete"]), ("dodany", 2, 0))
        usuniety = git_reads.diff_view(self.repo(), {"sciezka": "app/b.py"})
        self.assertEqual((usuniety["rodzaj"], usuniety["dodane"], usuniety["usuniete"]), ("usuniety", 0, 1))

    def test_plik_binarny_i_plik_bez_zmian(self) -> None:
        (self.klon / "obraz.bin").write_bytes(b"\x00\x01\x02\xff" * 100)
        self.assertEqual(git_reads.diff_view(self.repo(), {"sciezka": "obraz.bin"})["rodzaj"], "binarny")
        self.assertEqual(git_reads.diff_view(self.repo(), {"sciezka": "README.md"})["rodzaj"], "bez-zmian")

    def test_kontekst_przycina_niezmienione_wiersze(self) -> None:
        tresc = "".join(f"wiersz {i}\n" for i in range(1, 41))
        zatwierdz(self.klon, "Duży", **{"duzy.txt": tresc})
        zapisz(self.klon, "duzy.txt", tresc.replace("wiersz 20\n", "ZMIANA\n"))
        roznica = git_reads.diff_view(self.repo(), {"sciezka": "duzy.txt", "kontekst": 2})
        rodzaje = [w["t"] for w in roznica["wiersze"]]
        self.assertEqual(rodzaje, ["~", "=", "=", "-", "+", "=", "=", "~"])
        self.assertEqual(roznica["wiersze"][0]["ukryte"], 17)
        self.assertEqual(roznica["bloki"], [3])

    def test_roznica_w_commicie_i_w_zakresie(self) -> None:
        roznica = git_reads.diff_view(self.repo(), {"sciezka": "app/b.py", "zrodlo": "commit", "rewizja": "HEAD"})
        self.assertEqual((roznica["rodzaj"], roznica["dodane"]), ("dodany", 1))
        git(self.klon, "checkout", "-q", "-b", "funkcja")
        zatwierdz(self.klon, "Zmiana", **{"app__b.py": "y = 2\nw = 4\n"})
        zakres = git_reads.diff_view(self.repo(), {"sciezka": "app/b.py", "zrodlo": "zakres", "baza": "origin/main", "glowa": "funkcja"})
        self.assertEqual((zakres["rodzaj"], zakres["dodane"], zakres["usuniete"]), ("zmieniony", 1, 0))

    def test_niepoprawne_parametry(self) -> None:
        for parametry in ({"sciezka": "../etc/passwd"}, {"sciezka": "/etc/passwd"}, {"sciezka": ".git/config"}, {"sciezka": "a", "kontekst": 99},
                          {"sciezka": "a", "zrodlo": "inne"}, {"sciezka": "a", "zrodlo": "commit", "rewizja": "nie-ma"}, {}):
            with self.subTest(parametry=parametry), self.assertRaises(GitError):
                git_reads.diff_view(self.repo(), parametry)

    def test_limit_rozmiaru_roznicy(self) -> None:
        zapisz(self.klon, "ogromny.txt", "x" * (git_reads.MAX_DIFF_BYTES + 10) + "\n")
        with self.assertRaises(GitError) as blad:
            git_reads.diff_view(self.repo(), {"sciezka": "ogromny.txt"})
        self.assertEqual(blad.exception.code, "za-duzy")


class TestHistoriiGalezi(PodstawaOdczytow):
    def przygotuj_galezie(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "feature/a")
        zatwierdz(self.klon, "A1", **{"a1.txt": "1\n"})
        zatwierdz(self.klon, "A2", **{"a2.txt": "2\n"})
        git(self.klon, "checkout", "-q", "main")
        git(self.klon, "checkout", "-q", "-b", "feature/b", "origin/main")
        zatwierdz(self.klon, "B1", **{"b1.txt": "1\n"})
        git(self.klon, "checkout", "-q", "main")

    def test_historia_wszystkich_gałezi_z_odnosnikami(self) -> None:
        self.przygotuj_galezie()
        wynik = git_reads.history_view(self.repo(), {"limit": 10})
        tematy = {w["temat"] for w in wynik["wpisy"]}
        self.assertEqual(tematy, {"Pierwszy", "Drugi", "A1", "A2", "B1"})
        a2 = next(w for w in wynik["wpisy"] if w["temat"] == "A2")
        self.assertIn({"nazwa": "feature/a", "rodzaj": "lokalna"}, a2["odnosniki"])
        drugi = next(w for w in wynik["wpisy"] if w["temat"] == "Drugi")
        nazwy = {o["nazwa"] for o in drugi["odnosniki"]}
        self.assertTrue({"main", "origin/main", "HEAD"} <= nazwy)
        self.assertFalse(wynik["wiecej"])

    def test_historia_gałezi_stronicowanie_i_sciezka(self) -> None:
        pierwsza = git_reads.history_view(self.repo(), {"zakres": "main", "limit": 1})
        self.assertEqual((len(pierwsza["wpisy"]), pierwsza["wiecej"]), (1, True))
        druga = git_reads.history_view(self.repo(), {"zakres": "main", "limit": 1, "pomin": 1})
        self.assertEqual((druga["wpisy"][0]["temat"], druga["wiecej"]), ("Pierwszy", False))
        pliku = git_reads.history_view(self.repo(), {"zakres": "main", "sciezka": "app/b.py"})
        self.assertEqual([w["temat"] for w in pliku["wpisy"]], ["Drugi"])
        for zle in ({"limit": 0}, {"limit": 1000}, {"pomin": -1}, {"zakres": "nie-ma"}, {"zakres": "../x"}):
            with self.subTest(zle=zle), self.assertRaises(GitError):
                git_reads.history_view(self.repo(), zle)

    def test_szczegoly_commita(self) -> None:
        wynik = git_reads.commit_view(self.repo(), {"rewizja": "HEAD"})
        self.assertEqual(wynik["temat"], "Drugi")
        self.assertEqual(wynik["pliki"], [{"sciezka": "app/b.py", "zmiana": "dodany", "dodane": 1, "usuniete": 0}])
        pierwszy = git_reads.commit_view(self.repo(), {"rewizja": "HEAD~1"})
        self.assertEqual(sorted(f["sciezka"] for f in pierwszy["pliki"]), ["README.md", "app/a.py"])

    def test_galezie_z_liczbami_wzgledem_origin_main(self) -> None:
        self.przygotuj_galezie()
        wynik = git_reads.branches_view(self.repo())
        self.assertEqual(wynik["baza"], "origin/main")
        galezie = {g["galaz"]: g for g in wynik["galezie"]}
        self.assertEqual((galezie["feature/a"]["przed"], galezie["feature/a"]["za"]), (2, 0))
        self.assertEqual((galezie["feature/b"]["przed"], galezie["feature/b"]["za"]), (1, 0))
        self.assertEqual(galezie["main"]["przed"], 0)
        self.assertTrue(galezie["main"]["biezaca"])
        self.assertTrue(galezie["main"]["glowna"])
        self.assertTrue(galezie["origin/main"]["glowna"])
        self.assertFalse(galezie["feature/a"]["scalona"])
        self.assertTrue(galezie["main"]["scalona"])

    def test_porownanie_galezi_agenta_z_main(self) -> None:
        self.przygotuj_galezie()
        wynik = git_reads.compare_view(self.repo(), {"baza": "origin/main", "glowa": "feature/a"})
        self.assertEqual((wynik["przed"], wynik["za"], wynik["ff_mozliwe"]), (2, 0, True))
        self.assertEqual([c["temat"] for c in wynik["commity"]], ["A2", "A1"])
        self.assertEqual(sorted(f["sciezka"] for f in wynik["pliki"]), ["a1.txt", "a2.txt"])
        self.assertEqual((wynik["dodane"], wynik["usuniete"]), (2, 0))
        rozjazd = git_reads.compare_view(self.repo(), {"baza": "feature/a", "glowa": "feature/b"})
        self.assertEqual((rozjazd["przed"], rozjazd["za"], rozjazd["ff_mozliwe"]), (1, 2, False))

    def test_porownanie_z_niepoprawna_gałezia(self) -> None:
        with self.assertRaises(GitError):
            git_reads.compare_view(self.repo(), {"baza": "nie-ma", "glowa": "main"})


class TestKolejki(PodstawaOdczytow):
    def kolejka(self) -> list[dict]:
        s = services(self.ustawienia())
        return git_queue.queue_view(self.repo(), s.journal)["pozycje"]

    def test_pusta_kolejka_w_czystym_klonie(self) -> None:
        self.assertEqual(self.kolejka(), [])

    def test_zmiany_gałezie_i_main_niewypchniety(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "feature/a")
        zatwierdz(self.klon, "A1", **{"a1.txt": "1\n"})
        git(self.klon, "checkout", "-q", "main")
        zatwierdz(self.klon, "Lokalny na main", **{"lokalny.txt": "l\n"})
        zapisz(self.klon, "robocze.txt", "r\n")
        pozycje = {p["id"]: p for p in self.kolejka()}
        self.assertEqual(set(pozycje), {"zmiany", "galaz:feature/a", "glowna:main"})
        self.assertEqual(pozycje["zmiany"]["pliki"], 1)
        galaz = pozycje["galaz:feature/a"]
        self.assertEqual((galaz["commity"], galaz["za_baza"], galaz["ff"], galaz["wypchnieta"], galaz["stan"]), (1, 0, True, False, "gotowa"))
        self.assertEqual(pozycje["glowna:main"]["commity"], 1)

    def test_galaz_wypchnieta_i_zdalna_bez_lokalnej(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "feature/a")
        zatwierdz(self.klon, "A1", **{"a1.txt": "1\n"})
        git(self.klon, "push", "-q", "origin", "feature/a")
        git(self.klon, "checkout", "-q", "-b", "tylko-zdalna", "origin/main")
        zatwierdz(self.klon, "Z1", **{"z1.txt": "1\n"})
        git(self.klon, "push", "-q", "origin", "tylko-zdalna")
        git(self.klon, "checkout", "-q", "main")
        git(self.klon, "branch", "-q", "-D", "tylko-zdalna")
        pozycje = {p["id"]: p for p in self.kolejka()}
        self.assertEqual(set(pozycje), {"galaz:feature/a", "galaz:origin/tylko-zdalna"})
        self.assertTrue(pozycje["galaz:feature/a"]["wypchnieta"])
        self.assertEqual(pozycje["galaz:feature/a"]["przed_zdalna"], 0)
        zdalna = pozycje["galaz:origin/tylko-zdalna"]
        self.assertFalse(zdalna["lokalna"])
        self.assertEqual((zdalna["galaz"], zdalna["ref"]), ("tylko-zdalna", "origin/tylko-zdalna"))

    def test_galaz_scalona_lokalnie_nie_jest_osobna_pozycja(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "feature/a")
        zatwierdz(self.klon, "A1", **{"a1.txt": "1\n"})
        git(self.klon, "checkout", "-q", "main")
        git(self.klon, "merge", "-q", "--ff-only", "feature/a")
        self.assertEqual([p["id"] for p in self.kolejka()], ["glowna:main"])

    def test_odrzucenie_dotyczy_konca_galezi(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "feature/a", "origin/main")
        tip = zatwierdz(self.klon, "A1", **{"a1.txt": "1\n"})
        s = services(self.ustawienia())
        s.journal.reject("jawne-funkcja-repo-r", "feature/a", tip, "Brakuje testów.", "danaco-official")
        pozycja = git_queue.queue_view(self.repo(), s.journal)["pozycje"][0]
        self.assertEqual((pozycja["stan"], pozycja["komentarz"]), ("odrzucona", "Brakuje testów."))
        zatwierdz(self.klon, "A2", **{"a2.txt": "2\n"})
        pozycja = git_queue.queue_view(self.repo(), s.journal)["pozycje"][0]
        self.assertEqual((pozycja["stan"], pozycja["komentarz"]), ("gotowa", None))


class TestAdapteraOdczytow(PrzypadekGit):
    def kontekst(self) -> object:
        class K:
            ustawienia = self.ustawienia()
        return K()

    def test_wszystkie_odczyty_sa_zarejestrowane_i_dzialaja(self) -> None:
        k = self.kontekst()
        repo = "jawne-funkcja-repo-r"
        for nazwa, parametry in (("git-repozytoria", {}), ("git-status", {"repo": repo}), ("git-kolejka", {"repo": repo}), ("git-historia", {"repo": repo}),
                                 ("git-galezie", {"repo": repo}), ("git-porownanie", {"repo": repo, "baza": "origin/main", "glowa": "main"}),
                                 ("git-commit", {"repo": repo, "rewizja": "HEAD"}), ("git-diff", {"repo": repo, "sciezka": "README.md"}), ("git-czynnosci", {"repo": repo})):
            with self.subTest(odczyt=nazwa):
                wynik = git_api.ODCZYTY[nazwa](k, parametry)
                self.assertEqual(wynik["serwer"], "danaco-nexus")

    def test_bledy_git_to_bledy_akcji(self) -> None:
        k = self.kontekst()
        with self.assertRaises(BladAkcji) as blad:
            git_api.ODCZYTY["git-status"](k, {"repo": "nie-ma"})
        self.assertEqual(blad.exception.kod, "repo-nieznane")
        with self.assertRaises(BladAkcji):
            git_api.ODCZYTY["git-status"](k, "tekst")

    def test_odczyty_w_rejestrze_zarzadzania(self) -> None:
        from danaco_diagnostic import management_reads
        self.assertTrue(set(git_api.ODCZYTY) <= set(management_reads.ODCZYTY))

    def test_historia_czynnosci_z_limitem(self) -> None:
        k = self.kontekst()
        with self.assertRaises(BladAkcji):
            git_api.ODCZYTY["git-czynnosci"](k, {"limit": 0})
        s = services(k.ustawienia)  # type: ignore[attr-defined]
        s.journal.append({"repo": "jawne-funkcja-repo-r", "akcja": "commit", "galaz": "x", "przed": "a", "po": "b"})
        self.assertEqual(len(git_api.ODCZYTY["git-czynnosci"](k, {})["wpisy"]), 1)
        self.assertEqual(git_api.ODCZYTY["git-czynnosci"](k, {"repo": "jawne-funkcja-repo-r"})["wpisy"][0]["akcja"], "commit")


class TestHistoriiCzynnosci(PrzypadekZKatalogiem):
    def test_zapis_odczyt_i_limit(self) -> None:
        dziennik = Journal(self.katalog / "git")
        for numer in range(MAX_ENTRIES + 5):
            dziennik.append({"repo": "r", "akcja": "commit", "numer": numer})
        wpisy = dziennik.recent(limit=1000)
        self.assertEqual(len(wpisy), MAX_ENTRIES)
        self.assertEqual(wpisy[0]["numer"], MAX_ENTRIES + 4)
        self.assertEqual(oct(os.stat(dziennik.journal_file).st_mode & 0o777), "0o600")

    def test_odrzucenia(self) -> None:
        dziennik = Journal(self.katalog / "git")
        dziennik.reject("r", "feature/a", "abc1234", "Za dużo zmian.", "danaco-official")
        self.assertEqual(dziennik.rejection_for("r", "feature/a", "abc1234")["komentarz"], "Za dużo zmian.")
        self.assertIsNone(dziennik.rejection_for("r", "feature/a", "inny"))
        self.assertTrue(dziennik.clear_rejection("r", "feature/a"))
        self.assertFalse(dziennik.clear_rejection("r", "feature/a"))

    def test_uszkodzony_plik_nie_psuje_odczytu(self) -> None:
        dziennik = Journal(self.katalog / "git")
        dziennik.directory.mkdir()
        dziennik.journal_file.write_text("{nie json", encoding="utf-8")
        self.assertEqual(dziennik.recent(), [])
        dziennik.append({"repo": "r", "akcja": "fetch"})
        self.assertEqual(len(dziennik.recent()), 1)


if __name__ == "__main__":
    unittest.main()
