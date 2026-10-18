"""Pakiet `ustawienia/` po podziale: dawne nazwy dostępne z `danaco_diagnostic.ustawienia`, katalogi liczone przy wczytaniu (A01-30),
`_calkowita` (A01-42), autor zatwierdzeń z adresu właściciela (A01-43)."""

import socket
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import ustawienia
from danaco_diagnostic.ustawienia import BladUstawien, Sasiad, Ustawienia, domyslne, wczytanie, z_slownika
from danaco_diagnostic.ustawienia.asystent import _asystent
from danaco_diagnostic.ustawienia.poczta import _zarzadzanie_poczta_pola
from danaco_diagnostic.ustawienia.wartosci import _calkowita
from testy.pomoce.podstawa import PrzypadekZKatalogiem

MINIMALNE = {"serwer": "danaco-nexus", "wyjscie": "/opt/danaco-diagnostic"}

# Nazwy importowane z dawnego modułu `ustawienia.py` przez pozostałe moduły programu, testy i narzędzie wydań (`vars(u)` po zbiorach pól).
DAWNE_NAZWY = (
    "ADRESY_WEWNETRZNE_DOMYSLNE", "ALIASY_DOMYSLNE", "ASYSTENT_POLA", "AUTOR_GIT_EMAIL_DOMYSLNY", "AUTOR_GIT_NAZWA_DOMYSLNA", "Asystent",
    "BladUstawien", "CODE_CLI_DOMYSLNY", "CO_ILE_DOMYSLNE", "CelDodatkowy", "DANACO_CONFIG_POLA", "DanacoConfig", "EMAIL", "ETAPY_NEXUSA_1_0",
    "ETAPY_TESTOWE_DOMYSLNE", "GRUPY_STRON", "GRUPY_STRON_DOMYSLNE", "KATALOG_PROGRAMOW", "KATALOG_SEKRETOW", "KATALOG_SEKRETOW_SERWERA",
    "KATALOG_SERWERA", "KLUCZ_GOOGLE_DOMYSLNY", "KONFIGURACJA_GIT_POLA", "KONFIGURACJE_CLAUDE_DOMYSLNE", "KOSZ_DOMYSLNY", "KonfiguracjaGit",
    "MIEJSCE_ASYSTENTA_DOMYSLNE", "MOWA_POLA", "Mowa", "NAZWA_INTERFEJSU", "NAZWA_SERWERA", "NAZWY_PEEROW_DOMYSLNE", "NadpisanieCelu",
    "ODWIEDZINY_POLA", "Odwiedziny", "POLA_NAJWYZSZEGO_POZIOMU", "POLA_STRON", "PORTY_POCZTY_DOMYSLNE", "PORTY_POCZTY_OCZEKIWANE_DOMYSLNE",
    "POZIOMY_ALARMOW_CONFIG", "POZIOMY_NAJWYZSZE_STRON", "PROGI_DOMYSLNE", "PUBLIKACJA_POLA", "Poczta", "Publikacja", "RESOLWERY_DOMYSLNE",
    "SCIEZKA_USTAWIEN", "SEARCH_CONSOLE_POLA", "SESJE_DOMYSLNE", "Sasiad", "SearchConsole", "Siec", "Strony", "TECHNICZNE_DOMYSLNE",
    "TESTOWE_DOMYSLNE", "TOKENY_ASYSTENTA_DOMYSLNE", "USLUGI_DOMYSLNE", "USLUGI_RESTART_DOMYSLNE", "Ustawienia", "WITRYNY_DOMYSLNE",
    "WYSILKI_ASYSTENTA", "WZORCE_ZAPOMNIANYCH_DOMYSLNE", "WZOR_MIEJSCA_CODE_CLI", "WZOR_NAZWY_GIT", "WZOR_UZYTKOWNIKA", "ZAPARKOWANE_DOMYSLNE",
    "ZMIANY_ZRODLA_DOMYSLNE", "Zapomniane", "ZarzadzaniePoczta", "_adres_ip", "_adres_url", "_adresy_sieci", "_aliasy", "_asystent", "_blad",
    "_cel_dodatkowy", "_co_ile", "_danaco_config", "_grupy_stron", "_kody_http", "_konfiguracja_git", "_liczba", "_lista_tekstow", "_mowa",
    "_nadpisanie_celu", "_odwiedziny", "_poczta", "_porty_poczty", "_progi", "_publikacja", "_sasiedzi", "_sciezka", "_sciezka_lub_nic",
    "_sciezki", "_search_console", "_siec", "_slownik_hostow", "_strony", "_tekst", "_tekst_lub_nic", "_wzorce", "_wzorce_sciezek",
    "_zapomniane", "_zarzadzanie_poczta", "_zarzadzanie_poczta_pola", "_zmiany_zrodla", "wczytaj", "z_slownika",
)


