# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Podstawy strony „Chmura”: ustawienia, pliki z kluczami, pamięć podręczna odczytów i limit zapytań do API (bez sieci)."""

import tempfile
import unittest
from pathlib import Path

from danaco_diagnostic import cloud_settings
from danaco_diagnostic.cloud_cache import ReadCache, RequestGate, gated
from danaco_diagnostic.cloud_http import CloudError, HttpRequest, HttpResponse, read_env_file, require
from danaco_diagnostic.settings import BladUstawien, z_slownika

from .base import ustawienia_probne


class Zegar:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class TestUstawien(unittest.TestCase):
    def test_domyslne_wartosci_bez_sekcji(self) -> None:
        domyslne = cloud_settings.from_dict(None)
        self.assertTrue(domyslne.enabled)
        self.assertEqual(domyslne.ovh_file, Path("/etc/danaco/secrets/api/ovh.env"))
        self.assertEqual((domyslne.cache_ttl_s, domyslne.requests_per_minute, domyslne.disk_warn_percent, domyslne.disk_critical_percent), (300, 60, 85, 90))
        self.assertEqual(domyslne.upload_roots, (Path("/danaco-server/danaco-cloud"),))

    def test_sekcja_nadpisuje_pola_i_odrzuca_nieznane_oraz_zle_wartosci(self) -> None:
        wynik = cloud_settings.from_dict({"cache_ttl_s": 60, "mount_roots": ["/mnt", "/srv/udzialy"], "s3_buckets": ["danaco-modele"], "rclone_rc_url": "http://127.0.0.1:5572"})
        self.assertEqual((wynik.cache_ttl_s, wynik.mount_roots, wynik.s3_buckets, wynik.rclone_rc_url), (60, ("/mnt", "/srv/udzialy"), ("danaco-modele",), "http://127.0.0.1:5572"))
        for zle in ({"nieznane": 1}, {"cache_ttl_s": 1}, {"requests_per_minute": "x"}, {"rclone_rc_url": "http://obcy.example:5572"}, {"disk_warn_percent": 95, "disk_critical_percent": 90},
                    {"s3_buckets": ["Zly Zasobnik"]}, {"upload_roots": ["wzgledna"]}, {"enabled": "tak"}):
            with self.subTest(zle=zle), self.assertRaises(cloud_settings.CloudSettingsError):
                cloud_settings.from_dict(zle)

    def test_ustawienia_uslugi_przyjmuja_sekcje_cloud_i_maja_domyslna(self) -> None:
        with tempfile.TemporaryDirectory() as katalog:
            domyslne = ustawienia_probne(Path(katalog))
            self.assertEqual(domyslne.cloud, cloud_settings.CloudSettings())
            wlasne = ustawienia_probne(Path(katalog), cloud={"cache_ttl_s": 120})
            self.assertEqual(wlasne.cloud.cache_ttl_s, 120)
            with self.assertRaises(BladUstawien):
                ustawienia_probne(Path(katalog), cloud={"cache_ttl_s": 0})
        self.assertIsNotNone(z_slownika)


class TestPlikowZKluczami(unittest.TestCase):
    def setUp(self) -> None:
        katalog = tempfile.TemporaryDirectory()
        self.addCleanup(katalog.cleanup)
        self.plik = Path(katalog.name) / "api.env"

    def test_czyta_export_cudzyslowy_i_pomija_komentarze(self) -> None:
        self.plik.write_text("# komentarz\nexport A=1\nB='dwa'\n  export C=\"trzy\"  \nzepsuty wiersz\nexport D=\n", encoding="utf-8")
        self.assertEqual(read_env_file(self.plik), {"A": "1", "B": "dwa", "C": "trzy", "D": ""})

    def test_brak_pliku_i_brak_zmiennych_to_blad_bez_wartosci(self) -> None:
        with self.assertRaises(CloudError) as brak:
            read_env_file(self.plik)
        self.assertEqual(brak.exception.kod, "chmura-brak-danych")
        self.assertIn(str(self.plik), brak.exception.komunikat)
        self.plik.write_text("export TAJNY=sekret-123\n", encoding="utf-8")
        with self.assertRaises(CloudError) as zmienne:
            require(read_env_file(self.plik), ("TAJNY", "BRAKUJE"), self.plik)
        self.assertIn("BRAKUJE", zmienne.exception.komunikat)
        self.assertNotIn("sekret-123", zmienne.exception.komunikat)

    def test_za_duzy_plik_i_brak_prawa_odczytu(self) -> None:
        self.plik.write_bytes(b"x" * (70 * 1024))
        with self.assertRaises(CloudError) as duzy:
            read_env_file(self.plik)
        self.assertIn("64 KiB", duzy.exception.komunikat)
        self.plik.write_text("export A=1\n", encoding="utf-8")
        self.plik.chmod(0)
        try:
            import os
            if os.geteuid() != 0:
                with self.assertRaises(CloudError) as odmowa:
                    read_env_file(self.plik)
                self.assertIn("nie ma prawa odczytu", odmowa.exception.komunikat)
        finally:
            self.plik.chmod(0o600)


