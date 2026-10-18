import concurrent.futures
import hashlib
import hmac
import importlib.util
import json
import shutil
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from danaco_diagnostic.uwierzytelnianie import MAKS_LOGOWAN_WSTEPNYCH, ODSTEP_EMAILI_RESETU_S, BladAkcji, Uwierzytelnianie, kanoniczny_json

from .podstawa import (
    HASLO_PROBNE,
    FalszywyZegar,
    PrzypadekZKatalogiem,
    ustawienia_probne,
    zapisz_klucz,
    zapisz_modul_hasla,
)

PRAWDZIWY_MODUL = next((Path(sciezka) for sciezka in (
    "/danaco-server/danaco-config/danaco-server-config/guards/haslo.py", "/danaco-nexus/danaco-config/danaco-server-config/guards/haslo.py",
) if Path(sciezka).exists()), Path("/danaco-server/danaco-config/danaco-server-config/guards/haslo.py"))


class PodstawaUwierzytelniania(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.zegar = FalszywyZegar(10_000.0)
        self.zegar_unix = FalszywyZegar(1_790_000_000.0)
        self.modul = zapisz_modul_hasla(self.katalog)
        zapisz_klucz(self.katalog)

    def uwierzytelnianie(self, **ustawienia) -> Uwierzytelnianie:
        u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), **ustawienia)
        wynik = Uwierzytelnianie(u, self.zegar, self.zegar_unix)
        wynik.zwloka_po_bledzie_s = 0.0
        return wynik

    def kod(self, funkcja, *argumenty) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod



def zaloguj(u: Uwierzytelnianie, zrodlo: str = "10.0.0.1") -> str:
    """Pełne logowanie: hasło, kod (odczytany wprost, jak z e-maila) i sesja."""
    token = u.rozpocznij_logowanie(HASLO_PROBNE, zrodlo)
    u.sprawdz_kod(token, zrodlo, u.nowy_kod(token, zrodlo))
    return u.zakoncz_logowanie(token, zrodlo)