class TestReeksportu(unittest.TestCase):
    def test_dawne_nazwy_sa_dostepne_z_pakietu(self) -> None:
        brak = [nazwa for nazwa in DAWNE_NAZWY if not hasattr(ustawienia, nazwa)]
        self.assertEqual(brak, [])
        self.assertEqual(sorted(set(DAWNE_NAZWY) - set(ustawienia.__all__)), [])

    def test_zbiory_pol_sekcji_sa_zbiorami_tekstow_a_wycofane_krotka(self) -> None:
        """Narzędzie wydań zbiera z `vars(ustawienia)` zbiory `*_POLA`/`POLA_*`; pola wycofane nie mogą do nich trafić."""
        for nazwa, wartosc in vars(ustawienia).items():
            if nazwa.endswith("_POLA") or nazwa.startswith("POLA_"):
                if nazwa in ("POLA_WYCOFANE", "POLA_WYCOFANE_ASYSTENTA"):
                    self.assertIsInstance(wartosc, tuple, nazwa)
                else:
                    self.assertIsInstance(wartosc, set, nazwa)
                    self.assertTrue(all(isinstance(pole, str) for pole in wartosc), nazwa)
        self.assertEqual(set(ustawienia.POLA_WYCOFANE) & ustawienia.POLA_NAJWYZSZEGO_POZIOMU, set())
        self.assertEqual(set(ustawienia.POLA_WYCOFANE_ASYSTENTA) & ustawienia.ASYSTENT_POLA, set())

    def test_pola_wycofane_sa_przyjmowane_bez_znaczenia(self) -> None:
        dane = {**MINIMALNE, **{pole: [] for pole in ustawienia.POLA_WYCOFANE}}
        self.assertEqual(z_slownika(dane).serwer, "danaco-nexus")
        with self.assertRaisesRegex(BladUstawien, "nieznane pola: zupelnie_obce"):
            z_slownika({**MINIMALNE, "zupelnie_obce": 1})

    def test_funkcja_skladajaca_ustawienia_ma_najwyzej_60_wierszy(self) -> None:
        zrodlo = Path(wczytanie.__file__).read_text(encoding="utf-8").splitlines()
        start = next(i for i, wiersz in enumerate(zrodlo) if wiersz.startswith("def z_slownika("))
        koniec = next(i for i, wiersz in enumerate(zrodlo) if i > start and wiersz.startswith("def "))
        self.assertLessEqual(koniec - start, 60)


