# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import platforms_catalog, platforms_collect, platforms_rating
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.platforms_settings import PlatformsSettings, PlatformsSettingsError, from_dict
from danaco_diagnostic.settings import BladUstawien, z_slownika

from . import platforms_helpers as p
from .base import ustawienia_probne


def platforma(listing: dict, identyfikator: str) -> dict:
    return next(x for x in listing["platformy"] if x["id"] == identyfikator)


class TestUstawien(unittest.TestCase):
    def test_brak_pola_daje_wartosci_domyslne(self) -> None:
        self.assertEqual(from_dict(None), PlatformsSettings())
        self.assertTrue(from_dict({}).enabled)

    def test_poprawne_pola_sa_przyjete(self) -> None:
        wynik = from_dict({
            "enabled": True, "tls_warning_days": 20, "tls_critical_days": 5, "disabled": ["lynx"],
            "definitions": [{"id": "nowa", "name": "Nowa", "hosts": ["Nowa.Example.pl"], "units": ["nowa-*"], "databases": [{"id": "pg", "unit": "nowa-pg.service", "kind": "postgresql", "path": "/a/b"}]}],
            "assignments": {"units": {"x.service": "lex"}, "hosts": {"X.example.pl": "lex"}}, "database_paths": {"x.service": "/dane"}, "database_size_ttl_s": 300,
            "services": [{"id": "api", "name": "API", "kind": "api", "targets": ["https:api.example.pl"]}], "disabled_services": ["hub"],
        })
        self.assertEqual((wynik.tls_warning_days, wynik.tls_critical_days, wynik.disabled, wynik.database_size_ttl_s), (20, 5, ("lynx",), 300))
        self.assertEqual(wynik.definitions[0].fields["hosts"], ("nowa.example.pl",))
        self.assertEqual(wynik.assignments.hosts, (("x.example.pl", "lex"),))
        self.assertEqual(wynik.database_paths, {"x.service": "/dane"})

    def test_niepoprawne_pola_sa_odrzucone_z_komunikatem(self) -> None:
        zle = [
            ({"nieznane": 1}, "platforms"), ({"enabled": "tak"}, "platforms.enabled"), ({"tls_warning_days": 3, "tls_critical_days": 3}, "tls_critical_days"),
            ({"definitions": [{"id": "Zle Id"}]}, "definitions[0].id"), ({"definitions": [{"id": "a", "obce": 1}]}, "definitions[0]"),
            ({"definitions": [{"id": "a", "hosts": ["zły host"]}]}, "definitions[0].hosts"), ({"definitions": [{"id": "a"}, {"id": "a"}]}, "powtarza"),
            ({"definitions": [{"id": "a", "databases": [{"id": "d"}]}]}, "dokładnie jedno źródło"),
            ({"definitions": [{"id": "a", "databases": [{"id": "d", "unit": "u.service", "path": "względna"}]}]}, "ścieżką bezwzględną"),
            ({"assignments": {"units": {"x": "Zła Platforma"}}}, "assignments.units"), ({"assignments": {"obce": {}}}, "assignments"),
            ({"database_paths": {"x": "../etc"}}, "database_paths"), ({"services": [{"id": "s", "kind": "nieznany"}]}, "services[0].kind"),
            ({"disabled": ["Zle"]}, "disabled"), ({"database_size_ttl_s": 1}, "database_size_ttl_s"),
        ]
        for dane, fragment in zle:
            with self.subTest(dane=dane), self.assertRaises(PlatformsSettingsError) as blad:
                from_dict(dane)
            self.assertIn(fragment, str(blad.exception))

    def test_ustawienia_serwera_przyjmuja_pole_platforms_i_odrzucaja_blad(self) -> None:
        with tempfile.TemporaryDirectory() as katalog:
            u = ustawienia_probne(Path(katalog), platforms={"tls_warning_days": 30})
            self.assertEqual(u.platforms.tls_warning_days, 30)
            self.assertEqual(ustawienia_probne(Path(katalog)).platforms, PlatformsSettings())
            with self.assertRaises(BladUstawien) as blad:
                ustawienia_probne(Path(katalog), platforms={"tls_warning_days": "dużo"})
            self.assertIn("platforms.tls_warning_days", str(blad.exception))
            with self.assertRaises(BladUstawien):
                z_slownika({"wyjscie": "/x", "platform": {}})