class TestSesji(PodstawaUwierzytelniania):
    def test_sesja_dla_tego_adresu(self) -> None:
        u = self.uwierzytelnianie()
        klucz = zaloguj(u)
        u.sprawdz_sesje(klucz, "10.0.0.1", aktywnosc=False)
        for zly, zrodlo in ((klucz, "10.0.0.9"), ("obcy-klucz", "10.0.0.1"), (None, "10.0.0.1")):
            with self.subTest(zrodlo=zrodlo):
                with self.assertRaises(BladAkcji) as kontekst:
                    u.sprawdz_sesje(zly, zrodlo, aktywnosc=False)
                self.assertEqual(kontekst.exception.kod, "sesja-wygasla")

    def test_zle_haslo_nie_rozpoczyna_logowania_i_liczy_sie_do_limitu(self) -> None:
        u = self.uwierzytelnianie()
        for _ in range(4):
            self.assertEqual(self.kod(u.rozpocznij_logowanie, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")
        self.assertEqual(self.kod(u.rozpocznij_logowanie, "zle-haslo-xx", "10.0.0.1"), "haslo-zablokowane")
        self.assertEqual(self.kod(u.rozpocznij_logowanie, HASLO_PROBNE, "10.0.0.1"), "haslo-zablokowane")

    def test_godzina_bez_aktywnosci_konczy_sesje(self) -> None:
        u = self.uwierzytelnianie()
        klucz = zaloguj(u)
        self.zegar.przesun(3000)
        u.sprawdz_sesje(klucz, "10.0.0.1", aktywnosc=True)
        self.zegar.przesun(3000)
        u.sprawdz_sesje(klucz, "10.0.0.1", aktywnosc=False)
        self.zegar.przesun(601)
        self.assertEqual(self.kod(u.sprawdz_sesje, klucz, "10.0.0.1", False), "sesja-wygasla")

    def test_wylogowanie_i_limit_aktywnych_sesji(self) -> None:
        u = self.uwierzytelnianie()
        klucz = zaloguj(u)
        u.wyloguj(klucz)
        self.assertEqual(self.kod(u.sprawdz_sesje, klucz, "10.0.0.1", False), "sesja-wygasla")
        klucze = []
        for _ in range(11):
            klucze.append(zaloguj(u))
            self.zegar.przesun(31)
        self.assertEqual(self.kod(u.sprawdz_sesje, klucze[0], "10.0.0.1", False), "sesja-wygasla")
        u.sprawdz_sesje(klucze[-1], "10.0.0.1", aktywnosc=False)

    def test_sesje_przechodza_przez_ponowne_uruchomienie_uslugi(self) -> None:
        plik = self.katalog / "sesje.json"
        u = self.uwierzytelnianie()
        wazna = zaloguj(u)
        wygasla = zaloguj(u, "10.0.0.2")
        self.zegar.przesun(3000)
        u.sprawdz_sesje(wazna, "10.0.0.1", aktywnosc=True)
        self.zegar.przesun(700)
        self.assertEqual(u.zapisz_sesje(plik), 1)
        self.assertEqual(plik.stat().st_mode & 0o777, 0o600)
        nowa = self.uwierzytelnianie()
        self.assertEqual(nowa.wczytaj_sesje(plik), 1)
        self.assertFalse(plik.exists())
        nowa.sprawdz_sesje(wazna, "10.0.0.1", aktywnosc=False)
        self.assertEqual(self.kod(nowa.sprawdz_sesje, wazna, "10.0.0.9", False), "sesja-wygasla")
        self.assertEqual(self.kod(nowa.sprawdz_sesje, wygasla, "10.0.0.2", False), "sesja-wygasla")
        self.zegar.przesun(2901)
        self.assertEqual(self.kod(nowa.sprawdz_sesje, wazna, "10.0.0.1", False), "sesja-wygasla")

    def test_sesje_z_poprzedniego_uruchomienia_serwera_sa_odrzucane(self) -> None:
        plik = self.katalog / "sesje.json"
        u = self.uwierzytelnianie()
        zaloguj(u)
        u.zapisz_sesje(plik)
        self.zegar.przesun(-9000)  # zegar monotoniczny po ponownym uruchomieniu serwera liczy od zera
        self.assertEqual(self.uwierzytelnianie().wczytaj_sesje(plik), 0)
        plik.write_text("nie json", encoding="utf-8")
        self.assertEqual(self.uwierzytelnianie().wczytaj_sesje(plik), 0)
        self.assertFalse(plik.exists())


class TestLogowaniaWstepnego(PodstawaUwierzytelniania):
    def test_samo_haslo_nie_daje_sesji(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        self.assertEqual(self.kod(u.sprawdz_sesje, token, "10.0.0.1", False), "sesja-wygasla")
        self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", "123456"), "kod-niewazny")

    def test_kod_resetu_nie_daje_sesji_bez_nowego_hasla(self) -> None:
        """Zmiana hasła zaczyna się bez hasła: sam kod z e-maila albo klucz dostępu nie może z niej dać sesji."""
        u = self.uwierzytelnianie()
        token = u.rozpocznij_reset("10.0.0.1")
        u.sprawdz_kod(token, "10.0.0.1", u.nowy_kod(token, "10.0.0.1"))
        self.assertEqual(self.kod(u.zakoncz_logowanie, token, "10.0.0.1"), "logowanie-wygaslo")
        u.zakoncz_logowanie(token, "10.0.0.1", reset=True)
        zwykly = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        self.assertEqual(self.kod(u.zakoncz_logowanie, zwykly, "10.0.0.1", "", True), "logowanie-wygaslo")

    def test_piec_zlych_kodow_uniewaznia_kod(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        kod = u.nowy_kod(token, "10.0.0.1")
        zly = f"{(int(kod) + 1) % 1_000_000:06d}"
        for _ in range(5):
            self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", zly), "kod-zly")
        self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", kod), "kod-niewazny")

    def test_kod_z_cyframi_spoza_ascii_jest_zlym_kodem(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        u.nowy_kod(token, "10.0.0.1")
        self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", "\u0661\u0662\u0663\u0664\u0665\u0666"), "kod-zly")

    def test_wysylka_kodu_ma_odstep_i_limit(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        u.nowy_kod(token, "10.0.0.1")
        self.assertEqual(self.kod(u.nowy_kod, token, "10.0.0.1"), "kod-limit")
        for _ in range(4):
            self.zegar.przesun(31)
            u.nowy_kod(token, "10.0.0.1")
        self.zegar.przesun(31)
        self.assertEqual(self.kod(u.nowy_kod, token, "10.0.0.1"), "kod-limit")

    def test_logowanie_wstepne_wygasa_i_jest_zwiazane_z_adresem(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        self.assertEqual(self.kod(u.nowy_kod, token, "10.0.0.9"), "logowanie-wygaslo")
        self.zegar.przesun(301)
        self.assertEqual(self.kod(u.nowy_kod, token, "10.0.0.1"), "logowanie-wygaslo")

    def test_kod_po_wysylce_wazny_10_minut(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        kod = u.nowy_kod(token, "10.0.0.1")
        self.zegar.przesun(599)
        u.sprawdz_kod(token, "10.0.0.1", kod)
        self.zegar.przesun(2)
        self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", kod), "logowanie-wygaslo")

    def test_prosby_o_reset_nie_wypieraja_trwajacego_logowania(self) -> None:
        """Logowania po haśle i prośby o reset (bez hasła) mają osobne kolejki po 10: obcy, który zasypuje usługę prośbami o reset,
        nie przerwie drugiego kroku logowania właściciela."""
        u = self.uwierzytelnianie()
        logowanie = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        resety = [u.rozpocznij_reset(f"203.0.113.{numer // 3}") for numer in range(MAKS_LOGOWAN_WSTEPNYCH + 2)]
        ostatni_adres = f"203.0.113.{(MAKS_LOGOWAN_WSTEPNYCH + 1) // 3}"
        u.nowy_kod(logowanie, "10.0.0.1")
        self.assertEqual(self.kod(u.czy_reset, resety[0], "203.0.113.0"), "logowanie-wygaslo")
        self.assertEqual(self.kod(u.czy_reset, resety[1], "203.0.113.0"), "logowanie-wygaslo")
        self.assertTrue(u.czy_reset(resety[2], "203.0.113.0"))
        self.assertTrue(u.czy_reset(resety[-1], ostatni_adres))
        logowania = [u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.2") for _ in range(MAKS_LOGOWAN_WSTEPNYCH)]
        self.assertEqual(self.kod(u.czy_reset, logowanie, "10.0.0.1"), "logowanie-wygaslo")
        self.assertFalse(u.czy_reset(logowania[-1], "10.0.0.2"))
        self.assertTrue(u.czy_reset(resety[-1], ostatni_adres))

    def test_email_o_resecie_na_jeden_adres_najwyzej_raz_na_10_minut(self) -> None:
        u = self.uwierzytelnianie()
        u.sprawdz_odstep_emaila_resetu("wlasciciel@example.pl")
        u.odnotuj_email_resetu("wlasciciel@example.pl")
        self.assertEqual(self.kod(u.sprawdz_odstep_emaila_resetu, "wlasciciel@example.pl"), "kod-limit")
        u.sprawdz_odstep_emaila_resetu("inny@example.pl")
        self.zegar.przesun(ODSTEP_EMAILI_RESETU_S - 1)
        self.assertEqual(self.kod(u.sprawdz_odstep_emaila_resetu, "wlasciciel@example.pl"), "kod-limit")
        self.zegar.przesun(1)
        u.sprawdz_odstep_emaila_resetu("wlasciciel@example.pl")

    def test_wyzwanie_klucza_jest_jednorazowe(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        wyzwanie = u.wyzwanie_logowania(token, "10.0.0.1")
        self.assertEqual(u.odbierz_wyzwanie_logowania(token, "10.0.0.1"), wyzwanie)
        self.assertEqual(self.kod(u.odbierz_wyzwanie_logowania, token, "10.0.0.1"), "logowanie-wygaslo")


class TestHasla(PodstawaUwierzytelniania):
    def test_poprawne_i_bledne_haslo(self) -> None:
        u = self.uwierzytelnianie()
        u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.1")
        self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")
        self.assertEqual(self.kod(u.sprawdz_haslo, "", "10.0.0.1"), "zle-haslo")
        self.assertEqual(self.kod(u.sprawdz_haslo, "x" * 300, "10.0.0.1"), "zle-haslo")

    def test_dostepnosc_w_roznych_stanach(self) -> None:
        self.assertEqual(self.uwierzytelnianie().dostepnosc(), (True, None, None))
        (self.katalog / "skrot").unlink()
        mozliwe, powod, kod = self.uwierzytelnianie().dostepnosc()
        self.assertEqual((mozliwe, kod), (False, "haslo-nieustawione"))
        self.assertIn("nie jest ustawione", powod)
        inny = self.uwierzytelnianie(serwer="danaco-server")
        mozliwe, powod, kod = inny.dostepnosc()
        self.assertEqual((mozliwe, kod), (False, "akcje-niedostepne"))
        self.assertIn("danaco-nexus", powod)

    def test_brak_i_uszkodzony_modul_hasla(self) -> None:
        u = self.uwierzytelnianie()
        self.modul.write_text("to nie jest python (", encoding="utf-8")
        self.assertEqual(u.dostepnosc()[2], "akcje-niedostepne")
        self.assertEqual(self.kod(u.sprawdz_haslo, HASLO_PROBNE, "a"), "akcje-niedostepne")
        self.modul.unlink()
        self.assertEqual(u.dostepnosc()[2], "akcje-niedostepne")
        bez_modulu = Uwierzytelnianie(ustawienia_probne(self.katalog), self.zegar, self.zegar_unix)
        self.assertEqual(bez_modulu.dostepnosc()[2], "akcje-niedostepne")

    def test_zmiana_modulu_dziala_bez_restartu(self) -> None:
        u = self.uwierzytelnianie()
        u.sprawdz_haslo(HASLO_PROBNE, "a")
        zapisz_modul_hasla(self.katalog, "nowe-haslo-456")
        self.assertEqual(self.kod(u.sprawdz_haslo, HASLO_PROBNE, "a"), "zle-haslo")
        u.sprawdz_haslo("nowe-haslo-456", "a")

    def test_haslo_nieustawione(self) -> None:
        (self.katalog / "skrot").unlink()
        self.assertEqual(self.kod(self.uwierzytelnianie().sprawdz_haslo, HASLO_PROBNE, "a"), "haslo-nieustawione")

    @unittest.skipUnless(PRAWDZIWY_MODUL.exists(), "brak prawdziwego modułu hasła")
    def test_zgodnosc_z_prawdziwym_modulem_hasla(self) -> None:
        kopia = self.katalog / "haslo_kopia.py"
        zrodlo = PRAWDZIWY_MODUL.read_text(encoding="utf-8")
        # Pomocnik hasła zapisuje ścieżkę skrótu dotychczasowo literałem albo (po zmianie nazw) z katalogu wybieranego między nową i dotychczasową nazwą.
        wiersz = next((w for w in ('PLIK_SKROTU = "/etc/danaco/haslo/skrot"', 'PLIK_SKROTU = f"{KATALOG_HASLA}/skrot"') if w in zrodlo), None)
        self.assertIsNotNone(wiersz, "pomocnik hasła ma inny zapis ścieżki skrótu")
        kopia.write_text(zrodlo.replace(wiersz, f'PLIK_SKROTU = "{self.katalog / "haslo" / "skrot"}"'), encoding="utf-8")
        # Pomocnik hasła importuje moduł list kont (konta_straz) i znacznik sesji (session_marker, od P6.1 przebudowy)
        # oraz czyta konta.conf z własnego katalogu: kopia potrzebuje tych plików obok siebie.
        for pomocniczy in ("konta_straz.py", "session_marker.py", "konta.conf"):
            if (PRAWDZIWY_MODUL.parent / pomocniczy).exists():
                shutil.copy2(PRAWDZIWY_MODUL.parent / pomocniczy, self.katalog / pomocniczy)
        specyfikacja = importlib.util.spec_from_file_location("kopia_hasla", kopia)
        modul = importlib.util.module_from_spec(specyfikacja)
        specyfikacja.loader.exec_module(modul)
        (self.katalog / "haslo").mkdir()
        sol = bytes(range(16))
        wynik = modul.oblicz(HASLO_PROBNE, sol, **modul.SCRYPT)
        (self.katalog / "haslo" / "skrot").write_text(json.dumps({**modul.SCRYPT, "sol": sol.hex(), "skrot": wynik.hex()}), encoding="utf-8")
        u = Uwierzytelnianie(ustawienia_probne(self.katalog, haslo_modul=str(kopia)), self.zegar, self.zegar_unix)
        u.zwloka_po_bledzie_s = 0.0
        self.assertEqual(u.dostepnosc(), (True, None, None))
        u.sprawdz_haslo(HASLO_PROBNE, "a")
        self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "a"), "zle-haslo")


class TestLimituProb(PodstawaUwierzytelniania):
    def zablokuj(self, u: Uwierzytelnianie, adres: str = "10.0.0.1") -> str:
        bilety = []
        u.po_zablokowaniu = lambda bilet, adresy: bilety.append((bilet, adresy))
        for _ in range(4):
            self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", adres), "zle-haslo")
        self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", adres), "haslo-zablokowane")
        self.assertEqual(len(bilety), 1)
        return bilety[0][0]

    def test_blokada_po_pieciu_bledach_z_dowolnych_adresow_do_zmiany_hasla(self) -> None:
        u = self.uwierzytelnianie()
        adresy = []
        u.po_zablokowaniu = lambda bilet, a: adresy.extend(a)
        for numer in range(4):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", f"10.0.0.{numer}")
        self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.9"), "haslo-zablokowane")
        self.assertEqual(adresy, ["10.0.0.0", "10.0.0.1", "10.0.0.2", "10.0.0.3", "10.0.0.9"])
        self.zegar.przesun(7 * 24 * 3600)
        self.zegar_unix.przesun(7 * 24 * 3600)
        self.assertEqual(self.kod(u.sprawdz_haslo, HASLO_PROBNE, "10.9.9.9"), "haslo-zablokowane")
        self.assertEqual(self.kod(u.sprawdz_blokady, "10.9.9.9"), "haslo-zablokowane")
        u.ustaw_haslo("nowe-haslo-456")
        u.sprawdz_haslo("nowe-haslo-456", "10.0.0.1")

    def test_blokada_przechodzi_przez_restart_i_znika_po_zmianie_hasla_poza_strona(self) -> None:
        self.zablokuj(self.uwierzytelnianie())
        plik = self.katalog / "blokada-hasla.json"
        self.assertEqual(plik.stat().st_mode & 0o777, 0o600)
        nowa = self.uwierzytelnianie()
        self.assertEqual(self.kod(nowa.sprawdz_haslo, HASLO_PROBNE, "10.0.0.1"), "haslo-zablokowane")
        zapisz_modul_hasla(self.katalog, "z-sesji-claude-1")  # np. /haslo-ustaw w sesji Claude
        nowa.sprawdz_haslo("z-sesji-claude-1", "10.0.0.1")
        self.assertEqual(json.loads(plik.read_text(encoding="utf-8")), {})

    def test_bilet_z_emaila_jednorazowy_i_zastepuje_kod(self) -> None:
        u = self.uwierzytelnianie()
        bilet = self.zablokuj(u)
        self.assertEqual(self.kod(u.uzyj_biletu, "obcy-bilet", "10.0.0.5"), "bilet-niewazny")
        token = u.uzyj_biletu(bilet, "10.0.0.5")
        self.assertEqual(self.kod(u.uzyj_biletu, bilet, "10.0.0.5"), "bilet-niewazny")
        self.assertTrue(u.czy_reset(token, "10.0.0.5"))
        u.sprawdz_kod(token, "10.0.0.5", None)
        self.assertEqual(self.kod(u.zakoncz_logowanie, token, "10.0.0.5"), "logowanie-wygaslo")
        u.ustaw_haslo("nowe-haslo-456")
        u.zakoncz_logowanie(token, "10.0.0.5", reset=True)
        u.sprawdz_haslo("nowe-haslo-456", "10.0.0.1")

    def test_bilet_wygasa_po_dobie(self) -> None:
        u = self.uwierzytelnianie()
        bilet = self.zablokuj(u)
        self.zegar_unix.przesun(24 * 3600 + 1)
        self.assertEqual(self.kod(u.uzyj_biletu, bilet, "10.0.0.1"), "bilet-niewazny")

    def test_reset_kodem_dziala_przy_blokadzie(self) -> None:
        u = self.uwierzytelnianie()
        self.zablokuj(u)
        token = u.rozpocznij_reset("10.0.0.1")
        u.sprawdz_kod(token, "10.0.0.1", u.nowy_kod(token, "10.0.0.1"))

    def test_poprawne_haslo_zeruje_licznik(self) -> None:
        u = self.uwierzytelnianie()
        for _ in range(4):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1")
        u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.2")
        for _ in range(4):
            self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")

    def test_blokada_bez_poczty_tez_obowiazuje(self) -> None:
        u = self.uwierzytelnianie()
        u.po_zablokowaniu = mock.Mock(side_effect=RuntimeError("smtp"))
        for _ in range(4):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", "a")
        self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "a"), "haslo-zablokowane")
        self.assertEqual(self.kod(u.sprawdz_haslo, HASLO_PROBNE, "a"), "haslo-zablokowane")

    def test_zwloka_po_bledzie(self) -> None:
        u = self.uwierzytelnianie()
        u.zwloka_po_bledzie_s = 2.0
        with mock.patch("danaco_diagnostic.uwierzytelnianie.time.sleep") as spij:
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", "a")
        spij.assert_called_once_with(2.0)

    def rownoczesne_proby(self, u: Uwierzytelnianie, zrodla: list[str]) -> Counter:
        """Próby z błędnym hasłem wystartowane naraz (każda ma własny token); sprawdzenie hasła trwa chwilę."""
        wczytaj, zgodne = u._funkcje_hasla()

        def wolne_zgodne(haslo: str, zapis: dict) -> bool:
            time.sleep(0.02)
            return zgodne(haslo, zapis)

        start = threading.Barrier(len(zrodla))

        def proba(zrodlo: str) -> str:
            start.wait()
            return self.kod(u.sprawdz_haslo, "zle-haslo-xx", zrodlo)

        with mock.patch.object(u, "_funkcje_hasla", return_value=(wczytaj, wolne_zgodne)):
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(zrodla)) as pula:
                return Counter(pula.map(proba, zrodla))

    def test_rownoczesne_proby_nie_omijaja_limitu(self) -> None:
        wynik = self.rownoczesne_proby(self.uwierzytelnianie(), [f"10.0.0.{n % 4}" for n in range(12)])
        self.assertEqual(wynik, Counter({"zle-haslo": 4, "haslo-zablokowane": 8}))


class TestTokenow(PodstawaUwierzytelniania):
    def test_token_jest_jednorazowy_i_zwiazany_ze_zrodlem(self) -> None:
        u = self.uwierzytelnianie()
        token = u.wydaj_token("danaco-nexus", "zakoncz-proces", {"pid": 5, "start": "9"}, "10.0.0.1")
        self.assertEqual(self.kod(u.zuzyj_token, token, "10.0.0.2"), "token-niewazny")
        self.assertEqual(self.kod(u.zuzyj_token, token, "10.0.0.1"), "token-niewazny")
        token = u.wydaj_token("danaco-nexus", "zakoncz-proces", {"pid": 5, "start": "9"}, "10.0.0.1")
        wpis = u.zuzyj_token(token, "10.0.0.1")
        self.assertEqual((wpis.serwer, wpis.akcja, wpis.cel), ("danaco-nexus", "zakoncz-proces", '{"pid":5,"start":"9"}'))
        self.assertEqual(self.kod(u.zuzyj_token, token, "10.0.0.1"), "token-niewazny")

    def test_token_wygasa_po_120_sekundach(self) -> None:
        u = self.uwierzytelnianie()
        token = u.wydaj_token("s", "a", {}, "z")
        self.zegar.przesun(121)
        self.assertEqual(self.kod(u.zuzyj_token, token, "z"), "token-niewazny")

    def test_najwyzej_dwadziescia_aktywnych_tokenow(self) -> None:
        u = self.uwierzytelnianie()
        tokeny = [u.wydaj_token("s", "a", {"n": n}, "z") for n in range(25)]
        self.assertEqual(self.kod(u.zuzyj_token, tokeny[0], "z"), "token-niewazny")
        self.assertEqual(self.kod(u.zuzyj_token, tokeny[4], "z"), "token-niewazny")
        self.assertEqual(u.zuzyj_token(tokeny[24], "z").cel, '{"n":24}')
        self.assertEqual(u.zuzyj_token(tokeny[5], "z").cel, '{"n":5}')

    def test_nieznany_i_niepoprawny_token(self) -> None:
        u = self.uwierzytelnianie()
        self.assertEqual(self.kod(u.zuzyj_token, "zmyslony", "z"), "token-niewazny")
        self.assertEqual(self.kod(u.zuzyj_token, None, "z"), "token-niewazny")


class TestPodpisow(PodstawaUwierzytelniania):
    def ustaw(self) -> tuple[Uwierzytelnianie, Uwierzytelnianie]:
        wydawca = self.uwierzytelnianie(katalog_stanu=str(self.katalog / "stan-wydawcy"))
        odbiorca_u = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        odbiorca = Uwierzytelnianie(odbiorca_u, self.zegar, self.zegar_unix)
        return wydawca, odbiorca

    def test_poprawny_podpis(self) -> None:
        wydawca, odbiorca = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "zwolnij-pamiec-podreczna", "cel": {}, "tryb": "wykonaj"})
        dane = odbiorca.zweryfikuj_podpis(tresc, podpis)
        self.assertEqual((dane["akcja"], dane["zlecil"], dane["tryb"]), ("zwolnij-pamiec-podreczna", "danaco-nexus", "wykonaj"))
        self.assertEqual(len(dane["nonce"]), 32)

    def test_zmieniona_tresc_zly_podpis_i_brak_klucza(self) -> None:
        wydawca, odbiorca = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc.replace("restart-serwera", "restart-uslugi"), podpis), "zrodlo-niedozwolone")
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, "0" * 64), "zrodlo-niedozwolone")
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, None), "zrodlo-niedozwolone")
        (self.katalog / "klucz").unlink()
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "akcje-niedostepne")

    def test_powtorzenie_tego_samego_polecenia(self) -> None:
        wydawca, odbiorca = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        odbiorca.zweryfikuj_podpis(tresc, podpis)
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")
        inny_odbiorca_ten_sam_katalog = Uwierzytelnianie(odbiorca.ustawienia, self.zegar, self.zegar_unix)
        self.assertEqual(self.kod(inny_odbiorca_ten_sam_katalog.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")

    def test_nonce_po_dwoch_minutach_jest_zapominany_a_okno_czasu_i_tak_odrzuca(self) -> None:
        wydawca, odbiorca = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        odbiorca.zweryfikuj_podpis(tresc, podpis)
        self.zegar_unix.przesun(121)
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")
        plik = (self.katalog / "stan-odbiorcy" / "nonce").read_text(encoding="utf-8")
        self.assertEqual(len(plik.splitlines()), 1)

    def test_okno_czasu_30_sekund(self) -> None:
        wydawca, odbiorca = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.zegar_unix.przesun(31)
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")
        wydawca2, odbiorca2 = self.ustaw()
        tresc, podpis = wydawca2.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.zegar_unix.przesun(-31)
        self.assertEqual(self.kod(odbiorca2.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")
        self.zegar_unix.przesun(31 - 29)
        tresc, podpis = wydawca2.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.zegar_unix.przesun(29)
        odbiorca2.zweryfikuj_podpis(tresc, podpis)

    def test_czas_niebedacy_liczba_skonczona_jest_odrzucany(self) -> None:
        _, odbiorca = self.ustaw()
        klucz = bytes.fromhex((self.katalog / "klucz").read_text(encoding="utf-8").strip())
        for numer, czas in enumerate(("nan", "inf", "-inf")):
            with self.subTest(czas=czas):
                tresc = kanoniczny_json({"akcja": "restart-serwera", "cel": {}, "zlecil": "danaco-nexus", "czas": czas, "nonce": f"{numer:032x}"})
                podpis = hmac.new(klucz, tresc.encode("utf-8"), hashlib.sha256).hexdigest()
                self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")

    def test_polecenia_przyjmuje_tylko_od_serwera_naprawczego(self) -> None:
        obcy = Uwierzytelnianie(ustawienia_probne(self.katalog, serwer="danaco-obcy", serwer_akcji="danaco-obcy", katalog_stanu=str(self.katalog / "stan-obcego")), self.zegar, self.zegar_unix)
        _, odbiorca = self.ustaw()
        tresc, podpis = obcy.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")

    def test_polecenie_z_adresatem_przyjmuje_tylko_ten_serwer(self) -> None:
        """Pole `dla` w podpisanej treści: polecenie dla danaco-server odrzuca danaco-web mimo wspólnego klucza; treść bez adresata
        (starsze wydanie serwera naprawczego) jest nadal przyjmowana."""
        wydawca, odbiorca = self.ustaw()
        inny = Uwierzytelnianie(ustawienia_probne(self.katalog, serwer="danaco-web", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-innego")),
                                self.zegar, self.zegar_unix)
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}}, dla="danaco-server")
        self.assertEqual(json.loads(tresc)["dla"], "danaco-server")
        with self.assertRaises(BladAkcji) as kontekst:
            inny.zweryfikuj_podpis(tresc, podpis)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("zrodlo-niedozwolone", "To polecenie było przeznaczone dla serwera danaco-server."))
        self.assertEqual(odbiorca.zweryfikuj_podpis(tresc, podpis)["dla"], "danaco-server")
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}, "dla": "danaco-web"})
        self.assertEqual(self.kod(odbiorca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")
        inny.zweryfikuj_podpis(tresc, podpis)
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.assertNotIn("dla", json.loads(tresc))
        odbiorca.zweryfikuj_podpis(tresc, podpis)
        inny.zweryfikuj_podpis(tresc, podpis)

    def test_serwer_naprawczy_nie_przyjmuje_polecen_od_innych(self) -> None:
        wydawca, _ = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.assertEqual(self.kod(wydawca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")


if __name__ == "__main__":
    unittest.main()
