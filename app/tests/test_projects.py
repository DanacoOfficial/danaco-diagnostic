# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Projekty”: odczyty `projekty-lista` i `projekt-szczegoly` (moduły `projects` i `projects_runtime`) na drzewie testowym w układzie z dysku serwerów."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import projects, projects_runtime
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji
from tests import projects_helpers
from tests.base import ustawienia_probne

SESJE = {"sesje": [
    {"klucz": "k1", "konto": "danaco-official", "tytul": "Prace nad aplikacją", "kategoria": "aplikacja", "ostatnia_aktywnosc": "2026-10-21T10:00:00Z", "zapis_aktywnej": True,
     "katalog_projektu": "/danaco-nexus/danaco-projects/danaco-app/repository", "projekt": "danaco-app"},
    {"klucz": "k2", "konto": "danaco-nexus-agent", "tytul": "Stara sesja", "kategoria": "aplikacja", "ostatnia_aktywnosc": "2026-10-01T10:00:00Z", "zapis_aktywnej": False,
     "katalog_projektu": "/danaco-nexus/danaco-projects/danaco-app", "projekt": "danaco-app"},
    {"klucz": "k3", "konto": "danaco-nexus-agent", "tytul": "Inny projekt", "ostatnia_aktywnosc": "2026-10-21T09:00:00Z", "katalog_projektu": "/danaco-nexus/danaco-projects/danaco-diag", "projekt": None},
    {"klucz": "k4", "konto": "x", "tytul": "Bez projektu", "ostatnia_aktywnosc": "2026-10-21T09:00:00Z", "katalog_projektu": "/tmp/cos"},
]}