class TestKatalogowLiczonychPrzyWczytaniu(PrzypadekZKatalogiem):
    """A01-30: katalog serwera i katalog sekretów liczone w `z_slownika`, nie raz przy imporcie."""

    def test_katalog_serwera_z_nazwy_hosta_w_chwili_wczytania(self) -> None:
        with mock.patch.object(socket, "gethostname", return_value="danaco-probny.example.pl"):
            u = z_slownika({"wyjscie": "/w"})
        self.assertEqual((u.serwer, str(u.kosz), str(u.sesje)), ("danaco-probny", "/danaco-probny/danaco-trash", "/danaco-probny/danaco-users/sessions"))
        self.assertTrue(all(wzor.startswith("/danaco-probny/danaco-projects/") for wzor in u.konfiguracje_claude))
        self.assertEqual(str(u.danaco_config.korzen), str(ustawienia.KATALOG_SERWERA / "danaco-config"))

    def test_katalog_sekretow_wedlug_istnienia_katalogu_serwera(self) -> None:
        istnieje, brak = self.katalog / "secrets", self.katalog / "brak"
        istnieje.mkdir()
        with mock.patch.object(domyslne, "KATALOG_SEKRETOW_SERWERA", istnieje):
            self.assertEqual(z_slownika(MINIMALNE).klucz_serwerow, istnieje / "servers-key")
            self.assertEqual(domyslne.domyslny_katalog_sekretow(), istnieje)
        with mock.patch.object(domyslne, "KATALOG_SEKRETOW_SERWERA", brak):
            u = z_slownika(MINIMALNE)
        self.assertEqual((u.klucz_serwerow, u.profil), (domyslne.KATALOG_SEKRETOW_DAWNY / "servers-key", domyslne.KATALOG_SEKRETOW_DAWNY / "wlasciciel.json"))

    def test_sciezka_ustawien_bierze_pierwszy_istniejacy_plik(self) -> None:
        self.assertEqual(domyslne.sciezka_ustawien(self.katalog), self.katalog / "ustawienia.json")
        (self.katalog / "settings.json").write_text("{}")
        self.assertEqual(domyslne.sciezka_ustawien(self.katalog), self.katalog / "settings.json")
        (self.katalog / "ustawienia.json").write_text("{}")
        self.assertEqual(domyslne.sciezka_ustawien(self.katalog), self.katalog / "ustawienia.json")
        with mock.patch.object(domyslne, "KATALOG_SEKRETOW_SERWERA", self.katalog / "brak"), mock.patch.object(domyslne, "KATALOG_SEKRETOW_DAWNY", self.katalog):
            self.assertEqual(domyslne.sciezka_ustawien(), self.katalog / "ustawienia.json")
            self.assertEqual(domyslne.sciezka_ustawien(self.katalog / "brak"), self.katalog / "brak" / "ustawienia.json")

    def test_wczytaj_bez_sciezki_pyta_o_plik_w_chwili_wywolania(self) -> None:
        plik = self.katalog / "settings.json"
        plik.write_text('{"serwer": "danaco-nexus", "wyjscie": "/w"}', encoding="utf-8")
        with mock.patch.object(wczytanie, "sciezka_ustawien", return_value=plik) as wybor:
            self.assertEqual(ustawienia.wczytaj().wyjscie, Path("/w"))
        wybor.assert_called_once_with()
        self.assertEqual(ustawienia.wczytaj(str(plik)).serwer, "danaco-nexus")

    def test_token_cloudflare_w_biezacym_katalogu_sekretow(self) -> None:
        poczta = _zarzadzanie_poczta_pola({"serwer": "danaco-server"}, katalog_sekretow=self.katalog)
        self.assertEqual(poczta.plik_tokenu_cloudflare, self.katalog / "cloudflare-poczta.token")

    def test_dziennik_akcji_z_pola_katalog_logow(self) -> None:
        u = Ustawienia(serwer="danaco-nexus", wyjscie=Path("/w"))
        self.assertEqual((u.katalog_logow_ustawien, u.katalog_logow), (None, Path("/w/logs")))
        u = z_slownika({**MINIMALNE, "katalog_logow": "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production"})
        self.assertEqual(u.katalog_logow, u.katalog_logow_ustawien)
        self.assertEqual(str(u.katalog_logow), "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production")


