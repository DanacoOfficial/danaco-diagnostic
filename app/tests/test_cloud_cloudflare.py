# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyt Cloudflare na mocku API: dobór tokenu (zarządca tokenów nigdy nie jest używany), strefy, rekordy DNS i stan proxy, certyfikaty, workery, analityka, koszty."""

import json
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.cloud_cloudflare import CloudflareClient, status_group
from danaco_diagnostic.cloud_http import CloudError

from .mock_cloud import ACCOUNT, CF_TOKEN_ANALYTICS, CF_TOKEN_MANAGER, CF_TOKEN_READ, NOW, ZONE_A, ZONE_B, MockCloud, write_env_files


class PodstawaCloudflare(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.pliki = write_env_files(Path(katalog.name))
        self.api = MockCloud()
        self.klient = CloudflareClient(self.pliki["cloudflare"], self.api, lambda: NOW, warn_days=30)


class TestCloudflare(PodstawaCloudflare):
    def test_strefy_z_planem_stanem_i_serwerami_nazw(self) -> None:
        strefy = self.klient.zones()
        self.assertEqual([(z["nazwa"], z["stan"], z["plan"]) for z in strefy], [("danaco-group.pl", "pending", "Free Website"), ("e-kancelaria.app", "active", "Free Website")])
        self.assertEqual(strefy[1]["ns"], ["ada.ns.cloudflare.com", "bob.ns.cloudflare.com"])
        self.assertEqual(strefy[1]["konto_id"], ACCOUNT)

    def test_token_zarzadcy_nie_jest_uzywany_a_odmowa_przechodzi_do_nastepnego_tokenu(self) -> None:
        self.klient.overview()
        uzyte = set(self.api.tokens_used)
        self.assertNotIn(CF_TOKEN_MANAGER, uzyte)
        self.assertEqual(uzyte, {CF_TOKEN_READ, CF_TOKEN_ANALYTICS})
        # po pierwszym sukcesie kolejne zapytania tego rodzaju idą od razu działającym tokenem
        self.api.tokens_used.clear()
        self.klient.zones()
        self.assertEqual(self.api.tokens_used, [CF_TOKEN_READ])

    def test_rekordy_dns_tylko_do_odczytu_ze_stanem_proxy(self) -> None:
        rekordy = self.klient.records(ZONE_A, full=True)
        self.assertEqual((rekordy["liczba"], rekordy["wczytano"], rekordy["obciete"]), (6, 6, False))
        self.assertEqual(rekordy["wg_typu"], {"A": 3, "CNAME": 1, "MX": 1, "TXT": 1})
        self.assertEqual(rekordy["proxy"], {"wlaczone": 2, "wylaczone": 2})
        mx = next(r for r in rekordy["rekordy"] if r["typ"] == "MX")
        self.assertEqual((mx["proxy"], mx["priorytet"], mx["ttl"]), (None, 10, "auto"))
        przeglad = self.klient.records(ZONE_A)
        self.assertEqual(przeglad["rekordy"], [])
        self.assertEqual(przeglad["proxy"], rekordy["proxy"])

    def test_odczyty_nie_wysylaja_zmian_poza_zapytaniem_graphql_a_zapis_ma_trzy_metody(self) -> None:
        self.klient.overview()
        self.klient.zone_detail(ZONE_A)
        self.klient.dns_capability()
        metody = {(m, url.split("?")[0].rsplit("/", 1)[-1]) for m, url in self.api.calls if m != "GET"}
        self.assertEqual(metody, {("POST", "graphql")})
        self.assertEqual(self.api.writes, [])
        self.assertFalse([n for n in dir(self.klient) if n.startswith(("create", "update", "delete", "set_", "put", "patch", "write"))])
        self.assertEqual(sorted(n for n in dir(self.klient) if n.startswith("dns_record_") and n != "dns_record_get"), ["dns_record_add", "dns_record_change", "dns_record_remove"])

    def test_certyfikaty_i_ustawienia_ssl_i_trasy_workerow_strefy(self) -> None:
        szczegoly = self.klient.zone_detail(ZONE_A)
        cert = szczegoly["certyfikaty"]["dane"][0]
        self.assertEqual((cert["typ"], cert["wygasa"], cert["dni_do"], cert["ocena"], cert["ca"]), ("universal", "2026-11-10", 19, "wkrotce", "lets_encrypt"))
        self.assertEqual(szczegoly["ustawienia"]["dane"], {"ssl": "strict", "always_use_https": "on", "min_tls_version": "1.2"})
        self.assertEqual(szczegoly["trasy"]["dane"], [{"wzorzec": "api.e-kancelaria.app/*", "worker": "e-kancelaria-api"}])
        self.assertEqual(szczegoly["zapis_dns"], "za-zgoda")
        with self.assertRaises(CloudError) as brak:
            self.klient.zone_detail("d" * 32)
        self.assertEqual(brak.exception.kod, "chmura-nie-ma")

    def test_workery_z_oznaczeniem_e_kancelarii(self) -> None:
        workery = self.klient.workers([ACCOUNT])
        self.assertEqual(workery["stan"], "ok")
        self.assertEqual([(w["nazwa"], w["e_kancelaria"], w["zmieniono"]) for w in workery["elementy"]], [("e-kancelaria-api", True, "2026-10-20T09:30:00")])

    def test_analityka_ruch_zablokowane_i_kody_odpowiedzi(self) -> None:
        analityka = self.klient.analytics([ZONE_A, ZONE_B], {ZONE_A: "e-kancelaria.app", ZONE_B: "danaco-group.pl"})
        ruch = analityka["ruch"]
        self.assertEqual(ruch["siedem_dni"]["zapytania"], 1400)
        self.assertEqual(ruch["dzisiaj"], {"zapytania": 400, "z_pamieci": 300, "bajty": 1_000_000, "zagrozenia": 3})
        self.assertEqual(ruch["siedem_dni"]["kody"], {"2xx": 1290, "3xx": 10, "4xx": 90, "5xx": 10})
        self.assertEqual(ruch["wg_stref"][0]["strefa"], "e-kancelaria.app")
        zablokowane = analityka["zablokowane"]
        self.assertEqual((zablokowane["stan"], zablokowane["liczba"], zablokowane["okres"]), ("ok", 45, "24 h"))
        self.assertEqual(zablokowane["wg_akcji"], [{"dzialanie": "block", "liczba": 40}, {"dzialanie": "managed_challenge", "liczba": 5}])
        self.assertEqual(zablokowane["wg_stref"][0], {"strefa": "e-kancelaria.app", "liczba": 45})

    def test_brak_uprawnien_do_analityki_to_sekcja_a_nie_blad_strony(self) -> None:
        self.api.deny_cloudflare_analytics = True
        analityka = self.klient.analytics([ZONE_A], {ZONE_A: "e-kancelaria.app"})
        self.assertEqual(analityka["stan"], "brak-uprawnien")
        self.assertIn("Żaden token", analityka["komunikat"])

    def test_koszty_z_subskrypcji_przeliczone_na_miesiac(self) -> None:
        koszty = self.klient.costs([ACCOUNT])
        self.assertEqual(koszty["suma"], 10.0)
        self.assertEqual([(i["pozycja"], i["kwota"], i["waluta"]) for i in koszty["elementy"]], [("Free Website", 0.0, "USD"), ("Workers Paid", 10.0, "USD")])

    def test_przeglad_i_brak_tokenu(self) -> None:
        przeglad = self.klient.overview()
        self.assertEqual(przeglad["zapis_dns"], "za-zgoda")
        self.assertEqual({z["nazwa"]: z["dns"]["liczba"] for z in przeglad["strefy"]}, {"danaco-group.pl": 0, "e-kancelaria.app": 6})
        tekst = json.dumps(przeglad, ensure_ascii=False)
        for tajne in (CF_TOKEN_READ, CF_TOKEN_ANALYTICS, CF_TOKEN_MANAGER):
            self.assertNotIn(tajne, tekst)
        self.pliki["cloudflare"].write_text(f"export CF_TOKEN_MANAGER={CF_TOKEN_MANAGER}\nexport CF_ACCOUNT_ID={ACCOUNT}\n", encoding="utf-8")
        with self.assertRaises(CloudError) as brak:
            self.klient.zones()
        self.assertEqual(brak.exception.kod, "chmura-brak-danych")
        self.assertNotIn(CF_TOKEN_MANAGER, brak.exception.komunikat)

    def test_zaden_token_bez_uprawnien_to_odmowa_z_nazwa_rodzaju(self) -> None:
        self.pliki["cloudflare"].write_text(f"export CF_API_TOKEN={CF_TOKEN_ANALYTICS}\n", encoding="utf-8")
        with self.assertRaises(CloudError) as odmowa:
            self.klient.zones()
        self.assertEqual(odmowa.exception.kod, "chmura-odmowa")
        self.assertIn("„strefy”", odmowa.exception.komunikat)


class TestPomocniczych(unittest.TestCase):
    def test_grupy_kodow_odpowiedzi(self) -> None:
        self.assertEqual([status_group(c) for c in (200, 301, 404, 503, "x", 99, 700)], ["2xx", "3xx", "4xx", "5xx", None, None, None])


if __name__ == "__main__":
    unittest.main()
