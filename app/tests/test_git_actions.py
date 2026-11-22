# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Git”: akcje zatwierdzania commitów (commit, scalenie fast-forward, push do lokalnego repozytorium gołego), cofnięcie i odrzucenie — na tymczasowych repozytoriach."""

import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import management_actions, git_actions, git_queue, git_reads
from danaco_diagnostic.git_actions import COMMIT, FETCH, MERGE, PUSH, REJECT, RESET, REVERT, TRAILER, UNREJECT
from danaco_diagnostic.git_services import services
from danaco_diagnostic.authentication import BladAkcji

from .git_helpers import ENV, PrzypadekGit, git, zapisz, zatwierdz
from .base import ustawienia_probne

REPO = "jawne-funkcja-repo-r"


class K:
    zrodlo_zadania = "10.77.0.10"


class PodstawaAkcji(PrzypadekGit):
    def u(self, **pola: Any) -> Any:
        return self.ustawienia(**pola)

    def cel(self, **pola: Any) -> dict[str, Any]:
        return {"repo": REPO, **pola}

    def przygotuj(self, akcja: str, **pola: Any) -> Any:
        cel = git_actions.waliduj_cel(akcja, self.cel(**pola))
        return git_actions.przygotuj(K(), self.u(), akcja, cel)

    def wykonaj(self, akcja: str, **pola: Any) -> dict[str, Any]:
        cel = git_actions.waliduj_cel(akcja, self.cel(**pola))
        git_actions.przygotuj(K(), self.u(), akcja, cel)
        return git_actions.wykonaj(K(), self.u(), akcja, cel)

    def odmowa(self, akcja: str, **pola: Any) -> BladAkcji:
        with self.assertRaises(BladAkcji) as blad:
            self.przygotuj(akcja, **pola)
        return blad.exception

    def hash(self, ref: str = "HEAD") -> str:
        return git(self.klon, "rev-parse", ref)

    def galaz_z_commitem(self, nazwa: str = "feature/a", plik: str = "a1.txt") -> str:
        git(self.klon, "checkout", "-q", "-b", nazwa, "origin/main")
        tip = zatwierdz(self.klon, f"Zmiana {nazwa}", **{plik: "1\n"})
        git(self.klon, "checkout", "-q", "main")
        return tip

    def fakty(self, opis: Any) -> dict[str, str]:
        return {etykieta: wartosc for etykieta, wartosc in opis.szczegoly}


