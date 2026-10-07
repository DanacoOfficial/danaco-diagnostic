import concurrent.futures
import hashlib
import hmac
import importlib.util
import json
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie, kanoniczny_json

from .podstawa import (
    HASLO_PROBNE,
    FalszywyZegar,
    PrzypadekZKatalogiem,
    ustawienia_probne,
    zapisz_klucz,
    zapisz_modul_hasla,
)

PRAWDZIWY_MODUL = Path("/danaco/uslugi/claude/straze/haslo.py")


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
        wynik.zwloka_przy_spowolnieniu_s = 0.0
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
        for _ in range(5):
            self.assertEqual(self.kod(u.rozpocznij_logowanie, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")
        self.assertEqual(self.kod(u.rozpocznij_logowanie, HASLO_PROBNE, "10.0.0.1"), "za-duzo-prob")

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

    def test_zly_kod_liczy_sie_do_blokady_adresu_jak_zle_haslo(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        kod = u.nowy_kod(token, "10.0.0.1")
        zly = f"{(int(kod) + 1) % 1_000_000:06d}"
        for _ in range(5):
            self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", zly), "kod-zly")
        self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", kod), "za-duzo-prob")

    def test_piec_zlych_kodow_uniewaznia_kod(self) -> None:
        u = self.uwierzytelnianie()
        token = u.rozpocznij_logowanie(HASLO_PROBNE, "10.0.0.1")
        kod = u.nowy_kod(token, "10.0.0.1")
        zly = f"{(int(kod) + 1) % 1_000_000:06d}"
        for _ in range(5):
            self.assertIn(self.kod(u.sprawdz_kod, token, "10.0.0.1", zly), ("kod-zly", "za-duzo-prob"))
            u._blokady_adresow.clear()
            u._bledy_adresow.clear()
        self.assertEqual(self.kod(u.sprawdz_kod, token, "10.0.0.1", kod), "kod-niewazny")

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
        self.assertIn('PLIK_SKROTU = "/etc/danaco/haslo/skrot"', zrodlo)
        kopia.write_text(zrodlo.replace('PLIK_SKROTU = "/etc/danaco/haslo/skrot"', f'PLIK_SKROTU = "{self.katalog / "haslo" / "skrot"}"'), encoding="utf-8")
        specyfikacja = importlib.util.spec_from_file_location("kopia_hasla", kopia)
        modul = importlib.util.module_from_spec(specyfikacja)
        specyfikacja.loader.exec_module(modul)
        (self.katalog / "haslo").mkdir()
        sol = bytes(range(16))
        wynik = modul.oblicz(HASLO_PROBNE, sol, **modul.SCRYPT)
        (self.katalog / "haslo" / "skrot").write_text(json.dumps({**modul.SCRYPT, "sol": sol.hex(), "skrot": wynik.hex()}), encoding="utf-8")
        u = Uwierzytelnianie(ustawienia_probne(self.katalog, haslo_modul=str(kopia)), self.zegar, self.zegar_unix)
        u.zwloka_po_bledzie_s = 0.0
        u.zwloka_przy_spowolnieniu_s = 0.0
        self.assertEqual(u.dostepnosc(), (True, None, None))
        u.sprawdz_haslo(HASLO_PROBNE, "a")
        self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "a"), "zle-haslo")


class TestLimituProb(PodstawaUwierzytelniania):
    def test_blokada_adresu_po_pieciu_bledach(self) -> None:
        u = self.uwierzytelnianie()
        for _ in range(5):
            self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")
        with self.assertRaises(BladAkcji) as kontekst:
            u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "za-duzo-prob")
        self.assertEqual(kontekst.exception.dodatkowe["odblokowanie"], "2026-09-21T14:28:20Z")
        u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.2")
        self.zegar.przesun(901)
        self.zegar_unix.przesun(901)
        u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.1")

    def test_bledy_starsze_niz_okno_sie_nie_licza(self) -> None:
        u = self.uwierzytelnianie()
        for _ in range(4):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1")
        self.zegar.przesun(901)
        for _ in range(4):
            self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")
        u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.1")

    def test_poprawne_haslo_zeruje_licznik_adresu(self) -> None:
        u = self.uwierzytelnianie()
        for _ in range(4):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1")
        u.sprawdz_haslo(HASLO_PROBNE, "10.0.0.1")
        for _ in range(4):
            self.assertEqual(self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.0.0.1"), "zle-haslo")

    def test_bledy_z_obcych_adresow_nie_blokuja_wlasciciela(self) -> None:
        """Wiele złych haseł z różnych adresów nie odcina logowania z innego adresu (obcy nie zablokuje właściciela)."""
        u = self.uwierzytelnianie()
        for numer in range(40):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", f"10.0.{numer // 4}.{numer % 4}")
        u.sprawdz_haslo(HASLO_PROBNE, "10.9.9.9")
        self.assertTrue(u.dostepnosc()[0])

    def test_spowolnienie_przy_zgadywaniu_z_wielu_adresow(self) -> None:
        u = self.uwierzytelnianie()
        u.zwloka_przy_spowolnieniu_s = 7.0
        for numer in range(20):
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", f"10.1.{numer}.1")
        with mock.patch("danaco_diagnostic.uwierzytelnianie.time.sleep") as spij:
            self.kod(u.sprawdz_haslo, "zle-haslo-xx", "10.2.0.1")
            u.sprawdz_haslo(HASLO_PROBNE, "10.3.0.1")
        spij.assert_called_once_with(7.0)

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

    def test_rownoczesne_proby_z_adresu_nie_omijaja_limitu(self) -> None:
        wynik = self.rownoczesne_proby(self.uwierzytelnianie(), ["10.0.0.1"] * 12)
        self.assertEqual(wynik, Counter({"zle-haslo": 5, "za-duzo-prob": 7}))

    def test_rownoczesne_proby_z_wielu_adresow_licza_sie_na_adres(self) -> None:
        wynik = self.rownoczesne_proby(self.uwierzytelnianie(), [f"10.0.0.{n % 4}" for n in range(24)])
        self.assertEqual(wynik, Counter({"zle-haslo": 20, "za-duzo-prob": 4}))


class TestTokenow(PodstawaUwierzytelniania):
    def test_token_jest_jednorazowy_i_zwiazany_ze_zrodlem(self) -> None:
        u = self.uwierzytelnianie()
        token = u.wydaj_token("danaco-nexus", "zakoncz-proces", {"pid": 5, "start": "9"}, "10.0.0.1", None)
        self.assertEqual(self.kod(u.zuzyj_token, token, "10.0.0.2"), "token-niewazny")
        self.assertEqual(self.kod(u.zuzyj_token, token, "10.0.0.1"), "token-niewazny")
        token = u.wydaj_token("danaco-nexus", "zakoncz-proces", {"pid": 5, "start": "9"}, "10.0.0.1", "danaco-nexus")
        wpis = u.zuzyj_token(token, "10.0.0.1")
        self.assertEqual((wpis.serwer, wpis.akcja, wpis.cel, wpis.potwierdzenie), ("danaco-nexus", "zakoncz-proces", '{"pid":5,"start":"9"}', "danaco-nexus"))
        self.assertEqual(self.kod(u.zuzyj_token, token, "10.0.0.1"), "token-niewazny")

    def test_token_wygasa_po_120_sekundach(self) -> None:
        u = self.uwierzytelnianie()
        token = u.wydaj_token("s", "a", {}, "z", None)
        self.zegar.przesun(121)
        self.assertEqual(self.kod(u.zuzyj_token, token, "z"), "token-niewazny")

    def test_najwyzej_dwadziescia_aktywnych_tokenow(self) -> None:
        u = self.uwierzytelnianie()
        tokeny = [u.wydaj_token("s", "a", {"n": n}, "z", None) for n in range(25)]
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

    def test_serwer_naprawczy_nie_przyjmuje_polecen_od_innych(self) -> None:
        wydawca, _ = self.ustaw()
        tresc, podpis = wydawca.podpisz({"akcja": "restart-serwera", "cel": {}})
        self.assertEqual(self.kod(wydawca.zweryfikuj_podpis, tresc, podpis), "zrodlo-niedozwolone")


if __name__ == "__main__":
    unittest.main()
