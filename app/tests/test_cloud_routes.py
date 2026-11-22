# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy `/api/cloud/*` i akcje `cloud.object.*` przez prawdziwy serwer HTTP usługi: sesja, odczyty z pamięci, błędy dostawców, pobranie obiektu, wysłanie (potwierdzenie)
i usunięcie (potwierdzenie z hasłem, brak kosza), dziennik bez sekretów."""

import json
from datetime import datetime, timezone
from unittest import mock

from danaco_diagnostic import cloud_actions
from danaco_diagnostic.cloud_service import CloudService, register_service
from danaco_diagnostic.cloud_settings import CloudSettings
from danaco_diagnostic.log import Dziennik

from .mock_cloud import NOW, SECRET_VALUES, MockCloud, write_env_files
from .base import HASLO_PROBNE
from .sample_state import stan_zbiorczy
from .test_cloud_storage import MOUNTS, statvfs
from .test_server import PodstawaSerwera

ODCZYTY = ("/api/cloud/ovh", "/api/cloud/cloudflare", "/api/cloud/cloudflare/strefa?id=" + "a" * 32, "/api/cloud/huggingface", "/api/cloud/obiekty?zasobnik=danaco-modele",
           "/api/cloud/magazyny", "/api/cloud/limity")


class PodstawaTras(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.pliki = write_env_files(self.katalog)
        self.wysylka = self.katalog / "wysylka"
        self.wysylka.mkdir()
        self.api = MockCloud()
        self.ustawienia_chmury = CloudSettings(ovh_file=self.pliki["ovh"], cloudflare_file=self.pliki["cloudflare"], huggingface_s3_file=self.pliki["s3"],
                                               upload_roots=(self.wysylka,), max_upload_bytes=1000)
        stan = stan_zbiorczy(["http://127.0.0.1:18999"], datetime(2026, 10, 21, 18, tzinfo=timezone.utc))
        self.usluga_chmury = CloudService(self.ustawienia_chmury, lambda: stan, "danaco-nexus", transport=self.api, clock=lambda: NOW, mounts_text=lambda: MOUNTS, statvfs=statvfs(50))
        register_service(self.u, self.usluga_chmury)
        self.usluga.zbiorczy = json.dumps(stan).encode()
        self.wpisy_chmury: list[tuple[int, str]] = []
        zalozenie = mock.patch("danaco_diagnostic.cloud_routes.dziennik", Dziennik(wyslij=lambda p, t: self.wpisy_chmury.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def przygotuj(self, akcja: str, cel: dict) -> tuple[int, dict]:
        status, _, dane = self.json("POST", "/api/akcje/przygotuj", {"serwer": self.u.serwer, "akcja": akcja, "cel": cel}, self.naglowki)
        return status, dane

    def wykonaj(self, token: str, haslo: str | None = None) -> tuple[int, dict]:
        status, _, dane = self.json("POST", "/api/akcje/wykonaj", {"token": token, **({"haslo": haslo} if haslo is not None else {})}, self.naglowki)
        return status, dane


class TestTras(PodstawaTras):
    def test_kazda_trasa_wymaga_sesji(self) -> None:
        for sciezka in ODCZYTY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki={"Origin": "null"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("POST", "/api/cloud/obiekt/pobierz", {"zasobnik": "danaco-modele", "klucz": "readme.txt"}, {"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, _, dane = self.json("GET", "/api/cloud/obiekt/plik?t=zly", naglowki={"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (410, "bilet-niewazny"))
        self.assertEqual(self.api.calls, [], "żadne zapytanie do dostawców bez sesji")

    def test_odczyty_zwracaja_koperte_z_czasem_i_wiekiem(self) -> None:
        for sciezka in ODCZYTY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("GET", sciezka, naglowki=self.naglowki)
                self.assertEqual((status, dane["ok"]), (200, True), dane)
                if "limity" not in sciezka or "magazyny" in sciezka:
                    self.assertEqual({"odczytano", "wiek_s", "wazne_s", "z_pamieci", "nieaktualne", "dane", "alarmy"} - set(dane), set())
        status, _, dane = self.json("GET", "/api/cloud/ovh", naglowki=self.naglowki)
        self.assertEqual((dane["z_pamieci"], dane["limity"]["limit_na_minute"]), (True, 60))

    def test_odswiez_pyta_dostawce_od_nowa(self) -> None:
        self.json("GET", "/api/cloud/huggingface", naglowki=self.naglowki)
        zapytania = len(self.api.calls)
        self.json("GET", "/api/cloud/huggingface", naglowki=self.naglowki)
        self.assertEqual(len(self.api.calls), zapytania)
        status, _, dane = self.json("GET", "/api/cloud/huggingface?odswiez=1", naglowki=self.naglowki)
        self.assertEqual((status, dane["z_pamieci"]), (200, False))
        self.assertGreater(len(self.api.calls), zapytania)

    def test_odpowiedzi_nie_zawieraja_kluczy_i_nie_ma_trasy_zmian_dns(self) -> None:
        tekst = ""
        for sciezka in ODCZYTY:
            _, _, surowe = self.zapytanie("GET", sciezka, naglowki=self.naglowki)
            tekst += surowe.decode()
        for tajne in SECRET_VALUES:
            self.assertNotIn(tajne, tekst)
        for metoda, sciezka in (("POST", "/api/cloud/dns"), ("POST", "/api/cloud/cloudflare/dns"), ("POST", "/api/cloud/cloudflare/rekord"), ("POST", "/api/cloud/cloudflare")):
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json(metoda, sciezka, {"strefa": "a" * 32}, self.naglowki)
                self.assertIn(status, (404, 405))

    def test_blad_dostawcy_ma_status_i_komunikat_bez_klucza(self) -> None:
        self.pliki["ovh"].unlink()
        status, _, dane = self.json("GET", "/api/cloud/ovh", naglowki=self.naglowki)
        self.assertEqual((status, dane["kod"]), (503, "chmura-brak-danych"))
        self.assertIn("ovh.env", dane["komunikat"])
        status, _, dane = self.json("GET", "/api/cloud/obiekty?zasobnik=NIE", naglowki=self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))
        status, _, dane = self.json("GET", "/api/cloud/obiekty?zasobnik=nie-ma-takiego", naglowki=self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "chmura-nie-ma"))

    def test_limit_zapytan_zwraca_429_gdy_nie_ma_jeszcze_odczytu(self) -> None:
        self.usluga_chmury.gate.per_minute = 1
        status, _, dane = self.json("GET", "/api/cloud/ovh", naglowki=self.naglowki)
        self.assertEqual((status, dane["kod"]), (429, "chmura-limit"))
        self.assertIn("limit", dane["komunikat"])

    def test_wylaczona_strona_to_503(self) -> None:
        wylaczona = CloudService(CloudSettings(enabled=False), lambda: None, "danaco-nexus", transport=self.api)
        register_service(self.u, wylaczona)
        status, _, dane = self.json("GET", "/api/cloud/ovh", naglowki=self.naglowki)
        self.assertEqual((status, dane["kod"]), (503, "akcje-niedostepne"))
        self.assertEqual(self.api.calls, [])

    def test_pobranie_obiektu_linkiem_jednorazowym_z_wpisem_w_dzienniku(self) -> None:
        status, _, token = self.json("POST", "/api/cloud/obiekt/pobierz", {"zasobnik": "danaco-modele", "klucz": "modele/bielik.gguf"}, self.naglowki)
        self.assertEqual((status, token["rozmiar_b"], token["nazwa"]), (200, 5000, "bielik.gguf"))
        status, naglowki, tresc = self.zapytanie("GET", "/api/cloud/obiekt/plik?t=" + token["token"])
        self.assertEqual((status, tresc), (200, b"x" * 5000))
        self.assertIn('attachment; filename="bielik.gguf"', naglowki["content-disposition"])
        self.assertEqual((naglowki["content-length"], naglowki["cache-control"]), ("5000", "no-store"))
        status, _, ponowne = self.json("GET", "/api/cloud/obiekt/plik?t=" + token["token"])
        self.assertEqual((status, ponowne["kod"]), (410, "bilet-niewazny"))
        wpisy = " ".join(t for _, t in self.wpisy_chmury)
        self.assertIn("akcja=cloud.object.download", wpisy)
        self.assertIn("wynik=ok", wpisy)
        self.assertNotIn(token["token"], wpisy)

    def test_pobranie_nieistniejacego_obiektu_i_zlego_zadania(self) -> None:
        status, _, dane = self.json("POST", "/api/cloud/obiekt/pobierz", {"zasobnik": "danaco-modele", "klucz": "nie-ma.bin"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "chmura-nie-ma"))
        self.assertIn("akcja=cloud.object.download", self.wpisy_chmury[-1][1])
        self.assertIn("wynik=odmowa:chmura-nie-ma", self.wpisy_chmury[-1][1])
        status, _, dane = self.json("POST", "/api/cloud/obiekt/pobierz", {"zasobnik": "ZLY", "klucz": "x"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "dane-niepoprawne"))
        status, _, dane = self.json("POST", "/api/cloud/obiekt/pobierz", {"zasobnik": "danaco-modele", "klucz": "x"}, {"Origin": "https://obca.example", "Authorization": self.naglowki["Authorization"]})
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))


class TestAkcji(PodstawaTras):
    def plik(self, nazwa: str = "wysylany.txt", tresc: bytes = b"zawartosc 1234") -> str:
        sciezka = self.wysylka / nazwa
        sciezka.write_bytes(tresc)
        return str(sciezka)

    def test_wysylanie_wymaga_potwierdzenia_bez_hasla_i_sprawdza_rozmiar_w_chmurze(self) -> None:
        cel = {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucz": "wyslane/a.txt", "sciezka": self.plik()}
        status, opis = self.przygotuj(cloud_actions.UPLOAD, cel)
        self.assertEqual((status, opis["ok"], opis["wymaga_hasla"], opis["ryzyko"], opis["odwracalne"]), (200, True, False, "srednie", "tak"), opis)
        self.assertIn("Wysłać plik wysylany.txt do zasobnika danaco-modele?", opis["opis"])
        self.assertNotIn("wyslane/a.txt", self.api.objects["danaco-modele"])
        status, wynik = self.wykonaj(opis["token"])
        self.assertEqual((status, wynik["szczegoly"]["rozmiar_b"]), (200, 14), wynik)
        self.assertEqual(self.api.objects["danaco-modele"]["wyslane/a.txt"], b"zawartosc 1234")
        self.assertTrue(any("akcja=cloud.object.upload" in t and "wynik=ok" in t for _, t in self.wpisy))

    def test_nadpisanie_istniejacego_obiektu_wymaga_jawnej_zgody_i_ostrzega(self) -> None:
        cel = {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucz": "readme.txt", "sciezka": self.plik()}
        status, odmowa = self.przygotuj(cloud_actions.UPLOAD, cel)
        self.assertEqual((status, odmowa["kod"]), (409, "istnieje"))
        status, opis = self.przygotuj(cloud_actions.UPLOAD, {**cel, "nadpisz": True})
        self.assertEqual(status, 200)
        self.assertTrue(any("bezpowrotnie" in o for o in opis["ostrzezenia"]), opis["ostrzezenia"])
        self.assertIn("Nadpisanie", {s["etykieta"] for s in opis["szczegoly"]})

    def test_wysylanie_odrzuca_pliki_spoza_katalogow_wysylki_i_za_duze(self) -> None:
        poza = self.katalog / "poza.txt"
        poza.write_bytes(b"x")
        for sciezka, kod in ((str(poza), "sciezka-chroniona"), ("/etc/shadow", "sciezka-chroniona"), (self.plik("duzy", b"x" * 1001), "za-duzy"), (str(self.wysylka / "nie-ma"), "nie-ma")):
            with self.subTest(sciezka=sciezka):
                status, odmowa = self.przygotuj(cloud_actions.UPLOAD, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucz": "k", "sciezka": sciezka})
                self.assertEqual(odmowa["kod"], kod)
        self.assertEqual(self.api.s3_auth and [m for m, _ in self.api.calls if m == "PUT"], [])

    def test_usuniecie_pokazuje_ostrzezenie_o_braku_kosza_i_wymaga_hasla(self) -> None:
        cel = {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["readme.txt"]}
        status, opis = self.przygotuj(cloud_actions.DELETE, cel)
        self.assertEqual((status, opis.get("wymaga_hasla"), opis.get("ryzyko"), opis.get("odwracalne")), (200, True, "wysokie", "nie"), opis)
        self.assertIn("nie ma kosza", " ".join(opis["ostrzezenia"]))
        self.assertIn("trwale usunięty", opis["krytyczne"])
        self.assertIn("Nie. W chmurze nie ma kosza", opis["cofniecie"])
        # bez hasła w zalogowanej sesji: odmowa, obiekt zostaje
        status, odmowa = self.wykonaj(opis["token"])
        self.assertEqual((status, odmowa["kod"]), (403, "haslo-wymagane"))
        self.assertIn("readme.txt", self.api.objects["danaco-modele"])

    def test_usuniecie_ze_zlym_haslem_nic_nie_kasuje_a_z_dobrym_kasuje_i_weryfikuje(self) -> None:
        cel = {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["readme.txt"]}
        _, opis = self.przygotuj(cloud_actions.DELETE, cel)
        status, odmowa = self.wykonaj(opis["token"], "zle-haslo-xyz")
        self.assertEqual((status, odmowa["kod"]), (403, "zle-haslo"))
        self.assertIn("readme.txt", self.api.objects["danaco-modele"])
        _, opis = self.przygotuj(cloud_actions.DELETE, cel)
        status, wynik = self.wykonaj(opis["token"], HASLO_PROBNE)
        self.assertEqual((status, wynik["ok"]), (200, True), wynik)
        self.assertNotIn("readme.txt", self.api.objects["danaco-modele"])
        self.assertIn("został usunięty", wynik["komunikat"])
        self.assertTrue(any("akcja=cloud.object.delete" in t and "wynik=ok" in t for _, t in self.wpisy))
        # ponowne usunięcie tego samego obiektu: nie ma czego usuwać
        status, odmowa = self.przygotuj(cloud_actions.DELETE, cel)
        self.assertEqual((status, odmowa["kod"]), (404, "chmura-nie-ma"))

    def test_usuniecie_partii_z_jednym_oknem_i_czesciowym_niepowodzeniem(self) -> None:
        klucze = ["modele/bielik.gguf", "modele/pllum.gguf", "readme.txt"]
        status, opis = self.przygotuj(cloud_actions.DELETE, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": klucze})
        self.assertEqual((status, opis["wymaga_hasla"]), (200, True), opis)
        self.assertIn("Usunąć 3 obiektów z zasobnika danaco-modele?", opis["opis"])
        self.assertEqual({s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}["Liczba obiektów"], "3")
        self.api.objects["danaco-modele"].pop("readme.txt")  # zniknął między oknem a wykonaniem
        status, wynik = self.wykonaj(opis["token"], HASLO_PROBNE)
        self.assertEqual((status, wynik["ok"], wynik["szczegoly"]["usunieto"], wynik["szczegoly"]["nieudane"]), (200, True, 2, 1), wynik)
        self.assertEqual(wynik["komunikat"], "Usunięto 2 z 3 obiektów z zasobnika danaco-modele.")
        self.assertIn("readme.txt: obiektu nie ma już w zasobniku", wynik["wiersze"][0])
        self.assertEqual(set(self.api.objects["danaco-modele"]), set())

    def test_partia_bez_zadnego_usunietego_obiektu_to_blad(self) -> None:
        _, opis = self.przygotuj(cloud_actions.DELETE, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["readme.txt"]})
        self.api.objects["danaco-modele"].pop("readme.txt")
        status, wynik = self.wykonaj(opis["token"], HASLO_PROBNE)
        self.assertEqual((status, wynik["kod"]), (500, "blad-wykonania"))
        self.assertIn("Nie usunięto żadnego obiektu", wynik["komunikat"])

    def test_akcje_maja_osobny_limit_zapytan_od_odczytow(self) -> None:
        self.usluga_chmury.gate.per_minute = 3
        status, _, dane = self.json("GET", "/api/cloud/huggingface", naglowki=self.naglowki)  # lista zasobników i statystyki dwóch zasobników: 3 zapytania
        self.assertEqual((status, dane["limity"]["zostalo"]), (200, 0))
        status, opis = self.przygotuj(cloud_actions.DELETE, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["readme.txt"]})
        self.assertEqual(status, 200, opis)
        self.assertEqual(self.usluga_chmury.gate.status("huggingface-akcje")["lacznie"], 1)
        status, _, dane = self.json("GET", "/api/cloud/huggingface?odswiez=1", naglowki=self.naglowki)
        self.assertEqual((status, dane["nieaktualne"], dane["blad"]["kod"]), (200, True, "chmura-limit"))

    def test_walidacja_celu_i_zadne_haslo_ani_sekret_w_dzienniku(self) -> None:
        zle = ({}, {"dostawca": "ovh", "zasobnik": "danaco-modele", "klucze": ["k"]}, {"dostawca": "huggingface", "zasobnik": "ZLY", "klucze": ["k"]},
               {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": [""]}, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": []},
               {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["a", "a"]}, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": [f"k{i}" for i in range(11)]},
               {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": "k"}, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucz": "k"},
               {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["k"], "dodatek": 1})
        for cel in zle:
            with self.subTest(cel=cel):
                status, odmowa = self.przygotuj(cloud_actions.DELETE, cel)
                self.assertIn(status, (400,), odmowa)
        _, opis = self.przygotuj(cloud_actions.DELETE, {"dostawca": "huggingface", "zasobnik": "danaco-modele", "klucze": ["readme.txt"]})
        self.wykonaj(opis["token"], "haslo-ktore-nie-moze-trafic-do-dziennika")
        dziennik = json.dumps(self.wpisy) + json.dumps(self.wpisy_chmury)
        self.assertNotIn("haslo-ktore-nie-moze-trafic-do-dziennika", dziennik)
        for tajne in SECRET_VALUES:
            self.assertNotIn(tajne, dziennik)

    def test_akcje_chmury_nie_przechodza_na_drugi_serwer(self) -> None:
        from danaco_diagnostic import management_actions
        self.assertTrue(set(cloud_actions.AKCJE) <= management_actions.TYLKO_LOKALNIE)
        self.assertTrue(management_actions.wymaga_hasla(self.u, cloud_actions.DELETE, {}))
        self.assertFalse(management_actions.wymaga_hasla(self.u, cloud_actions.UPLOAD, {}))


if __name__ == "__main__":
    import unittest
    unittest.main()