class TestKatalogu(unittest.TestCase):
    def setUp(self) -> None:
        self.katalog = platforms_catalog.build_catalog()

    def test_domyslne_platformy_obejmuja_realna_liste(self) -> None:
        self.assertEqual(
            [x.id for x in self.katalog.platforms],
            ["nexus-2", "nexus-1", "mail", "e-kancelaria", "lex-institutions", "lex", "pilot", "core", "lynx", "console", "aio", "too", "diagnostic", "group"],
        )
        self.assertEqual(len({x.id for x in self.katalog.platforms}), len(self.katalog.platforms))

    def test_hosty_trafiaja_do_wlasciwych_platform(self) -> None:
        oczekiwane = {
            "danaco-lex.pl": "lex", "test.danaco-lex.pl": "lex", "mta-sts.danaco-lex.pl": "mail", "autoconfig.danaco-group.pl": "mail", "mail.danaco-core.pl": "mail",
            "mail.danaco-nexus.pl": "nexus-1", "app.danaco-nexus.pl": "nexus-1", "nexus.mail.pl": "nexus-1", "e-kancelaria.app": "e-kancelaria", "api.e-kancelaria.app": "e-kancelaria",
            "e-kancelaria.online": "e-kancelaria", "hub.danaco-core.pl": "pilot", "mcp.danaco-core.pl": "core", "cloud.danaco-core.pl": "core", "console2.danaco-group.pl": "console",
            "pobierz.danaco-group.pl": "console", "admin.danaco-group.pl": "aio", "too.danaco-group.pl": "too", "diagnostyka.danaco-group.pl": "diagnostic",
            "www.danaco-group.pl": "group", "cloud.danaco-group.pl": "group", "test.danaco-group.pl": "group", "hp.danaco-group.pl": None, "previews.danaco-group.pl": None,
            "naharnowicz.com.pl": None,
        }
        for host, platforma_ in oczekiwane.items():
            with self.subTest(host=host):
                self.assertEqual(self.katalog.platform_for_host(host), platforma_)

    def test_uslugi_trafiaja_do_platform_po_nazwie_i_katalogu_projektu(self) -> None:
        oczekiwane = {
            "danaco-lex-api.service": "lex", "danaco-lex-pdf.service": "lex", "danaco-postgresql-18.service": "lex", "danaco-instytucje-api.service": "lex-institutions",
            "danaco-e-kancelaria-instytucje-proxy.service": "e-kancelaria", "e-kancelaria.service": "e-kancelaria", "danaco-core-mail.service": "mail", "danaco-mail-server.service": "mail",
            "danaco-mcp.service": "core", "danaco-core-cloud-backup.service": "core", "danaco-hub.service": "pilot", "danaco-nexus-2-postgres-ci.service": "nexus-2",
            "danaco-nexus-api.service": "nexus-1", "nexus-one@production.service": "nexus-1", "danaco-aio-backup.service": "aio", "danaco-too-postgresql.service": "too", "ssh.service": None,
        }
        for jednostka, platforma_ in oczekiwane.items():
            with self.subTest(jednostka=jednostka):
                self.assertEqual(self.katalog.platform_for_unit(jednostka), platforma_)
        self.assertEqual(self.katalog.platform_for_unit("obca.service", "/danaco-server/danaco-projects/danaco-lynx/environments/production/current/x"), "lynx")
        self.assertIsNone(self.katalog.platform_for_unit("obca.service", "/tmp/x"))

    def test_kontenery_trafiaja_do_platform_po_nazwie_i_projekcie_compose(self) -> None:
        self.assertEqual(self.katalog.platform_for_container("qdrant"), "lex")
        self.assertEqual(self.katalog.platform_for_container("danaco-collabora", "danaco-collabora"), "group")
        self.assertEqual(self.katalog.platform_for_container("nextcloud-app", "danaco-group"), "group")
        self.assertEqual(self.katalog.platform_for_container("danaco-aio-redis-1"), "aio")
        self.assertIsNone(self.katalog.platform_for_container("kui-proba-1011"))

    def test_rodzaj_bazy_z_nazwy_uslugi_i_obrazu(self) -> None:
        self.assertEqual(platforms_catalog.database_kind("danaco-nexus-postgres.service"), "postgresql")
        self.assertEqual(platforms_catalog.database_kind("danaco-nexus-valkey.service"), "valkey")
        self.assertIsNone(platforms_catalog.database_kind("danaco-nexus-2-postgres-ci-cleanup.service"))
        self.assertIsNone(platforms_catalog.database_kind("danaco-notify@danaco-postgresql-18.service.service"))
        self.assertEqual(platforms_catalog.database_kind("x", "postgres:16-alpine"), "postgresql")
        self.assertEqual(platforms_catalog.database_kind("x", "minio/minio:RELEASE.2025@sha256:abc"), "minio")
        self.assertIsNone(platforms_catalog.database_kind("db", "nextcloud:34-apache"))

    def test_ustawienia_zmieniaja_katalog(self) -> None:
        ust = from_dict({
            "disabled": ["lynx"], "definitions": [{"id": "lex", "hosts": ["inny.example.pl"]}, {"id": "nowa", "name": "Nowa", "units": ["nowa-*"]}, {"id": "bez-nazwy", "units": ["x"]}],
            "assignments": {"units": {"danaco-lex-api.service": "nowa", "x.service": "nieistniejaca"}, "hosts": {"mcp.danaco-core.pl": "lex"}},
            "services": [{"id": "mcp", "address": "mcp.example.pl"}, {"id": "nowa-usluga", "name": "Nowa", "kind": "api", "targets": ["https:a.example.pl"]}, {"id": "zla", "name": "Z"}],
            "disabled_services": ["hub"],
        })
        katalog = platforms_catalog.build_catalog(ust)
        self.assertNotIn("lynx", [x.id for x in katalog.platforms])
        self.assertEqual(katalog.platform("lex").hosts, ("inny.example.pl",))
        self.assertEqual(katalog.platform("lex").units, ("danaco-lex-*", "danaco-postgresql-*"), "pole niepodane w ustawieniach zostaje z wartości domyślnych")
        self.assertEqual(katalog.platform("nowa").units, ("nowa-*",))
        self.assertEqual(katalog.platform_for_unit("danaco-lex-api.service"), "nowa", "jawne przypisanie wygrywa z wykryciem")
        self.assertEqual(katalog.platform_for_host("mcp.danaco-core.pl"), "lex")
        self.assertIsNone(katalog.platform_for_host("danaco-lex.pl"), "zmienione hosty zastępują domyślne")
        self.assertEqual(next(s for s in katalog.services if s.id == "mcp").address, "mcp.example.pl")
        self.assertIn("nowa-usluga", [s.id for s in katalog.services])
        self.assertNotIn("hub", [s.id for s in katalog.services])
        ostrzezenia = " ".join(katalog.warnings)
        for fragment in ("bez-nazwy", "nieistniejaca", "zla"):
            self.assertIn(fragment, ostrzezenia)


