# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy `/api/projects*` i `/api/repositories*` przez prawdziwy serwer HTTP usługi: sesja, odczyty z drzewa testowego i lokalnych klonów, GitHub na mocku API."""

from unittest import mock

from danaco_diagnostic import danaco_code_cli_sessions, projects, projects_routes, projects_runtime, repositories
from danaco_diagnostic.management_reads import OdczytySerwerow

from . import mock_github, projects_helpers
from .mock_github import MockGitHub
from .test_projects import SESJE
from .test_server import PodstawaSerwera

TRASY = ("/api/projects", "/api/projects/detail?server=danaco-nexus&id=danaco-app", "/api/repositories", "/api/repositories/detail?id=danaco-app")


class PodstawaApiProjektow(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.korzen = projects_helpers.drzewo_projektow(self.katalog)
        caddy = self.katalog / "Caddyfile"
        caddy.write_text(projects_helpers.CADDYFILE, encoding="utf-8")
        oryginal = projects_runtime.witryny_caddy
        self.usluga.odczyty = OdczytySerwerow(lambda: self.u)
        projects_runtime._pamiec_sesji.clear()
        repositories._pamiec.clear()
        self.mock_github = MockGitHub()
        projects_routes.ustaw_klienta(projects_routes.KlientGitHub(token_loader=lambda: mock_github.TOKEN_PROBNY, transport=self.mock_github))
        self.addCleanup(projects_routes.ustaw_klienta, None)
        self.addCleanup(projects_runtime._pamiec_sesji.clear)
        self.addCleanup(repositories._pamiec.clear)
        for patch in (mock.patch.object(projects, "katalog_projektow", return_value=self.korzen),
                      mock.patch.object(projects_runtime, "wczytaj_jednostki", return_value=projects_helpers.JEDNOSTKI),
                      mock.patch.object(projects_runtime, "witryny_caddy", side_effect=lambda _p: oryginal([caddy])),
                      mock.patch.object(projects_runtime, "nasluchuje", return_value=False),
                      mock.patch.object(projects_runtime, "stany_jednostek", return_value={}),
                      mock.patch.object(danaco_code_cli_sessions, "odczytaj_liste", return_value=SESJE)):
            patch.start()
            self.addCleanup(patch.stop)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def get(self, sciezka: str) -> tuple[int, dict]:
        status, _, dane = self.json("GET", sciezka, None, self.naglowki)
        return status, dane


class TestApiProjektow(PodstawaApiProjektow):
    def test_kazda_trasa_wymaga_sesji(self) -> None:
        for sciezka in TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, None, {"Origin": "null"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.mock_github.wywolania, [])

    def test_trasy_sa_tylko_do_odczytu(self) -> None:
        for sciezka in TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", sciezka.split("?")[0], {}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))

    def test_lista_projektow(self) -> None:
        status, dane = self.get("/api/projects")
        self.assertEqual(status, 200, dane)
        self.assertEqual([p["id"] for p in dane["projects"]], ["danaco-app", "danaco-data", "danaco-diag", "danaco-multi"])
        self.assertEqual(dane["servers"][0]["server"], "danaco-nexus")
        self.assertTrue(dane["servers"][0]["ok"])
        app = dane["projects"][0]
        self.assertEqual((app["production"]["version"], app["github"]["repo"], app["server"], app["sessions"]["count"]), ("2222bbbb", "DanacoGroup/danaco-app", "danaco-nexus", 2))

    def test_szczegoly_projektu(self) -> None:
        status, dane = self.get("/api/projects/detail?server=danaco-nexus&id=danaco-diag")
        self.assertEqual(status, 200, dane)
        self.assertEqual(dane["project"]["production"]["version"], "33333333")
        self.assertTrue(dane["project"]["registry"])

    def test_szczegoly_projektu_bledy(self) -> None:
        for sciezka, kod in (("/api/projects/detail?server=danaco-nexus&id=nie-ma", 404), ("/api/projects/detail?server=nie-ma&id=danaco-app", 404),
                             ("/api/projects/detail?server=danaco-nexus&id=..%2Fx", 400), ("/api/projects/detail", 404)):
            with self.subTest(sciezka=sciezka):
                status, dane = self.get(sciezka)
                self.assertEqual(status, kod, dane)
                self.assertFalse(dane["ok"])

    def test_lista_repozytoriow_laczy_github_i_klony(self) -> None:
        status, dane = self.get("/api/repositories")
        self.assertEqual(status, 200, dane)
        wpisy = {w["id"]: w for w in dane["repositories"]}
        self.assertIn("danaco-app", wpisy)
        self.assertEqual(wpisy["danaco-app"]["github"]["ci"]["state"], "success")
        self.assertEqual(wpisy["danaco-app"]["clones"][0]["state"], "clean")
        self.assertEqual(wpisy["danaco-api"]["clones"], [])
        self.assertTrue(dane["github"]["ok"])

    def test_token_nie_trafia_do_odpowiedzi(self) -> None:
        for sciezka in ("/api/repositories", "/api/repositories/detail?id=danaco-app"):
            status, _, tresc = self.zapytanie("GET", sciezka, None, self.naglowki)
            self.assertEqual(status, 200)
            self.assertNotIn(mock_github.TOKEN_PROBNY.encode(), tresc)

    def test_github_niedostepny_nie_przerywa_listy(self) -> None:
        self.mock_github.rzuc = TimeoutError("czas")
        status, dane = self.get("/api/repositories")
        self.assertEqual(status, 200, dane)
        self.assertFalse(dane["github"]["ok"])
        self.assertEqual(dane["github"]["error"]["code"], "siec")
        wpisy = {w["id"]: w for w in dane["repositories"]}
        self.assertEqual(wpisy["danaco-app"]["clones"][0]["branch"], "main")
        self.assertEqual(wpisy["danaco-app"]["github_error"]["code"], "siec")

    def test_szczegoly_repozytorium(self) -> None:
        status, dane = self.get("/api/repositories/detail?id=danaco-app")
        self.assertEqual(status, 200, dane)
        repo = dane["repository"]
        self.assertEqual(repo["github"]["pull_requests"][0]["number"], 7)
        self.assertEqual(repo["projects"], ["danaco-app"])
        status, dane = self.get("/api/repositories/detail?id=nie-ma-takiego")
        self.assertEqual((status, dane["kod"]), (404, "nie-ma"))

    def test_odswiezenie_nie_czesciej_niz_co_15_s(self) -> None:
        self.get("/api/repositories")
        liczba = len(self.mock_github.wywolania)
        self.get("/api/repositories?refresh=1")
        self.assertEqual(len(self.mock_github.wywolania), liczba)
