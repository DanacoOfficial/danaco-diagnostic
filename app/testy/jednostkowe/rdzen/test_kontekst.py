"""Kontekst próbki i moduły z jego podziału: teksty po polsku, czas, bezpieczne wywołanie zbieracza, wykonawcy poleceń, hierarchia wyjątków,
wersja programu z pliku i normalizacja adresów IP (dawne nazwy w `kontekst`, `ustawienia` i pakiecie wskazują te same obiekty)."""

import ipaddress
import sys
import unittest
from pathlib import Path
from unittest import mock

import danaco_diagnostic
from danaco_diagnostic import kontekst as dawny_kontekst
from danaco_diagnostic import odwiedziny_klasyfikacja, ustawienia
from danaco_diagnostic.rdzen import adresy_ip, bledy, czas, kontekst, polecenia, teksty, wersja
from danaco_diagnostic.rdzen.bledy import BladZrodla
from danaco_diagnostic.rdzen.kontekst import Kontekst, bezpiecznie, niedostepne

from ...podstawa import PrzypadekZKatalogiem, ustawienia_probne


class TestTekstow(unittest.TestCase):
    def test_bajty_tekst_w_kazdej_jednostce_z_przecinkiem_dziesietnym(self) -> None:
        przypadki = [
            (0, "0 B"), (1, "1 B"), (512, "512 B"), (1023, "1023 B"), (1024, "1,0 KiB"), (1536, "1,5 KiB"), (1024 ** 2, "1,0 MiB"),
            (1024 ** 3 * 1.5, "1,5 GiB"), (1024 ** 4, "1,0 TiB"), (1024 ** 5, "1024,0 TiB"), (1024 ** 7, "1073741824,0 TiB"), (1023.6, "1024 B"),
        ]
        for bajty, oczekiwane in przypadki:
            with self.subTest(bajty=bajty):
                self.assertEqual(teksty.bajty_tekst(bajty), oczekiwane)

    def test_bajty_tekst_jest_dostepne_pod_dawna_nazwa_w_kontekscie(self) -> None:
        self.assertIs(kontekst.bajty_tekst, teksty.bajty_tekst)
        self.assertIs(kontekst.iso, czas.iso)
        self.assertIs(kontekst.polecenie_systemowe, polecenia.polecenie_systemowe)

    def test_czas_trwania(self) -> None:
        for sekundy, oczekiwane in ((0, "0 s"), (40, "40 s"), (300, "5 min"), (3600, "1 godz."), (3660, "1 godz. 1 min"), (86400, "1 dzień"),
                                    (3 * 86400 + 4 * 3600, "3 dni 4 godz."), (-5, "0 s"), (59.9, "59 s")):
            with self.subTest(sekundy=sekundy):
                self.assertEqual(teksty.czas_trwania(sekundy), oczekiwane)

    def test_liczba_z_nazwa(self) -> None:
        for liczba, oczekiwane in ((0, "0 procesów"), (1, "1 proces"), (2, "2 procesy"), (4, "4 procesy"), (5, "5 procesów"), (12, "12 procesów"),
                                   (14, "14 procesów"), (22, "22 procesy"), (112, "112 procesów"), (123, "123 procesy")):
            with self.subTest(liczba=liczba):
                self.assertEqual(teksty.liczba_z_nazwa(liczba, "proces", "procesy", "procesów"), oczekiwane)

    def test_zakoncz_zdanie_i_zaokraglij(self) -> None:
        self.assertEqual(teksty.zakoncz_zdanie("Trwa 3 godz."), "Trwa 3 godz.")
        self.assertEqual(teksty.zakoncz_zdanie("Trwa 3 min"), "Trwa 3 min.")
        self.assertEqual((teksty.zaokraglij(None), teksty.zaokraglij(1.26), teksty.zaokraglij(1.256, 2)), (None, 1.3, 1.26))


class TestCzasu(unittest.TestCase):
    def test_iso_i_odwrotnosc(self) -> None:
        self.assertIsNone(czas.iso(None))
        self.assertEqual(czas.iso(0), "1970-01-01T00:00:00Z")
        self.assertEqual(czas.unix_z_iso("2026-10-18T12:30:00Z"), 1792326600.0)
        self.assertEqual(czas.unix_z_iso(czas.iso(1792326600)), 1792326600.0)
        for zly in (None, "", "2026-10-18 12:30", "wczoraj"):
            with self.subTest(zly=zly):
                self.assertIsNone(czas.unix_z_iso(zly))

    def test_czas_lokalny_w_strefie_wyswietlania_i_zapas_utc(self) -> None:
        # 12:30 UTC 18.10.2026 to 14:30 czasu letniego w Polsce.
        self.assertEqual(czas.czas_lokalny(1792326600), "14:30")
        self.assertEqual(czas.czas_lokalny(1792326600, "%d.%m %H:%M"), "18.10 14:30")
        self.assertIsNone(czas.czas_lokalny(None))
        with mock.patch.object(czas, "ZoneInfo", side_effect=czas.ZoneInfoNotFoundError):
            self.assertEqual(czas.czas_lokalny(1792326600), "12:30 UTC")