class ProjektyProbne(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        katalog = Path(self._tmp.name)
        self.korzen = projects_helpers.drzewo_projektow(katalog)
        caddy = katalog / "Caddyfile"
        caddy.write_text(projects_helpers.CADDYFILE, encoding="utf-8")
        ustawienia = ustawienia_probne(katalog, strony={"pliki_caddy": [str(caddy)]})
        self.k = Kontekst(ustawienia, wykonawca=projects_helpers.systemctl_falszywy({"danaco-app.service", "danaco-multi-website.service"}))
        for patch in (mock.patch.object(projects_runtime, "wczytaj_jednostki", return_value=projects_helpers.JEDNOSTKI),
                      mock.patch.object(projects_runtime, "nasluchuje", return_value=False),
                      mock.patch.object(projects.pwd, "getpwnam", side_effect=lambda n: object() if n in ("danaco-nexus-agent", "danaco-official") else (_ for _ in ()).throw(KeyError(n)))):
            patch.start()
            self.addCleanup(patch.stop)

    def lista(self) -> dict[str, dict]:
        wynik = projects.read_list(self.k, None, korzen=self.korzen, sesje_wczytaj=lambda _k: SESJE)
        return {p["id"]: p for p in wynik["projects"]}

    def test_wszystkie_projekty_sa_na_liscie_w_kolejnosci(self) -> None:
        wynik = projects.read_list(self.k, None, korzen=self.korzen, sesje_wczytaj=lambda _k: SESJE)
        self.assertEqual([p["id"] for p in wynik["projects"]], ["danaco-app", "danaco-data", "danaco-diag", "danaco-multi"])
        self.assertEqual(wynik["server"], "danaco-nexus")
        self.assertTrue(wynik["exists"])

    def test_lista_nie_przyjmuje_parametrow(self) -> None:
        with self.assertRaises(BladAkcji):
            projects.read_list(self.k, {"x": 1}, korzen=self.korzen)

    def test_brak_katalogu_projektow_to_pusta_lista(self) -> None:
        wynik = projects.read_list(self.k, None, korzen=self.korzen / "nie-ma", sesje_wczytaj=lambda _k: SESJE)
        self.assertEqual(wynik["projects"], [])
        self.assertFalse(wynik["exists"])

    def test_wersja_produkcji_z_dowiazania_current(self) -> None:
        p = self.lista()["danaco-app"]
        self.assertEqual(p["production"]["version"], "2222bbbb")
        self.assertEqual(p["production"]["source"], "current")
        self.assertEqual(p["production"]["programs"][0]["commit"], "2222bbbb" + "0" * 32)
        self.assertEqual(p["layout"]["kind"], "standard")
        self.assertEqual(p["production"]["since"], "2026-10-15T10:01:00Z")

    def test_ostatnie_wydanie_z_rejestru_tsv_i_wynik(self) -> None:
        p = self.lista()["danaco-app"]
        self.assertEqual(p["last_release"], {"version": "2222bbbb", "time": "2026-10-15T10:01:00Z", "result": "ok", "kind": "rollback", "program": None, "source": "registry"})
        self.assertEqual(p["registry_count"], 5)
        self.assertTrue(p["registry_source"].endswith("releases.tsv"))

    def test_kandydaci_stagingu_z_adresem_i_nieudana_proba(self) -> None:
        kandydaci = {(c["version"], c["source"]): c for c in self.lista()["danaco-app"]["candidates"]}
        biezacy = kandydaci[("3333cccc", "current")]
        self.assertEqual(biezacy["status"], "ready")
        self.assertEqual(biezacy["relation"], "newer")
        self.assertEqual(biezacy["address"], "https://test.app.probna.example")
        nieudany = kandydaci[("3333cccc", "registry")]
        self.assertEqual(nieudany["status"], "failed")

    def test_adres_produkcji_z_readme_potwierdzony_w_caddy(self) -> None:
        p = self.lista()["danaco-app"]
        self.assertEqual(p["address"], "https://app.probna.example")
        zrodla = {(a["url"], a["stage"]): a["source"] for a in p["addresses"]}
        self.assertEqual(zrodla[("https://app.probna.example", "production")], "readme")
        self.assertEqual(zrodla[("https://test.app.probna.example", "staging")], "caddy-proxy")
        self.assertEqual(zrodla[("http://127.0.0.1:3101", "staging")], "service")

    def test_repozytorium_github_z_origin_klonu(self) -> None:
        p = self.lista()["danaco-app"]
        self.assertEqual(p["github"], {"repo": "DanacoGroup/danaco-app", "source": "origin"})
        self.assertEqual(p["clones"][0]["branch"], "main")
        self.assertEqual(self.lista()["danaco-data"]["github"]["repo"], None)

    def test_uslugi_projektu_ze_stanem_i_etapem(self) -> None:
        uslugi = {u["unit"]: u for u in self.lista()["danaco-app"]["services"]}
        self.assertEqual(sorted(uslugi), ["danaco-app-staging.service", "danaco-app-worker.service", "danaco-app.service"])
        self.assertEqual(uslugi["danaco-app.service"]["active_state"], "active")
        self.assertEqual(uslugi["danaco-app.service"]["since"], "2026-10-20T10:00:00Z")
        self.assertEqual(uslugi["danaco-app.service"]["ports"], [3100])
        self.assertEqual(uslugi["danaco-app-staging.service"]["stage"], "staging")
        self.assertEqual(uslugi["danaco-app-staging.service"]["active_state"], "inactive")
        self.assertEqual([u["unit"] for u in self.lista()["danaco-diag"]["services"]], ["danaco-diag.service"])

    def test_konta_projektu_tylko_istniejace_konta_systemu(self) -> None:
        konta = self.lista()["danaco-app"]["accounts"]
        self.assertEqual([k["account"] for k in konta], ["danaco-nexus-agent"])
        self.assertEqual(konta[0]["transcripts"], 1)

    def test_sesje_projektu_licza_aktywne_i_pomijaja_cudze(self) -> None:
        sesje = self.lista()["danaco-app"]["sessions"]
        self.assertEqual((sesje["count"], sesje["active"], sesje["last_activity"]), (2, 1, "2026-10-21T10:00:00Z"))
        self.assertEqual(self.lista()["danaco-diag"]["sessions"]["count"], 1)
        self.assertEqual(self.lista()["danaco-data"]["sessions"]["count"], 0)

    def test_program_diagnostyczny_wersja_z_rejestru_json_i_staging(self) -> None:
        p = self.lista()["danaco-diag"]
        self.assertEqual(p["layout"]["kind"], "diagnostic")
        self.assertEqual(p["production"]["version"], "33333333")
        self.assertEqual(p["production"]["source"], "registry")
        kandydaci = {c["source"]: c for c in p["candidates"]}
        test = kandydaci["last-test"]
        self.assertEqual((test["version"], test["status"]), ("9d8c7b6a5", "failed"))
        self.assertEqual((test["test"]["passed"], test["test"]["failed"]), (2, 1))
        self.assertEqual(test["address"], "http://127.0.0.1:9195")
        self.assertTrue(test["ephemeral"])
        self.assertEqual(kandydaci["registry"]["version"], "44444444")
        self.assertEqual(p["address"], "https://diag.probna.example")

    def test_rejestr_json_cofniecie_i_okresy(self) -> None:
        wynik = projects.read_detail(self.k, {"id": "danaco-diag"}, korzen=self.korzen, sesje_wczytaj=lambda _k: SESJE)["project"]
        self.assertEqual((wynik["registry"][0]["version"], wynik["registry"][0]["stage"], wynik["registry"][0]["result"]), ("44444444", "staging", "failed"))
        pierwszy = next(w for w in wynik["registry"] if w["stage"] == "production")
        self.assertEqual((pierwszy["version"], pierwszy["kind"], pierwszy["until"]), ("33333333", "release", None))
        cofniecie = next(w for w in wynik["registry"] if w["kind"] == "rollback")
        self.assertEqual((cofniecie["version"], cofniecie["previous"]), ("11111111", "22222222"))
        self.assertEqual(wynik["last_release"]["version"], "33333333")

    def test_projekt_z_programami_ma_wersje_programow(self) -> None:
        p = self.lista()["danaco-multi"]
        self.assertEqual(p["layout"]["kind"], "elements")
        self.assertEqual(p["production"]["version"], "services bbbb2222, website aaaa1111")
        kandydat = p["candidates"][0]
        self.assertEqual((kandydat["program"], kandydat["version"], kandydat["relation"]), ("website", "cccc3333", "newer"))
        self.assertEqual(kandydat["address"], "http://127.0.0.1:3201")
        self.assertEqual(self.lista()["danaco-multi"]["registry_count"], 2)

    def test_projekt_tylko_z_danymi_nie_ma_wydan(self) -> None:
        p = self.lista()["danaco-data"]
        self.assertEqual((p["layout"]["kind"], p["production"]["version"], p["last_release"], p["candidates"], p["address"]), ("data-only", None, None, [], None))

    def test_szczegoly_maja_readme_wydania_i_sesje(self) -> None:
        p = projects.read_detail(self.k, {"id": "danaco-app"}, korzen=self.korzen, sesje_wczytaj=lambda _k: SESJE)["project"]
        self.assertIn("Aplikacja próbna", p["readme"])
        self.assertEqual({w["release"] for w in p["releases"]}, {"2026-10-14-1111aaaa", "2026-10-15-2222bbbb"})
        self.assertEqual([s["key"] for s in p["sessions"]["items"]], ["k1", "k2"])
        self.assertEqual(p["registry"][0]["time"], "2026-10-16T10:00:00Z")
        self.assertEqual(p["title"], "aplikacja probna")
        self.assertIn("Konto admin", p["users"])

    def test_szczegoly_odrzucaja_zly_i_nieznany_identyfikator(self) -> None:
        for identyfikator in ("../etc", "", None, "a/b", "x" * 200):
            with self.assertRaises(BladAkcji, msg=str(identyfikator)):
                projects.read_detail(self.k, {"id": identyfikator}, korzen=self.korzen)
        with self.assertRaises(BladAkcji) as kontekst:
            projects.read_detail(self.k, {"id": "nie-ma-takiego"}, korzen=self.korzen)
        self.assertEqual(kontekst.exception.kod, "nie-ma")

    def test_blad_odczytu_sesji_nie_blokuje_listy(self) -> None:
        def zepsute(_k: object) -> dict:
            raise OSError("brak")
        wynik = projects.read_list(self.k, None, korzen=self.korzen, sesje_wczytaj=zepsute)
        self.assertEqual(len(wynik["projects"]), 4)
        self.assertTrue(wynik["notes"])
        self.assertEqual(wynik["projects"][0]["sessions"]["count"], 0)


class PomocnikiProjektow(unittest.TestCase):
    def test_etykieta_wersji(self) -> None:
        for nazwa, oczekiwana in (("2026-10-14-ac7a8784", "ac7a8784"), ("20261017-f60baa8", "f60baa8"), ("20261001-124942-6b56faec", "6b56faec"), ("2026-10-15_0140_nr-18", "nr-18"),
                                  ("fac5fe72", "fac5fe72"), ("cos-innego", "cos-innego")):
            self.assertEqual(projects.etykieta_wersji(nazwa), oczekiwana, nazwa)

    def test_opis_readme(self) -> None:
        opis = projects.opis_readme("# /x/y — program probny\n\n## Cel\nPierwsza linia\ndruga.\n\n## Kto korzysta\nKonto admin.\n\n## Wykaz\n")
        self.assertEqual(opis, {"title": "program probny", "purpose": "Pierwsza linia druga.", "users": "Konto admin."})
        self.assertEqual(projects.opis_readme(None), {"title": None, "purpose": None, "users": None})

    def test_przypisanie_jednostek_wygrywa_dluzsza_nazwa(self) -> None:
        jednostki = {"danaco-lex-instytucje-api.service": "[Service]\n", "danaco-lex-api.service": "[Service]\n", "inna.service": "ExecStart=/x/danaco-projects/danaco-lex/a\n",
                     "wspolna.service": "A=/danaco-projects/danaco-lex/x B=/danaco-projects/danaco-lex-instytucje/y\n", "obca.service": "x"}
        wynik = projects_runtime.przypisz_jednostki(["danaco-lex", "danaco-lex-instytucje"], jednostki)
        self.assertEqual(wynik["danaco-lex"], ["danaco-lex-api.service", "inna.service", "wspolna.service"])
        self.assertEqual(wynik["danaco-lex-instytucje"], ["danaco-lex-instytucje-api.service", "wspolna.service"])

    def test_porty_i_etap_jednostki(self) -> None:
        self.assertEqual(projects_runtime.porty_jednostki("Environment=PORT=3000\nExecStart=x --port 8080 127.0.0.1:9000 PORT=80"), [3000, 8080, 9000])
        self.assertEqual(projects_runtime.etap_jednostki("a-staging.service", ""), "staging")
        self.assertEqual(projects_runtime.etap_jednostki("a.service", "WorkingDirectory=/x/environments/staging/current"), "staging")
        self.assertEqual(projects_runtime.etap_jednostki("a.service", ""), "production")

    def test_adres_produkcji_wybiera_publiczna_domene_bez_www(self) -> None:
        adresy = [{"url": "http://127.0.0.1:1", "stage": "production", "source": "service", "scope": "local"},
                  {"url": "https://www.a.pl", "stage": "production", "source": "caddy-root", "scope": "public"},
                  {"url": "https://a.pl", "stage": "production", "source": "caddy-root", "scope": "public"}]
        self.assertEqual(projects_runtime.adres_produkcji(adresy), "https://a.pl")
        self.assertIsNone(projects_runtime.adres_produkcji([]))

    def test_etap_domeny(self) -> None:
        self.assertEqual(projects_runtime.etap_domeny("test.danaco-lex.pl"), "staging")
        self.assertEqual(projects_runtime.etap_domeny("danaco-lex.pl"), "production")


if __name__ == "__main__":
    unittest.main()