class TestWalidacji(unittest.TestCase):
    def test_wiadomosc_zawsze_konczy_sie_wierszem_co_authored_by(self) -> None:
        self.assertEqual(git_actions.with_trailer("Dodaj stronę"), f"Dodaj stronę\n\n{TRAILER}\n")
        self.assertEqual(git_actions.with_trailer(f"Temat\n\nOpis\n\n{TRAILER}"), f"Temat\n\nOpis\n\n{TRAILER}\n")
        self.assertEqual(git_actions.with_trailer("  Temat\r\n\r\nOpis  \r\n"), f"Temat\n\nOpis\n\n{TRAILER}\n")
        for zle in ("", "   \n", TRAILER, None, 5, "a\x00b", "x" * 5000):
            with self.subTest(zle=zle), self.assertRaises(BladAkcji):
                git_actions.with_trailer(zle)

    def test_poprawne_cele(self) -> None:
        wynik = git_actions.waliduj_cel(COMMIT, {"repo": "r1", "pliki": ["b.py", "a.py", "a.py"], "wiadomosc": "Temat"})
        self.assertEqual(wynik, {"repo": "r1", "pliki": ["a.py", "b.py"], "wiadomosc": f"Temat\n\n{TRAILER}\n"})
        self.assertEqual(git_actions.waliduj_cel(MERGE, {"repo": "r1", "galaz": "feature/a"}), {"repo": "r1", "galaz": "feature/a"})
        self.assertEqual(git_actions.waliduj_cel(PUSH, {"repo": "r1", "galaz": "main"}), {"repo": "r1", "galaz": "main"})
        self.assertEqual(git_actions.waliduj_cel(REVERT, {"repo": "r1", "rewizja": "abc1234"}), {"repo": "r1", "rewizja": "abc1234"})
        self.assertEqual(git_actions.waliduj_cel(RESET, {"repo": "r1", "czynnosc": "20261021T120000Z-abcdef"}), {"repo": "r1", "czynnosc": "20261021T120000Z-abcdef"})
        self.assertEqual(git_actions.waliduj_cel(FETCH, {"repo": "r1"}), {"repo": "r1"})
        self.assertEqual(git_actions.waliduj_cel(REJECT, {"repo": "r1", "galaz": "x", "rewizja": "abc1234", "komentarz": " Popraw. "})["komentarz"], "Popraw.")

    def test_niepoprawne_cele(self) -> None:
        przypadki = [
            (COMMIT, {"repo": "r1", "pliki": [], "wiadomosc": "x"}), (COMMIT, {"repo": "r1", "pliki": ["../x"], "wiadomosc": "x"}), (COMMIT, {"repo": "r1", "pliki": [".git/config"], "wiadomosc": "x"}),
            (COMMIT, {"repo": "r1", "pliki": ["a"] * 1, "wiadomosc": "x", "dodatkowe": 1}), (COMMIT, {"repo": "../r", "pliki": ["a"], "wiadomosc": "x"}),
            (COMMIT, {"repo": "r1", "pliki": [f"p{i}" for i in range(201)], "wiadomosc": "x"}), (COMMIT, {"repo": "r1", "pliki": "a", "wiadomosc": "x"}),
            (MERGE, {"repo": "r1", "galaz": "--force"}), (MERGE, {"repo": "r1", "galaz": "a..b"}), (PUSH, {"repo": "r1"}), (PUSH, {"repo": "r1", "galaz": "x.lock"}),
            (REVERT, {"repo": "r1", "rewizja": "HEAD"}), (RESET, {"repo": "r1", "czynnosc": "../x"}), (REJECT, {"repo": "r1", "galaz": "x", "rewizja": "abc1234", "komentarz": ""}),
            (REJECT, {"repo": "r1", "galaz": "x", "rewizja": "zła", "komentarz": "k"}), (FETCH, {}), (FETCH, None), (UNREJECT, {"repo": "r1"}),
        ]
        for akcja, cel in przypadki:
            with self.subTest(akcja=akcja, cel=cel), self.assertRaises(BladAkcji):
                git_actions.waliduj_cel(akcja, cel)

    def test_haslo_tylko_przy_pushu_do_galezi_chronionej(self) -> None:
        u = ustawienia_probne(Path("/tmp/git-test-haslo"))
        self.assertTrue(git_actions.wymaga_hasla(u, PUSH, {"repo": "r", "galaz": "main"}))
        self.assertTrue(git_actions.wymaga_hasla(u, PUSH, {"repo": "r", "galaz": "master"}))
        self.assertFalse(git_actions.wymaga_hasla(u, PUSH, {"repo": "r", "galaz": "feature/a"}))
        self.assertFalse(git_actions.wymaga_hasla(u, MERGE, {"repo": "r", "galaz": "main"}))
        self.assertTrue(management_actions.wymaga_hasla(u, PUSH, {"repo": "r", "galaz": "main"}))

    def test_akcje_sa_zarejestrowane_w_mechanizmie_akcji(self) -> None:
        for akcja in git_actions.AKCJE:
            self.assertIn(akcja, management_actions.AKCJE)
            self.assertIn(akcja, management_actions.WALIDATORY)
        from danaco_diagnostic import actions
        self.assertTrue(set(git_actions.AKCJE) <= set(actions.AKCJE))