class TestOceny(unittest.TestCase):
    def test_usluga(self) -> None:
        r = platforms_rating.rate_unit
        self.assertEqual(r(p.usluga("a.service")), "ok")
        self.assertEqual(r(p.usluga("a.service", stan="awaria")), "critical")
        self.assertEqual(r(p.usluga("a.service", stan="awaria", waznosc="narzedzie")), "warning")
        self.assertEqual(r(p.usluga("a.service", stan="zatrzymana", dodatkowa=True)), "neutral")
        self.assertEqual(r(p.usluga("a.service", stan="zatrzymana")), "critical")
        self.assertEqual(r(p.usluga("a.service", stan="uruchamia", pod_stan="auto-restart")), "critical")
        self.assertEqual(r(p.usluga("a.service", stan="uruchamia", wyzwalacze=["a.timer"])), "neutral")
        self.assertEqual(r(p.usluga("a-staging.service", stan="awaria")), "warning", "środowisko testowe nie przekracza ostrzeżenia")

    def test_kontener(self) -> None:
        r = platforms_rating.rate_container
        self.assertEqual(r(p.kontener("a")), "ok")
        self.assertEqual(r(p.kontener("a", zdrowie="chory")), "critical")
        self.assertEqual(r(p.kontener("a", oom=True)), "warning")
        self.assertEqual(r(p.kontener("a", stan="restartuje")), "critical")
        self.assertEqual(r(p.kontener("a", stan="zatrzymany")), "critical")
        self.assertEqual(r(p.kontener("a", stan="zatrzymany", restart_polityka="no")), "neutral")
        self.assertEqual(r(p.kontener("kui-proba-1", stan="restartuje")), "warning")

    def test_certyfikat_i_najgorszy_stan(self) -> None:
        self.assertEqual([platforms_rating.rate_certificate(d, 14, 3) for d in (60, 14, 10, 3, 0, -1, None)], ["ok", "warning", "warning", "critical", "critical", "critical", "ok"])
        self.assertEqual(platforms_rating.worst(["ok", "unknown", "warning"]), "warning")
        self.assertEqual(platforms_rating.worst(["ok", "unknown"]), "unknown")
        self.assertEqual(platforms_rating.worst([]), "ok")

    def test_cel_strony(self) -> None:
        c = p.cel("a.pl")
        self.assertEqual(platforms_rating.rate_target(c, p.wynik(c), False), "ok")
        self.assertEqual(platforms_rating.rate_target(c, p.wynik(c, stan="blad"), False), "critical")
        self.assertEqual(platforms_rating.rate_target(p.cel("a.pl", poziom_maks="ostrzezenie"), p.wynik(c, stan="blad"), False), "warning")
        self.assertEqual(platforms_rating.rate_target(p.cel("a.pl", poziom_maks="informacja"), p.wynik(c, stan="blad"), False), "ok")
        self.assertEqual(platforms_rating.rate_target(c, p.wynik(c, stan="uwaga"), False), "warning")
        self.assertEqual(platforms_rating.rate_target(c, p.wynik(c, stan="nieznany"), False), "unknown")
        self.assertEqual(platforms_rating.rate_target(c, None, False), "unknown")
        self.assertEqual(platforms_rating.rate_target(c, p.wynik(c), True), "unknown")
        self.assertEqual(platforms_rating.rate_target(p.cel("t.a.pl", grupa="testowe"), p.wynik(c, stan="blad"), False), "warning")


