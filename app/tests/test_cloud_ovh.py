# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyt OVH na mocku API: podpis żądań, serwery, domeny, udziały NAS-HA, rachunki i koszty, brak uprawnień klucza, brak kluczy."""

import json
import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic.cloud_http import CloudError
from danaco_diagnostic.cloud_ovh import OvhClient, center_label, renewal_view

from .mock_cloud import NOW, OVH_AK, OVH_AS, OVH_CK, MockCloud, write_env_files


class PodstawaOvh(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.pliki = write_env_files(Path(katalog.name))
        self.api = MockCloud()
        self.klient = OvhClient(self.pliki["ovh"], self.api, lambda: NOW, warn_days=30)


class TestOvh(PodstawaOvh):
    def test_zapytania_sa_podpisane_czasem_serwera_ovh(self) -> None:
        self.assertEqual(self.klient.account()["nichandle"], "dn12345-ovh")
        self.assertEqual([m for m, _ in self.api.calls], ["GET", "GET"])
        self.assertTrue(self.api.calls[0][1].endswith("/1.0/auth/time"))
        self.assertTrue(self.api.calls[1][1].endswith("/1.0/me"))

    def test_zly_klucz_dostaje_403_jako_brak_uprawnien(self) -> None:
        self.pliki["ovh"].write_text(self.pliki["ovh"].read_text().replace(OVH_CK, "inny-ck"), encoding="utf-8")
        with self.assertRaises(CloudError) as blad:
            self.klient.account()
        self.assertEqual(blad.exception.kod, "chmura-odmowa")
        self.assertNotIn("inny-ck", blad.exception.komunikat)

    def test_serwery_dedykowane_i_vps_z_regionem_i_odnowieniem(self) -> None:
        serwery = self.klient.servers()
        dedykowany = next(s for s in serwery["elementy"] if s["rodzaj"] == "dedykowany")
        self.assertEqual((dedykowany["nazwa"], dedykowany["stan"], dedykowany["centrum"], dedykowany["ip"]), ("danaco-server", "ok", "Strasburg (SBG3)", "51.77.1.10"))
        self.assertEqual(dedykowany["odnowienie"]["wygasa"], "2026-11-05")
        self.assertEqual((dedykowany["odnowienie"]["dni_do"], dedykowany["odnowienie"]["ocena"], dedykowany["odnowienie"]["automatyczne"]), (14, "wkrotce", False))
        vps = next(s for s in serwery["elementy"] if s["rodzaj"] == "vps")
        self.assertEqual((vps["nazwa"], vps["stan"], vps["odnowienie"]["ocena"], vps["odnowienie"]["automatyczne"], vps["model"]), ("danaco-vps", "running", "ok", True, "vps-starter"))

    def test_domeny_posortowane_wedlug_wygasniecia_z_wygasla_na_poczatku(self) -> None:
        domeny = self.klient.domains()["elementy"]
        self.assertEqual([(d["nazwa"], d["odnowienie"]["ocena"]) for d in domeny], [("danaco-nexus.pl", "wygasla"), ("danaco-group.pl", "ok"), ("nexus.mail.pl", "ok")])
        self.assertEqual(domeny[0]["odnowienie"]["dni_do"], -12)

    def test_udzial_nas_ha_pokazuje_zajetosc_91_proc_z_migawkami(self) -> None:
        magazyny = self.klient.storage()
        udzial = next(m for m in magazyny["elementy"] if m["rodzaj"] == "nasha")
        gib = 1024 ** 3
        self.assertEqual((udzial["nazwa"], udzial["centrum"], udzial["rozmiar_b"], udzial["uzyte_b"]), ("udzial-ovh-danaco", "Strasburg (SBG3)", 1000 * gib, 910 * gib))
        self.assertEqual(udzial["uzycie_proc"], 91.0)
        partycja = udzial["partycje"][0]
        self.assertEqual((partycja["nazwa"], partycja["protokol"], partycja["migawki_b"], partycja["uzycie_proc"]), ("kopie", "NFS", 30 * gib, 91.0))

    def test_brak_prawa_klucza_do_jednej_sciezki_nie_psuje_pozostalych_sekcji(self) -> None:
        magazyny = self.klient.storage()
        self.assertEqual(magazyny["podsekcje"]["veeam"]["stan"], "brak-uprawnien")
        self.assertEqual(magazyny["podsekcje"]["veeam"]["sciezka"], "/veeamCloudConnect")
        self.assertIn("OVH odmówił dostępu", magazyny["podsekcje"]["veeam"]["komunikat"])
        self.assertEqual(magazyny["podsekcje"]["nas-ha"]["stan"], "ok")
        self.assertEqual(magazyny["podsekcje"]["public-cloud"]["stan"], "ok")

    def test_rachunki_i_koszty_miesieczne(self) -> None:
        rachunki = self.klient.bills()
        self.assertEqual([b["id"] for b in rachunki["elementy"]], ["FR2", "FR1", "FR3"])
        self.assertEqual(rachunki["elementy"][1]["pdf"], "https://www.ovh.com/cgi-bin/order/facture.pdf?reference=FR1")
        self.assertEqual(rachunki["miesiecznie"], [{"miesiac": "2026-10", "waluta": "PLN", "suma": 150.5, "rachunkow": 2}, {"miesiac": "2026-09", "waluta": "PLN", "suma": 120.0, "rachunkow": 1}])
        zapytanie = next(url for _, url in self.api.calls if "/me/bill?" in url)
        self.assertIn("date.from=2026-04-14", zapytanie)

    def test_przeglad_zawiera_wszystkie_sekcje_i_zadnego_klucza(self) -> None:
        przeglad = self.klient.overview()
        self.assertEqual(set(przeglad), {"dostawca", "konto", "serwery", "domeny", "magazyny", "rachunki", "koszty"})
        tekst = json.dumps(przeglad, ensure_ascii=False)
        for tajne in (OVH_AS, OVH_CK, OVH_AK):
            self.assertNotIn(tajne, tekst)

    def test_brak_kluczy_i_nieznany_punkt_koncowy(self) -> None:
        self.pliki["ovh"].write_text("export OVH_ENDPOINT=ovh-eu\n", encoding="utf-8")
        with self.assertRaises(CloudError) as brak:
            self.klient.account()
        self.assertEqual(brak.exception.kod, "chmura-brak-danych")
        self.assertIn("OVH_AK", brak.exception.komunikat)
        self.pliki["ovh"].write_text(f"export OVH_ENDPOINT=ovh-mars\nexport OVH_AK=a\nexport OVH_AS={OVH_AS}\nexport OVH_CK=c\n", encoding="utf-8")
        with self.assertRaises(CloudError) as endpoint:
            self.klient.account()
        self.assertIn("nieznaną wartość", endpoint.exception.komunikat)
        self.assertNotIn(OVH_AS, endpoint.exception.komunikat)

    def test_limit_zapytan_i_niedostepnosc_przerywaja_caly_przeglad(self) -> None:
        self.api.fail_after = 3
        with self.assertRaises(CloudError) as blad:
            self.klient.overview()
        self.assertEqual(blad.exception.kod, "chmura-niedostepny")


class TestPomocniczych(unittest.TestCase):
    def test_nazwa_centrum_i_ocena_odnowienia(self) -> None:
        self.assertEqual(center_label("gra11"), "Gravelines (GRA11)")
        self.assertEqual(center_label("xyz1"), "XYZ1")
        self.assertEqual(center_label("Region OpenStack: os-gra3"), "Gravelines (GRA3)")
        self.assertEqual(center_label("sbg"), "Strasburg (SBG)")
        self.assertIsNone(center_label(None))
        self.assertEqual(renewal_view({}, NOW, 30)["ocena"], "brak-daty")
        self.assertEqual(renewal_view({"expiration": "2026-10-22"}, NOW, 30)["ocena"], "wkrotce")
        self.assertEqual(renewal_view({"expiration": "2026-10-01", "renew": {"automatic": True}}, NOW, 30)["ocena"], "wygasla")


if __name__ == "__main__":
    unittest.main()
