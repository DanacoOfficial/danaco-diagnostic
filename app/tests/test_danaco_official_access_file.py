# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Plik pochodny dla pomocnika połączenia z komputerem (DIAG-1): zawartość (tylko trzy pola), zapis przy starcie usługi, wczytanie przez pomocnika
"""Plik pochodny dla pomocnika połączenia z komputerem: zawartość (tylko trzy pola), zapis przy starcie usługi, wczytanie przez pomocnika
na koncie bez roota (zaufanie do właściciela i praw), brak dostępu pomocnika do `settings.json` i działanie polecenia `danaco-official-access` od początku do końca."""

import socket
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import danaco_official_access_file as plik_dostepu
from danaco_diagnostic import accesses
from danaco_diagnostic.log import dziennik
from danaco_diagnostic.settings import BladUstawien, wczytaj, z_slownika
from danaco_diagnostic.service import Usluga

from .base import PrzypadekZKatalogiem, ustawienia_probne

APLIKACJA = Path(__file__).resolve().parents[1]
KATALOG_KONFIGURACJI = APLIKACJA.parent / "diagnostic-config"
JA = frozenset({os.getuid()})
SEKRETNE = ("secrets", "klucz", "haslo", "token", "poczta", "printer", "asystent", "sasiedzi", "profil")


