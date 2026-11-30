# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rozpoznanie adresów produkcji i stagingu (Caddy) oraz kandydatów (rejestry wydań, katalogi staging) na drzewie próbnym."""

import json
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import preview_browser_targets as t

CADDYFILE = """
{
	email x@example.pl
}
http://127.0.0.1:8079 {
	respond "ok"
}
grupa.example.pl, www.grupa.example.pl {
	log {
		output file /srv/logs/danaco-grupa/production/caddy/grupa.access.log
	}
	root * /srv/danaco-projects/danaco-grupa/environments/production/current/www
	file_server
}
cloud.grupa.example.pl {
	log {
		output file /srv/logs/danaco-grupa/production/caddy/cloud.access.log
	}
	reverse_proxy 127.0.0.1:8200
}
test.grupa.example.pl {
	root * /srv/danaco-projects/danaco-grupa/environments/staging/current/www
	file_server
}
panel.example.pl {
	log {
		output file /srv/logs/danaco-panel/production/caddy/panel.access.log
	}
	basic_auth {
		operator {$DANACO_CADDY_PANEL_HASH:abc}
	}
	reverse_proxy 127.0.0.1:9000
}
previews.example.pl {
	basic_auth {
		danaco-official {$DANACO_CADDY_PREVIEWS_HASH:abc}
	}
	root * /srv/previews
	file_server browse
}
test.panel.example.pl {
	log {
		output file /srv/logs/danaco-panel/staging/caddy/panel.access.log
	}
	basic_auth @z_zewnatrz {
		operator hash
	}
	reverse_proxy 127.0.0.1:9100
}
pobierz.example.pl {
	log {
		output file /srv/logs/danaco-panel/production/caddy/pobierz.access.log
	}
	handle_path /wydania/* {
		basic_auth {
			operator {$DANACO_CADDY_HUB_HASH:abc}
		}
		file_server
	}
	file_server
}
formularz.example.pl {
	log {
		output file /srv/logs/danaco-panel/staging/caddy/formularz.access.log
	}
	handle {
		respond <<HTML
			<form method="get"><input name="haslo"></form>
			HTML 401
	}
}
:80 {
	respond "domyslna"
}
https://*.wildcard.example.pl {
	respond "x"
}
https://z-portem.example.pl:8443 {
	respond "x"
}
127.0.0.1:9999 {
	respond "x"
}
"""

REGISTRY = """# czas UTC	etap	wydanie	commit	wynik	poprzednie
2026-10-01T10:00:00Z	staging	2026-10-01-aaaa1111	aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111	ok	-
2026-10-01T10:05:00Z	production	2026-10-01-aaaa1111	aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111	ok	-
2026-10-05T10:00:00Z	staging	2026-10-05-bbbb2222	bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222	ok	2026-10-01-aaaa1111
2026-10-06T09:00:00Z	staging	2026-10-06-cccc3333	cccc3333cccc3333cccc3333cccc3333cccc3333	blad	2026-10-05-bbbb2222
"""


class TargetsBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.directory = Path(self._tmp.name)
        self.caddy = self.directory / "Caddyfile"
        self.caddy.write_text(CADDYFILE, encoding="utf-8")
        self.projects = self.directory / "projects"
        self.previews = self.directory / "previews"
        self.make_group_project()

    def make_group_project(self) -> None:
        env = self.projects / "danaco-grupa" / "environments"
        for environment, releases in (("production", ["2026-10-01-aaaa1111"]), ("staging", ["2026-10-05-bbbb2222", "2026-10-06-cccc3333", "2026-10-01-aaaa1111"])):
            for release in releases:
                (env / environment / "releases" / release).mkdir(parents=True)
        (env / "production" / "current").symlink_to("releases/2026-10-01-aaaa1111")
        (env / "staging" / "current").symlink_to("releases/2026-10-05-bbbb2222")
        (env / "rollback").mkdir()
        (env / "rollback" / "releases.tsv").write_text(REGISTRY, encoding="utf-8")
        (self.previews / "danaco-grupa").mkdir(parents=True)
        (self.previews / "danaco-grupa" / "index.html").write_text("<html></html>", encoding="utf-8")

    def targets(self, **extra) -> t.Targets:
        return t.collect_targets(server="danaco-server", caddy_files=[self.caddy], projects_root=self.projects, previews_dir=self.previews, peer=None, now=1000.0, **extra)


