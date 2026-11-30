# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Usługa strony „Chmura”: koperty odczytów z czasem i limitem, pamięć podręczna, alarmy, ostatni odczyt przy błędzie, tokeny pobierania, kontrola pliku do wysłania."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic.cloud_http import CloudError
from danaco_diagnostic.cloud_service import CloudService, check_upload_source
from danaco_diagnostic.cloud_settings import CloudSettings
from danaco_diagnostic.authentication import BladAkcji

from .mock_cloud import NOW, SECRET_VALUES, MockCloud, write_env_files
from .sample_state import stan_zbiorczy
from .test_cloud_storage import MOUNTS, statvfs


class Zegar:
    def __init__(self) -> None:
        self.t = NOW

    def __call__(self) -> float:
        return self.t


class PodstawaUslugi(unittest.TestCase):
    ustawienia_dodatkowe: dict = {}

    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.katalog = Path(katalog.name)
        self.pliki = write_env_files(self.katalog)
        (self.katalog / "wysylka").mkdir()
        self.zegar = Zegar()
        self.api = MockCloud()
        pola = dict(ovh_file=self.pliki["ovh"], cloudflare_file=self.pliki["cloudflare"], huggingface_s3_file=self.pliki["s3"], upload_roots=(self.katalog / "wysylka",),
                    max_upload_bytes=1000, max_download_bytes=6000, **self.ustawienia_dodatkowe)
        self.ustawienia = CloudSettings(**pola)
        stan = stan_zbiorczy(["http://127.0.0.1:18999"], datetime(2026, 10, 21, 18, tzinfo=timezone.utc))
        self.usluga = CloudService(self.ustawienia, lambda: stan, "danaco-server", transport=self.api, clock=self.zegar, mounts_text=lambda: MOUNTS, statvfs=statvfs(50))

    def poziomy(self, koperta: dict) -> dict[str, str]:
        return {a["id"]: a["poziom"] for a in koperta["alarmy"]}