class TestCommitu(PodstawaAkcji):
    def test_commit_tylko_zaznaczonych_plikow_z_wiadomoscia_i_weryfikacja(self) -> None:
        zapisz(self.klon, "app/a.py", "x = 1\nprint(x)\nprint('zmiana')\n")
        zapisz(self.klon, "nowy.txt", "nowy\n")
        zapisz(self.klon, "zostaje.txt", "zostaje\n")
        przed = self.hash()
        opis = self.przygotuj(COMMIT, pliki=["app/a.py", "nowy.txt"], wiadomosc="Dodaj zmianę\n\nDłuższy opis.")
        fakty = self.fakty(opis)
        self.assertEqual(fakty["Temat"], "Dodaj zmianę")
        self.assertEqual(fakty["Opis"], "Dłuższy opis.")
        self.assertEqual(fakty["Stopka"], TRAILER)
        self.assertEqual((fakty["Plik 1"], fakty["Plik 2"]), ("M app/a.py", "A nowy.txt"))
        self.assertEqual(fakty["Gałąź"], "main")
        self.assertFalse(opis.wymaga_hasla)
        self.assertEqual(self.hash(), przed, "przygotowanie niczego nie zmienia")
        self.assertEqual(git(self.klon, "status", "--porcelain").count("\n") + 1, 3)
        wynik = self.wykonaj(COMMIT, pliki=["app/a.py", "nowy.txt"], wiadomosc="Dodaj zmianę\n\nDłuższy opis.")
        po = self.hash()
        self.assertNotEqual(po, przed)
        self.assertEqual(git(self.klon, "log", "-1", "--format=%B").splitlines()[-1], TRAILER)
        self.assertEqual(git(self.klon, "log", "-1", "--format=%an <%ae>"), "danaco-official <support@danaco-group.pl>")
        self.assertEqual(sorted(git(self.klon, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines()), ["app/a.py", "nowy.txt"])
        self.assertEqual(git(self.klon, "status", "--porcelain"), "?? zostaje.txt")
        self.assertEqual(wynik["szczegoly"]["rewizja_po"], po[:8])
        self.assertEqual(wynik["szczegoly"]["pliki"], 2)
        wpis = services(self.u()).journal.recent(REPO)[0]
        self.assertEqual((wpis["akcja"], wpis["galaz"], wpis["przed"], wpis["po"]), ("commit", "main", przed, po))
        self.assertEqual(wpis["pliki"], ["app/a.py", "nowy.txt"])
        self.assertEqual(wynik["szczegoly"]["czynnosc"], wpis["id"])

    def test_commit_zachowuje_inne_zmiany_w_indeksie(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        zapisz(self.klon, "b.txt", "b\n")
        git(self.klon, "add", "b.txt")
        self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Tylko a")
        self.assertEqual(git(self.klon, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"), "a.txt")
        self.assertEqual(git(self.klon, "status", "--porcelain"), "A  b.txt")

    def test_commit_usuniecia_i_zmiany_nazwy(self) -> None:
        (self.klon / "app/b.py").unlink()
        git(self.klon, "mv", "README.md", "CZYTAJ.md")
        self.wykonaj(COMMIT, pliki=["app/b.py", "CZYTAJ.md"], wiadomosc="Usuń i przenieś")
        pliki = git(self.klon, "diff-tree", "--no-commit-id", "--name-status", "-r", "-M", "HEAD").splitlines()
        self.assertEqual(sorted(p.split("\t")[0][0] + ":" + p.split("\t")[-1] for p in pliki), ["D:app/b.py", "R:CZYTAJ.md"])
        self.assertEqual(git(self.klon, "status", "--porcelain"), "")

    def test_commit_w_pustym_repozytorium(self) -> None:
        pusty = self.katalog / "pusty" / "x"
        pusty.parent.mkdir()
        git(self.katalog, "init", "-q", "-b", "main", str(pusty))
        zapisz(pusty, "a.txt", "a\n")
        u = ustawienia_probne(self.katalog, git_repositories=self.surowe(repositories=[str(pusty)]))
        cel = git_actions.waliduj_cel(COMMIT, {"repo": "jawne-pusty-x", "pliki": ["a.txt"], "wiadomosc": "Początek"})
        git_actions.przygotuj(K(), u, COMMIT, cel)
        wynik = git_actions.wykonaj(K(), u, COMMIT, cel)
        self.assertEqual(git(pusty, "log", "-1", "--format=%s"), "Początek")
        self.assertIsNone(services(u).journal.recent("jawne-pusty-x")[0]["przed"])
        self.assertIn("rewizja_po", wynik["szczegoly"])

    def test_odmowy(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        self.assertEqual(self.odmowa(COMMIT, pliki=["nie-ma.txt"], wiadomosc="x").kod, "cel-zmienil-sie")
        git(self.klon, "checkout", "-q", "--detach")
        self.assertIn("odłączona", self.odmowa(COMMIT, pliki=["a.txt"], wiadomosc="x").komunikat)

    def test_konflikt_blokuje_commit(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "inna", "HEAD~1")
        zatwierdz(self.klon, "Inna", **{"app__b.py": "y = 3\n"})
        git(self.klon, "checkout", "-q", "main")
        subprocess.run(["git", "-C", str(self.klon), "merge", "inna"], capture_output=True, env=ENV, check=False)
        blad = self.odmowa(COMMIT, pliki=["app/b.py"], wiadomosc="x")
        self.assertIn("trwa operacja git (scalanie)", blad.komunikat)

    def test_niepowodzenie_commitu_cofa_dodanie_do_indeksu(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        (self.klon / ".git" / "hooks").mkdir(exist_ok=True)
        cel = git_actions.waliduj_cel(COMMIT, self.cel(pliki=["a.txt"], wiadomosc="x"))
        git_actions.przygotuj(K(), self.u(), COMMIT, cel)
        lock = self.klon / ".git" / "index.lock"
        # Blokada indeksu zatrzymuje `git add`, więc nic nie trafia do indeksu ani do historii.
        lock.write_text("", encoding="utf-8")
        with self.assertRaises(BladAkcji):
            git_actions.wykonaj(K(), self.u(), COMMIT, cel)
        lock.unlink()
        self.assertEqual(git(self.klon, "status", "--porcelain"), "?? a.txt")
        self.assertEqual(services(self.u()).journal.recent(REPO), [])

    def test_commit_na_gałezi_chronionej_ma_wyzsze_ryzyko_i_ostrzezenie(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        opis = self.przygotuj(COMMIT, pliki=["a.txt"], wiadomosc="x")
        self.assertEqual(opis.ryzyko, "srednie")
        self.assertTrue(any("chronionej main" in o for o in opis.ostrzezenia))
        git(self.klon, "checkout", "-q", "-b", "feature/a")
        self.assertEqual(self.przygotuj(COMMIT, pliki=["a.txt"], wiadomosc="x").ryzyko, "niskie")


class TestScalenia(PodstawaAkcji):
    def test_scalenie_fast_forward_gdy_main_nie_jest_bieżaca(self) -> None:
        tip = self.galaz_z_commitem()
        git(self.klon, "checkout", "-q", "-b", "inna")
        przed = self.hash("main")
        opis = self.przygotuj(MERGE, galaz="feature/a")
        fakty = self.fakty(opis)
        self.assertEqual(fakty["Cel"], f"main: {przed[:8]} → {tip[:8]}")
        self.assertEqual(fakty["Commity"], "1")
        self.assertEqual(self.hash("main"), przed)
        wynik = self.wykonaj(MERGE, galaz="feature/a")
        self.assertEqual(self.hash("main"), tip)
        self.assertEqual(git(self.klon, "symbolic-ref", "--short", "HEAD"), "inna")
        self.assertEqual(wynik["szczegoly"]["rewizja_po"], tip[:8])
        wpis = services(self.u()).journal.recent(REPO)[0]
        self.assertEqual((wpis["akcja"], wpis["galaz"], wpis["przed"], wpis["po"], wpis["zrodlo"]), ("merge", "main", przed, tip, "feature/a"))

    def test_scalenie_gdy_main_jest_biezaca_aktualizuje_drzewo(self) -> None:
        tip = self.galaz_z_commitem()
        self.wykonaj(MERGE, galaz="feature/a")
        self.assertEqual(self.hash(), tip)
        self.assertTrue((self.klon / "a1.txt").exists())

    def test_odmowy_scalenia(self) -> None:
        self.galaz_z_commitem()
        zatwierdz(self.klon, "Lokalny na main", **{"lokalny.txt": "l\n"})
        self.assertIn("nie byłoby fast-forward", self.odmowa(MERGE, galaz="feature/a").komunikat)
        self.assertIn("gałęzią główną", self.odmowa(MERGE, galaz="main").komunikat)
        self.assertEqual(self.odmowa(MERGE, galaz="nie-ma").kod, "rewizja-nieznana")

    def test_odmowa_gdy_galaz_nie_zawiera_origin_main(self) -> None:
        self.galaz_z_commitem()
        # origin/main idzie do przodu poza klonem, a lokalny main go dogania, ale gałąź agenta nie.
        inny = self.katalog / "inny"
        git(self.katalog, "clone", "-q", str(self.zdalne), str(inny))
        zatwierdz(inny, "Cudzy", **{"cudzy.txt": "c\n"})
        git(inny, "push", "-q", "origin", "main")
        git(self.klon, "pull", "-q", "--ff-only", "origin", "main")
        self.assertIn("nie byłoby fast-forward", self.odmowa(MERGE, galaz="feature/a").komunikat)

    def test_odmowa_gdy_origin_main_nie_jest_przodkiem_a_main_jest(self) -> None:
        tip = self.galaz_z_commitem()
        inny = self.katalog / "inny"
        git(self.katalog, "clone", "-q", str(self.zdalne), str(inny))
        zatwierdz(inny, "Cudzy", **{"cudzy.txt": "c\n"})
        git(inny, "push", "-q", "origin", "main")
        git(self.klon, "fetch", "-q", "origin")
        blad = self.odmowa(MERGE, galaz="feature/a")
        self.assertEqual(blad.kod, "cel-niedozwolony")
        self.assertIn("origin/main", blad.komunikat)
        self.assertEqual(self.hash("feature/a"), tip)

    def test_odmowa_przy_niezatwierdzonych_zmianach_na_main(self) -> None:
        self.galaz_z_commitem()
        zapisz(self.klon, "README.md", "zmienione\n")
        self.assertIn("niezatwierdzone zmiany", self.odmowa(MERGE, galaz="feature/a").komunikat)

    def test_scalenie_juz_scalonej_galezi_jest_odmowa(self) -> None:
        self.galaz_z_commitem()
        self.wykonaj(MERGE, galaz="feature/a")
        self.assertEqual(self.odmowa(MERGE, galaz="feature/a").kod, "cel-zmienil-sie")


class TestPushu(PodstawaAkcji):
    def zdalny_hash(self, galaz: str) -> str:
        return git(self.zdalne, "rev-parse", f"refs/heads/{galaz}")

    def test_push_galezi_agenta_do_lokalnego_zdalnego_i_weryfikacja(self) -> None:
        tip = self.galaz_z_commitem()
        opis = self.przygotuj(PUSH, galaz="feature/a")
        fakty = self.fakty(opis)
        self.assertEqual(fakty["Commity do wysłania"], "1")
        self.assertEqual(fakty["Commit 1"].split(" ", 1)[1], "Zmiana feature/a")
        self.assertFalse(opis.wymaga_hasla)
        self.assertEqual(opis.ryzyko, "niskie")
        self.assertEqual(opis.odwracalne, "nie")
        wynik = self.wykonaj(PUSH, galaz="feature/a")
        self.assertEqual(self.zdalny_hash("feature/a"), tip)
        self.assertEqual(wynik["szczegoly"]["rewizja_po"], tip[:8])
        self.assertIn("ls-remote", wynik["szczegoly"]["weryfikacja"])
        self.assertEqual(services(self.u()).journal.recent(REPO)[0]["akcja"], "push")
        self.assertEqual(self.odmowa(PUSH, galaz="feature/a").kod, "cel-zmienil-sie")

    def test_pelny_przeplyw_zatwierdzenia_commit_scalenie_push_main(self) -> None:
        git(self.klon, "checkout", "-q", "-b", "feature/a", "origin/main")
        zapisz(self.klon, "nowa.txt", "nowa\n")
        self.wykonaj(COMMIT, pliki=["nowa.txt"], wiadomosc="Dodaj nową")
        tip = self.hash()
        git(self.klon, "checkout", "-q", "main")
        self.wykonaj(MERGE, galaz="feature/a")
        opis = self.przygotuj(PUSH, galaz="main")
        self.assertTrue(opis.wymaga_hasla)
        self.assertEqual(opis.ryzyko, "wysokie")
        self.wykonaj(PUSH, galaz="main")
        self.assertEqual(self.zdalny_hash("main"), tip)
        self.assertEqual(git(self.zdalne, "log", "-1", "--format=%B", "main").splitlines()[-1], TRAILER)
        s = services(self.u())
        self.assertEqual([w["akcja"] for w in reversed(s.journal.recent(REPO))], ["commit", "merge", "push"])
        self.assertEqual(git_queue.queue_view(git_reads.Repo(s.runner, s.settings, s.clones()[0]), s.journal)["pozycje"], [])

    def test_push_do_main_na_serwerze_bez_panelu_jest_odmowa(self) -> None:
        zatwierdz(self.klon, "Lokalny", **{"lokalny.txt": "l\n"})
        u = ustawienia_probne(self.katalog, git_repositories=self.surowe(), serwer_akcji="danaco-server", sasiedzi=[])
        cel = git_actions.waliduj_cel(PUSH, self.cel(galaz="main"))
        with self.assertRaises(BladAkcji) as blad:
            git_actions.przygotuj(K(), u, PUSH, cel)
        self.assertIn("panelu serwera danaco-server", blad.exception.komunikat)
        self.assertNotEqual(self.zdalny_hash("main"), self.hash())

    def test_odmowy_pushu(self) -> None:
        self.assertEqual(self.odmowa(PUSH, galaz="main").kod, "cel-zmienil-sie")
        self.assertIn("nie ma lokalnej gałęzi", self.odmowa(PUSH, galaz="nie-ma").komunikat)
        inny = self.katalog / "inny"
        git(self.katalog, "clone", "-q", str(self.zdalne), str(inny))
        zatwierdz(inny, "Cudzy", **{"cudzy.txt": "c\n"})
        git(inny, "push", "-q", "origin", "main")
        git(self.klon, "fetch", "-q", "origin")
        zatwierdz(self.klon, "Lokalny", **{"lokalny.txt": "l\n"})
        self.assertIn("rozjechała się", self.odmowa(PUSH, galaz="main").komunikat)

    def test_brak_origin(self) -> None:
        git(self.klon, "remote", "remove", "origin")
        git(self.klon, "checkout", "-q", "-b", "x")
        zatwierdz(self.klon, "X", **{"x.txt": "x\n"})
        self.assertIn("nie ma zdalnego repozytorium", self.odmowa(PUSH, galaz="x").komunikat)

    def test_pobranie_zmian_aktualizuje_kolejke(self) -> None:
        self.galaz_z_commitem()
        inny = self.katalog / "inny"
        git(self.katalog, "clone", "-q", str(self.zdalne), str(inny))
        zatwierdz(inny, "Cudzy", **{"cudzy.txt": "c\n"})
        git(inny, "push", "-q", "origin", "main")
        s = services(self.u())
        repo = git_reads.Repo(s.runner, s.settings, s.clones()[0])
        self.assertEqual(git_queue.queue_view(repo, s.journal)["pozycje"][0]["stan"], "gotowa")
        wynik = self.wykonaj(FETCH)
        self.assertEqual(wynik["szczegoly"]["zmienione_odnosniki"], 1)
        pozycja = git_queue.queue_view(repo, s.journal)["pozycje"][0]
        self.assertEqual((pozycja["stan"], pozycja["za_baza"]), ("wymaga-rebase", 1))
        self.assertEqual(self.wykonaj(FETCH)["szczegoly"]["zmienione_odnosniki"], 0)


class TestCofniecia(PodstawaAkcji):
    def test_cofniecie_commitu_przez_revert_dodaje_commit_z_wiadomoscia(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Dodaj a")
        zly = self.hash()
        opis = self.przygotuj(REVERT, rewizja=zly)
        self.assertEqual(self.fakty(opis)["Cofany commit"], f"{zly[:8]} Dodaj a")
        wynik = self.wykonaj(REVERT, rewizja=zly)
        self.assertFalse((self.klon / "a.txt").exists())
        self.assertEqual(git(self.klon, "rev-parse", "HEAD^"), zly)
        wiadomosc = git(self.klon, "log", "-1", "--format=%B")
        self.assertTrue(wiadomosc.startswith('Revert "Dodaj a"'))
        self.assertEqual(wiadomosc.splitlines()[-1], TRAILER)
        self.assertEqual(services(self.u()).journal.recent(REPO)[0]["akcja"], "revert")
        self.assertEqual(wynik["szczegoly"]["rewizja_przed"], zly[:8])

    def test_revert_odmowy(self) -> None:
        self.assertIn("pierwszy commit", self.odmowa(REVERT, rewizja=self.hash("HEAD~1")).komunikat)
        zapisz(self.klon, "README.md", "brudne\n")
        self.assertIn("niezatwierdzone zmiany", self.odmowa(REVERT, rewizja=self.hash()).komunikat)
        git(self.klon, "checkout", "--", "README.md")
        git(self.klon, "checkout", "-q", "-b", "inna", "HEAD~1")
        obcy = zatwierdz(self.klon, "Obcy", **{"obcy.txt": "o\n"})
        git(self.klon, "checkout", "-q", "main")
        self.assertIn("nie należy do historii", self.odmowa(REVERT, rewizja=obcy).komunikat)
        git(self.klon, "merge", "-q", "--no-ff", "-m", "Scal", "inna")
        self.assertIn("jest scaleniem", self.odmowa(REVERT, rewizja=self.hash()).komunikat)

    def test_revert_z_konfliktem_zostawia_czysty_klon(self) -> None:
        zatwierdz(self.klon, "Zmiana 1", **{"c.txt": "1\n"})
        pierwszy = self.hash()
        zatwierdz(self.klon, "Zmiana 2", **{"c.txt": "2\n"})
        przed = self.hash()
        cel = git_actions.waliduj_cel(REVERT, self.cel(rewizja=pierwszy))
        git_actions.przygotuj(K(), self.u(), REVERT, cel)
        with self.assertRaises(BladAkcji) as blad:
            git_actions.wykonaj(K(), self.u(), REVERT, cel)
        self.assertEqual(blad.exception.kod, "konflikt-cofniecia")
        self.assertEqual(self.hash(), przed)
        self.assertEqual(git(self.klon, "status", "--porcelain"), "")

    def test_cofniecie_czynnosci_z_historii_przywraca_galaz(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        zapisz(self.klon, "inne.txt", "inne\n")
        przed = self.hash()
        czynnosc = self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Dodaj a")["szczegoly"]["czynnosc"]
        opis = self.przygotuj(RESET, czynnosc=czynnosc)
        self.assertEqual(self.fakty(opis)["Commit 1"].split(" ", 1)[1], "Dodaj a")
        self.assertEqual(opis.odwracalne, "częściowo")
        self.wykonaj(RESET, czynnosc=czynnosc)
        self.assertEqual(self.hash(), przed)
        self.assertEqual(git(self.klon, "status", "--porcelain").splitlines(), ["A  a.txt", "?? inne.txt"], "pliki zostają, zmiany wracają do indeksu")
        self.assertEqual((self.klon / "a.txt").read_text(encoding="utf-8"), "a\n")
        wpisy = services(self.u()).journal.recent(REPO)
        self.assertEqual(wpisy[0]["akcja"], "reset")
        self.assertEqual(wpisy[1]["cofniete_przez"], wpisy[0]["id"])
        self.assertIn("już cofnięta", self.odmowa(RESET, czynnosc=czynnosc).komunikat)

    def test_cofniecie_scalenia_gdy_main_nie_jest_biezaca(self) -> None:
        self.galaz_z_commitem()
        git(self.klon, "checkout", "-q", "-b", "inna")
        przed = self.hash("main")
        czynnosc = self.wykonaj(MERGE, galaz="feature/a")["szczegoly"]["czynnosc"]
        self.wykonaj(RESET, czynnosc=czynnosc)
        self.assertEqual(self.hash("main"), przed)
        self.assertEqual(git(self.klon, "symbolic-ref", "--short", "HEAD"), "inna")

    def test_odmowy_cofniecia(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        czynnosc = self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Dodaj a")["szczegoly"]["czynnosc"]
        zapisz(self.klon, "b.txt", "b\n")
        self.assertEqual(self.odmowa(RESET, czynnosc="20200101T000000Z-aaaaaa").kod, "cel-zmienil-sie")
        self.wykonaj(COMMIT, pliki=["b.txt"], wiadomosc="Dodaj b")
        self.assertIn("zmieniła się od tej czynności", self.odmowa(RESET, czynnosc=czynnosc).komunikat)

    def test_wypchnietego_commitu_nie_cofa_sie_resetem(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        czynnosc = self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Dodaj a")["szczegoly"]["czynnosc"]
        git(self.klon, "push", "-q", "origin", "main")
        self.assertIn("już wypchnięta", self.odmowa(RESET, czynnosc=czynnosc).komunikat)

    def test_cofniecie_scalenia_na_biezacej_galezi_wymaga_czystych_plikow(self) -> None:
        self.galaz_z_commitem()
        przed = self.hash()
        czynnosc = self.wykonaj(MERGE, galaz="feature/a")["szczegoly"]["czynnosc"]
        zapisz(self.klon, "README.md", "brudne\n")
        self.assertIn("niezatwierdzone zmiany", self.odmowa(RESET, czynnosc=czynnosc).komunikat)
        git(self.klon, "checkout", "--", "README.md")
        self.wykonaj(RESET, czynnosc=czynnosc)
        self.assertEqual(self.hash(), przed)
        self.assertFalse((self.klon / "a1.txt").exists(), "cofnięcie scalenia przywraca też pliki")

    def test_cofniecie_commitu_nie_rusza_niezatwierdzonych_plikow(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        czynnosc = self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Dodaj a")["szczegoly"]["czynnosc"]
        zapisz(self.klon, "README.md", "brudne\n")
        self.wykonaj(RESET, czynnosc=czynnosc)
        self.assertEqual((self.klon / "README.md").read_text(encoding="utf-8"), "brudne\n")

    def test_czynnosci_innego_klonu_nie_da_sie_cofnac(self) -> None:
        zapisz(self.klon, "a.txt", "a\n")
        czynnosc = self.wykonaj(COMMIT, pliki=["a.txt"], wiadomosc="Dodaj a")["szczegoly"]["czynnosc"]
        drugi = self.katalog / "drugi" / "x"
        drugi.parent.mkdir()
        git(self.katalog, "clone", "-q", str(self.zdalne), str(drugi))
        u = ustawienia_probne(self.katalog, git_repositories=self.surowe(repositories=[str(self.klon), str(drugi)]))
        cel = git_actions.waliduj_cel(RESET, {"repo": "jawne-drugi-x", "czynnosc": czynnosc})
        with self.assertRaises(BladAkcji):
            git_actions.przygotuj(K(), u, RESET, cel)


class TestOdrzucenia(PodstawaAkcji):
    def test_odrzucenie_z_komentarzem_i_cofniecie(self) -> None:
        tip = self.galaz_z_commitem()
        opis = self.przygotuj(REJECT, galaz="feature/a", rewizja=tip[:8], komentarz="Brakuje testów.")
        self.assertEqual(self.fakty(opis)["Komentarz dla agenta"], "Brakuje testów.")
        self.wykonaj(REJECT, galaz="feature/a", rewizja=tip[:8], komentarz="Brakuje testów.")
        s = services(self.u())
        pozycje = git_queue.queue_view(git_reads.Repo(s.runner, s.settings, s.clones()[0]), s.journal)["pozycje"]
        self.assertEqual((pozycje[0]["stan"], pozycje[0]["komentarz"]), ("odrzucona", "Brakuje testów."))
        self.assertEqual(s.journal.rejection_for(REPO, "feature/a", tip)["rewizja"], tip, "w rejestrze jest pełny skrót")
        self.assertEqual(git(self.klon, "rev-parse", "feature/a"), tip, "odrzucenie nie zmienia gałęzi")
        self.assertEqual(services(self.u()).journal.recent(REPO)[0]["akcja"], "reject")
        plik = self.klon / ".git" / "danaco-review.json"
        zapis = json.loads(plik.read_text(encoding="utf-8"))["odrzucone_galezie"]
        self.assertEqual([(w["galaz"], w["rewizja"], w["komentarz"]) for w in zapis], [("feature/a", tip, "Brakuje testów.")])
        self.assertEqual(git(self.klon, "status", "--porcelain"), "", "plik dla agenta leży poza drzewem roboczym")
        self.assertEqual(oct(plik.stat().st_mode & 0o044), "0o44", "plik jest czytelny dla agenta")
        self.wykonaj(UNREJECT, galaz="feature/a")
        self.assertEqual(json.loads(plik.read_text(encoding="utf-8")), {"odrzucone_galezie": []})
        self.assertEqual(s.journal.rejections(), {})
        self.assertEqual(git_queue.queue_view(git_reads.Repo(s.runner, s.settings, s.clones()[0]), s.journal)["pozycje"][0]["stan"], "gotowa")

    def test_odrzucenie_nieaktualnego_konca_galezi(self) -> None:
        self.galaz_z_commitem()
        self.assertEqual(self.odmowa(REJECT, galaz="feature/a", rewizja="deadbeef", komentarz="x").kod, "cel-zmienil-sie")
        self.assertEqual(self.odmowa(UNREJECT, galaz="feature/a").kod, "cel-zmienil-sie")


if __name__ == "__main__":
    unittest.main()