class TestSites(TargetsBase):
    def site(self, host: str) -> t.Site:
        return self.targets().hosts()[host]

    def test_recognizes_project_and_environment_from_log_and_root(self) -> None:
        self.assertEqual((self.site("grupa.example.pl").project, self.site("grupa.example.pl").environment), ("danaco-grupa", "production"))
        self.assertEqual((self.site("www.grupa.example.pl").project, self.site("www.grupa.example.pl").environment), ("danaco-grupa", "production"))
        self.assertEqual((self.site("test.grupa.example.pl").project, self.site("test.grupa.example.pl").environment), ("danaco-grupa", "staging"))
        self.assertEqual((self.site("test.panel.example.pl").project, self.site("test.panel.example.pl").environment), ("danaco-panel", "staging"))
        self.assertEqual(self.site("previews.example.pl").environment, "previews")

    def test_skips_addresses_that_are_not_plain_domains(self) -> None:
        hosts = set(self.targets().hosts())
        self.assertFalse({"127.0.0.1", "wildcard.example.pl", "z-portem.example.pl", "localhost"} & hosts)
        self.assertTrue(all("*" not in h and ":" not in h for h in hosts))

    def test_full_and_partial_auth_and_known_credential(self) -> None:
        self.assertEqual((self.site("panel.example.pl").auth, self.site("panel.example.pl").credential), ("basic", None))
        self.assertEqual((self.site("previews.example.pl").auth, self.site("previews.example.pl").credential), ("basic", "previews"))
        self.assertEqual(self.site("test.panel.example.pl").auth, "partial")
        self.assertEqual(self.site("pobierz.example.pl").auth, "partial")
        self.assertEqual((self.site("formularz.example.pl").auth, self.site("formularz.example.pl").credential), ("partial", None), "strona z hasłem w formularzu (odpowiedź 401)")
        self.assertEqual(self.site("grupa.example.pl").auth, "none")

    def test_allowed_hosts_come_only_from_caddy_configuration(self) -> None:
        hosts = self.targets().hosts()
        self.assertIn("grupa.example.pl", hosts)
        for foreign in ("evil.example.org", "127.0.0.1", "localhost", "169.254.169.254"):
            self.assertNotIn(foreign, hosts)
        self.assertIsNone(t.allowed_host(self.targets(), "EVIL.example.org"))
        self.assertIsNotNone(t.allowed_host(self.targets(), "GRUPA.example.pl"))

    def test_split_address(self) -> None:
        self.assertEqual(t.split_address("https://Grupa.example.pl/a/b?x=1"), ("https", "grupa.example.pl", "/a/b?x=1"))
        self.assertEqual(t.split_address("https://grupa.example.pl"), ("https", "grupa.example.pl", "/"))
        for bad in ("ftp://grupa.example.pl/", "https://u:p@grupa.example.pl/", "https://grupa.example.pl:8443/", "https://127.0.0.1/", "https://localhost/", "javascript:alert(1)", "//grupa.example.pl/", "", "https:///x", "https://[::1]/"):
            with self.subTest(bad=bad):
                self.assertIsNone(t.split_address(bad))


