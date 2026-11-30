# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
from unittest import mock

from danaco_diagnostic import backup_points
from danaco_diagnostic import server as modul_serwera
from danaco_diagnostic.authentication import BladAkcji

from .test_server import PodstawaSerwera

ID_PUNKTU = "f90b2d6b-9679-4a79-938e-2e8b3bc149fc"
TRASY_ODCZYTU = {
    "stan": "punkt-stan", "przywroc/podglad": "punkt-przywroc-podglad", "porownaj": "punkt-porownaj",
}


class TestPunktowKopiiWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.naglowki = {"Origin": "null"}

    def zaloguj_sie(self) -> None:
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def wywolaj(self, trasa: str, tresc: dict, oczekiwany: int = 200) -> dict:
        status, _, dane = self.json("POST", "/api/kopie/punkt/" + trasa, {"serwer": "danaco-nexus", **tresc}, self.naglowki)
        self.assertEqual(status, oczekiwany, dane)
        return dane

    def wpisy_akcji(self, akcja: str) -> list[str]:
        return [tekst for _, tekst in self.wpisy if f"akcja={akcja} " in tekst]

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in (*TRASY_ODCZYTU, "montuj", "odmontuj", "przywroc"):
            with self.subTest(trasa=trasa):
                status, _, dane = self.json("POST", "/api/kopie/punkt/" + trasa, {"serwer": "danaco-nexus", "id": ID_PUNKTU}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()

    def test_odczyty_przekazuja_tylko_znane_pola_i_nie_trafiaja_do_dziennika(self) -> None:
        self.zaloguj_sie()
        for trasa, operacja in TRASY_ODCZYTU.items():
            with self.subTest(trasa=trasa):
                self.usluga.pliki.json.reset_mock()
                self.usluga.pliki.json.return_value = {"zamontowany": None}
                self.wywolaj(trasa, {"sciezka": "/p/a", "katalog": "/k", "nazwa": "n", "cel": "/c", "konflikt": "zamien", "obce": 1})
                self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", operacja, {"sciezka": "/p/a", "katalog": "/k", "nazwa": "n", "cel": "/c"}))
        self.assertEqual([t for _, t in self.wpisy if "akcja=kopie-punkt" in t or "akcja=pliki-punkt" in t], [])

    def test_montowanie_i_odmontowanie_trafiaja_do_dziennika_akcji(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "zamontowano", "czas_montowania_s": 21.5, "zamontowany": {"id": ID_PUNKTU, "utworzono": "2026-10-08T22:03:00Z"}}
        self.wywolaj("montuj", {"id": ID_PUNKTU, "obce": 1})
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", "punkt-montuj", {"id": ID_PUNKTU}))
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], modul_serwera.LIMIT_MONTOWANIA_PUNKTU_S)
        wpis = self.wpisy_akcji("kopie-punkt-montuj")[0]
        self.assertIn("wynik=ok", wpis)
        self.assertIn(ID_PUNKTU, wpis)
        self.assertIn("2026-10-08T22:03:00Z", wpis)
        self.usluga.pliki.json.return_value = {"status": "odmontowano", "punkt": ID_PUNKTU, "utworzono": "2026-10-08T22:03:00Z"}
        self.wywolaj("odmontuj", {})
        self.assertIn("wynik=ok", self.wpisy_akcji("kopie-punkt-odmontuj")[0])

    def test_odmowy_montowania_maja_kody_http_i_trafiaja_do_dziennika(self) -> None:
        self.zaloguj_sie()
        przypadki = [("fuse-niezgodny", 502), ("blad-montowania", 502), ("inny-punkt-zamontowany", 409), ("nie-ma-punktu", 404), ("punkt-uszkodzony", 409),
                     ("punkt-zajety", 409), ("brak-agenta", 503), ("limit-czasu", 504)]
        for kod, oczekiwany in przypadki:
            with self.subTest(kod=kod):
                self.usluga.pliki.json.side_effect = BladAkcji(kod, "Odmowa.")
                self.assertEqual(self.wywolaj("montuj", {"id": ID_PUNKTU}, oczekiwany)["kod"], kod)
                self.assertIn(f"wynik=blad:{kod}", self.wpisy_akcji("kopie-punkt-montuj")[-1])

    def test_przywrocenie_przekazuje_znane_pola_i_zapisuje_miejsce_docelowe_oraz_punkt(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "przywrocono", "sciezka": "/p/md5/etc/x.conf", "cel": "/etc/x.conf", "zastapiono": True,
                                               "punkt": {"id": ID_PUNKTU, "utworzono": "2026-10-08T22:03:00Z", "rodzaj": "full"}}
        self.wywolaj("przywroc", {"sciezka": "/p/md5/etc/x.conf", "katalog": "/etc", "nazwa": "x.conf", "konflikt": "zamien", "trwale": True})
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3],
                         ("danaco-nexus", "punkt-przywroc", {"sciezka": "/p/md5/etc/x.conf", "katalog": "/etc", "nazwa": "x.conf", "konflikt": "zamien"}))
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], modul_serwera.LIMIT_KOPIOWANIA_PLIKOW_S)
        wpis = self.wpisy_akcji("pliki-punkt-przywroc")[0]
        self.assertIn("wynik=ok", wpis)
        self.assertIn('"do":"/etc/x.conf"', wpis)
        self.assertIn(ID_PUNKTU, wpis)

    def test_konflikt_nazwy_przy_przywracaniu_nie_trafia_do_dziennika(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "konflikt", "cel": "/etc/x.conf", "proponowana_nazwa": "x (kopia).conf", "cel_typ": "plik"}
        self.assertEqual(self.wywolaj("przywroc", {"sciezka": "/p/x", "katalog": "/etc"})["status"], "konflikt")
        self.assertEqual(self.wpisy_akcji("pliki-punkt-przywroc"), [])

    def test_odmowy_przywracania_maja_kody_http_i_trafiaja_do_dziennika(self) -> None:
        self.zaloguj_sie()
        przypadki = [("kopia-tylko-odczyt", 403), ("poza-punktem", 403), ("punkt-niezamontowany", 409), ("bez-kosza", 409),
                     ("sciezka-chroniona", 403), ("caly-wolumin", 400), ("brak-celu", 400), ("brak-miejsca", 507)]
        for kod, oczekiwany in przypadki:
            with self.subTest(kod=kod):
                self.usluga.pliki.json.side_effect = BladAkcji(kod, "Odmowa.")
                self.assertEqual(self.wywolaj("przywroc", {"sciezka": "/p/x", "katalog": "/etc"}, oczekiwany)["kod"], kod)
                self.assertIn(f"wynik=blad:{kod}", self.wpisy_akcji("pliki-punkt-przywroc")[-1])

    def test_limity_czasu_uslugi_sa_wieksze_od_limitow_na_serwerze(self) -> None:
        self.assertGreater(modul_serwera.LIMIT_MONTOWANIA_PUNKTU_S, backup_points.LIMIT_MONTOWANIA_S)

    def test_kazdy_kod_odmowy_modulu_ma_status_http(self) -> None:
        with open(backup_points.__file__, encoding="utf-8") as plik:
            zrodlo = plik.read()
        import re
        kody = set(re.findall(r'BladPliku\("([a-z-]+)"', zrodlo))
        self.assertEqual(sorted(k for k in kody if k not in modul_serwera.STATUSY_BLEDOW), [])
