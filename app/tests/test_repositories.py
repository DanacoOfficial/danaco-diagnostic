# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Repozytoria”: lokalne klony (`repositories`), klient GitHub na mocku API (`repositories_github`) i łączenie danych w trasach (`projects_routes`)."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from danaco_diagnostic import projects_routes, repositories
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.repositories_github import BladGitHub, KlientGitHub
from danaco_diagnostic.authentication import BladAkcji
from tests import mock_github, projects_helpers
from tests.mock_github import MockGitHub
from tests.base import ustawienia_probne


def _klient(mock: MockGitHub | None = None, token: str | None = mock_github.TOKEN_PROBNY, zegar=None) -> tuple[KlientGitHub, MockGitHub]:
    mock = mock or MockGitHub()
    return KlientGitHub(token_loader=lambda: token, transport=mock, zegar=zegar or (lambda: 0.0)), mock


class KlonyLokalne(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.katalog = Path(self._tmp.name)
        self.korzen = projects_helpers.drzewo_projektow(self.katalog)
        self.k = Kontekst(ustawienia_probne(self.katalog))
        self.app = self.korzen / "danaco-app" / "repository"

    def odczyt(self) -> dict[str, dict]:
        wynik = repositories.read_clones(self.k, None, korzen_projektow=self.korzen, pamiec=False)
        return {c["project"]: c for c in wynik["clones"]}

    def test_czysty_klon_z_origin(self) -> None:
        klon = self.odczyt()["danaco-app"]
        self.assertEqual((klon["state"], klon["branch"], klon["github"], klon["dirty_count"], klon["ahead"], klon["behind"]), ("clean", "main", "DanacoGroup/danaco-app", 0, 0, 0))
        self.assertEqual(klon["head"]["subject"], "start")
        self.assertEqual(klon["server"], "danaco-nexus")
        self.assertEqual(klon["upstream"], "origin/main")

    def test_niezatwierdzone_zmiany_sa_liczone(self) -> None:
        projects_helpers.zapisz(self.app / "a.txt", "zmiana\n")
        projects_helpers.zapisz(self.app / "nowy.txt", "nowy\n")
        projects_helpers.zapisz(self.app / "dir" / "inny.txt", "inny\n")
        klon = self.odczyt()["danaco-app"]
        self.assertEqual((klon["state"], klon["changed"], klon["untracked"], klon["dirty_count"]), ("dirty", 1, 2, 3))
        self.assertEqual({p["path"] for p in klon["samples"]}, {"a.txt", "nowy.txt", "dir/"})

    def test_commit_przed_originem(self) -> None:
        projects_helpers.zapisz(self.app / "b.txt", "b\n")
        projects_helpers.git(self.app, "add", "-A")
        projects_helpers.git(self.app, "commit", "-q", "-m", "lokalny")
        klon = self.odczyt()["danaco-app"]
        self.assertEqual((klon["state"], klon["ahead"], klon["behind"]), ("ahead", 1, 0))
        self.assertEqual(klon["head"]["subject"], "lokalny")

    def test_rozjazd_przed_i_za_originem(self) -> None:
        projects_helpers.zapisz(self.app / "b.txt", "b\n")
        projects_helpers.git(self.app, "add", "-A")
        projects_helpers.git(self.app, "commit", "-q", "-m", "lokalny")
        projects_helpers.git(self.app, "checkout", "-q", "-b", "inna", "HEAD~1")
        projects_helpers.zapisz(self.app / "c.txt", "c\n")
        projects_helpers.git(self.app, "add", "-A")
        projects_helpers.git(self.app, "commit", "-q", "-m", "zdalny")
        projects_helpers.git(self.app, "update-ref", "refs/remotes/origin/main", "HEAD")
        projects_helpers.git(self.app, "checkout", "-q", "main")
        klon = self.odczyt()["danaco-app"]
        self.assertEqual((klon["state"], klon["ahead"], klon["behind"]), ("diverged", 1, 1))
        galezie = {g["branch"]: g for g in klon["branches_unpushed"]}
        self.assertEqual((galezie["main"]["reason"], galezie["main"]["ahead"], galezie["main"]["behind"]), ("diverged", 1, 1))
        self.assertEqual(galezie["inna"]["reason"], "no-upstream")
        self.assertEqual(klon["branches_unpushed"][0]["branch"], "main")

    def test_za_originem(self) -> None:
        projects_helpers.zapisz(self.app / "b.txt", "b\n")
        projects_helpers.git(self.app, "add", "-A")
        projects_helpers.git(self.app, "commit", "-q", "-m", "zdalny")
        projects_helpers.git(self.app, "update-ref", "refs/remotes/origin/main", "HEAD")
        projects_helpers.git(self.app, "reset", "-q", "--hard", "HEAD~1")
        klon = self.odczyt()["danaco-app"]
        self.assertEqual((klon["state"], klon["ahead"], klon["behind"]), ("behind", 0, 1))

    def test_klon_bez_origin_nie_ma_rozjazdu(self) -> None:
        projects_helpers.zrob_klon(self.korzen / "danaco-data" / "repository", github=None)
        klon = self.odczyt()["danaco-data"]
        self.assertEqual((klon["github"], klon["origin"], klon["upstream"], klon["ahead"], klon["state"]), (None, None, None, None, "clean"))

    def test_operacja_w_toku_i_schowek(self) -> None:
        projects_helpers.zapisz(self.app / "a.txt", "do schowka\n")
        projects_helpers.git(self.app, "stash", "-q")
        (self.app / ".git" / "MERGE_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
        klon = self.odczyt()["danaco-app"]
        self.assertEqual((klon["operation"], klon["stash"]), ("merge", 1))
        self.assertEqual(klon["state"], "operation")

    def test_konfiguracja_uruchamiajaca_programy_blokuje_status(self) -> None:
        projects_helpers.git(self.app, "config", "filter.x.clean", "cat")
        klon = self.odczyt()["danaco-app"]
        self.assertEqual(klon["state"], "blocked")
        self.assertIn("filter.x.clean", klon["blocked"])
        self.assertIsNone(klon["dirty_count"])
        self.assertEqual(klon["head"]["subject"], "start")

    def test_uszkodzone_repozytorium_nie_przerywa_listy(self) -> None:
        (self.app / ".git" / "HEAD").write_text("zepsute\n", encoding="utf-8")
        wynik = self.odczyt()
        self.assertEqual(wynik["danaco-app"]["state"], "error")
        self.assertEqual(wynik["danaco-app"]["head"], None)

    def test_parametry_sa_odrzucane(self) -> None:
        with self.assertRaises(BladAkcji):
            repositories.read_clones(self.k, {"x": 1}, korzen_projektow=self.korzen)

    def test_rozbior_statusu_v2(self) -> None:
        wyjscie = "\0".join(["# branch.oid " + "a" * 40, "# branch.head main", "# branch.upstream origin/main", "# branch.ab +2 -3",
                              "1 .M N... 100644 100644 100644 aaa bbb dir/plik ze spacja.txt", "2 R. N... 100644 100644 100644 aaa bbb R100 nowa.txt", "stara.txt",
                              "u UU N... 100644 100644 100644 100644 a b c konflikt.txt", "? nieznany.txt", ""])
        wynik = repositories.rozbierz_status(wyjscie)
        self.assertEqual((wynik["branch"], wynik["upstream"], wynik["ahead"], wynik["behind"]), ("main", "origin/main", 2, 3))
        self.assertEqual((wynik["changed"], wynik["staged"], wynik["conflicts"], wynik["untracked"], wynik["dirty_count"]), (2, 1, 1, 1, 4))
        self.assertEqual([p["path"] for p in wynik["samples"]], ["dir/plik ze spacja.txt", "nowa.txt", "konflikt.txt", "nieznany.txt"])


class KlientGitHubMock(unittest.TestCase):
    def test_lista_repozytoriow_konta_z_ci_i_pr(self) -> None:
        klient, mock = _klient()
        wynik = klient.lista()
        nazwy = [r["name"] for r in wynik["repositories"]]
        self.assertEqual(nazwy, ["danaco-api", "danaco-app", "danaco-lib"])
        repo = {r["name"]: r for r in wynik["repositories"]}
        self.assertEqual((repo["danaco-app"]["ci"]["state"], repo["danaco-app"]["open_prs"]), ("success", 1))
        self.assertEqual((repo["danaco-api"]["ci"]["state"], repo["danaco-api"]["ci"]["failed"], repo["danaco-api"]["open_prs"]), ("failure", 1, 0))
        self.assertEqual(repo["danaco-lib"]["ci"]["state"], "none")
        self.assertEqual(repo["danaco-app"]["last_commit"]["subject"], "Ostatni commit w danaco-app")
        self.assertEqual(repo["danaco-app"]["last_commit"]["author"], "Danaco Agent")
        self.assertEqual(klient.limit_pozostalo, "4990")

    def test_token_idzie_tylko_w_naglowku_i_nie_trafia_do_wyniku(self) -> None:
        klient, mock = _klient()
        wynik = klient.lista()
        self.assertTrue(all(n["Authorization"] == "Bearer " + mock_github.TOKEN_PROBNY for n in mock.naglowki))
        self.assertTrue(all(mock_github.TOKEN_PROBNY not in sciezka for sciezka in mock.wywolania))
        self.assertNotIn(mock_github.TOKEN_PROBNY, str(wynik))

    def test_brak_uprawnienia_checks_nie_psuje_ci(self) -> None:
        klient, mock = _klient()
        klient.lista()
        self.assertTrue(any("/check-runs" not in s for s in mock.wywolania))
        self.assertFalse(any("check-runs" in s for s in mock.wywolania))

    def test_szczegoly_maja_pr_ze_stanem_ci_commity_i_przebiegi(self) -> None:
        klient, _ = _klient()
        wynik = klient.szczegoly("danaco-app")
        pr = wynik["pull_requests"][0]
        self.assertEqual((pr["number"], pr["head"], pr["base"], pr["draft"], pr["ci"]["state"]), (7, "feature/projects", "main", False, "pending"))
        self.assertEqual(len(wynik["commits"]), 3)
        self.assertEqual(wynik["commits"][0]["subject"], "Commit 0 w danaco-app")
        self.assertEqual({(r["name"], r["conclusion"]) for r in wynik["ci_checks"]}, {("Testy", "success"), ("Lint", "success")})
        self.assertTrue(wynik["runs"])

    def test_nieznane_i_niepoprawne_repozytorium(self) -> None:
        klient, _ = _klient()
        with self.assertRaises(BladGitHub) as kontekst:
            klient.szczegoly("nie-ma-takiego")
        self.assertEqual(kontekst.exception.kod, "nie-ma")
        with self.assertRaises(BladGitHub):
            klient.szczegoly("../x")

    def test_brak_tokenu(self) -> None:
        klient, mock = _klient(token=None)
        with self.assertRaises(BladGitHub) as kontekst:
            klient.lista()
        self.assertEqual(kontekst.exception.kod, "brak-tokenu")
        self.assertEqual(mock.wywolania, [])

    def test_bledy_http_i_sieci(self) -> None:
        for status, kod in ((401, "token-niewazny"), (404, "nie-ma"), (500, "odpowiedz"), (403, "brak-uprawnienia")):
            klient, _ = _klient(MockGitHub(blad=status))
            with self.assertRaises(BladGitHub, msg=str(status)) as kontekst:
                klient.lista()
            self.assertEqual(kontekst.exception.kod, kod)
        klient, _ = _klient(MockGitHub(rzuc=TimeoutError("czas")))
        with self.assertRaises(BladGitHub) as kontekst:
            klient.lista()
        self.assertEqual(kontekst.exception.kod, "siec")

    def test_pamiec_podreczna_i_odswiezenie_nie_czesciej_niz_co_15_s(self) -> None:
        czas = [0.0]
        klient, mock = _klient(zegar=lambda: czas[0])
        klient.lista()
        liczba = len(mock.wywolania)
        klient.lista()
        self.assertEqual(len(mock.wywolania), liczba)
        czas[0] = 5.0
        klient.lista(odswiez=True)
        self.assertEqual(len(mock.wywolania), liczba)
        czas[0] = 20.0
        klient.lista(odswiez=True)
        self.assertGreater(len(mock.wywolania), liczba)
        czas[0] = 200.0
        liczba = len(mock.wywolania)
        klient.lista()
        self.assertGreater(len(mock.wywolania), liczba)

    def test_token_z_pliku_env(self) -> None:
        from danaco_diagnostic import repositories_github
        with TemporaryDirectory() as katalog:
            plik = Path(katalog) / "github.env"
            plik.write_text(f"# komentarz\nGITHUB_TOKEN={mock_github.TOKEN_PROBNY}\n", encoding="utf-8")
            self.assertEqual(repositories_github.wczytaj_token((Path(katalog) / "brak.env", plik)), mock_github.TOKEN_PROBNY)
            plik.write_text("INNE=1\nGITHUB_TOKEN=krotki\n", encoding="utf-8")
            self.assertIsNone(repositories_github.wczytaj_token((plik,)))


class Polaczenie(unittest.TestCase):
    """Łączenie GitHuba i klonów w wpisy repozytoriów oraz trasy na fałszywych odczytach serwerów."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.korzen = projects_helpers.drzewo_projektow(Path(self._tmp.name))
        klon_lokalny = projects_helpers.zrob_klon(self.korzen / "danaco-data" / "repository", github=None)
        k = Kontekst(ustawienia_probne(Path(self._tmp.name)))
        self.klony = repositories.read_clones(k, None, korzen_projektow=self.korzen, pamiec=False)["clones"]
        self.assertTrue(klon_lokalny.is_dir())
        projects_routes.ustaw_klienta(_klient()[0])
        self.addCleanup(projects_routes.ustaw_klienta, None)

    def test_klon_dopasowany_po_nazwie_i_klon_lokalny_osobno(self) -> None:
        github = projects_routes.klient_github().lista()
        wpisy = {w["id"]: w for w in projects_routes.polacz_repozytoria(github, None, self.klony)}
        self.assertEqual(sorted(wpisy), ["danaco-api", "danaco-app", "danaco-data", "danaco-lib"])
        self.assertEqual(wpisy["danaco-app"]["projects"], ["danaco-app"])
        self.assertEqual(wpisy["danaco-app"]["summary"]["clone_count"], 1)
        self.assertEqual(wpisy["danaco-api"]["clones"], [])
        self.assertTrue(wpisy["danaco-data"]["local_only"])
        self.assertIsNone(wpisy["danaco-data"]["github"])
        self.assertIsNone(wpisy["danaco-data"]["github_error"])

    def test_gdy_github_niedostepny_zostaja_klony_z_komunikatem(self) -> None:
        blad = {"code": "siec", "message": "GitHub nie odpowiada"}
        wpisy = {w["id"]: w for w in projects_routes.polacz_repozytoria(None, blad, self.klony)}
        self.assertEqual(wpisy["danaco-app"]["github_error"], blad)
        self.assertIsNone(wpisy["danaco-app"]["github"])

    def test_najgorszy_stan_klonow(self) -> None:
        self.assertEqual(projects_routes.gorszy_stan(["clean", "dirty", "ahead"]), "dirty")
        self.assertEqual(projects_routes.gorszy_stan(["clean", "diverged", "dirty"]), "diverged")
        self.assertEqual(projects_routes.gorszy_stan([]), "none")

    def _usluga(self, odczyty: dict) -> SimpleNamespace:
        ustawienia = SimpleNamespace(serwer="danaco-server", sasiedzi=[SimpleNamespace(serwer="danaco-nexus", wylaczony=False, ssh="x"), SimpleNamespace(serwer="danaco-off", wylaczony=True, ssh="y")])

        def odczytaj(serwer: str, nazwa: str, parametry: object) -> dict:
            wynik = odczyty[(serwer, nazwa)]
            if isinstance(wynik, Exception):
                raise wynik
            return wynik
        return SimpleNamespace(ustawienia=ustawienia, odczyty=SimpleNamespace(odczytaj=odczytaj))

    def test_lista_repozytoriow_laczy_serwery_i_zgłasza_niedostepny_serwer(self) -> None:
        usluga = self._usluga({("danaco-server", "repozytoria-lokalne"): {"collected": "t", "clones": self.klony},
                               ("danaco-nexus", "repozytoria-lokalne"): BladAkcji("serwer-niedostepny", "Brak połączenia SSH z serwerem danaco-nexus.")})
        wynik = projects_routes.lista_repozytoriow(usluga)
        self.assertEqual([s["server"] for s in wynik["servers"]], ["danaco-server", "danaco-nexus"])
        self.assertEqual([s["ok"] for s in wynik["servers"]], [True, False])
        self.assertEqual(wynik["servers"][1]["error"]["code"], "serwer-niedostepny")
        self.assertTrue(wynik["github"]["ok"])
        self.assertEqual(len(wynik["repositories"]), 4)

    def test_szczegoly_repozytorium_i_nieznane(self) -> None:
        usluga = self._usluga({("danaco-server", "repozytoria-lokalne"): {"collected": "t", "clones": self.klony}, ("danaco-nexus", "repozytoria-lokalne"): {"collected": "t", "clones": []}})
        wynik = projects_routes.szczegoly_repozytorium(usluga, "danaco-app")["repository"]
        self.assertEqual(wynik["github"]["pull_requests"][0]["number"], 7)
        self.assertEqual(len(wynik["clones"]), 1)
        lokalne = projects_routes.szczegoly_repozytorium(usluga, "danaco-data")["repository"]
        self.assertIsNone(lokalne["github"])
        self.assertEqual(lokalne["github_error"]["code"], "lokalne")
        with self.assertRaises(BladAkcji) as kontekst:
            projects_routes.szczegoly_repozytorium(usluga, "nie-ma-takiego")
        self.assertEqual(kontekst.exception.kod, "nie-ma")

    def test_lista_projektow_i_szczegoly_przez_odczyty_serwerow(self) -> None:
        usluga = self._usluga({("danaco-server", "projekty-lista"): {"projects": [{"id": "a", "server": "danaco-server"}], "collected": "t", "root": "/x", "notes": []},
                               ("danaco-nexus", "projekty-lista"): {"projects": [{"id": "b", "server": "danaco-nexus"}], "collected": "t", "root": "/y", "notes": []},
                               ("danaco-nexus", "projekt-szczegoly"): {"project": {"id": "b"}, "server": "danaco-nexus"}})
        wynik = projects_routes.lista_projektow(usluga)
        self.assertEqual([(p["server"], p["id"]) for p in wynik["projects"]], [("danaco-server", "a"), ("danaco-nexus", "b")])
        self.assertEqual(projects_routes.szczegoly_projektu(usluga, "danaco-nexus", "b")["project"]["id"], "b")
        for serwer, identyfikator in (("danaco-off", "b"), ("danaco-nexus", "../x")):
            with self.assertRaises(BladAkcji):
                projects_routes.szczegoly_projektu(usluga, serwer, identyfikator)


if __name__ == "__main__":
    unittest.main()