class TestBezpiecznie(PrzypadekZKatalogiem):
    def test_wynik_zbieracza_albo_sekcja_niedostepne(self) -> None:
        self.assertEqual(bezpiecznie("x", "powód", lambda: {"dostepne": True}), {"dostepne": True})
        with mock.patch.object(kontekst.dziennik, "blad_zrodla") as dziennik:
            wynik = bezpiecznie("zrodlo", "powód ogólny", lambda: (_ for _ in ()).throw(BladZrodla("Źródło milczy.")), z_lista=True)
        self.assertEqual(wynik, {"dostepne": False, "powod": "Źródło milczy.", "lista": []})
        dziennik.assert_called_once()
        self.assertEqual(dziennik.call_args.args[0], "zrodlo")

    def test_inny_wyjatek_daje_powod_ogolny_i_wpis_w_dzienniku(self) -> None:
        def pada():
            raise ValueError("szczegół techniczny")
        with mock.patch.object(kontekst.dziennik, "blad_zrodla") as dziennik:
            self.assertEqual(bezpiecznie("zrodlo", "Nie udało się odczytać.", pada), niedostepne("Nie udało się odczytać."))
        self.assertIsInstance(dziennik.call_args.args[1], ValueError)


class TestWykonawcow(PrzypadekZKatalogiem):
    def test_uruchom_i_uruchom_z_bledami_wolaja_podstawionego_wykonawce_i_postep(self) -> None:
        wywolania: list[list[str]] = []
        postepy: list[int] = []
        k = Kontekst(ustawienia_probne(self.katalog), wykonawca=lambda argv, czas_s: wywolania.append(argv) or (0, "ok"), postep=lambda: postepy.append(1))
        self.assertEqual(k.uruchom(["a"]), (0, "ok"))
        self.assertEqual(k.uruchom_z_bledami(["b", "c"], 2.0), (0, "ok"))
        self.assertEqual((wywolania, len(postepy)), ([["a"], ["b", "c"]], 2))

    def test_osobny_wykonawca_z_bledami_ma_pierwszenstwo(self) -> None:
        k = Kontekst(ustawienia_probne(self.katalog), wykonawca=lambda argv, czas_s: (0, "zwykly"), wykonawca_z_bledami=lambda argv, czas_s: (1, "z bledami"))
        self.assertEqual((k.uruchom(["x"]), k.uruchom_z_bledami(["x"])), ((0, "zwykly"), (1, "z bledami")))

    def test_domyslny_wykonawca_z_bledami_laczy_stderr_ze_stdout_bez_powloki(self) -> None:
        k = Kontekst(ustawienia_probne(self.katalog))
        self.assertIs(k.wykonawca, polecenia.polecenie_systemowe)
        program = [sys.executable, "-c", "import sys; print('wyjscie'); print('blad', file=sys.stderr); sys.exit(3)"]
        kod, tekst = k.uruchom_z_bledami(program, 10.0)
        self.assertEqual(kod, 3)
        self.assertEqual(sorted(tekst.split()), ["blad", "wyjscie"])
        self.assertEqual(k.uruchom(program, 10.0), (3, "wyjscie\n"))

    def test_brak_programu_i_limit_czasu_to_bledy_polecenia(self) -> None:
        with self.assertRaises(polecenia.BladPolecenia) as brak:
            polecenia.polecenie_systemowe(["/nie/ma/takiego/programu"], 1.0)
        self.assertIn("nie jest zainstalowane", str(brak.exception))
        with self.assertRaises(polecenia.BladLimituCzasu):
            polecenia.polecenie_systemowe([sys.executable, "-c", "import time; time.sleep(5)"], 0.2)

    def test_pamiec_miedzy_probkami_i_czas_unix(self) -> None:
        poprzednia: dict = {}
        k = Kontekst(ustawienia_probne(self.katalog), poprzednia)
        self.assertEqual(k.pamiec("licznik", list), [])
        k.pamiec("licznik", list).append(1)
        self.assertEqual(Kontekst(ustawienia_probne(self.katalog), poprzednia).pamiec("licznik", list), [1])
        self.assertAlmostEqual(k.teraz_unix(), k.teraz.timestamp())