class TestProjects(TargetsBase):
    def project(self, name: str = "danaco-grupa") -> dict:
        return next(p for p in self.targets().projects if p["project"] == name)

    def test_production_and_staging_addresses_from_caddy(self) -> None:
        p = self.project()
        self.assertEqual((p["production_url"], p["staging_url"]), ("https://www.grupa.example.pl/", "https://test.grupa.example.pl/"))
        self.assertEqual(p["production_hosts"][:2], ["www.grupa.example.pl", "grupa.example.pl"])
        self.assertEqual(p["production_hosts"][-1], "cloud.grupa.example.pl", "hosty usługowe na końcu")

    def test_candidates_from_registry_and_directories(self) -> None:
        p = self.project()
        self.assertEqual((p["production"], p["staging"]), ("2026-10-01-aaaa1111", "2026-10-05-bbbb2222"))
        states = {r["id"]: r["state"] for r in p["releases"]}
        self.assertEqual(states, {"2026-10-01-aaaa1111": "production", "2026-10-05-bbbb2222": "staging", "2026-10-06-cccc3333": "failed"})
        candidate = next(r for r in p["releases"] if r["state"] == "staging")
        self.assertEqual((candidate["version"], candidate["commit"], candidate["date"], candidate["url"], candidate["url_source"]),
                         ("bbbb2222", "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222", "2026-10-05T10:00:00Z", "https://test.grupa.example.pl/", "staging"))

    def test_production_release_has_the_production_address_and_others_none(self) -> None:
        releases = {r["id"]: r for r in self.project()["releases"]}
        self.assertEqual((releases["2026-10-01-aaaa1111"]["url"], releases["2026-10-01-aaaa1111"]["url_source"]), ("https://www.grupa.example.pl/", "production"))
        self.assertIsNone(releases["2026-10-06-cccc3333"]["url"])

    def test_static_preview_when_there_is_no_staging_site(self) -> None:
        env = self.projects / "danaco-no-host" / "environments"
        (env / "staging" / "releases" / "r1").mkdir(parents=True)
        (env / "staging" / "current").symlink_to("releases/r1")
        (self.previews / "danaco-no-host").mkdir(parents=True)
        (self.previews / "danaco-no-host" / "index.html").write_text("x", encoding="utf-8")
        p = self.project("danaco-no-host")
        self.assertEqual((p["releases"][0]["url"], p["releases"][0]["url_source"]), ("https://previews.example.pl/danaco-no-host/", "static-preview"))

    def test_diagnostic_style_json_registry(self) -> None:
        rollback = self.projects / "danaco-panel" / "environments" / "production" / "releases" / "rollback"
        rollback.mkdir(parents=True)
        (self.projects / "danaco-panel" / "environments" / "production" / "releases" / "abc1234").mkdir()
        rollback.joinpath("wydania.json").write_text(json.dumps([
            {"wersja": "abc1234", "produkcja_od": "2026-10-07T01:00:00Z", "commit": "abc1234" + "0" * 33, "test": "ok"},
            {"wersja": "def5678", "commit": "def5678" + "0" * 33, "test": "ok", "czas": "2026-10-08T01:00:00Z", "gotowa": True},
            {"wersja": "bad9999", "commit": "bad9999" + "0" * 33, "test": "nieudany", "czas": "2026-10-09T01:00:00Z"},
        ]), encoding="utf-8")
        p = self.project("danaco-panel")
        self.assertEqual(p["production"], "abc1234")
        self.assertEqual({r["id"]: r["state"] for r in p["releases"]}, {"abc1234": "production", "def5678": "candidate", "bad9999": "failed"})

    def test_components_with_separate_registries_inherit_the_parent_sites(self) -> None:
        (self.projects / "danaco-grupa" / "environments" / "rollback" / "shop").mkdir()
        (self.projects / "danaco-grupa" / "environments" / "rollback" / "shop" / "releases.tsv").write_text(REGISTRY, encoding="utf-8")
        self.assertIn("danaco-grupa-shop", {p["project"] for p in self.targets().projects})
        p = self.project("danaco-grupa-shop")
        self.assertEqual((p["component"], p["production_url"]), ("shop", "https://www.grupa.example.pl/"))

    def test_projects_visible_only_in_caddy_have_an_entry_without_registry(self) -> None:
        p = self.project("danaco-panel")
        self.assertEqual((p["releases"], p["production_url"], p["staging_url"]), ([], "https://panel.example.pl/", "https://test.panel.example.pl/"))
        self.assertTrue(p.get("no_registry"))

    def test_sites_outside_projects_are_listed_separately(self) -> None:
        other = {s["host"] for s in self.targets().as_data()["other_sites"]}
        self.assertIn("previews.example.pl", other)
        self.assertNotIn("grupa.example.pl", other)

    def test_missing_projects_directory_gives_an_empty_list(self) -> None:
        self.assertEqual(t.list_projects(self.directory / "nie-ma"), [])

    def test_damaged_registry_files_do_not_stop_the_read(self) -> None:
        (self.projects / "danaco-grupa" / "environments" / "rollback" / "releases.tsv").write_bytes(b"\xff\xfe\x00zle\n\t\t\n")
        self.assertIn("danaco-grupa", {p["project"] for p in self.targets().projects})

    def test_cache_and_time(self) -> None:
        arguments = dict(server="danaco-server", caddy_files=[self.caddy], projects_root=self.projects, previews_dir=self.previews, peer=None)
        a = t.cached_targets(**arguments, now=5000.0)
        b = t.cached_targets(**arguments, now=5001.0)
        c = t.cached_targets(**arguments, now=5000.0 + t.CACHE_SECONDS + 1)
        self.assertIs(a, b)
        self.assertIsNot(a, c)


class TestPeerServer(unittest.TestCase):
    def test_sites_of_the_peer_from_the_configuration_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sites_dir = Path(tmp) / "sites"
            sites_dir.mkdir()
            (sites_dir / "a.caddy").write_text("nexus.example.pl {\n\tlog {\n\t\toutput file /n/logs/danaco-nexus/nexus/production/caddy/a.log\n\t}\n\treverse_proxy 127.0.0.1:1\n}\n"
                                               "test-nexus.example.pl {\n\tlog {\n\t\toutput file /n/logs/danaco-nexus/nexus/staging/caddy/a.log\n\t}\n\treverse_proxy 127.0.0.1:2\n}\n", encoding="utf-8")
            sites, errors = t.peer_sites("danaco-nexus", str(sites_dir / "*.caddy"))
            self.assertEqual(errors, [])
            self.assertEqual({(s.host, s.environment, s.project, s.server) for s in sites},
                             {("nexus.example.pl", "production", "danaco-nexus-nexus", "danaco-nexus"), ("test-nexus.example.pl", "staging", "danaco-nexus-nexus", "danaco-nexus")})

    def test_missing_files_are_an_error_to_show(self) -> None:
        sites, errors = t.peer_sites("danaco-nexus", "/nie/ma/*.caddy")
        self.assertEqual(sites, [])
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
