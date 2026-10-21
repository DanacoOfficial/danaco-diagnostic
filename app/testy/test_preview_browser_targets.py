"""Rozpoznanie adresów produkcji i przedsionka (Caddy) oraz kandydatów (rejestry wydań, katalogi staging) na drzewie próbnym."""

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

TSV_GRUPA = """# czas UTC	etap	wydanie	commit	wynik	poprzednie
2026-10-01T10:00:00Z	staging	2026-10-01-aaaa1111	aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111	ok	-
2026-10-01T10:05:00Z	production	2026-10-01-aaaa1111	aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111	ok	-
2026-10-05T10:00:00Z	staging	2026-10-05-bbbb2222	bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222	ok	2026-10-01-aaaa1111
2026-10-06T09:00:00Z	staging	2026-10-06-cccc3333	cccc3333cccc3333cccc3333cccc3333cccc3333	blad	2026-10-05-bbbb2222
"""


class PodstawaCeli(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.katalog = Path(self._tmp.name)
        self.caddy = self.katalog / "Caddyfile"
        self.caddy.write_text(CADDYFILE, encoding="utf-8")
        self.projekty = self.katalog / "projekty"
        self.podglady = self.katalog / "previews"
        self.zrob_projekt_grupa()

    def zrob_projekt_grupa(self) -> None:
        env = self.projekty / "danaco-grupa" / "environments"
        for srodowisko, wydania in (("production", ["2026-10-01-aaaa1111"]), ("staging", ["2026-10-05-bbbb2222", "2026-10-06-cccc3333", "2026-10-01-aaaa1111"])):
            for wydanie in wydania:
                (env / srodowisko / "releases" / wydanie).mkdir(parents=True)
        (env / "production" / "current").symlink_to("releases/2026-10-01-aaaa1111")
        (env / "staging" / "current").symlink_to("releases/2026-10-05-bbbb2222")
        (env / "rollback").mkdir()
        (env / "rollback" / "releases.tsv").write_text(TSV_GRUPA, encoding="utf-8")
        (self.podglady / "danaco-grupa").mkdir(parents=True)
        (self.podglady / "danaco-grupa" / "index.html").write_text("<html></html>", encoding="utf-8")

    def cele(self, **dodatkowe) -> t.Cele:
        return t.zbierz_cele(serwer="danaco-server", pliki_caddy=[self.caddy], korzen_projektow=self.projekty, katalog_podgladow=self.podglady, drugi_serwer=None, teraz=1000.0, **dodatkowe)


class TestWitryny(PodstawaCeli):
    def witryna(self, host: str) -> t.Witryna:
        return self.cele().hosty()[host]

    def test_rozpoznaje_projekt_i_srodowisko_z_dziennika_i_root(self) -> None:
        self.assertEqual((self.witryna("grupa.example.pl").projekt, self.witryna("grupa.example.pl").srodowisko), ("danaco-grupa", "production"))
        self.assertEqual((self.witryna("www.grupa.example.pl").projekt, self.witryna("www.grupa.example.pl").srodowisko), ("danaco-grupa", "production"))
        self.assertEqual((self.witryna("test.grupa.example.pl").projekt, self.witryna("test.grupa.example.pl").srodowisko), ("danaco-grupa", "staging"))
        self.assertEqual((self.witryna("test.panel.example.pl").projekt, self.witryna("test.panel.example.pl").srodowisko), ("danaco-panel", "staging"))
        self.assertEqual(self.witryna("previews.example.pl").srodowisko, "previews")

    def test_pomija_adresy_ktore_nie_sa_zwyklymi_domenami(self) -> None:
        hosty = set(self.cele().hosty())
        self.assertFalse({"127.0.0.1", "wildcard.example.pl", "z-portem.example.pl", "localhost"} & hosty)
        self.assertTrue(all("*" not in h and ":" not in h for h in hosty))

    def test_uwierzytelnienie_pelne_czesciowe_i_poswiadczenie_znane(self) -> None:
        self.assertEqual((self.witryna("panel.example.pl").uwierzytelnienie, self.witryna("panel.example.pl").poswiadczenie), ("basic", None))
        self.assertEqual((self.witryna("previews.example.pl").uwierzytelnienie, self.witryna("previews.example.pl").poswiadczenie), ("basic", "previews"))
        self.assertEqual(self.witryna("test.panel.example.pl").uwierzytelnienie, "czesciowe")
        self.assertEqual(self.witryna("pobierz.example.pl").uwierzytelnienie, "czesciowe")
        self.assertEqual(self.witryna("grupa.example.pl").uwierzytelnienie, "brak")

    def test_lista_dozwolonych_hostow_to_tylko_konfiguracja_caddy(self) -> None:
        hosty = self.cele().hosty()
        self.assertIn("grupa.example.pl", hosty)
        for obcy in ("evil.example.org", "127.0.0.1", "localhost", "169.254.169.254"):
            self.assertNotIn(obcy, hosty)
        self.assertIsNone(t.host_dozwolony(self.cele(), "EVIL.example.org"))
        self.assertIsNotNone(t.host_dozwolony(self.cele(), "GRUPA.example.pl"))

    def test_adres_na_host(self) -> None:
        self.assertEqual(t.adres_na_host("https://Grupa.example.pl/a/b?x=1"), ("https", "grupa.example.pl", "/a/b?x=1"))
        self.assertEqual(t.adres_na_host("https://grupa.example.pl"), ("https", "grupa.example.pl", "/"))
        for zly in ("ftp://grupa.example.pl/", "https://u:p@grupa.example.pl/", "https://grupa.example.pl:8443/", "https://127.0.0.1/", "https://localhost/", "javascript:alert(1)", "//grupa.example.pl/", "", "https:///x", "https://[::1]/"):
            with self.subTest(zly=zly):
                self.assertIsNone(t.adres_na_host(zly))


class TestProjekty(PodstawaCeli):
    def projekt(self, nazwa: str = "danaco-grupa") -> dict:
        return next(p for p in self.cele().projekty if p["projekt"] == nazwa)

    def test_adresy_produkcji_i_przedsionka_z_caddy(self) -> None:
        p = self.projekt()
        self.assertEqual((p["produkcja_adres"], p["przedsionek_adres"]), ("https://www.grupa.example.pl/", "https://test.grupa.example.pl/"))
        self.assertEqual(p["produkcja_hosty"][:2], ["www.grupa.example.pl", "grupa.example.pl"])
        self.assertEqual(p["produkcja_hosty"][-1], "cloud.grupa.example.pl", "hosty usługowe na końcu")

    def test_kandydaci_z_rejestru_i_katalogow(self) -> None:
        p = self.projekt()
        self.assertEqual((p["produkcja"], p["przedsionek"]), ("2026-10-01-aaaa1111", "2026-10-05-bbbb2222"))
        stany = {w["id"]: w["stan"] for w in p["wydania"]}
        self.assertEqual(stany, {"2026-10-01-aaaa1111": "na-produkcji", "2026-10-05-bbbb2222": "w-przedsionku", "2026-10-06-cccc3333": "nieudany"})
        kandydat = next(w for w in p["wydania"] if w["stan"] == "w-przedsionku")
        self.assertEqual((kandydat["wersja"], kandydat["commit"], kandydat["data"], kandydat["adres"], kandydat["zrodlo_adresu"]), ("bbbb2222", "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222", "2026-10-05T10:00:00Z", "https://test.grupa.example.pl/", "przedsionek"))

    def test_wydanie_na_produkcji_ma_adres_produkcji_a_nieobecne_w_przedsionku_nie_ma_adresu(self) -> None:
        wydania = {w["id"]: w for w in self.projekt()["wydania"]}
        self.assertEqual((wydania["2026-10-01-aaaa1111"]["adres"], wydania["2026-10-01-aaaa1111"]["zrodlo_adresu"]), ("https://www.grupa.example.pl/", "produkcja"))
        self.assertIsNone(wydania["2026-10-06-cccc3333"]["adres"])

    def test_podglad_statyczny_gdy_brak_witryny_przedsionka(self) -> None:
        env = self.projekty / "danaco-bez-hosta" / "environments"
        (env / "staging" / "releases" / "r1").mkdir(parents=True)
        (env / "staging" / "current").symlink_to("releases/r1")
        (self.podglady / "danaco-bez-hosta").mkdir(parents=True)
        (self.podglady / "danaco-bez-hosta" / "index.html").write_text("x", encoding="utf-8")
        p = self.projekt("danaco-bez-hosta")
        self.assertEqual((p["wydania"][0]["adres"], p["wydania"][0]["zrodlo_adresu"]), ("https://previews.example.pl/danaco-bez-hosta/", "podglad-statyczny"))

    def test_rejestr_wydan_diagnostic_w_formacie_json(self) -> None:
        rollback = self.projekty / "danaco-panel" / "environments" / "production" / "releases" / "rollback"
        rollback.mkdir(parents=True)
        (self.projekty / "danaco-panel" / "environments" / "production" / "releases" / "abc1234").mkdir()
        rollback.joinpath("wydania.json").write_text(json.dumps([
            {"wersja": "abc1234", "produkcja_od": "2026-10-07T01:00:00Z", "commit": "abc1234" + "0" * 33, "test": "ok"},
            {"wersja": "def5678", "commit": "def5678" + "0" * 33, "test": "ok", "czas": "2026-10-08T01:00:00Z", "gotowa": True},
            {"wersja": "bad9999", "commit": "bad9999" + "0" * 33, "test": "nieudany", "czas": "2026-10-09T01:00:00Z"},
        ]), encoding="utf-8")
        p = self.projekt("danaco-panel")
        self.assertEqual(p["produkcja"], "abc1234")
        self.assertEqual({w["id"]: w["stan"] for w in p["wydania"]}, {"abc1234": "na-produkcji", "def5678": "kandydat", "bad9999": "nieudany"})

    def test_komponenty_z_osobnymi_rejestrami_dziedzicza_witryny_projektu_nadrzednego(self) -> None:
        env = self.projekty / "danaco-grupa-sklep"
        # komponent: environments/rollback/<komponent>/releases.tsv w projekcie danaco-grupa
        (self.projekty / "danaco-grupa" / "environments" / "rollback" / "sklep").mkdir()
        (self.projekty / "danaco-grupa" / "environments" / "rollback" / "sklep" / "releases.tsv").write_text(TSV_GRUPA, encoding="utf-8")
        del env
        self.assertIn("danaco-grupa-sklep", {p["projekt"] for p in self.cele().projekty})
        p = self.projekt("danaco-grupa-sklep")
        self.assertEqual((p["komponent"], p["produkcja_adres"]), ("sklep", "https://www.grupa.example.pl/"))

    def test_projekty_widoczne_tylko_w_caddy_maja_wpis_bez_rejestru(self) -> None:
        p = self.projekt("danaco-panel")
        self.assertEqual((p["wydania"], p["produkcja_adres"], p["przedsionek_adres"]), ([], "https://panel.example.pl/", "https://test.panel.example.pl/"))
        self.assertTrue(p.get("bez_rejestru"))

    def test_witryny_spoza_projektow_sa_osobno(self) -> None:
        inne = {w["host"] for w in self.cele().jako_dane()["inne_witryny"]}
        self.assertIn("previews.example.pl", inne)
        self.assertNotIn("grupa.example.pl", inne)

    def test_brak_katalogu_projektow_to_pusta_lista(self) -> None:
        self.assertEqual(t.projekty(self.katalog / "nie-ma"), [])

    def test_uszkodzone_pliki_rejestrow_nie_przerywaja_odczytu(self) -> None:
        (self.projekty / "danaco-grupa" / "environments" / "rollback" / "releases.tsv").write_bytes(b"\xff\xfe\x00zle\n\t\t\n")
        self.assertIn("danaco-grupa", {p["projekt"] for p in self.cele().projekty})

    def test_pamiec_podreczna_i_czas(self) -> None:
        a = t.cele_z_pamieci(serwer="danaco-server", pliki_caddy=[self.caddy], korzen_projektow=self.projekty, katalog_podgladow=self.podglady, drugi_serwer=None, teraz=5000.0)
        b = t.cele_z_pamieci(serwer="danaco-server", pliki_caddy=[self.caddy], korzen_projektow=self.projekty, katalog_podgladow=self.podglady, drugi_serwer=None, teraz=5001.0)
        c = t.cele_z_pamieci(serwer="danaco-server", pliki_caddy=[self.caddy], korzen_projektow=self.projekty, katalog_podgladow=self.podglady, drugi_serwer=None, teraz=5000.0 + t.PAMIEC_PODRECZNA_S + 1)
        self.assertIs(a, b)
        self.assertIsNot(a, c)


class TestDrugiSerwer(unittest.TestCase):
    def test_witryny_drugiego_serwera_z_drzewa_konfiguracji(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sites = Path(tmp) / "sites"
            sites.mkdir()
            (sites / "a.caddy").write_text("nexus.example.pl {\n\tlog {\n\t\toutput file /n/logs/danaco-nexus/nexus/production/caddy/a.log\n\t}\n\treverse_proxy 127.0.0.1:1\n}\n"
                                           "test-nexus.example.pl {\n\tlog {\n\t\toutput file /n/logs/danaco-nexus/nexus/staging/caddy/a.log\n\t}\n\treverse_proxy 127.0.0.1:2\n}\n", encoding="utf-8")
            witryny, bledy = t.witryny_drugiego_serwera("danaco-nexus", str(sites / "*.caddy"))
            self.assertEqual(bledy, [])
            self.assertEqual({(w.host, w.srodowisko, w.projekt, w.serwer) for w in witryny},
                             {("nexus.example.pl", "production", "danaco-nexus-nexus", "danaco-nexus"), ("test-nexus.example.pl", "staging", "danaco-nexus-nexus", "danaco-nexus")})

    def test_brak_plikow_to_blad_do_pokazania(self) -> None:
        witryny, bledy = t.witryny_drugiego_serwera("danaco-nexus", "/nie/ma/*.caddy")
        self.assertEqual(witryny, [])
        self.assertTrue(bledy)


if __name__ == "__main__":
    unittest.main()