class TestModelu(unittest.TestCase):
    def test_stan_bazowy_jest_zdrowy_dla_platform_z_danymi(self) -> None:
        lista = p.model().listing()
        for identyfikator in ("lex", "e-kancelaria", "mail", "group", "aio", "core", "console", "too", "pilot", "lynx", "diagnostic", "nexus-1", "lex-institutions"):
            with self.subTest(platforma=identyfikator):
                self.assertEqual(platforma(lista, identyfikator)["stan"], "ok", platforma(lista, identyfikator)["powody"])
        self.assertEqual(platforma(lista, "nexus-2")["uslugi"]["razem"], 1)
        self.assertEqual({s["serwer"] for s in lista["serwery"]}, {p.SERVER, p.NEXUS})
        self.assertEqual({h["host"] for h in lista["nieprzypisane"]["hosty"]}, {"hp.danaco-group.pl"})
        self.assertEqual([k["nazwa"] for k in lista["nieprzypisane"]["kontenery"]], ["kui-proba-1011"])

    def test_licznik_skladnikow_i_wersja_platformy(self) -> None:
        lex = platforma(p.model().listing(), "lex")
        self.assertEqual(lex["strony"], {"razem": 2, "ok": 2, "uwaga": 0, "blad": 0, "nieznany": 0, "testowe": 1})
        self.assertEqual((lex["uslugi"]["razem"], lex["uslugi"]["dziala"], lex["uslugi"]["zatrzymane"]), (6, 6, 1))
        self.assertEqual(lex["kontenery"]["razem"], 1)
        self.assertEqual(lex["bazy"]["razem"], 2)
        self.assertEqual(lex["bazy"]["rozmiar_b"], int(41.5 * p.GB) + int(6.2 * p.GB))
        self.assertFalse(lex["bazy"]["rozmiar_niepelny"])
        self.assertEqual(lex["wersja"]["wydanie"], "2026-10-14-990814b4")
        self.assertEqual(lex["certyfikat"]["min_dni"], 60)
        self.assertEqual((lex["projekt"], lex["odwiedziny_host"], lex["serwery"]), ("danaco-lex", "danaco-lex.pl", [p.SERVER]))

    def test_awaria_uslugi_daje_stan_krytyczny_i_powod(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_usluge(stan, p.SERVER, "danaco-lex-query.service").update(stan="awaria", pod_stan="failed")
        lex = platforma(p.model(stan).listing(), "lex")
        self.assertEqual(lex["stan"], "critical")
        self.assertEqual(lex["uslugi"]["problem"], 1)
        self.assertEqual([r for r in lex["powody"] if r["skladnik"] == "uslugi"][0]["tekst"], "Nie działa: danaco-lex-query.service.")
        self.assertEqual(platforma(p.model(stan).listing(), "e-kancelaria")["stan"], "ok", "awaria jednej platformy nie psuje innych")

    def test_oceny_skladnikow_wybieraja_najgorszy_stan(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_wynik(stan, "https:www.danaco-lex.pl").update(stan="uwaga")
        p.znajdz_kontener(stan, p.SERVER, "qdrant").update(zdrowie="chory")
        lex = platforma(p.model(stan).listing(), "lex")
        self.assertEqual(lex["stan"], "critical")
        self.assertEqual({r["skladnik"]: r["poziom"] for r in lex["powody"]}, {"strony": "warning", "kontenery": "critical", "bazy": "critical"}, "chory Qdrant to kontener i baza naraz")

    def test_strona_nie_odpowiada_w_zaleznosci_od_poziomu_celu(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_wynik(stan, "https:danaco-lex.pl").update(stan="blad", kod=502, powody=["Odpowiedź 502."])
        self.assertEqual(platforma(p.model(stan).listing(), "lex")["stan"], "critical")
        stan = p.stan_bazowy()
        p.znajdz_wynik(stan, "https:mta-sts.danaco-lex.pl").update(stan="blad")
        self.assertEqual(platforma(p.model(stan).listing(), "mail")["stan"], "warning", "cel o poziomie ostrzeżenia nie daje stanu krytycznego")

    def test_certyfikaty_daja_ostrzezenie_i_stan_krytyczny(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_wynik(stan, "https:danaco-lex.pl").update(certyfikat_dni=10)
        lex = platforma(p.model(stan).listing(), "lex")
        self.assertEqual((lex["stan"], lex["certyfikat"]["min_dni"], lex["certyfikat"]["host"]), ("warning", 10, "danaco-lex.pl"))
        self.assertEqual(lex["powody"][0]["skladnik"], "certyfikaty")
        p.znajdz_wynik(stan, "https:danaco-lex.pl").update(certyfikat_dni=2)
        self.assertEqual(platforma(p.model(stan).listing(), "lex")["stan"], "critical")
        self.assertEqual(platforma(p.model(stan, tls_warning_days=30, tls_critical_days=20).listing(), "lex")["stan"], "critical")
        stan2 = p.stan_bazowy()
        p.znajdz_wynik(stan2, "https:danaco-lex.pl").update(certyfikat_dni=25)
        self.assertEqual(platforma(p.model(stan2).listing(), "lex")["stan"], "ok")
        self.assertEqual(platforma(p.model(stan2, tls_warning_days=30, tls_critical_days=5).listing(), "lex")["stan"], "warning")

    def test_baza_zatrzymana_i_brak_jednostki(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_usluge(stan, p.SERVER, "danaco-too-postgresql.service").update(stan="zatrzymana", pod_stan="dead")
        too = platforma(p.model(stan).listing(), "too")
        self.assertEqual(too["stan"], "critical")
        self.assertEqual(too["bazy"]["problem"], 1)
        stan = p.stan_bazowy()
        stan["serwery"][p.SERVER]["uslugi"] = [u for u in stan["serwery"][p.SERVER]["uslugi"] if u["jednostka"] != "danaco-postgresql-18.service"]
        baza = p.model(stan).detail("lex")["bazy"][0]
        self.assertEqual((baza["ocena"], baza["powod"]), ("unknown", "Usługi bazy nie ma na liście usług serwera."))

    def test_bazy_wykryte_w_kontenerach_maja_rozmiar_z_pomiaru(self) -> None:
        aio = p.model().detail("aio")
        bazy = {b["nazwa_zrodla"]: b for b in aio["bazy"]}
        self.assertEqual(set(bazy), {"danaco-aio-postgres-1", "danaco-aio-redis-1", "danaco-aio-minio-1"})
        self.assertEqual(bazy["danaco-aio-postgres-1"]["rozmiar_b"], int(0.2 * p.GB))
        self.assertEqual(bazy["danaco-aio-postgres-1"]["rodzaj"], "postgresql")
        self.assertIsNone(bazy["danaco-aio-redis-1"]["rozmiar_b"])
        self.assertIn("jeszcze trwa", bazy["danaco-aio-redis-1"]["rozmiar_powod"])
        self.assertEqual(aio["platforma"]["bazy"]["rozmiar_niepelny"], True)

    def test_baza_zewnetrzna_bierze_stan_z_celu_stron(self) -> None:
        stan = p.stan_bazowy()
        d1 = [b for b in p.model(stan).detail("e-kancelaria")["bazy"] if b["rodzaj"] == "d1"][0]
        self.assertEqual((d1["zrodlo"], d1["ocena"], d1["stan"], d1["rozmiar_b"]), ("zewnetrzna", "ok", "dziala", None))
        p.znajdz_wynik(stan, "https:api.e-kancelaria.app/health").update(stan="blad")
        e = platforma(p.model(stan).listing(), "e-kancelaria")
        self.assertEqual(e["stan"], "critical")
        self.assertEqual({r["skladnik"] for r in e["powody"]}, {"strony", "bazy"})

    def test_serwer_niedostepny_daje_brak_danych_a_nie_falszywy_blad(self) -> None:
        stan = p.stan_bazowy()
        stan["serwery"][p.NEXUS] = {"serwer": p.NEXUS, "osiagalny": False, "powod": "Brak połączenia.", "ostatni_stan": None}
        lista = p.model(stan).listing()
        nexus = platforma(lista, "nexus-1")
        self.assertEqual(nexus["stan"], "unknown")
        self.assertIn("nie odpowiada", nexus["powody"][0]["tekst"])
        self.assertEqual(nexus["uslugi"]["razem"], 0)
        self.assertEqual(platforma(lista, "lex")["stan"], "ok")
        self.assertEqual(platforma(lista, "diagnostic")["stan"], "unknown", "Diagnostic działa na obu serwerach, więc brak jednego to brak danych")
        wylaczony = p.stan_bazowy()
        wylaczony["serwery"][p.NEXUS] = {"serwer": p.NEXUS, "osiagalny": False, "wylaczony": True, "ostatni_stan": None}
        self.assertEqual(platforma(p.model(wylaczony).listing(), "diagnostic")["stan"], "ok", "serwer wyłączony celowo nie obniża oceny")

    def test_nieaktualne_sprawdzanie_stron_to_brak_danych(self) -> None:
        stan = p.stan_bazowy()
        for serwer in stan["serwery"].values():
            serwer["strony"]["zmierzono"] = "2026-10-20T10:00:00Z"
        lex = platforma(p.model(stan).listing(), "lex")
        self.assertEqual(lex["stan"], "unknown")
        self.assertEqual(lex["strony"]["nieznany"], 2)

    def test_wynik_z_zewnatrz_ma_pierwszenstwo_nad_lokalnym(self) -> None:
        stan = p.stan_bazowy()
        cel = next(c for c in stan["serwery"][p.SERVER]["strony"]["cele"] if c["id"] == "https:danaco-lex.pl")
        stan["serwery"][p.SERVER]["strony"]["wyniki"].append(p.wynik(cel, stan="blad", droga="lokalnie"))
        strony = {s["id"]: s for s in p.model(stan).detail("lex")["strony"]}
        self.assertEqual((strony["https:danaco-lex.pl"]["stan"], strony["https:danaco-lex.pl"]["droga"]), ("ok", "zewnatrz"))

    def test_alarmy_sa_przypisane_do_platform(self) -> None:
        stan = p.stan_bazowy()
        stan["serwery"][p.SERVER]["alarmy"] = [
            p.alarm("krytyczny", "usluga", "danaco-lex-api.service", "Usługa nie działa."), p.alarm("ostrzezenie", "kontener", "danaco-aio-redis-1", "Kontener wymaga uwagi."),
            p.alarm("ostrzezenie", "strony", "https:www.danaco-group.pl", "Strona wymaga uwagi."), p.alarm("informacja", "zadanie", "danaco-aio-backup.timer", "Timer."),
            p.alarm("krytyczny", "dysk", "/", "Dysk pełny."),
        ]
        lista = p.model(stan).listing()
        self.assertEqual(platforma(lista, "lex")["alarmy"], {"krytyczny": 1, "ostrzezenie": 0, "informacja": 0})
        self.assertEqual(platforma(lista, "aio")["alarmy"], {"krytyczny": 0, "ostrzezenie": 1, "informacja": 1})
        self.assertEqual(platforma(lista, "group")["alarmy"]["ostrzezenie"], 1)
        self.assertEqual(platforma(lista, "lex")["stan"], "critical")
        self.assertEqual(sum(sum(x["alarmy"].values()) for x in lista["platformy"]), 4, "alarm dysku nie należy do żadnej platformy")
        szczegoly = p.model(stan).detail("lex")["alarmy"]
        self.assertEqual((szczegoly[0]["serwer"], szczegoly[0]["obszar"]), (p.SERVER, "usluga"))

    def test_wersja_produkcji_e_kancelarii_ma_kilka_programow(self) -> None:
        szczegoly = p.model().detail("e-kancelaria")
        self.assertEqual({w["program"] for w in szczegoly["wydania"]}, {"website", "analysis"})
        self.assertEqual(szczegoly["platforma"]["wersja"]["liczba_programow"], 2)
        self.assertEqual(szczegoly["platforma"]["wersja"]["program"], "website", "ostatnie wydanie to najnowsze z programów")
        self.assertEqual(p.model().detail("diagnostic")["wydania"][0]["wydanie"], "fac5fe72")

    def test_szczegoly_platformy_i_nieznana_platforma(self) -> None:
        m = p.model()
        d = m.detail("mail")
        self.assertEqual({s["host"] for s in d["strony"]}, {"mail.danaco-group.pl", "mail.danaco-core.pl", "mta-sts.danaco-lex.pl"})
        self.assertEqual({c["host"] for c in d["certyfikaty"]}, {"mail.danaco-group.pl", "mail.danaco-core.pl", "mta-sts.danaco-lex.pl"})
        self.assertEqual(len(d["certyfikaty"]), 3, "ten sam host z kilku portów to jeden certyfikat")
        self.assertEqual(sorted(u["jednostka"] for u in d["uslugi"]), ["danaco-core-mail.service", "danaco-mail-server.service", "danaco-mail.service"])
        self.assertIsNone(m.detail("nie-ma-takiej"))
        nexus = m.detail("nexus-1")
        self.assertEqual({u["serwer"] for u in nexus["uslugi"]}, {p.NEXUS})
        self.assertEqual([s for s in nexus["strony"] if s["testowy"]][0]["host"], "test.danaco-nexus.pl")
        self.assertTrue(nexus["strony"][-1]["testowy"], "cele testowe są na końcu listy")

    def test_bazy_nexusa_sa_wykrywane_z_nazw_uslug_bez_sekcji_rozmiarow(self) -> None:
        stan = p.stan_bazowy()
        del stan["serwery"][p.NEXUS]["platformy"]
        bazy = p.model(stan).detail("nexus-1")["bazy"]
        self.assertEqual({b["nazwa_zrodla"] for b in bazy}, {"danaco-nexus-postgres.service", "danaco-nexus-valkey.service", "danaco-nexus-qdrant.service", "nexus-minio-1"})
        self.assertTrue(all(b["rozmiar_b"] is None for b in bazy))
        self.assertIn("nie jest znany", [b for b in bazy if b["rodzaj"] == "valkey"][0]["rozmiar_powod"], "bez ścieżki katalogu danych rozmiar jest nieznany")
        self.assertEqual(platforma(p.model(stan).listing(), "nexus-1")["wersja"], None)

    def test_przypisanie_z_ustawien_przenosi_skladniki(self) -> None:
        m = p.model(assignments={"hosts": {"hp.danaco-group.pl": "group"}, "units": {"danaco-lynx-ai.service": "lex"}, "containers": {"kui-proba-1011": "aio"}})
        lista = m.listing()
        self.assertEqual(lista["nieprzypisane"]["hosty"], [])
        self.assertEqual(platforma(lista, "lynx")["uslugi"]["razem"], 0)
        self.assertEqual(platforma(lista, "lynx")["stan"], "unknown")
        self.assertEqual(platforma(lista, "lex")["uslugi"]["razem"], 7)
        self.assertEqual(lista["nieprzypisane"]["kontenery"], [])
        self.assertIn("hp.danaco-group.pl", [s["host"] for s in m.detail("group")["strony"]])

    def test_platforma_wylaczona_i_nowa_platforma_z_ustawien(self) -> None:
        m = p.model(disabled=["lynx"], definitions=[{"id": "hp", "name": "Biuro", "hosts": ["hp.*"], "description": "Drukarka biura."}])
        ids = [x["id"] for x in m.listing()["platformy"]]
        self.assertNotIn("lynx", ids)
        self.assertEqual(ids[-1], "hp")
        self.assertEqual(platforma(m.listing(), "hp")["strony"]["razem"], 1)
        self.assertEqual(m.listing()["nieprzypisane"]["hosty"], [])
        self.assertIsNone(m.detail("lynx"))

    def test_stan_bez_sekcji_serwerow_nie_przerywa_modelu(self) -> None:
        for stan in ({}, {"serwery": {}}, {"serwery": {"a": None, "b": {"osiagalny": True}, "c": {"osiagalny": True, "uslugi": "zle", "strony": [], "alarmy": {}}}}):
            with self.subTest(stan=stan):
                lista = p.platforms_model.build(stan, now=p.NOW).listing()
                self.assertEqual(len(lista["platformy"]), 14)
                self.assertTrue(all(x["stan"] in ("unknown", "ok") for x in lista["platformy"]))


class TestUslugFirmy(unittest.TestCase):
    def uslugi(self, stan: dict | None = None, **pola: object) -> dict:
        return {u["id"]: u for u in p.model(stan, **pola).services()["uslugi"]}

    def test_stan_bazowy_ma_wszystkie_uslugi_zdrowe(self) -> None:
        for identyfikator, usluga in self.uslugi().items():
            with self.subTest(usluga=identyfikator):
                self.assertEqual(usluga["stan"], "ok", usluga["powody"])
                self.assertIsNotNone(usluga["certyfikat"])
        mcp = self.uslugi()["mcp"]
        self.assertEqual((mcp["adres"], mcp["rodzaj"], mcp["platforma"], mcp["dostepnosc"]["h24"]), ("mcp.danaco-core.pl", "mcp", "core", 100.0))
        self.assertEqual(mcp["cele"][0]["oczekiwane_kody"], [401])

    def test_poczta_laczy_porty_i_strone_w_jedna_usluge(self) -> None:
        poczta = self.uslugi()["mail-group"]
        self.assertEqual({c["id"] for c in poczta["cele"]}, {"poczta:mail.danaco-group.pl:25", "poczta:mail.danaco-group.pl:587", "https:mail.danaco-group.pl"})
        stan = p.stan_bazowy()
        p.znajdz_wynik(stan, "poczta:mail.danaco-group.pl:587").update(stan="blad", powody=["Port 587 nie odpowiada."])
        awaria = self.uslugi(stan)["mail-group"]
        self.assertEqual(awaria["stan"], "critical")
        self.assertIn("Port 587 nie odpowiada.", awaria["powody"][0]["tekst"])

    def test_dostepnosc_to_najgorsza_wartosc_i_certyfikat_najblizszy(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_wynik(stan, "https:cloud.danaco-group.pl").update(dostepnosc={"h24": 100.0, "d7": 98.5, "d30": 99.0})
        chmura = self.uslugi(stan)["cloud-group"]
        self.assertEqual(chmura["dostepnosc"], {"h24": 100.0, "d7": 98.5, "d30": 99.0})
        p.znajdz_wynik(stan, "https:cloud.danaco-group.pl").update(certyfikat_dni=12, certyfikat_do=p.iso(p.NOW + 12 * 86400))
        chmura = self.uslugi(stan)["cloud-group"]
        self.assertEqual((chmura["stan"], chmura["certyfikat"]["min_dni"], chmura["certyfikat"]["ocena"]), ("warning", 12, "warning"))

    def test_worker_cloudflare_i_brak_celu(self) -> None:
        stan = p.stan_bazowy()
        worker = self.uslugi(stan)["ekancelaria-worker"]
        self.assertEqual((worker["rodzaj"], worker["adres"], worker["platforma"]), ("worker", "api.e-kancelaria.app", "e-kancelaria"))
        brak = self.uslugi(stan, services=[{"id": "bez-celu", "name": "Bez celu", "kind": "api", "targets": ["https:nie-ma.example.pl"]}])["bez-celu"]
        self.assertEqual((brak["stan"], brak["powody"][0]["poziom"]), ("unknown", "unknown"))
        self.assertIn("Żaden cel", brak["powody"][0]["tekst"])
        self.assertEqual(self.uslugi(stan)["ekancelaria-engine"]["cele"][0]["id"], "https:e-kancelaria.app/engine/stan")

    def test_usluga_tla_obniza_ocene_uslugi_publicznej(self) -> None:
        stan = p.stan_bazowy()
        p.znajdz_usluge(stan, p.SERVER, "danaco-mcp.service").update(stan="awaria", pod_stan="failed")
        mcp = self.uslugi(stan)["mcp"]
        self.assertEqual(mcp["stan"], "critical")
        self.assertEqual(mcp["uslugi"][0]["jednostka"], "danaco-mcp.service")

    def test_ustawienia_dodaja_i_ukrywaja_uslugi(self) -> None:
        wynik = self.uslugi(services=[{"id": "moje", "name": "Moje API", "kind": "api", "targets": ["https:too.danaco-group.pl"], "address": "too.danaco-group.pl/api"}], disabled_services=["hub", "mcp"])
        self.assertNotIn("mcp", wynik)
        self.assertEqual(wynik["moje"]["stan"], "ok")
        self.assertIsNone(wynik["moje"]["platforma"])


class TestZbierania(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.korzen = Path(self.tmp.name)
        self.projekty = self.korzen / p.SERVER / "danaco-projects"

    def wydanie(self, projekt: str, nazwa: str, zawartosc: str | None = None, program: str | None = None) -> None:
        produkcja = self.projekty / projekt / "environments" / "production"
        if program:
            katalog = produkcja / "releases" / program / nazwa
            katalog.mkdir(parents=True)
            dowiazanie = produkcja / program / "current"
            dowiazanie.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(f"../releases/{program}/{nazwa}", dowiazanie)
        else:
            katalog = produkcja / "releases" / nazwa
            katalog.mkdir(parents=True)
            os.symlink(f"releases/{nazwa}", produkcja / "current")
        if zawartosc is not None:
            (katalog / "RELEASE").write_text(zawartosc, encoding="utf-8")

    def test_rejestr_wydan_projektu_z_plikiem_release(self) -> None:
        self.wydanie("danaco-lex", "2026-10-14-990814b4", "project=danaco-lex\nrelease=2026-10-14-990814b4\ncommit=990814b41732\nref=main\nbuilt=2026-10-14T22:58:34Z\nsekret=NIE\n")
        (self.projekty / "danaco-lex" / "environments" / "production" / "releases" / "2026-10-13-aaaaaaaa").mkdir()
        wpisy = platforms_collect.read_project_releases(self.projekty, "danaco-lex")
        self.assertEqual(len(wpisy), 1)
        w = wpisy[0]
        self.assertEqual((w["projekt"], w["program"], w["wydanie"], w["commit"], w["ref"], w["zbudowano"], w["liczba_wydan"]), ("danaco-lex", None, "2026-10-14-990814b4", "990814b41732", "main", "2026-10-14T22:58:34Z", 2))
        self.assertEqual([x["wydanie"] for x in w["poprzednie"]], ["2026-10-13-aaaaaaaa"])
        self.assertNotIn("sekret", json.dumps(w))

    def test_wydanie_bez_pliku_release_bierze_nazwe_katalogu_i_czas_zmiany(self) -> None:
        self.wydanie("danaco-too", "20261017-f60baa8")
        w = platforms_collect.read_project_releases(self.projekty, "danaco-too")[0]
        self.assertEqual((w["wydanie"], w["commit"]), ("20261017-f60baa8", None))
        self.assertRegex(w["zbudowano"], r"^\d{4}-\d\d-\d\dT")

    def test_projekt_z_kilkoma_programami(self) -> None:
        self.wydanie("danaco-e-kancelaria", "2026-10-14-bc4eaacf", "release=2026-10-14-bc4eaacf\nbuilt=2026-10-14T14:25:58Z\n", program="website")
        self.wydanie("danaco-e-kancelaria", "2026-10-14-aa11", "release=2026-10-14-aa11\n", program="analysis")
        wpisy = platforms_collect.read_project_releases(self.projekty, "danaco-e-kancelaria")
        self.assertEqual([(w["program"], w["wydanie"]) for w in wpisy], [("analysis", "2026-10-14-aa11"), ("website", "2026-10-14-bc4eaacf")])

    def test_brak_projektu_i_uszkodzone_dowiazanie(self) -> None:
        self.assertEqual(platforms_collect.read_project_releases(self.projekty, "nie-ma"), [])
        produkcja = self.projekty / "danaco-x" / "environments" / "production"
        produkcja.mkdir(parents=True)
        os.symlink("releases/nie-istnieje", produkcja / "current")
        w = platforms_collect.read_project_releases(self.projekty, "danaco-x")[0]
        self.assertEqual((w["wydanie"], w["zbudowano"], w["poprzednie"]), ("nie-istnieje", None, []))

    def test_plik_wersji(self) -> None:
        plik = self.korzen / "VERSION"
        plik.write_text("fac5fe72\n", encoding="utf-8")
        w = platforms_collect.read_version_file(plik, "diagnostic")
        self.assertEqual((w["wydanie"], w["platforma"], w["zrodlo"]), ("fac5fe72", "diagnostic", "plik-wersji"))
        self.assertIsNone(platforms_collect.read_version_file(self.korzen / "brak", "diagnostic"))

    def test_rozmiar_katalogu_i_limity(self) -> None:
        dane = self.korzen / "dane"
        (dane / "a").mkdir(parents=True)
        (dane / "plik1").write_bytes(b"x" * 10000)
        (dane / "a" / "plik2").write_bytes(b"y" * 5000)
        os.symlink(dane / "plik1", dane / "dowiazanie")
        rozmiar, niepelny = platforms_collect.directory_size(dane)
        self.assertGreaterEqual(rozmiar, 15000)
        self.assertLess(rozmiar, 15000 + 6 * 4096 + 8192)
        self.assertFalse(niepelny)
        self.assertTrue(platforms_collect.directory_size(dane, max_entries=1)[1])
        for numer in range(600):
            (dane / "a" / f"p{numer}").write_bytes(b"")
        czas = iter([0.0, 10.0, 20.0, 30.0])
        self.assertTrue(platforms_collect.directory_size(dane, budget_s=1.0, clock=lambda: next(czas))[1], "przekroczony limit czasu daje wynik niepełny")
        with self.assertRaises(OSError):
            platforms_collect.directory_size(self.korzen / "brak")

    def kontekst(self, **pola: object) -> Kontekst:
        u = ustawienia_probne(self.korzen, serwer=p.SERVER, **pola)
        return Kontekst(u, {}, korzen=self.korzen)

    def test_sekcja_stanu_zbiera_wydania_i_rozmiary_baz_z_katalogu_serwera(self) -> None:
        self.wydanie("danaco-lex", "2026-10-14-990814b4", "release=2026-10-14-990814b4\ncommit=990\n")
        baza = self.korzen / "danaco-server" / "danaco-projects" / "danaco-lex" / "bazy-danych" / "qdrant" / "storage"
        baza.mkdir(parents=True)
        (baza / "segment").write_bytes(b"z" * 20000)
        sekcja = platforms_collect.collect(self.kontekst(), wait=True)
        self.assertTrue(sekcja["dostepne"])
        self.assertEqual([w["projekt"] for w in sekcja["wydania"]], ["danaco-lex"])
        self.assertEqual([b["nazwa"] for b in sekcja["bazy"]], ["qdrant"])
        self.assertGreaterEqual(sekcja["bazy"][0]["rozmiar_b"], 20000)
        self.assertEqual(sekcja["bazy"][0]["sciezka"], str(baza))
        # katalog tymczasowy testu może leżeć pod /danaco-nexus (testy wydania na nexusie) — sprawdzamy dane bez tej ścieżki
        self.assertNotIn("nexus", json.dumps(sekcja).replace(str(self.korzen), ""))

    def test_sekcja_jest_buforowana_a_wylaczony_modul_zwraca_powod(self) -> None:
        k = self.kontekst()
        pierwsza = platforms_collect.collect(k, wait=True)
        self.assertIs(platforms_collect.collect(k), pierwsza)
        wylaczona = platforms_collect.collect(self.kontekst(platforms={"enabled": False}))
        self.assertEqual(wylaczona["dostepne"], False)
        self.assertIn("wyłączony", wylaczona["powod"])

    def test_brak_dostepu_do_katalogu_bazy_daje_powod_zamiast_bledu(self) -> None:
        meter = platforms_collect.SizeMeter()
        with mock.patch.object(platforms_collect, "directory_size", side_effect=PermissionError):
            meter.update({"baza": self.korzen}, 60, wait=True)
        wynik = meter.snapshot()["baza"]
        self.assertEqual((wynik["rozmiar_b"], wynik["powod"]), (None, "Brak dostępu do katalogu danych."))

    def test_miernik_nie_liczy_ponownie_przed_uplywem_ttl(self) -> None:
        zegar = [1000.0]
        meter = platforms_collect.SizeMeter(clock=lambda: zegar[0])
        with mock.patch.object(platforms_collect, "directory_size", return_value=(5, False)) as liczenie:
            meter.update({"a": self.korzen}, 60, wait=True)
            meter.update({"a": self.korzen}, 60, wait=True)
            self.assertEqual(liczenie.call_count, 1)
            zegar[0] += 61
            meter.update({"a": self.korzen}, 60, wait=True)
            self.assertEqual(liczenie.call_count, 2)


if __name__ == "__main__":
    unittest.main()
