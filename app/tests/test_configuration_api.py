# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import io
import json
from unittest import mock

import danaco_diagnostic.__main__ as program
from danaco_diagnostic import configuration_repository
from danaco_diagnostic import server as modul_serwera
from danaco_diagnostic import config_deployment
from danaco_diagnostic.server_files import OPERACJE_DO_ODCZYTU, OPERACJE_Z_LIMITEM_JEDNOSTKI
from danaco_diagnostic.settings import BladUstawien, z_slownika
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .sample_repository import KATALOG, PrzypadekZRepozytorium
from .test_server import PodstawaSerwera

ODCZYTY = {
    "stan": {}, "pliki": {"rewizja": "abc", "prefiks": "a"}, "plik": {"sciezka": "a", "rewizja": "robocza"}, "historia": {"sciezka": "a", "limit": 5, "pomin": 1},
    "zmiana": {"rewizja": "abc"}, "roznica": {"sciezka": "a", "od": "x", "do": "y", "od_sciezka": "b", "do_sciezka": "c", "kontekst": 3},
}


class TestTrasKonfiguracji(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.naglowki = {"Origin": "null"}

    def zaloguj_sie(self) -> None:
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def wywolaj(self, trasa: str, tresc: dict, oczekiwany: int = 200) -> dict:
        status, _, dane = self.json("POST", "/api/konfiguracja/" + trasa, {"serwer": "danaco-nexus", **tresc}, self.naglowki)
        self.assertEqual(status, oczekiwany, dane)
        return dane

    def wpisy_akcji(self) -> list[str]:
        return [tekst for _, tekst in self.wpisy if "akcja=pliki-zapisz " in tekst]

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in (*ODCZYTY, "sprawdz", "zapisz", "usun", "cofnij", "wdroz", "testy"):
            with self.subTest(trasa=trasa):
                status, _, dane = self.json("POST", "/api/konfiguracja/" + trasa, {"serwer": "danaco-nexus", "tresc": "x"}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()

    def test_odczyty_przekazuja_tylko_znane_pola_i_nie_trafiaja_do_dziennika(self) -> None:
        self.zaloguj_sie()
        for trasa, pola in ODCZYTY.items():
            with self.subTest(trasa=trasa):
                self.usluga.pliki.json.reset_mock()
                self.usluga.pliki.json.return_value = {"wpisy": []}
                self.wywolaj(trasa, {**pola, "obce": 1, "tresc": "x"})
                self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", "konfig-" + trasa, pola))
        self.assertEqual(self.wpisy_akcji(), [])

    def test_sprawdzenie_przekazuje_tresc_na_wejscie_operacji(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"kontrola": {"ok": True}}
        self.wywolaj("sprawdz", {"sciezka": "a/b.json", "tresc": "{}\n", "obce": 1})
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", "konfig-sprawdz", {"sciezka": "a/b.json"}, b"{}\n"))
        self.assertEqual(self.wywolaj("sprawdz", {"sciezka": "a"}, 400)["kod"], "dane-niepoprawne")

    def test_zapis_trafia_do_dziennika_z_rewizja_sciezka_i_wdrozeniem(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {
            "status": "zapisano", "zapisano": True, "sciezka": "d/a.conf", "sciezka_bezwzgledna": "/danaco-nexus/danaco-config/d/a.conf", "rewizja": "f" * 40,
            "wdrozenie": [{"katalog": "d", "ok": True, "kod": 0, "wyjscie": "dlugie wyjscie"}],
        }
        wynik = self.wywolaj("zapisz", {"sciezka": "d/a.conf", "tresc": "a=1\n", "komunikat": "Zmiana a", "zmieniono_ns": "1-2-3-4", "wdroz": True, "testy": ["wykaz"],
                                        "potwierdzam": "d/a.conf", "pomin_kontrole": False, "obce": 1})
        self.assertEqual(wynik["status"], "zapisano")
        wywolanie = self.usluga.pliki.json.call_args
        self.assertEqual(wywolanie.args, ("danaco-nexus", "konfig-zapisz", {"sciezka": "d/a.conf", "komunikat": "Zmiana a", "zmieniono_ns": "1-2-3-4", "testy": ["wykaz"],
                                                                              "wdroz": True, "potwierdzam": "d/a.conf", "pomin_kontrole": False}, b"a=1\n"))
        self.assertEqual(wywolanie.kwargs["czas_s"], modul_serwera.LIMIT_KONFIGURACJI_S + config_deployment.LIMIT_TESTOW_S + config_deployment.LIMIT_WDROZENIA_S
                         + 2 * modul_serwera.LIMIT_DODATKOWY_KONFIGURACJI_S)
        wpis = self.wpisy_akcji()[0]
        self.assertIn("wynik=ok", wpis)
        self.assertIn('"sciezka":"/danaco-nexus/danaco-config/d/a.conf"', wpis)
        self.assertIn('"rodzaj":"zapis"', wpis)
        self.assertIn("f" * 40, wpis)
        self.assertNotIn("dlugie wyjscie", wpis)
        self.assertNotIn("a=1", wpis)

    def test_czas_zapisu_bez_testow_i_wdrozenia_jest_krotki(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "zapisano", "zapisano": True}
        self.wywolaj("zapisz", {"sciezka": "a", "tresc": "x", "komunikat": "k"})
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], modul_serwera.LIMIT_KONFIGURACJI_S)

    def test_odmowa_zapisu_trafia_do_dziennika_jako_blad(self) -> None:
        self.zaloguj_sie()
        for kod, status in (("plik-zmieniony", 409), ("walidacja-nieudana", 422), ("zmiana-w-trakcie", 409), ("operacja-git-w-toku", 409), ("rewizja-nieznana", 404),
                            ("konfiguracja-niedostepna", 503), ("sciezka-chroniona", 403), ("git-blad", 500), ("konflikt-cofniecia", 409)):
            with self.subTest(kod=kod):
                self.usluga.pliki.json.side_effect = BladAkcji(kod, "Odmowa.")
                self.assertEqual(self.wywolaj("zapisz", {"sciezka": "a", "tresc": "x", "komunikat": "k"}, status)["kod"], kod)
                self.assertIn(f"wynik=blad:{kod}", self.wpisy_akcji()[-1])

    def test_wynik_wymagajacy_potwierdzenia_nie_trafia_do_dziennika(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "wymaga-potwierdzenia", "zapisano": False, "ryzyka": [{"rodzaj": "na-zywo"}]}
        self.assertEqual(self.wywolaj("zapisz", {"sciezka": "a", "tresc": "x", "komunikat": "k"})["status"], "wymaga-potwierdzenia")
        self.assertEqual(self.wpisy_akcji(), [])

    def test_nieudane_testy_i_nieudane_wdrozenie_trafiaja_do_dziennika_jako_ostrzezenie(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "testy-nieudane", "zapisano": False, "testy": {"ok": False}}
        self.wywolaj("zapisz", {"sciezka": "a", "tresc": "x", "komunikat": "k", "testy": True})
        self.assertIn("wynik=blad:testy-nieudane", self.wpisy_akcji()[-1])
        self.usluga.pliki.json.return_value = {"status": "zapisano", "zapisano": True, "rewizja": "a" * 40, "wdrozenie": [{"katalog": "d", "ok": False, "kod": 3}]}
        self.wywolaj("zapisz", {"sciezka": "a", "tresc": "x", "komunikat": "k", "wdroz": True})
        wpis = self.wpisy_akcji()[-1]
        self.assertIn("wynik=blad:wdrozenie-nieudane", wpis)
        self.assertIn('"kod":3', wpis)

    def test_usuniecie_pliku_przekazuje_znane_pola_i_trafia_do_dziennika(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "usunieto", "zapisano": True, "sciezka": "d/a.conf", "sciezka_bezwzgledna": "/danaco-nexus/danaco-config/d/a.conf",
                                               "rewizja": "c" * 40, "w_koszu": False}
        wynik = self.wywolaj("usun", {"sciezka": "d/a.conf", "komunikat": "Usunięcie a", "zmieniono_ns": "1-2-3-4", "potwierdzam": "d/a.conf", "tresc": "x", "obce": 1})
        self.assertEqual(wynik["status"], "usunieto")
        wywolanie = self.usluga.pliki.json.call_args
        self.assertEqual(wywolanie.args, ("danaco-nexus", "konfig-usun", {"sciezka": "d/a.conf", "komunikat": "Usunięcie a", "zmieniono_ns": "1-2-3-4", "potwierdzam": "d/a.conf"}, None))
        self.assertEqual(wywolanie.kwargs["czas_s"], modul_serwera.LIMIT_KONFIGURACJI_S)
        wpis = self.wpisy_akcji()[-1]
        self.assertIn("wynik=ok", wpis)
        self.assertIn('"rodzaj":"usuniecie"', wpis)
        self.assertIn('"sciezka":"/danaco-nexus/danaco-config/d/a.conf"', wpis)

    def test_odmowa_usuniecia_trafia_do_dziennika_jako_blad(self) -> None:
        self.zaloguj_sie()
        for kod, status in (("plik-zmieniony", 409), ("robocze-zmiany", 409), ("nie-ma", 404), ("sciezka-chroniona", 403)):
            with self.subTest(kod=kod):
                self.usluga.pliki.json.side_effect = BladAkcji(kod, "Odmowa.")
                self.assertEqual(self.wywolaj("usun", {"sciezka": "a", "komunikat": "k", "zmieniono_ns": "1-2-3-4"}, status)["kod"], kod)
                self.assertIn(f"wynik=blad:{kod}", self.wpisy_akcji()[-1])

    def test_cofniecie_przekazuje_znane_pola_i_trafia_do_dziennika(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"status": "cofnieto", "zapisano": True, "rewizja": "b" * 40, "cofnieta": "a" * 40}
        self.wywolaj("cofnij", {"rewizja": "a" * 40, "komunikat": "Cofam", "testy": True, "wdroz": False, "potwierdzam": "a" * 40, "sciezka": "x"})
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", "konfig-cofnij", {"rewizja": "a" * 40, "komunikat": "Cofam", "testy": True, "wdroz": False, "potwierdzam": "a" * 40}, None))
        wpis = self.wpisy_akcji()[-1]
        self.assertIn('"rodzaj":"cofniecie"', wpis)
        self.assertIn('"cofnieta":"' + "a" * 40, wpis)

    def test_wdrozenie_na_zadanie_sprawdzenie_bez_dziennika_wdrozenie_z_dziennikiem(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"katalog": "d", "tryb": "sprawdz", "ok": True, "kod": 0}
        self.wywolaj("wdroz", {"katalog": "d", "tryb": "sprawdz", "obszary": ["a"], "obce": 1})
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", "konfig-wdroz", {"katalog": "d", "tryb": "sprawdz", "obszary": ["a"]}))
        self.assertEqual(self.wpisy_akcji(), [])
        self.usluga.pliki.json.return_value = {"katalog": "d", "tryb": "wdroz", "ok": True, "kod": 0}
        self.wywolaj("wdroz", {"katalog": "d", "tryb": "wdroz"})
        wpis = self.wpisy_akcji()[-1]
        self.assertIn('"rodzaj":"wdrozenie"', wpis)
        self.assertIn('"tryb":"wdroz"', wpis)
        self.usluga.pliki.json.return_value = {"katalog": "d", "tryb": "wdroz", "ok": False, "kod": 3}
        self.wywolaj("wdroz", {"katalog": "d", "tryb": "wdroz"})
        self.assertIn("wynik=blad:wdrozenie-nieudane", self.wpisy_akcji()[-1])

    def test_testy_na_zadanie(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {"ok": True, "uruchomienia": []}
        self.wywolaj("testy", {"katalog": "d", "nazwy": ["wykaz"], "obce": 1})
        self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", "konfig-testy", {"katalog": "d", "nazwy": ["wykaz"]}, None))
        self.assertIn('"rodzaj":"testy"', self.wpisy_akcji()[-1])
        self.assertIn("wynik=ok", self.wpisy_akcji()[-1])
        self.usluga.pliki.json.return_value = {"ok": False, "nazwy": ["wykaz"], "uruchomienia": []}
        self.wywolaj("testy", {"katalog": "d"})
        self.assertIn("wynik=blad:testy-nieudane", self.wpisy_akcji()[-1])

    def test_operacje_sa_znane_programowi_na_serwerze_i_ponowienia_dotycza_tylko_odczytow(self) -> None:
        self.assertEqual(set(configuration_repository.OPERACJE), {"konfig-" + o for o in (*ODCZYTY, "sprawdz", "zapisz", "usun", "cofnij", "wdroz", "testy")})
        for operacja in ("konfig-" + o for o in (*ODCZYTY, "sprawdz")):
            self.assertIn(operacja, OPERACJE_DO_ODCZYTU)
        for operacja in ("konfig-zapisz", "konfig-usun", "konfig-cofnij", "konfig-wdroz", "konfig-testy"):
            self.assertNotIn(operacja, OPERACJE_DO_ODCZYTU)
            self.assertIn(operacja, OPERACJE_Z_LIMITEM_JEDNOSTKI)


class TestLancuchaPolecenia(PrzypadekZRepozytorium):
    """Ten sam łańcuch wykonawców co na serwerze (`danaco-diagnostic pliki konfig-… -`), z parametrami na standardowym wejściu."""

    def uruchom(self, operacja: str, parametry: dict, tresc: bytes = b"", **ustawienia) -> tuple[int, dict | None, dict | None]:
        argumenty = program.zbuduj_parser().parse_args(["pliki", operacja, "-"])
        wejscie = io.BytesIO(json.dumps(parametry).encode("utf-8") + b"\n" + tresc)
        wyjscie, bledy = io.BytesIO(), io.BytesIO()
        u = ustawienia_probne(self.katalog, konfiguracja_git={"katalog": str(self.korzen), "autor_email": "wlasciciel@example.pl", **ustawienia})
        with mock.patch("sys.stdin", mock.Mock(buffer=wejscie)), mock.patch("sys.stdout", mock.Mock(buffer=wyjscie)), mock.patch("sys.stderr", mock.Mock(buffer=bledy)):
            kod = program.polecenie_pliki(u, argumenty)
        return kod, json.loads(wyjscie.getvalue()) if wyjscie.getvalue() else None, json.loads(bledy.getvalue()) if bledy.getvalue() else None

    def test_odczyt_i_zapis_przez_polecenie_pliki(self) -> None:
        kod, wynik, _ = self.uruchom("konfig-plik", {"sciezka": f"{KATALOG}/rules/zwykly.conf"})
        self.assertEqual((kod, wynik["tresc"]), (0, "x=1\ny=22\nz=3\n"))
        kod, wynik, _ = self.uruchom("konfig-zapisz", {"sciezka": f"{KATALOG}/rules/zwykly.conf", "komunikat": "Zapis przez polecenie", "zmieniono_ns": wynik["zmieniono_ns"]}, b"x=9\n")
        self.assertEqual((kod, wynik["status"]), (0, "zapisano"))
        self.assertEqual(self.git("log", "-1", "--format=%an|%ae|%s"), "Danaco Admin|wlasciciel@example.pl|Zapis przez polecenie")

    def test_odmowa_ma_kod_2_i_json_na_stderr(self) -> None:
        kod, wynik, blad = self.uruchom("konfig-plik", {"sciezka": "secrets/token"})
        self.assertEqual((kod, wynik, blad["kod"]), (2, None, "sciezka-chroniona"))
        kod, _, blad = self.uruchom("konfig-stan", {}, katalog=str(self.katalog / "brak"))
        self.assertEqual((kod, blad["kod"]), (2, "konfiguracja-niedostepna"))

    def test_inne_operacje_eksploratora_dzialaja_jak_dotad(self) -> None:
        kod, wynik, _ = self.uruchom("lista", {"sciezka": str(self.korzen)})
        self.assertEqual(kod, 0)
        self.assertIn("README.md", [w["nazwa"] for w in wynik["wpisy"]])


class TestUstawienKonfiguracjiGit(PrzypadekZRepozytorium):
    def ustawienia(self, **konfiguracja):
        dane = {"serwer": "danaco-nexus", "wyjscie": str(self.katalog / "w")}
        if konfiguracja:
            dane["konfiguracja_git"] = konfiguracja
        return z_slownika(dane)

    def test_wartosci_domyslne_to_katalog_serwera_i_autor_wlasciciel(self) -> None:
        u = self.ustawienia()
        self.assertEqual(str(u.repozytorium_konfiguracji), "/danaco-nexus/danaco-config")
        self.assertEqual((u.konfiguracja_git.autor_nazwa, u.konfiguracja_git.autor_email), ("Danaco Admin", "dnaharnowicz@naharnowicz.com.pl"))
        self.assertEqual(str(z_slownika({"serwer": "danaco-server", "wyjscie": "/w"}).repozytorium_konfiguracji), "/danaco-server/danaco-config")

    def test_nadpisanie_i_walidacja(self) -> None:
        u = self.ustawienia(katalog="/inny/katalog", autor_nazwa="Ktoś", autor_email="k@example.pl")
        self.assertEqual((str(u.repozytorium_konfiguracji), u.konfiguracja_git.autor_nazwa), ("/inny/katalog", "Ktoś"))
        for zle in ({"autor_email": "bez-malpy"}, {"autor_nazwa": "A <b>"}, {"autor_nazwa": "x" * 101}, {"katalog": "wzgledny"}, {"nieznane": 1}, {"autor_nazwa": ""}):
            with self.subTest(zle=zle), self.assertRaises(BladUstawien):
                self.ustawienia(**zle)
        with self.assertRaises(BladUstawien):
            z_slownika({"serwer": "danaco-nexus", "wyjscie": "/w", "konfiguracja_git": "tekst"})
