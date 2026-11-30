# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
from unittest import mock

from danaco_diagnostic import server as modul_serwera
from danaco_diagnostic.authentication import BladAkcji

from .test_server import PodstawaSerwera

TRASY_ODCZYTU = {
    "wlasciwosci": "wlasciwosci-odczyt", "wlasciwosci/rozmiar": "wlasciwosci-rozmiar", "wlasciwosci/suma": "wlasciwosci-suma",
}
TRASY_ZMIAN = ("przenies", "kopiuj", "spakuj")


class TestWlasciwosciWApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.naglowki = {"Origin": "null"}

    def zaloguj_sie(self) -> None:
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def wywolaj(self, trasa: str, tresc: dict, oczekiwany: int = 200) -> dict:
        status, _, dane = self.json("POST", "/api/pliki/" + trasa, {"serwer": "danaco-nexus", **tresc}, self.naglowki)
        self.assertEqual(status, oczekiwany, dane)
        return dane

    def wpisy_akcji(self, akcja: str) -> list[str]:
        return [tekst for _, tekst in self.wpisy if f"akcja={akcja} " in tekst]

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in (*TRASY_ODCZYTU, *TRASY_ZMIAN, "historia"):
            with self.subTest(trasa=trasa):
                status, _, dane = self.json("POST", "/api/pliki/" + trasa, {"serwer": "danaco-nexus", "sciezka": "/tmp/x", "katalog": "/tmp"}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()

    def test_odczyty_przekazuja_tylko_sciezke_i_nie_trafiaja_do_dziennika(self) -> None:
        self.zaloguj_sie()
        for trasa, operacja in TRASY_ODCZYTU.items():
            with self.subTest(trasa=trasa):
                self.usluga.pliki.json.reset_mock()
                self.usluga.pliki.json.return_value = {"sciezka": "/tmp/x"}
                dane = self.wywolaj(trasa, {"sciezka": "/tmp/x", "katalog": "/etc", "nazwa": "obca"})
                self.assertEqual(dane["sciezka"], "/tmp/x")
                self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", operacja, {"sciezka": "/tmp/x"}))
        self.assertEqual([tekst for _, tekst in self.wpisy if "akcja=pliki-wlasciwosci" in tekst], [])

    def test_limity_czasu_sa_wieksze_od_limitow_operacji_na_serwerze(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {}
        oczekiwane = {"wlasciwosci/rozmiar": modul_serwera.LIMIT_ROZMIARU_KATALOGU_S, "wlasciwosci/suma": modul_serwera.LIMIT_SUMY_PLIKU_S,
                      "przenies": modul_serwera.LIMIT_KOPIOWANIA_PLIKOW_S, "kopiuj": modul_serwera.LIMIT_KOPIOWANIA_PLIKOW_S,
                      "spakuj": modul_serwera.LIMIT_PAKOWANIA_PLIKOW_S}
        for trasa, limit in oczekiwane.items():
            with self.subTest(trasa=trasa):
                self.wywolaj(trasa, {"sciezka": "/tmp/x", "katalog": "/tmp/cel"})
                self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], limit)
        from danaco_diagnostic import zip_archive, copying, properties
        self.assertGreater(modul_serwera.LIMIT_ROZMIARU_KATALOGU_S, properties.LIMIT_ROZMIARU_S)
        self.assertGreater(modul_serwera.LIMIT_SUMY_PLIKU_S, properties.LIMIT_SUMY_S)
        self.assertGreater(modul_serwera.LIMIT_KOPIOWANIA_PLIKOW_S, copying.LIMIT_KOPIOWANIA_S)
        self.assertGreater(modul_serwera.LIMIT_PAKOWANIA_PLIKOW_S, zip_archive.LIMIT_PAKOWANIA_S)

    def test_zmiany_przekazuja_znane_pola_i_zapisuja_miejsce_docelowe(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "przeniesiono", "sciezka": "/tmp/a/x.txt", "cel": "/tmp/b/y.txt"}
        self.wywolaj("przenies", {"sciezka": "/tmp/a/x.txt", "katalog": "/tmp/b", "nazwa": "y.txt", "konflikt": "nowa-nazwa", "trwale": True, "obce": 1})
        self.assertEqual(self.usluga.pliki.json.call_args.args[:3],
                         ("danaco-nexus", "przenies", {"sciezka": "/tmp/a/x.txt", "katalog": "/tmp/b", "nazwa": "y.txt", "konflikt": "nowa-nazwa"}))
        wpis = self.wpisy_akcji("pliki-przenies")[0]
        self.assertIn("wynik=ok", wpis)
        self.assertIn('"do":"/tmp/b/y.txt"', wpis)
        self.assertIn('"konflikt":"nowa-nazwa"', wpis)

    def test_konflikt_nazwy_nie_trafia_do_dziennika_zmian(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "konflikt", "cel": "/tmp/b/x.txt", "proponowana_nazwa": "x (kopia).txt", "cel_typ": "plik"}
        dane = self.wywolaj("kopiuj", {"sciezka": "/tmp/a/x.txt", "katalog": "/tmp/b"})
        self.assertEqual((dane["status"], dane["proponowana_nazwa"]), ("konflikt", "x (kopia).txt"))
        self.assertEqual(self.wpisy_akcji("pliki-kopiuj"), [])

    def test_odmowy_serwera_docelowego_maja_kody_http_i_trafiaja_do_dziennika(self) -> None:
        self.zaloguj_sie()
        przypadki = [("to-samo-miejsce", 409), ("cel-w-zrodle", 409), ("sciezka-chroniona", 403), ("kosz-tylko-odczyt", 403), ("za-duzy", 413),
                     ("limit-wpisow", 413), ("limit-czasu", 504), ("brak-miejsca", 507), ("bez-kosza", 409), ("nie-plik", 409),
                     ("punkt-montowania", 409), ("katalog-niebezpieczny", 403), ("program-przestarzaly", 502)]
        for kod, oczekiwany in przypadki:
            with self.subTest(kod=kod):
                self.usluga.pliki.json.side_effect = BladAkcji(kod, "Odmowa.")
                dane = self.wywolaj("spakuj", {"sciezka": "/tmp/x"}, oczekiwany)
                self.assertEqual(dane["kod"], kod)
                self.assertIn(f"wynik=blad:{kod}", self.wpisy_akcji("pliki-spakuj")[-1])

    def test_pakowanie_zaznaczonych_przekazuje_nazwy_i_zapisuje_je_w_dzienniku(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "spakowano", "sciezka": "/tmp/a", "nazwy": ["x", "y"], "cel": "/tmp/a/a.zip"}
        nazwy = [f"plik-{i}" for i in range(modul_serwera.MAKS_NAZW_W_DZIENNIKU + 5)]
        self.wywolaj("spakuj", {"sciezka": "/tmp/a", "nazwy": nazwy, "katalog": "/tmp/a", "nazwa": "a.zip"})
        self.assertEqual(self.usluga.pliki.json.call_args.args[2], {"sciezka": "/tmp/a", "katalog": "/tmp/a", "nazwa": "a.zip", "nazwy": nazwy})
        wpis = self.wpisy_akcji("pliki-spakuj")[-1]
        self.assertIn('"liczba":%d' % len(nazwy), wpis)
        self.assertIn('"plik-0"', wpis)
        self.assertNotIn(f'"plik-{len(nazwy) - 1}"', wpis)
        for trasa in ("kopiuj", "przenies"):
            with self.subTest(trasa=trasa):
                self.wywolaj(trasa, {"sciezka": "/tmp/a/x", "katalog": "/tmp/b", "nazwy": ["y"]})
                self.assertNotIn("nazwy", self.usluga.pliki.json.call_args.args[2])

    def test_przenoszenie_zaznaczonych_odmawia_wpisom_chronionym_i_z_kosza_osobno(self) -> None:
        """Pasek zaznaczonych wysyła wpis po wpisie: odmowa jednego (chroniony, w koszu) nie zatrzymuje pozostałych i każdy ma swój wpis w dzienniku."""
        self.zaloguj_sie()
        odmowy = {"/etc/ssh": "sciezka-chroniona", "/danaco-nexus/danaco-trash/x": "kosz-tylko-odczyt"}

        def operacja(serwer: str, nazwa: str, parametry: dict, *_: object, **__: object) -> dict:
            if parametry["sciezka"] in odmowy:
                raise BladAkcji(odmowy[parametry["sciezka"]], "Odmowa.")
            return {"status": "przeniesiono", "sciezka": parametry["sciezka"], "cel": parametry["katalog"] + "/" + parametry["sciezka"].rsplit("/", 1)[1]}

        self.usluga.pliki.json.side_effect = operacja
        wyniki = {}
        for sciezka in ("/srv/a.txt", "/etc/ssh", "/danaco-nexus/danaco-trash/x", "/srv/b.txt"):
            status, _, dane = self.json("POST", "/api/pliki/przenies", {"serwer": "danaco-nexus", "sciezka": sciezka, "katalog": "/srv/cel"}, self.naglowki)
            wyniki[sciezka] = (status, dane.get("kod"))
        self.assertEqual(wyniki, {"/srv/a.txt": (200, None), "/etc/ssh": (403, "sciezka-chroniona"), "/danaco-nexus/danaco-trash/x": (403, "kosz-tylko-odczyt"), "/srv/b.txt": (200, None)})
        wpisy = self.wpisy_akcji("pliki-przenies")
        self.assertEqual([w.count("wynik=ok") for w in wpisy], [1, 0, 0, 1])
        self.assertIn("wynik=blad:sciezka-chroniona", wpisy[1])

    def test_historia_zbiera_zmiany_sciezki_tylko_dla_tego_serwera(self) -> None:
        self.zaloguj_sie()
        katalog_logow = self.katalog / "logi"
        modul_serwera.dziennik.ustaw_katalog_akcji(katalog_logow)
        self.usluga.pliki.json.return_value = {"sciezka": "/srv/a/plik.txt"}
        self.wywolaj("nazwa", {"sciezka": "/srv/a/plik.txt", "nowa": "nowy.txt"})
        self.usluga.pliki.json.return_value = {"status": "przeniesiono", "sciezka": "/srv/a/nowy.txt", "cel": "/srv/b/nowy.txt"}
        self.wywolaj("przenies", {"sciezka": "/srv/a/nowy.txt", "katalog": "/srv/b"})
        self.usluga.pliki.json.return_value = {"sciezka": "/srv/inny"}
        self.wywolaj("katalog", {"sciezka": "/srv/inny"})
        self.usluga.pliki.json.side_effect = BladAkcji("brak-dostepu", "Brak dostępu do /srv/b/nowy.txt.")
        self.wywolaj("usun", {"sciezka": "/srv/b/nowy.txt"}, 403)
        self.usluga.pliki.json.side_effect = None
        self.usluga.pliki.json.return_value = {"sciezka": "/srv/b/nowy.txt"}
        self.usluga.pliki.json.reset_mock()
        historia = self.wywolaj("historia", {"sciezka": "/srv/b/./nowy.txt"})["wpisy"]
        self.assertEqual([w["akcja"] for w in historia], ["pliki-usun", "pliki-przenies"])
        self.assertEqual(historia[0]["wynik"], "blad:brak-dostepu")
        self.assertEqual(historia[1]["szczegoly"]["z"], "/srv/a/nowy.txt")
        self.assertEqual(historia[1]["szczegoly"]["do"], "/srv/b/nowy.txt")
        stara = self.wywolaj("historia", {"sciezka": "/srv/a/plik.txt"})["wpisy"]
        self.assertEqual([(w["akcja"], w["szczegoly"]["do"]) for w in stara], [("pliki-nazwa", "/srv/a/nowy.txt")])
        self.assertEqual(self.wywolaj("historia", {"sciezka": "/srv/nic"})["wpisy"], [])
        self.usluga.pliki.json.assert_not_called()

    def test_historia_odrzuca_zla_sciezke(self) -> None:
        self.zaloguj_sie()
        dane = self.wywolaj("historia", {"sciezka": "bez-ukosnika"}, 400)
        self.assertEqual(dane["kod"], "sciezka-niepoprawna")