class TestLimituZapytan(unittest.TestCase):
    def test_okno_przesuwne_na_dostawce(self) -> None:
        zegar = Zegar()
        brama = RequestGate(3, zegar)
        for _ in range(3):
            brama.acquire("ovh")
        with self.assertRaises(CloudError) as limit:
            brama.acquire("ovh")
        self.assertEqual(limit.exception.kod, "chmura-limit")
        self.assertEqual(limit.exception.dodatkowe["reset_s"], 61)
        brama.acquire("cloudflare")  # osobny limit dostawcy
        status = brama.status("ovh")
        self.assertEqual((status["uzyto_w_oknie"], status["zostalo"], status["odrzucone"], status["lacznie"]), (3, 0, 1, 3))
        zegar.t += 61
        brama.acquire("ovh")
        self.assertEqual(brama.status("ovh")["uzyto_w_oknie"], 1)

    def test_transport_za_brama_liczy_kazde_zapytanie_i_przerywa_po_limicie(self) -> None:
        brama = RequestGate(2, Zegar())
        wyslane: list[str] = []

        def transport(zadanie: HttpRequest) -> HttpResponse:
            wyslane.append(zadanie.url)
            return HttpResponse(200)
        bramkowany = gated(transport, brama, "ovh")
        bramkowany(HttpRequest("GET", "https://a"))
        bramkowany(HttpRequest("GET", "https://b"))
        with self.assertRaises(CloudError):
            bramkowany(HttpRequest("GET", "https://c"))
        self.assertEqual(wyslane, ["https://a", "https://b"])


class TestPamieciOdczytow(unittest.TestCase):
    def test_swiezy_wpis_z_pamieci_ze_znacznikiem_czasu(self) -> None:
        zegar = Zegar()
        pamiec = ReadCache(zegar)
        wywolania: list[int] = []

        def wczytaj() -> dict[str, int]:
            wywolania.append(1)
            return {"n": len(wywolania)}
        pierwszy = pamiec.get("ovh", wczytaj, 300)
        self.assertEqual((pierwszy["dane"], pierwszy["z_pamieci"], pierwszy["wiek_s"], pierwszy["nieaktualne"]), ({"n": 1}, False, 0, False))
        self.assertEqual(pierwszy["odczytano"], "1970-01-01T00:16:40Z")
        zegar.t += 100
        drugi = pamiec.get("ovh", wczytaj, 300)
        self.assertEqual((drugi["dane"], drugi["z_pamieci"], drugi["wiek_s"], drugi["wazne_s"]), ({"n": 1}, True, 100, 300))
        zegar.t += 250
        trzeci = pamiec.get("ovh", wczytaj, 300)
        self.assertEqual((trzeci["dane"], trzeci["z_pamieci"]), ({"n": 2}, False))
        self.assertEqual(len(wywolania), 2)

    def test_wymuszenie_odswieza_a_blad_dostawcy_zwraca_ostatni_odczyt_jako_nieaktualny(self) -> None:
        zegar = Zegar()
        pamiec = ReadCache(zegar)
        pamiec.get("cf", lambda: {"v": 1}, 300)
        zegar.t += 10

        def limit() -> dict[str, int]:
            raise CloudError("chmura-limit", "Limit.")
        stary = pamiec.get("cf", limit, 300, force=True)
        self.assertEqual((stary["dane"], stary["nieaktualne"], stary["z_pamieci"], stary["blad"]["kod"]), ({"v": 1}, True, True, "chmura-limit"))
        zegar.t += 400
        po_terminie = pamiec.get("cf", limit, 300)
        self.assertEqual((po_terminie["dane"], po_terminie["nieaktualne"], po_terminie["wiek_s"]), ({"v": 1}, True, 410))

    def test_blad_bez_wczesniejszego_odczytu_jest_zgloszony_a_niepowodzenie_nie_zapisuje_pamieci(self) -> None:
        pamiec = ReadCache(Zegar())

        def zepsute() -> int:
            raise CloudError("chmura-niedostepny", "Brak.")
        with self.assertRaises(CloudError):
            pamiec.get("x", zepsute, 60)
        self.assertEqual(pamiec.get("x", lambda: 7, 60)["dane"], 7)

    def test_uniewaznienie_i_czas_ostatniego_odczytu(self) -> None:
        zegar = Zegar()
        pamiec = ReadCache(zegar)
        pamiec.get("huggingface", lambda: 1, 60)
        pamiec.get("huggingface:obiekty:a", lambda: 2, 60)
        zegar.t += 5
        pamiec.get("ovh", lambda: 3, 60)
        self.assertEqual(pamiec.last_read("huggingface"), 1000.0)
        self.assertEqual(pamiec.invalidate("huggingface"), 2)
        self.assertIsNone(pamiec.last_read("huggingface"))
        self.assertEqual(pamiec.last_read("ovh"), 1005.0)


if __name__ == "__main__":
    unittest.main()
