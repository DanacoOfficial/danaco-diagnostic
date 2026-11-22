# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Klient S3: podpis SigV4 sprawdzony na przykładach z dokumentacji AWS, zasobniki, lista z paginacją, rozmiar i liczba obiektów, HEAD, wysyłanie i usuwanie na mocku."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.cloud_http import CloudError
from danaco_diagnostic.cloud_s3 import S3Client, check_bucket, check_key, sign_headers

from .mock_cloud import NOW, S3_ACCESS, S3_SECRET, MockCloud, write_env_files

AWS_ACCESS = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
MOMENT = datetime(2013, 5, 24, tzinfo=timezone.utc)


def signature(authorization: str) -> str:
    return authorization.rsplit("Signature=", 1)[1]


class TestPodpisu(unittest.TestCase):
    def test_przyklad_get_object_z_zakresem_z_dokumentacji_aws(self) -> None:
        headers = sign_headers("GET", "https://examplebucket.s3.amazonaws.com/test.txt", {"range": "bytes=0-9"}, EMPTY, AWS_ACCESS, AWS_SECRET, "us-east-1", MOMENT)
        self.assertEqual(signature(headers["Authorization"]), "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")
        self.assertIn("SignedHeaders=host;range;x-amz-content-sha256;x-amz-date", headers["Authorization"])
        self.assertIn("Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request", headers["Authorization"])

    def test_przyklad_put_object_ze_znakiem_dolara_w_kluczu(self) -> None:
        trescia = "44ce7dd67c959e0d3524ffac1771dfbba87d2b6b4b4e99e42034a8b803f8b072"
        headers = sign_headers("PUT", "https://examplebucket.s3.amazonaws.com/test%24file.text", {"Date": "Fri, 24 May 2013 00:00:00 GMT", "x-amz-storage-class": "REDUCED_REDUNDANCY"},
                               trescia, AWS_ACCESS, AWS_SECRET, "us-east-1", MOMENT)
        self.assertEqual(signature(headers["Authorization"]), "98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd")

    def test_przyklad_lista_obiektow_z_zapytaniem(self) -> None:
        headers = sign_headers("GET", "https://examplebucket.s3.amazonaws.com/?max-keys=2&prefix=J", {}, EMPTY, AWS_ACCESS, AWS_SECRET, "us-east-1", MOMENT)
        self.assertEqual(signature(headers["Authorization"]), "34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7")