class TestOdczytow(PodstawaUslugi):
    def test_ovh_w_kopercie_z_czasem_odczytu_alarmami_i_limitem(self) -> None:
        koperta = self.usluga.ovh()
        self.assertEqual((koperta["ok"], koperta["dostawca"], koperta["z_pamieci"], koperta["nieaktualne"], koperta["wazne_s"]), (True, "ovh", False, False, 300))
        self.assertEqual(koperta["odczytano"], "2026-10-21T18:00:00Z")
        poziomy = self.poziomy(koperta)
        self.assertEqual(poziomy["ovh:serwer:ns3001234.ip-51-77-1.eu:wkrotce"], "ostrzezenie")
        self.assertEqual(poziomy["ovh:domena:danaco-nexus.pl:wygasla"], "krytyczny")
        self.assertEqual(poziomy["ovh:magazyn:zpool-12345"], "krytyczny")
        self.assertEqual(poziomy["ovh:sekcja:magazyny:/veeamCloudConnect"], "informacja")
        self.assertEqual([a["poziom"] for a in koperta["alarmy"]], sorted((a["poziom"] for a in koperta["alarmy"]), key=["krytyczny", "ostrzezenie", "informacja"].index))
        self.assertEqual(koperta["limity"]["lacznie"], len(self.api.calls))
        self.assertEqual(koperta["limity"]["limit_na_minute"], 60)

    def test_drugi_odczyt_z_pamieci_nie_pyta_api_a_odswiezenie_pyta(self) -> None:
        self.usluga.ovh()
        zapytania = len(self.api.calls)
        self.zegar.t += 120
        druga = self.usluga.ovh()
        self.assertEqual((druga["z_pamieci"], druga["wiek_s"], len(self.api.calls)), (True, 120, zapytania))
        trzecia = self.usluga.ovh(force=True)
        self.assertEqual((trzecia["z_pamieci"], trzecia["wiek_s"]), (False, 0))
        self.assertGreater(len(self.api.calls), zapytania)

    def test_po_wyczerpaniu_limitu_wraca_ostatni_odczyt_z_dopiskiem(self) -> None:
        self.usluga.ovh()
        self.usluga.gate.per_minute = len(self.api.calls)  # limit zużyty do końca
        self.zegar.t += 400  # pamięć po terminie, a okno limitu (60 s) minęło, więc zużyjmy je ponownie
        for _ in range(self.usluga.gate.per_minute):
            self.usluga.gate.acquire("ovh")
        stara = self.usluga.ovh()
        self.assertEqual((stara["nieaktualne"], stara["blad"]["kod"], stara["wiek_s"]), (True, "chmura-limit", 400))
        self.assertGreater(stara["limity"]["odrzucone"], 0)
        self.assertEqual(stara["dane"]["konto"]["nichandle"], "dn12345-ovh")

    def test_cloudflare_analityka_ma_wlasny_czas_waznosci(self) -> None:
        koperta = self.usluga.cloudflare()
        self.assertEqual((koperta["dostawca"], koperta["wazne_s"], koperta["analityka_wazne_s"]), ("cloudflare", 300, 900))
        self.assertEqual(koperta["dane"]["analityka"]["zablokowane"]["liczba"], 45)
        self.assertEqual(self.poziomy(koperta)["cloudflare:zablokowane"], "informacja")
        self.assertEqual(self.poziomy(koperta)["cloudflare:strefa:danaco-group.pl"], "ostrzezenie")
        zapytania = len(self.api.calls)
        self.zegar.t += 400  # strefy po terminie, analityka jeszcze ważna
        self.usluga.cloudflare()
        nowe = [url for _, url in self.api.calls[zapytania:]]
        self.assertTrue(nowe and not any("graphql" in url for url in nowe))

    def test_strefa_cloudflare_osobno_bez_zapisu_dns(self) -> None:
        koperta = self.usluga.cloudflare_zone("a" * 32)
        self.assertEqual((koperta["dane"]["zapis_dns"], koperta["dane"]["strefa"]["nazwa"]), ("za-zgoda", "e-kancelaria.app"))
        for zly in (None, "", "a/../b", "x" * 80, 5):
            with self.subTest(zly=zly), self.assertRaises(CloudError):
                self.usluga.cloudflare_zone(zly)

    def test_huggingface_zasobniki_z_rozmiarem_i_liczba_obiektow(self) -> None:
        koperta = self.usluga.huggingface()
        dane = koperta["dane"]
        self.assertEqual(dane["punkt_koncowy"], "s3.hf.co")
        self.assertEqual([(b["nazwa"], b["liczba"], b["rozmiar_b"]) for b in dane["zasobniki"]], [("danaco-modele", 3, 12004), ("danaco-zbiory", 33, 471)])
        self.assertEqual((dane["obiektow"], dane["suma_b"]), (36, 12475))
        self.assertFalse(dane["koszty"]["dostepne"])

    def test_lista_obiektow_w_pamieci_z_wlasnym_czasem(self) -> None:
        pierwsza = self.usluga.objects("danaco-zbiory", "zbiory/")
        self.assertEqual([p["klucz"] for p in pierwsza["dane"]["pliki"]], ["zbiory/b.jsonl"])
        zapytania = len(self.api.calls)
        self.zegar.t += 30
        self.assertTrue(self.usluga.objects("danaco-zbiory", "zbiory/")["z_pamieci"])
        self.assertEqual(len(self.api.calls), zapytania)
        self.zegar.t += 40  # po 60 s od odczytu
        self.assertFalse(self.usluga.objects("danaco-zbiory", "zbiory/")["z_pamieci"])
        for zle in ({"bucket": "X"}, {"bucket": "danaco-zbiory", "prefix": "a\nb"}):
            with self.subTest(zle=zle), self.assertRaises(CloudError):
                self.usluga.objects(zle["bucket"], zle.get("prefix", ""))

    def test_magazyny_z_alarmem_91_proc_i_kopiami(self) -> None:
        koperta = self.usluga.storage()
        dane = koperta["dane"]
        udzial = next(m for m in dane["magazyny"] if m["punkt"].endswith("udzial_sieciowy_ovh_serwera_danaco") and m["serwer"] == "danaco-nexus")
        self.assertEqual((udzial["uzycie_proc"], udzial["poziom"]), (91.0, "krytyczny"))
        self.assertIn("magazyny:danaco-nexus:/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco", self.poziomy(koperta))
        self.assertEqual(self.poziomy(koperta)["magazyny:kopie:danaco-nexus"], "ostrzezenie")
        self.assertEqual(dane["progi"], {"ostrzezenie": 85, "krytyczny": 90})
        self.assertEqual(sorted(dane["serwery"]), ["danaco-nexus", "danaco-server"])
        self.assertEqual(dane["rclone"]["transfery"]["zrodlo"], "brak")

    def test_limity_i_ostatnie_odczyty(self) -> None:
        self.usluga.ovh()
        limity = self.usluga.limits()
        self.assertEqual(set(limity["limity"]), {"ovh", "cloudflare", "huggingface"})
        self.assertGreater(limity["limity"]["ovh"]["lacznie"], 0)
        self.assertEqual(limity["pamiec"], {"uslugi_s": 300, "analityka_s": 900, "obiekty_s": 60})
        self.assertEqual(limity["ostatnie_odczyty"]["ovh"], "2026-10-21T18:00:00Z")
        self.assertIsNone(limity["ostatnie_odczyty"]["cloudflare"])

    def test_zadna_koperta_nie_zawiera_kluczy_ani_sekretow(self) -> None:
        wynik = [self.usluga.ovh(), self.usluga.cloudflare(), self.usluga.cloudflare_zone("a" * 32), self.usluga.huggingface(), self.usluga.storage(), self.usluga.limits()]
        tekst = json.dumps(wynik, ensure_ascii=False)
        for tajne in SECRET_VALUES:
            self.assertNotIn(tajne, tekst)

    def test_brak_plikow_z_kluczami_to_blad_kodowy_z_nazwa_pliku(self) -> None:
        self.pliki["ovh"].unlink()
        with self.assertRaises(CloudError) as blad:
            self.usluga.ovh()
        self.assertEqual(blad.exception.kod, "chmura-brak-danych")
        self.assertIn("ovh.env", blad.exception.komunikat)