class PodstawaPliku(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.etc = self.katalog / "etc"
        self.etc.mkdir(mode=0o755)
        self.etc.chmod(0o755)
        self.plik = self.etc / "danaco-official-access.json"
        self.u = ustawienia_probne(self.katalog, printer={"enabled": True}, poczta={"serwer": "poczta.example.invalid", "port": 587, "nadawca": "a@example.invalid",
                                                                                   "plik_hasla": str(self.katalog / "sekret-poczty")})

    def zapisz_i_wczytaj(self):
        plik_dostepu.zapisz(self.u, self.plik)
        return plik_dostepu.wczytaj(self.plik, JA)


class TestZawartosciPliku(PodstawaPliku):
    def test_plik_ma_tylko_trzy_pola_potrzebne_do_polaczenia(self) -> None:
        plik_dostepu.zapisz(self.u, self.plik)
        dane = json.loads(self.plik.read_text(encoding="utf-8"))
        self.assertEqual(dane, {"serwer": self.u.serwer, "wyjscie": str(self.u.wyjscie), "danaco_config": {"korzen": str(self.u.danaco_config.korzen)}})
        self.assertEqual(self.u.katalog_danych, Path(dane["wyjscie"]) / "data", "katalog danych wynika z pola wyjscie")

    def test_plik_nie_zawiera_sciezek_sekretow_ani_sekcji_poczty_drukarki_i_asystenta(self) -> None:
        self.assertIsNotNone(self.u.printer)
        self.assertIsNotNone(self.u.poczta)
        plik_dostepu.zapisz(self.u, self.plik)
        tekst = self.plik.read_text(encoding="utf-8").lower()
        for slowo in SEKRETNE:
            self.assertNotIn(slowo, tekst.replace(str(self.katalog).lower(), ""), slowo)
        self.assertNotIn("sekret-poczty", tekst)

    def test_prawdziwe_ustawienia_startowe_serwerow_daja_plik_bez_sekretow(self) -> None:
        for sciezka in sorted(KATALOG_KONFIGURACJI.glob("settings-*.json")):
            with self.subTest(plik=sciezka.name):
                u = z_slownika(json.loads(sciezka.read_text(encoding="utf-8")))
                dane = json.loads(plik_dostepu.tresc(u))
                self.assertEqual(set(dane), {"serwer", "wyjscie", "danaco_config"})
                self.assertEqual(set(dane["danaco_config"]), {"korzen"})
                self.assertNotIn("/etc/danaco/secrets", plik_dostepu.tresc(u))

    def test_zapis_ustawia_prawa_0644_i_jest_idempotentny(self) -> None:
        self.assertTrue(plik_dostepu.zapisz(self.u, self.plik))
        self.assertEqual(oct(self.plik.stat().st_mode & 0o777), "0o644")
        czas = self.plik.stat().st_mtime_ns
        self.assertFalse(plik_dostepu.zapisz(self.u, self.plik), "ta sama treść i prawa: bez zapisu")
        self.assertEqual(self.plik.stat().st_mtime_ns, czas)
        self.plik.chmod(0o600)
        self.assertTrue(plik_dostepu.zapisz(self.u, self.plik), "inne prawa: plik jest odtwarzany")
        self.assertEqual(oct(self.plik.stat().st_mode & 0o777), "0o644")
        self.assertEqual([p.name for p in self.etc.iterdir()], ["danaco-official-access.json"], "po zapisie nie zostaje plik tymczasowy")

    def test_zmiana_pola_nadpisuje_plik_atomowo(self) -> None:
        plik_dostepu.zapisz(self.u, self.plik)
        inne = ustawienia_probne(self.katalog, danaco_config={"korzen": str(self.katalog / "inny-korzen"), "przechwytywanie": False})
        self.assertTrue(plik_dostepu.zapisz(inne, self.plik))
        self.assertEqual(json.loads(self.plik.read_text(encoding="utf-8"))["danaco_config"]["korzen"], str(self.katalog / "inny-korzen"))

    def test_brak_katalogu_docelowego_to_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            plik_dostepu.zapisz(self.u, self.etc / "brak" / "danaco-official-access.json")

    def test_plik_pochodny_jest_poprawnymi_ustawieniami_dla_wydania_pomocnika_sprzed_zmiany(self) -> None:
        plik_dostepu.zapisz(self.u, self.plik)
        wczytane = wczytaj(self.plik)
        self.assertEqual((wczytane.serwer, wczytane.wyjscie, wczytane.danaco_config.korzen), (self.u.serwer, self.u.wyjscie, self.u.danaco_config.korzen))


class TestWczytaniaPrzezPomocnika(PodstawaPliku):
    def test_wczytanie_daje_serwer_wyjscie_i_korzen_a_reszta_to_wartosci_domyslne(self) -> None:
        wczytane = self.zapisz_i_wczytaj()
        self.assertEqual((wczytane.serwer, wczytane.wyjscie, wczytane.danaco_config.korzen), (self.u.serwer, self.u.wyjscie, self.u.danaco_config.korzen))
        self.assertEqual(wczytane.katalog_danych, self.u.katalog_danych)
        self.assertIsNone(wczytane.printer)
        self.assertIsNone(wczytane.poczta)
        self.assertEqual(wczytane.sasiedzi, ())

    def test_inne_klucze_w_pliku_sa_pomijane_takze_gdy_sa_niepoprawne(self) -> None:
        """Pełna stara kopia ustawień (np. dotychczasowy `/danaco-nexus/danaco-services/danaco-diagnostic/config/ustawienia.json`) nie jest interpretowana poza trzema polami."""
        dane = json.loads(plik_dostepu.tresc(self.u))
        dane.update({"poczta": {"plik_hasla": "/etc/danaco/secrets/danaco-diagnostic/mail.password"}, "port": "to-nie-jest-liczba", "nieznane": 1})
        self.plik.write_text(json.dumps(dane), encoding="utf-8")
        self.plik.chmod(0o644)
        wczytane = plik_dostepu.wczytaj(self.plik, JA)
        self.assertEqual(wczytane.port, 9180, "port z pliku nie jest czytany")
        self.assertIsNone(wczytane.poczta)

    def test_brakujace_pole_to_odmowa(self) -> None:
        for pole in ("serwer", "wyjscie", "danaco_config"):
            with self.subTest(pole=pole):
                dane = json.loads(plik_dostepu.tresc(self.u))
                del dane[pole]
                self.plik.write_text(json.dumps(dane), encoding="utf-8")
                self.plik.chmod(0o644)
                with self.assertRaises(BladUstawien):
                    plik_dostepu.wczytaj(self.plik, JA)
        self.plik.write_text(json.dumps({"serwer": "a", "wyjscie": "/x", "danaco_config": {}}), encoding="utf-8")
        with self.assertRaises(BladUstawien):
            plik_dostepu.wczytaj(self.plik, JA)

    def test_plik_zapisywalny_przez_grupe_lub_innych_to_odmowa(self) -> None:
        plik_dostepu.zapisz(self.u, self.plik)
        for tryb in (0o664, 0o646, 0o666):
            with self.subTest(tryb=oct(tryb)):
                self.plik.chmod(tryb)
                with self.assertRaisesRegex(BladUstawien, "zapisywalny"):
                    plik_dostepu.wczytaj(self.plik, JA)

    def test_katalog_zapisywalny_dla_innych_to_odmowa(self) -> None:
        plik_dostepu.zapisz(self.u, self.plik)
        self.etc.chmod(0o777)
        with self.assertRaisesRegex(BladUstawien, "zapisywalny"):
            plik_dostepu.wczytaj(self.plik, JA)

    def test_wlasciciel_spoza_zaufanych_to_odmowa(self) -> None:
        plik_dostepu.zapisz(self.u, self.plik)
        with self.assertRaisesRegex(BladUstawien, "nie należy do roota"):
            plik_dostepu.wczytaj(self.plik, frozenset({os.getuid() + 1}))
        with mock.patch.object(plik_dostepu, "_zaufani_wlasciciele", return_value=frozenset({0})), self.assertRaisesRegex(BladUstawien, "nie należy do roota"):
            plik_dostepu.wczytaj(self.plik)

    def test_domyslnie_zaufani_to_root_i_konto_uslugi(self) -> None:
        with mock.patch.object(plik_dostepu.pwd, "getpwnam", return_value=mock.Mock(pw_uid=4242)):
            self.assertEqual(plik_dostepu._zaufani_wlasciciele(), frozenset({0, 4242}))
        with mock.patch.object(plik_dostepu.pwd, "getpwnam", side_effect=KeyError("x")):
            self.assertEqual(plik_dostepu._zaufani_wlasciciele(), frozenset({0}))

    def test_dowiazanie_symboliczne_zamiast_pliku_to_odmowa(self) -> None:
        cel = self.katalog / "cel.json"
        cel.write_text(plik_dostepu.tresc(self.u), encoding="utf-8")
        self.plik.symlink_to(cel)
        with self.assertRaises(BladUstawien):
            plik_dostepu.wczytaj(self.plik, JA)

    def test_zbyt_duzy_albo_niepoprawny_plik_to_odmowa(self) -> None:
        self.plik.write_text("x" * (plik_dostepu.MAKS_ROZMIAR_B + 1), encoding="utf-8")
        self.plik.chmod(0o644)
        with self.assertRaisesRegex(BladUstawien, "za duży"):
            plik_dostepu.wczytaj(self.plik, JA)
        for tresc in ("nie json", "[]", '{"serwer": "a", "wyjscie": "/x", "danaco_config": []}'):
            with self.subTest(tresc=tresc):
                self.plik.write_text(tresc, encoding="utf-8")
                with self.assertRaises(BladUstawien):
                    plik_dostepu.wczytaj(self.plik, JA)

    def test_brak_pliku_to_odmowa_z_powodem(self) -> None:
        with self.assertRaisesRegex(BladUstawien, "nie można odczytać"):
            plik_dostepu.wczytaj(self.etc / "nie-ma.json", JA)


class TestZapisuPrzyStarcieUslugi(PodstawaPliku):
    def usluga(self, plik: Path | None) -> Usluga:
        return Usluga(self.u, self.katalog / "settings.json", plik_dostepu_komputera=plik)

    def test_start_uslugi_zapisuje_plik_pochodny(self) -> None:
        usluga = self.usluga(self.plik)
        usluga._zapisz_plik_dostepu_komputera()
        self.assertEqual(json.loads(self.plik.read_text(encoding="utf-8"))["serwer"], self.u.serwer)
        self.assertEqual(oct(self.plik.stat().st_mode & 0o777), "0o644")

    def test_bez_sciezki_usluga_nie_dotyka_systemu_plikow(self) -> None:
        with mock.patch.object(plik_dostepu, "zapisz") as zapis:
            self.usluga(None)._zapisz_plik_dostepu_komputera()
        zapis.assert_not_called()

    def test_brak_katalogu_i_blad_zapisu_nie_zatrzymuja_uslugi(self) -> None:
        self.usluga(self.etc / "brak" / "danaco-official-access.json")._zapisz_plik_dostepu_komputera()
        self.etc.chmod(0o555)
        try:
            with mock.patch.object(dziennik, "blad_zrodla") as blad:
                self.usluga(self.plik)._zapisz_plik_dostepu_komputera()
            if os.geteuid() != 0:
                blad.assert_called_once()
                self.assertEqual(blad.call_args.args[0], "danaco-official-access-file")
        finally:
            self.etc.chmod(0o755)

    def _nakladka_rm(self, kod: int = 0) -> Path:
        """Próbna nakładka `rm`: zapisuje wywołanie do dziennika i (przy kodzie 0) przenosi plik do `kosz/` zamiast go kasować."""
        kosz = self.katalog / "kosz"
        kosz.mkdir(exist_ok=True)
        program = self.katalog / "rm-probny"
        program.write_text(f'#!/bin/sh\necho "$@" >> "{self.katalog}/wywolania-rm"\n[ {kod} -eq 0 ] && mv "$2" "{kosz}/"\nexit {kod}\n', encoding="utf-8")
        program.chmod(0o755)
        return program

    def test_start_uslugi_usuwa_dawny_plik_do_kosza_nakladka_rm(self) -> None:
        dawny = self.etc / plik_dostepu.NAZWA_DAWNEGO_PLIKU
        dawny.write_text("{}\n", encoding="utf-8")
        usluga = self.usluga(self.plik)
        usluga.ustawienia = ustawienia_probne(self.katalog, rm_kosz=str(self._nakladka_rm()))
        usluga._zapisz_plik_dostepu_komputera()
        self.assertFalse(dawny.exists())
        self.assertTrue((self.katalog / "kosz" / plik_dostepu.NAZWA_DAWNEGO_PLIKU).exists(), "dawny plik idzie do kosza, bez kopii .bak")
        self.assertEqual([p.name for p in self.etc.iterdir()], ["danaco-official-access.json"])
        usluga._zapisz_plik_dostepu_komputera()  # drugi start: nic do usunięcia

    def test_dawny_plik_zostaje_bez_nakladki_albo_gdy_nowego_pliku_nie_ma_i_przy_bledzie_nakladki(self) -> None:
        dawny = self.etc / plik_dostepu.NAZWA_DAWNEGO_PLIKU
        dawny.write_text("{}\n", encoding="utf-8")
        self.assertFalse(plik_dostepu.usun_dawny(self.plik, self._nakladka_rm()), "nowy plik jeszcze nie istnieje")
        plik_dostepu.zapisz(self.u, self.plik)
        self.assertFalse(plik_dostepu.usun_dawny(self.plik, None), "bez nakładki rm nic nie jest kasowane")
        with self.assertRaises(OSError):
            plik_dostepu.usun_dawny(self.plik, self._nakladka_rm(kod=1))
        self.assertTrue(dawny.exists())

    def test_ustawienia_domyslne_uslugi_nie_wskazuja_pliku(self) -> None:
        self.assertIsNone(self.usluga(None).plik_dostepu_komputera)


class TestPolecenia(PodstawaPliku):
    """Pomocnik uruchomiony jak w ssh_config: osobnym procesem, tylko z plikiem pochodnym; `settings.json` jest dla niego nieczytelne."""

    def uruchom(self, plik: Path, *dodatkowe_env: tuple[str, str]) -> subprocess.CompletedProcess:
        srodowisko = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(APLIKACJA), **dict(dodatkowe_env)}
        return subprocess.run(["/usr/bin/python3", "-s", "-m", "danaco_diagnostic", "--ustawienia", str(plik), "danaco-official-access", "komputer", "22"],
                              capture_output=True, text=True, timeout=60, check=False, env=srodowisko, cwd=self.katalog)

    def test_pomocnik_ufa_tylko_plikowi_roota_albo_konta_uslugi(self) -> None:
        """Plik założony przez zwykłe konto testu (nie root, nie konto usługi) nie przechodzi kontroli właściciela; pomocnik kończy się kodem błędu ustawień."""
        plik_dostepu.zapisz(self.u, self.plik)
        self.plik.chmod(0o644)
        wynik = self.uruchom(self.plik)
        if os.geteuid() == 0:
            self.assertEqual(wynik.returncode, 1, wynik.stderr)
            self.assertIn("odmowa połączenia z komputerem", wynik.stderr)
        else:
            self.assertEqual(wynik.returncode, 78, wynik.stderr)
            self.assertIn("nie należy do roota", wynik.stderr)

    def test_pomocnik_odmawia_pliku_o_zlych_prawach(self) -> None:
        self.plik.write_text(plik_dostepu.tresc(self.u), encoding="utf-8")
        self.plik.chmod(0o666)
        wynik = self.uruchom(self.plik)
        self.assertEqual(wynik.returncode, 78, wynik.stderr)
        self.assertIn("pomocnik mu nie ufa", wynik.stderr)

    def test_ustawienia_z_pliku_pochodnego_wystarczaja_do_kontroli_dostepu_do_komputera(self) -> None:
        """Model dostępów i rejestr pc-access.tsv leżą w korzeniu danaco-config z pliku pochodnego; bez modelu jest odmowa z powodem, a z modelem kontrola działa."""
        from danaco_diagnostic import accesses_actions
        from danaco_diagnostic.authentication import BladAkcji

        u = self.zapisz_i_wczytaj()
        self.assertEqual(accesses.sciezka_modelu(u), self.u.danaco_config.korzen / accesses.PLIK_MODELU)
        with self.assertRaises(BladAkcji) as blad:
            accesses_actions.dostep_do_komputera(u, "danaco-nexus-agent")
        self.assertEqual(blad.exception.kod, "dostepy-niedostepne")
        model = self.u.danaco_config.korzen / accesses.PLIK_MODELU
        model.parent.mkdir(parents=True)
        model.write_text((KATALOG_KONFIGURACJI / "access.json").read_text(encoding="utf-8"), encoding="utf-8")
        mozna, powod, polaczenie = accesses_actions.dostep_do_komputera(u, "danaco-nexus-agent")
        self.assertFalse(mozna)
        self.assertIn("nie ma dostępu do komputera", powod)
        self.assertEqual(polaczenie.cel_klucza, "danaco-official-pc")

    def test_pomocnik_nie_ma_dostepu_do_settings_json_w_katalogu_sekretow(self) -> None:
        """Ścieżka domyślna dla `danaco-official-access` to plik pochodny, nie `settings.json` (root 0600)."""
        from danaco_diagnostic.__main__ import zbuduj_parser

        self.assertEqual(plik_dostepu.SCIEZKA_DOSTEPU_KOMPUTERA, Path("/") / socket.gethostname().split(".")[0] / "danaco-services/danaco-diagnostic/config/danaco-official-access.json")
        self.assertIsNone(zbuduj_parser().parse_args(["danaco-official-access", "h", "22"]).ustawienia)

    def test_model_startowy_wskazuje_plik_pochodny_dla_pomocnika(self) -> None:
        model = accesses.z_danych(json.loads((KATALOG_KONFIGURACJI / "access.json").read_text(encoding="utf-8")))
        self.assertEqual(model.asystent.polaczenie_komputera.ustawienia_pomocnika, str(plik_dostepu.SCIEZKA_DOSTEPU_KOMPUTERA))

    def test_model_startowy_nie_ma_dawnej_nazwy_pliku_ustawien(self) -> None:
        tekst = (KATALOG_KONFIGURACJI / "access.json").read_text(encoding="utf-8")
        self.assertNotIn("ustawienia.json", tekst)
        self.assertIn("danaco-server-config/diagnostic/{katalog}/settings.json", tekst)


if __name__ == "__main__":
    unittest.main()