class TestWyjatkowRdzenia(unittest.TestCase):
    def test_komunikat_kod_i_dodatkowe(self) -> None:
        blad = bledy.BladProgramu("Nie udało się.", "kod-bledu", serwer="danaco-nexus")
        self.assertEqual((str(blad), blad.komunikat, blad.kod, blad.dodatkowe), ("Nie udało się.", "Nie udało się.", "kod-bledu", {"serwer": "danaco-nexus"}))
        self.assertEqual((bledy.BladZrodla("x").kod, bledy.BladZrodla("x").dodatkowe), ("", {}))

    def test_dziedziczenie(self) -> None:
        self.assertTrue(issubclass(bledy.BladLimituCzasu, bledy.BladPolecenia))
        self.assertTrue(issubclass(bledy.BladPolecenia, bledy.BladZrodla))
        for klasa in (bledy.BladZrodla, bledy.BladUstawien):
            with self.subTest(klasa=klasa.__name__):
                self.assertTrue(issubclass(klasa, bledy.BladProgramu))
        self.assertIsInstance(bledy.BladLimituCzasu("x"), Exception)

    def test_dawne_miejsca_importu_wskazuja_te_same_klasy(self) -> None:
        self.assertIs(dawny_kontekst.BladZrodla, bledy.BladZrodla)
        self.assertIs(dawny_kontekst.BladPolecenia, bledy.BladPolecenia)
        self.assertIs(dawny_kontekst.BladLimituCzasu, bledy.BladLimituCzasu)
        self.assertIs(ustawienia.BladUstawien, bledy.BladUstawien)


class TestWersji(unittest.TestCase):
    def test_pakiet_reeksportuje_stale_rdzenia(self) -> None:
        self.assertIs(danaco_diagnostic.wersja_programu, wersja.wersja_programu)
        self.assertEqual((danaco_diagnostic.NAZWA_USLUGI, danaco_diagnostic.WERSJA_KONTRAKTU), (wersja.NAZWA_USLUGI, wersja.WERSJA_KONTRAKTU))
        self.assertEqual(danaco_diagnostic.WERSJA_KONTRAKTU, 1)

    def test_plik_wersji_lezy_w_katalogu_app_obok_pakietu(self) -> None:
        self.assertEqual(wersja.plik_wersji(), Path(danaco_diagnostic.__file__).resolve().parents[1] / "WERSJA")

    def test_wersja_z_pliku_albo_nieznana(self) -> None:
        with mock.patch.object(wersja, "plik_wersji", return_value=Path("/nie/ma/takiego/pliku")):
            self.assertEqual(wersja.wersja_programu(), "nieznana")
        plik = mock.Mock()
        plik.read_text.return_value = " abc1234 \n"
        with mock.patch.object(wersja, "plik_wersji", return_value=plik):
            self.assertEqual(wersja.wersja_programu(), "abc1234")
        plik.read_text.return_value = "\n"
        with mock.patch.object(wersja, "plik_wersji", return_value=plik):
            self.assertEqual(wersja.wersja_programu(), "nieznana")


class TestAdresowIp(unittest.TestCase):
    def test_adres_ipv4_ipv6_i_odwzorowany(self) -> None:
        self.assertEqual(adresy_ip.znormalizuj_adres(" 10.0.0.1 "), ipaddress.IPv4Address("10.0.0.1"))
        self.assertEqual(adresy_ip.znormalizuj_adres("[2001:db8::1]"), ipaddress.IPv6Address("2001:db8::1"))
        self.assertEqual(adresy_ip.znormalizuj_adres("::ffff:10.0.0.1"), ipaddress.IPv4Address("10.0.0.1"))
        for zly in ("", "nie-adres", "10.0.0", "2001:db8::zz"):
            with self.subTest(zly=zly):
                self.assertIsNone(adresy_ip.znormalizuj_adres(zly))

    def test_kopia_w_domenie_odwiedzin_daje_te_same_wyniki(self) -> None:
        """Rdzeń nie importuje domen, więc funkcja jest kopią `odwiedziny_klasyfikacja.adres` do fali 3."""
        for tekst in ("10.0.0.1", "::ffff:192.168.1.5", "[2001:db8::1]", "zle"):
            with self.subTest(tekst=tekst):
                self.assertEqual(adresy_ip.znormalizuj_adres(tekst), odwiedziny_klasyfikacja.adres(tekst))


if __name__ == "__main__":
    unittest.main()