class TestPobierania(PodstawaUslugi):
    def test_token_jest_jednorazowy_zwiazany_ze_zrodlem_i_wygasa(self) -> None:
        wydany = self.usluga.issue_download("danaco-modele", "modele/bielik.gguf", "10.0.0.1")
        self.assertEqual((wydany["rozmiar_b"], wydany["nazwa"], wydany["wygasa_s"]), (5000, "bielik.gguf", 120))
        with self.assertRaises(CloudError) as obce:
            self.usluga.consume_download(wydany["token"], "10.0.0.2")
        self.assertEqual(obce.exception.kod, "bilet-niewazny")
        self.usluga_ponownie = self.usluga.issue_download("danaco-modele", "modele/bielik.gguf", "10.0.0.1")
        wpis = self.usluga.consume_download(self.usluga_ponownie["token"], "10.0.0.1")
        self.assertEqual((wpis["zasobnik"], wpis["klucz"]), ("danaco-modele", "modele/bielik.gguf"))
        with self.assertRaises(CloudError):
            self.usluga.consume_download(self.usluga_ponownie["token"], "10.0.0.1")
        trzeci = self.usluga.issue_download("danaco-modele", "readme.txt", "10.0.0.1")
        self.zegar.t += 121
        with self.assertRaises(CloudError):
            self.usluga.consume_download(trzeci["token"], "10.0.0.1")

    def test_brak_obiektu_i_za_duzy_obiekt(self) -> None:
        with self.assertRaises(CloudError) as brak:
            self.usluga.issue_download("danaco-modele", "nie-ma.bin", "x")
        self.assertEqual(brak.exception.kod, "chmura-nie-ma")
        self.api.objects["danaco-modele"]["duzy.bin"] = b"x" * 6001
        with self.assertRaises(CloudError) as duzy:
            self.usluga.issue_download("danaco-modele", "duzy.bin", "x")
        self.assertEqual(duzy.exception.kod, "za-duzy")

    def test_limit_niewykorzystanych_tokenow(self) -> None:
        for _ in range(50):
            self.usluga.issue_download("danaco-modele", "readme.txt", "x")
        with self.assertRaises(CloudError) as limit:
            self.usluga.issue_download("danaco-modele", "readme.txt", "x")
        self.assertEqual(limit.exception.kod, "limit-wpisow")


class TestPlikuDoWyslania(PodstawaUslugi):
    def test_dozwolony_plik_z_katalogu_wysylki(self) -> None:
        plik = self.katalog / "wysylka" / "dane.bin"
        plik.write_bytes(b"x" * 100)
        sciezka, rozmiar = check_upload_source(str(plik), self.ustawienia)
        self.assertEqual((sciezka, rozmiar), (plik.resolve(), 100))

    def test_odrzucone_przypadki(self) -> None:
        wysylka = self.katalog / "wysylka"
        (wysylka / "pusty").write_bytes(b"")
        (wysylka / "duzy").write_bytes(b"x" * 1001)
        (self.katalog / "poza.txt").write_bytes(b"x")
        (wysylka / "podkatalog").mkdir()
        os.symlink(self.katalog / "poza.txt", wysylka / "dowiazanie")
        przypadki = {"wzgledna/sciezka": "sciezka-niepoprawna", 5: "sciezka-niepoprawna", str(self.katalog / "poza.txt"): "sciezka-chroniona", str(wysylka / "dowiazanie"): "sciezka-chroniona",
                     str(wysylka / ".." / "poza.txt"): "sciezka-chroniona", str(wysylka / "brak"): "nie-ma", str(wysylka / "podkatalog"): "nie-plik",
                     str(wysylka / "pusty"): "dane-niepoprawne", str(wysylka / "duzy"): "za-duzy", "/etc/shadow": "sciezka-chroniona"}
        for sciezka, kod in przypadki.items():
            with self.subTest(sciezka=sciezka), self.assertRaises(BladAkcji) as blad:
                check_upload_source(sciezka, self.ustawienia)
            self.assertEqual(blad.exception.kod, kod)


if __name__ == "__main__":
    unittest.main()