class PodstawaS3(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.katalog = Path(katalog.name)
        self.pliki = write_env_files(self.katalog)
        self.api = MockCloud()
        self.klient = S3Client(self.pliki["s3"], self.api, lambda: NOW, max_objects=20000)


class TestS3(PodstawaS3):
    def test_zasobniki_i_statystyki(self) -> None:
        self.assertEqual([b["nazwa"] for b in self.klient.list_buckets()], ["danaco-modele", "danaco-zbiory"])
        self.assertEqual(self.klient.bucket_stats("danaco-modele"), {"liczba": 3, "rozmiar_b": 12004, "co_najmniej": False, "ostatnia_zmiana": "2026-10-20T10:00:00Z"})
        zbiory = self.klient.bucket_stats("danaco-zbiory")
        self.assertEqual((zbiory["liczba"], zbiory["rozmiar_b"], zbiory["co_najmniej"]), (33, 1 + 2 + 3 + sum(range(1, 31)), False))

    def test_limit_liczenia_oznacza_wynik_jako_co_najmniej(self) -> None:
        klient = S3Client(self.pliki["s3"], self.api, lambda: NOW, max_objects=100)
        for indeks in range(1200):
            self.api.objects["danaco-modele"][f"duzo/{indeks:05d}"] = b"1"
        statystyki = klient.bucket_stats("danaco-modele")
        self.assertTrue(statystyki["co_najmniej"])
        self.assertEqual(statystyki["liczba"], 1000)
        self.assertEqual(len([u for _, u in self.api.calls if "list-type=2" in u]), 1)

    def test_lista_katalogu_z_paginacja_i_prefiksem(self) -> None:
        glowna = self.klient.list_objects("danaco-zbiory", limit=1)
        self.assertEqual([k["nazwa"] for k in glowna["katalogi"]], ["archiwum/"])
        self.assertEqual(glowna["dalej"], "1")
        druga = self.klient.list_objects("danaco-zbiory", token=glowna["dalej"], limit=1)
        self.assertEqual([k["nazwa"] for k in druga["katalogi"]], ["zbiory/"])
        self.assertIsNone(druga["dalej"])
        archiwum = self.klient.list_objects("danaco-zbiory", prefix="archiwum/", limit=10)
        self.assertEqual((len(archiwum["pliki"]), archiwum["dalej"]), (10, "10"))
        wnetrze = self.klient.list_objects("danaco-zbiory", prefix="zbiory/", limit=50)
        self.assertEqual([k["nazwa"] for k in wnetrze["katalogi"]], ["zbiory/a/"])
        self.assertEqual([(p["klucz"], p["rozmiar_b"]) for p in wnetrze["pliki"]], [("zbiory/b.jsonl", 3)])
        self.assertIsNone(wnetrze["dalej"])

    def test_head_nieistniejacy_i_istniejacy_obiekt(self) -> None:
        self.assertIsNone(self.klient.head("danaco-modele", "brak.bin"))
        glowa = self.klient.head("danaco-modele", "modele/bielik.gguf")
        self.assertEqual((glowa["rozmiar_b"], glowa["typ"]), (5000, "application/octet-stream"))
        self.assertEqual(len(glowa["etag"]), 32)

    def test_wysylanie_pliku_ze_skrotem_tresci_i_usuniecie(self) -> None:
        plik = self.katalog / "wysylany.txt"
        plik.write_bytes(b"zawartosc pliku 1234")
        self.klient.put_file("danaco-modele", "wyslane/wysylany.txt", plik)
        self.assertEqual(self.api.objects["danaco-modele"]["wyslane/wysylany.txt"], b"zawartosc pliku 1234")
        put = next(url for method, url in self.api.calls if method == "PUT")
        self.assertTrue(put.endswith("/danaco-modele/wyslane/wysylany.txt"))
        self.assertEqual(self.klient.head("danaco-modele", "wyslane/wysylany.txt")["rozmiar_b"], 20)
        self.klient.delete("danaco-modele", "wyslane/wysylany.txt")
        self.assertIsNone(self.klient.head("danaco-modele", "wyslane/wysylany.txt"))

    def test_klucze_ze_znakami_specjalnymi_sa_kodowane_w_adresie(self) -> None:
        self.api.objects["danaco-modele"]["a b/ąę $.txt"] = b"1"
        self.assertEqual(self.klient.head("danaco-modele", "a b/ąę $.txt")["rozmiar_b"], 1)
        adres = next(url for method, url in self.api.calls if method == "HEAD")
        self.assertTrue(adres.endswith("/danaco-modele/a%20b/%C4%85%C4%99%20%24.txt"), adres)

    def test_odmowa_i_brak_zasobnika_to_czytelne_bledy_bez_kluczy(self) -> None:
        with self.assertRaises(CloudError) as brak:
            self.klient.list_objects("nie-ma-takiego")
        self.assertEqual(brak.exception.kod, "chmura-nie-ma")
        self.pliki["s3"].write_text("export DANACO_AWS_ACCESS_KEY_ID=zly\nexport DANACO_AWS_SECRET_ACCESS_KEY=tajny\n", encoding="utf-8")
        with self.assertRaises(CloudError) as odmowa:
            self.klient.list_buckets()
        self.assertEqual(odmowa.exception.kod, "chmura-odmowa")
        self.assertNotIn("tajny", odmowa.exception.komunikat)
        self.pliki["s3"].write_text("export DANACO_AWS_ACCESS_KEY_ID=zly\n", encoding="utf-8")
        with self.assertRaises(CloudError) as brak_zmiennej:
            self.klient.list_buckets()
        self.assertIn("DANACO_AWS_SECRET_ACCESS_KEY", brak_zmiennej.exception.komunikat)

    def test_lista_zasobnikow_z_ustawien_gdy_punkt_koncowy_jej_nie_udostepnia(self) -> None:
        self.pliki["s3"].write_text("export DANACO_AWS_ACCESS_KEY_ID=zly\nexport DANACO_AWS_SECRET_ACCESS_KEY=x\n", encoding="utf-8")
        klient = S3Client(self.pliki["s3"], self.api, lambda: NOW, buckets=("danaco-modele",))
        self.assertEqual(klient.list_buckets(), [{"nazwa": "danaco-modele", "utworzono": None}])

    def test_nazwy_zasobnikow_i_kluczy_sa_walidowane(self) -> None:
        for zla in ("A", "x", "ma spacje", "../x", "a..b", None, 5):
            with self.subTest(zla=zla), self.assertRaises(CloudError):
                check_bucket(zla)
        for zly in ("", "a\nb", "a\x00b", "x" * 1100, None):
            with self.subTest(zly=zly), self.assertRaises(CloudError):
                check_key(zly)
        self.assertEqual(check_key("", allow_prefix=True), "")

    def test_odpowiedz_z_deklaracja_xml_jest_odrzucona(self) -> None:
        from danaco_diagnostic.cloud_http import HttpResponse

        def transport(zadanie):
            return HttpResponse(200, {}, b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><ListAllMyBucketsResult/>')
        klient = S3Client(self.pliki["s3"], transport, lambda: NOW)
        with self.assertRaises(CloudError):
            klient.list_buckets()

    def test_zadne_zapytanie_nie_niesie_sekretu_w_adresie(self) -> None:
        self.klient.list_buckets()
        self.klient.bucket_stats("danaco-modele")
        self.assertFalse([u for _, u in self.api.calls if S3_SECRET in u or S3_ACCESS in u])
        self.assertTrue(all(S3_SECRET not in a for a in self.api.s3_auth))
        self.assertIn("calls", json.dumps({"calls": 1}))


if __name__ == "__main__":
    unittest.main()