class TestLiczbCalkowitych(unittest.TestCase):
    """A01-42: liczby całkowite ustawień bez rzutowania `int(_liczba(...))`, które obcinało ułamki po cichu."""

    def test_calkowita_przyjmuje_liczbe_calkowita_takze_zapisana_z_kropka(self) -> None:
        self.assertEqual(_calkowita({}, "port", 587, 1, 65535), 587)
        self.assertEqual(_calkowita({"port": 25}, "port", 587, 1, 65535), 25)
        wartosc = _calkowita({"port": 465.0}, "port", 587, 1, 65535)
        self.assertEqual((wartosc, type(wartosc)), (465, int))

    def test_calkowita_odrzuca_ulamek_prawde_tekst_i_wartosc_poza_zakresem(self) -> None:
        for zla in (587.5, True, "587", None, 0, 65536):
            with self.assertRaisesRegex(BladUstawien, "„port” musi być liczbą całkowitą od 1 do 65535", msg=repr(zla)):
                _calkowita({"port": zla}, "port", 587, 1, 65535)

    def test_pola_calkowite_ustawien_odrzucaja_ulamki(self) -> None:
        for dane, pole in (
            ({**MINIMALNE, "port": 9180.5}, "port"),
            ({**MINIMALNE, "poczta": {"serwer": "s", "port": 587.5, "nadawca": "a@b.pl", "plik_hasla": "/h"}}, "port"),
            ({**MINIMALNE, "strony": {"rownolegle": 2.5}}, "rownolegle"),
            ({**MINIMALNE, "odwiedziny": {"retencja_dni": 9.9}}, "retencja_dni"),
            ({**MINIMALNE, "odwiedziny": {"search_console": {"klucz": "/k", "opoznienie_dni": 1.5}}}, "opoznienie_dni"),
            ({**MINIMALNE, "asystent": {"mowa": {"limit_czasu_s": 90.1}}}, "limit_czasu_s"),
            ({**MINIMALNE, "danaco_config": {"retencja_dni": 30.5}}, "retencja_dni"),
        ):
            with self.assertRaisesRegex(BladUstawien, f"„{pole}” musi być liczbą całkowitą", msg=pole):
                z_slownika(dane)
        self.assertEqual(z_slownika({**MINIMALNE, "port": 9181.0}).port, 9181)


class TestAutoraZatwierdzen(unittest.TestCase):
    """A01-43: autor zatwierdzeń w repozytorium konfiguracji bez prywatnego adresu w kodzie."""

    def test_adres_wlasciciela_z_ustawien_jest_adresem_autora(self) -> None:
        u = z_slownika({**MINIMALNE, "email_wlasciciela": "wlasciciel@danaco-group.pl"})
        self.assertEqual((u.konfiguracja_git.autor_nazwa, u.konfiguracja_git.autor_email), ("Danaco Admin", "wlasciciel@danaco-group.pl"))

    def test_bez_adresu_wlasciciela_zapasowy_adres_bez_skrzynki(self) -> None:
        self.assertEqual(z_slownika(MINIMALNE).konfiguracja_git.autor_email, "noreply@danaco-group.pl")
        self.assertEqual(ustawienia.AUTOR_GIT_EMAIL_DOMYSLNY, "noreply@danaco-group.pl")
        self.assertEqual(ustawienia.KonfiguracjaGit().autor_email, "noreply@danaco-group.pl")

    def test_adres_z_sekcji_konfiguracja_git_ma_pierwszenstwo(self) -> None:
        u = z_slownika({**MINIMALNE, "email_wlasciciela": "wlasciciel@danaco-group.pl", "konfiguracja_git": {"autor_email": "robot@danaco-group.pl"}})
        self.assertEqual(u.konfiguracja_git.autor_email, "robot@danaco-group.pl")
        with self.assertRaisesRegex(BladUstawien, "konfiguracja_git.autor_email"):
            z_slownika({**MINIMALNE, "konfiguracja_git": {"autor_email": "bez-malpy"}})


class TestSekcjiAsystenta(unittest.TestCase):
    def test_serwery_mowy_sprawdzane_wobec_podanych_sasiadow(self) -> None:
        sasiad = Sasiad("danaco-nexus", ("http://10.77.0.2:9180",), ssh="danaco-nexus", ssh_konto="konto")
        self.assertEqual(_asystent({"mowa": {"mowa_serwer": "danaco-nexus"}}, (sasiad,)).mowa.mowa_serwer, "danaco-nexus")
        with self.assertRaisesRegex(BladUstawien, "asystent.mowa.mowa_serwer"):
            _asystent({"mowa": {"mowa_serwer": "danaco-nexus"}})
        self.assertEqual(_asystent(None).mowa.mowa_serwer, "")
