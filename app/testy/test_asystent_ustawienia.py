"""Ustawienia asystenta: zapis, odczyt, walidacja i uszkodzony plik, lista i usuwanie rozmów z sesją Code CLI i załącznikami, instrukcja z historią wersji."""

import json
import os
import threading
import time
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import asystent, asystent_ustawienia
from danaco_diagnostic.asystent import przygotuj_zapytanie
from danaco_diagnostic.asystent_ustawienia import (
    DOMYSLNE, MAKS_INSTRUKCJI_ZNAKOW, MAKS_WERSJI_INSTRUKCJI, PLIK_USTAWIEN, ZNACZNIK_GRANICY, Instrukcja, PlikUstawien, sprawdz_instrukcje,
)
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import sesja_cli, wznowienie, zapisz_mock_code_cli
from .test_asystent import KONTO_ASYSTENTA, TAJNE_PYTANIE, PodstawaAsystenta, ProcesProbny, tekst_delta, wiersz

POPRAWNA_INSTRUKCJA = "Mów krótko.\n" + ZNACZNIK_GRANICY + "\nKonto {konto}. {serwery}\nStan: {plik_stanu}\n{lista_napraw}\n"


class PodstawaUstawien(PodstawaAsystenta):
    def setUp(self) -> None:
        super().setUp()
        dziennik = asystent.dziennik
        zalozenie = mock.patch.object(asystent_ustawienia, "dziennik", dziennik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def dane(self) -> Path:
        return self.u.katalog_danych_asystenta

    def plik_ustawien(self) -> Path:
        return self.dane() / PLIK_USTAWIEN

    def ostrzezenia(self) -> str:
        return "\n".join(t for _, t in self.wpisy)

    def zaloz_sesje_cli(self, sesja: str) -> list[Path]:
        """Pliki sesji Code CLI w takim układzie, jaki zostawia Code CLI 2.1 w katalogu konfiguracji asystenta."""
        konfiguracja = self.dane() / "konfiguracja"
        pliki = [konfiguracja / "projects" / "asystent" / f"{sesja}.jsonl", konfiguracja / "projects" / "asystent" / sesja / "tool-results" / "a.txt",
                 konfiguracja / "session-env" / sesja / "x"]
        for plik in pliki:
            plik.parent.mkdir(parents=True, exist_ok=True)
            plik.write_text("niezamaskowany wynik polecenia", encoding="utf-8")
        return pliki


class TestPlikuUstawien(PodstawaUstawien):
    def test_bez_pliku_wartosci_domyslne_jak_przed_oknem_ustawien(self) -> None:
        wl = self.asystent.ustawienia_wlasciciela()
        self.assertEqual(wl, DOMYSLNE)
        self.assertEqual((wl.retencja_dni, wl.maks_rozmow, wl.pamiec_modelu_dni, wl.tempo, wl.wypelniacz, wl.koniec_po_ciszy_min), (30, 8, 30, 1.0, True, 0))
        self.assertFalse(self.plik_ustawien().exists())

    def test_zapis_czesciowy_atomowy_tylko_dla_roota_i_odczyt_od_razu(self) -> None:
        nowe, roznice = self.asystent.zmien_ustawienia({"tempo": 1.25, "czytaj_odpowiedzi": True})
        self.assertEqual((nowe.tempo, nowe.czytaj_odpowiedzi, nowe.retencja_dni), (1.25, True, 30))
        self.assertEqual(roznice, {"tempo": 1.25, "czytaj_odpowiedzi": True})
        self.assertEqual(self.plik_ustawien().stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.plik_ustawien().read_text(encoding="utf-8"))["tempo"], 1.25)
        self.assertEqual([p.name for p in self.dane().iterdir() if p.name.startswith(".")], [])
        self.assertEqual(self.asystent.ustawienia_wlasciciela().tempo, 1.25)
        _, roznice = self.asystent.zmien_ustawienia({"tempo": 1.25, "wypelniacz": False})
        self.assertEqual(roznice, {"wypelniacz": False})
        self.assertEqual(self.nowy_asystent().ustawienia_wlasciciela().czytaj_odpowiedzi, True)

    def test_walidacja_zakresow_i_typow(self) -> None:
        zle = [{"retencja_dni": 0}, {"retencja_dni": 366}, {"retencja_dni": 3.5}, {"retencja_dni": True}, {"maks_rozmow": 51}, {"pamiec_modelu_dni": 0},
               {"tempo": 0.7}, {"tempo": 1.55}, {"tempo": "1.0"}, {"tempo": True}, {"koniec_po_ciszy_min": -1}, {"koniec_po_ciszy_min": 121},
               {"pamietaj_rozmowy": "tak"}, {"glos": "../etc/passwd"}, {"glos": 5}, {"nieznane": 1}, {}, []]
        for zmiany in zle:
            with self.subTest(zmiany=zmiany), self.assertRaises(BladAkcji) as blad:
                self.asystent.zmien_ustawienia(zmiany)
            self.assertEqual(blad.exception.kod, "zle-zadanie")
        self.assertFalse(self.plik_ustawien().exists())
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.zmien_ustawienia({"tempo": 2.0})
        self.assertEqual(blad.exception.komunikat, "Tempo mowy: wybierz wartość od 0,75 do 1,50.")
        for zmiany in ({"retencja_dni": 1}, {"retencja_dni": 365}, {"tempo": 0.75}, {"tempo": 1.5}, {"glos": ""}, {"glos": "lokalny:pl_PL-gosia-medium"}, {"koniec_po_ciszy_min": 0}):
            with self.subTest(zmiany=zmiany):
                self.asystent.zmien_ustawienia(zmiany)

    def test_uszkodzony_plik_daje_wartosci_domyslne_i_ostrzezenie(self) -> None:
        self.dane().mkdir(parents=True, exist_ok=True)
        for zawartosc in ("{nie json", "[1, 2]", "\x00\x01"):
            with self.subTest(zawartosc=zawartosc):
                self.plik_ustawien().write_text(zawartosc, encoding="utf-8")
                os.utime(self.plik_ustawien(), ns=(time.time_ns(), time.time_ns()))
                self.assertEqual(PlikUstawien(self.dane).wczytaj(), DOMYSLNE)
        self.assertIn("plik ustawień", self.ostrzezenia())

    def test_pole_poza_zakresem_w_pliku_traci_tylko_to_pole(self) -> None:
        self.dane().mkdir(parents=True, exist_ok=True)
        self.plik_ustawien().write_text(json.dumps({"tempo": 9, "retencja_dni": 7, "obce": 1}), encoding="utf-8")
        wl = PlikUstawien(self.dane).wczytaj()
        self.assertEqual((wl.tempo, wl.retencja_dni), (1.0, 7))
        self.assertIn("pole tempo ma niepoprawną wartość", self.ostrzezenia())
        self.assertIn("pole obce", self.ostrzezenia())
        self.asystent.zmien_ustawienia({"maks_rozmow": 3})
        self.assertEqual(json.loads(self.plik_ustawien().read_text(encoding="utf-8")), {**DOMYSLNE.slownik(), "retencja_dni": 7, "maks_rozmow": 3})

    def test_zmiana_pliku_na_dysku_dziala_od_nastepnego_odczytu(self) -> None:
        self.asystent.zmien_ustawienia({"tempo": 1.1})
        self.assertEqual(self.asystent.ustawienia_wlasciciela().tempo, 1.1)
        self.plik_ustawien().write_text(json.dumps({"tempo": 0.9, "wypelniacz": False}), encoding="utf-8")
        os.utime(self.plik_ustawien(), ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
        self.assertEqual((self.asystent.ustawienia_wlasciciela().tempo, self.asystent.ustawienia_wlasciciela().wypelniacz), (0.9, False))

    def test_stan_i_widok_ustawien_dla_strony(self) -> None:
        self.asystent.zmien_ustawienia({"koniec_po_ciszy_min": 5})
        self.assertEqual(self.asystent.widok_stanu()["ustawienia"]["koniec_po_ciszy_min"], 5)
        widok = self.asystent.widok_ustawien()
        self.assertEqual(widok["zakresy"]["tempo"], {"min": 0.75, "max": 1.5, "krok": 0.05})
        self.assertEqual(widok["zakresy"]["maks_rozmow"], {"min": 1, "max": 50})
        self.assertEqual(widok["model"], {"miejsce": "danaco-official/asystent", "model": "claude-opus-5-5", "wysilek": "medium", "limit_czasu_s": 900, "maks_krokow": 40, "konto": KONTO_ASYSTENTA, "pamiec_dni": 30})
        self.assertEqual(widok["domyslne"], DOMYSLNE.slownik())
        self.assertEqual(self.asystent.widok_stanu()["model"], "claude-opus-5-5")

    def test_widok_ustawien_bez_miejsca_pokazuje_przyczyne(self) -> None:
        zapisz_mock_code_cli(self.mock_code_cli, None, kod=1, blad="danaco-code-cli: danaco-official/asystent: brak konfiguracji złożonej (danaco-code-cli render danaco-official/asystent)\n")
        widok = self.asystent.widok_ustawien()
        self.assertEqual((widok["model"]["miejsce"], widok["model"]["konto"]), ("danaco-official/asystent", KONTO_ASYSTENTA))
        self.assertIn("brak konfiguracji złożonej", widok["model"]["blad"])
        self.assertNotIn("model", widok["model"])
        self.assertIn("konfiguracja Code CLI niedostępna", self.ostrzezenia())


class TestGlosuZUstawien(PodstawaUstawien):
    def test_tempo_i_glos_z_ustawien_gdy_strona_ich_nie_podaje(self) -> None:
        self.google.dostepny_ = True
        self.asystent.zmien_ustawienia({"tempo": 1.3, "glos": "google:pl-PL-Chirp3-HD-Aoede"})
        self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(self.google.wywolania[-1][2:], ("google:pl-PL-Chirp3-HD-Aoede", 1.3))
        self.asystent.mowa.syntezuj("Dzień dobry.", "google:pl-PL-Chirp3-HD-Achernar", 0.8)
        self.assertEqual(self.google.wywolania[-1][2:], ("google:pl-PL-Chirp3-HD-Achernar", 0.8))
        self.assertEqual(self.asystent.mowa.konfiguracja()["glos_domyslny"], "google:pl-PL-Chirp3-HD-Aoede")

    def test_glos_spoza_listy_daje_glos_z_ustawien_uslugi(self) -> None:
        self.google.dostepny_ = True
        self.asystent.zmien_ustawienia({"glos": "google:pl-PL-Chirp3-HD-Nieznany"})
        self.assertEqual(self.asystent.mowa.konfiguracja()["glos_domyslny"], "google:pl-PL-Chirp3-HD-Achernar")

    def test_tempo_glosu_lokalnego_to_skala_dlugosci_piper(self) -> None:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = b"RIFF....WAVEdane"
        self.uruchamiacz.procesy = [proces]
        self.asystent.zmien_ustawienia({"tempo": 1.25})
        self.asystent.mowa.syntezuj("Dzień dobry.", "lokalny:glos")
        polecenie = self.uruchamiacz.polecenia[0]
        self.assertEqual(polecenie[polecenie.index("--length_scale") + 1], "0.800")


class TestPamieciModelu(PodstawaUstawien):
    def test_czas_pamieci_modelu_zapisuje_sie_w_ustawieniach_a_proces_dostaje_plik_miejsca_bez_zmian(self) -> None:
        self.asystent.zmien_ustawienia({"pamiec_modelu_dni": 3})
        self.assertEqual(self.asystent.ustawienia_wlasciciela().pamiec_modelu_dni, 3)
        self.zdarzenia()
        parametry = json.loads(self.uruchamiacz.uzyte[0].stdin.getvalue().split(b"\n")[0])
        plik = Path(parametry["argumenty"][parametry["argumenty"].index("--settings") + 1])
        self.assertEqual(plik, self.katalog_miejsca / "ustawienia.json")
        self.assertEqual(json.loads(plik.read_text(encoding="utf-8"))["cleanupPeriodDays"], 30)


class TestRozmowWUstawieniach(PodstawaUstawien):
    def test_lista_od_najnowszej_z_pierwszym_pytaniem_i_liczba_wiadomosci(self) -> None:
        pierwsza = self.zdarzenia("Jak działa Caddy?\n\nSprawdź " + "x" * 300)[0]["rozmowa"]
        self.zdarzenia("drugie", rozmowa=pierwsza)
        druga = self.zdarzenia("Co z dyskami?")[0]["rozmowa"]
        lista = self.asystent.lista_rozmow()
        self.assertEqual([r["id"] for r in lista], [druga, pierwsza])
        self.assertEqual((lista[1]["wiadomosci"], lista[1]["aktywna"]), (4, False))
        self.assertTrue(lista[1]["pierwsze_pytanie"].startswith("Jak działa Caddy? Sprawdź x"))
        self.assertEqual(len(lista[1]["pierwsze_pytanie"]), 140)
        self.assertEqual(lista[0]["pierwsze_pytanie"], "Co z dyskami?")

    def test_usuniecie_pojedynczej_usuwa_historie_sesje_cli_i_zalaczniki(self) -> None:
        zostaje = self.zdarzenia("zostaje")[0]["rozmowa"]
        usuwana = self.asystent.dodaj_zalacznik(None, "a.log", b"x")["rozmowa"]
        self.zdarzenia(TAJNE_PYTANIE, rozmowa=usuwana)
        sesja = self.asystent.rozmowa(usuwana)["sesja"]
        sesja_zostaje = self.asystent.rozmowa(zostaje)["sesja"]
        pliki = self.zaloz_sesje_cli(sesja)
        pliki_zostaja = self.zaloz_sesje_cli(sesja_zostaje)
        self.asystent.usun_rozmowe(usuwana)
        self.assertIsNone(self.asystent.historia(usuwana))
        self.assertIsNone(self.nowy_asystent().historia(usuwana))
        self.assertNotIn(TAJNE_PYTANIE, (self.dane() / "rozmowy.json").read_text(encoding="utf-8"))
        self.assertEqual([p for p in pliki if p.exists()], [])
        self.assertFalse((self.dane() / "konfiguracja" / "projects" / "asystent" / sesja).exists())
        self.assertFalse((self.katalog / "asystent" / "zalaczniki" / usuwana).exists())
        self.assertTrue(all(p.exists() for p in pliki_zostaja))
        self.assertEqual([r["id"] for r in self.asystent.lista_rozmow()], [zostaje])
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.usun_rozmowe(usuwana)
        self.assertEqual(blad.exception.kod, "rozmowa-nieznana")

    def test_rozmowy_w_trakcie_odpowiedzi_nie_da_sie_usunac(self) -> None:
        blokada = threading.Event()
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zaczynam")], blokuj=blokada)]
        przebieg = self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "długie"}))
        strumien = przebieg.zdarzenia()
        for zdarzenie in strumien:
            if zdarzenie["typ"] == "tekst":
                break
        sesja = self.asystent.rozmowa(przebieg.rozmowa)["sesja"]
        pliki = self.zaloz_sesje_cli(sesja)
        self.assertTrue(self.asystent.lista_rozmow()[0]["aktywna"])
        for dzialanie in (lambda: self.asystent.usun_rozmowe(przebieg.rozmowa), self.asystent.usun_wszystkie_rozmowy):
            with self.assertRaises(BladAkcji) as blad:
                dzialanie()
            self.assertEqual(blad.exception.kod, "rozmowa-trwa")
        self.assertTrue(all(p.exists() for p in pliki))
        strumien.close()
        self.asystent.usun_rozmowe(przebieg.rozmowa)
        self.assertEqual([p for p in pliki if p.exists()], [])
        self.assertEqual(self.asystent.lista_rozmow(), [])

    def test_pytanie_do_usunietej_rozmowy_zaczyna_nowa_z_nowa_sesja(self) -> None:
        rozmowa = self.zdarzenia()[0]["rozmowa"]
        sesja = self.asystent.rozmowa(rozmowa)["sesja"]
        self.asystent.usun_rozmowe(rozmowa)
        nowa = self.zdarzenia("dalej", rozmowa=rozmowa)[0]["rozmowa"]
        self.assertNotEqual(nowa, rozmowa)
        parametry = json.loads(self.uruchamiacz.uzyte[-1].stdin.getvalue().split(b"\n")[0])
        self.assertNotEqual(sesja_cli(parametry), sesja)
        self.assertFalse(wznowienie(parametry))

    def test_usuniecie_wszystkich_usuwa_tez_sesje_rozmow_zapomnianych_wczesniej(self) -> None:
        rozmowy = [self.zdarzenia(f"pytanie {i}")[0]["rozmowa"] for i in range(3)]
        pliki = [p for r in rozmowy for p in self.zaloz_sesje_cli(self.asystent.rozmowa(r)["sesja"])]
        osierocona = self.zaloz_sesje_cli("11111111-2222-4333-8444-555555555555")
        obcy = self.dane() / "konfiguracja" / "projects" / "asystent" / "notatka.txt"
        obcy.write_text("x", encoding="utf-8")
        self.assertEqual(self.asystent.usun_wszystkie_rozmowy(), 3)
        self.assertEqual(self.asystent.lista_rozmow(), [])
        self.assertEqual(json.loads((self.dane() / "rozmowy.json").read_text(encoding="utf-8")), {"rozmowy": []})
        self.assertEqual([p for p in pliki + osierocona if p.exists()], [])
        self.assertTrue(obcy.exists())

    def test_usuniecie_wszystkich_nie_rusza_sesji_rozmowy_zalozonej_w_trakcie(self) -> None:
        stara = self.zaloz_sesje_cli("11111111-2222-4333-8444-555555555555")
        nowa_sesja = "66666666-7777-4888-9999-000000000000"
        nowa = self.zaloz_sesje_cli(nowa_sesja)
        oryginal = asystent.usun_sesje_cli

        # Między wyczyszczeniem mapy a przeglądem katalogu właściciel zadaje nowe pytanie: rozmowa z sesją `nowa_sesja` jest już w mapie.
        def usun_i_zadaj_pytanie(konfiguracja, sesja, **opcje):
            if not self.asystent._rozmowy:
                self.asystent._rozmowy["0123456789abcdef"] = {"sesja": nowa_sesja, "rozpoczeta": True, "zmieniona": 0.0, "wiadomosci": []}
            return oryginal(konfiguracja, sesja, **opcje)

        with mock.patch.object(asystent, "usun_sesje_cli", usun_i_zadaj_pytanie):
            self.asystent.usun_wszystkie_rozmowy()
        self.assertEqual([p for p in stara if p.exists()], [])
        self.assertTrue(all(p.exists() for p in nowa))

    def test_dowiazanie_w_katalogu_sesji_nie_prowadzi_usuwania_poza_konfiguracje(self) -> None:
        rozmowa = self.zdarzenia()[0]["rozmowa"]
        sesja = self.asystent.rozmowa(rozmowa)["sesja"]
        poza = self.katalog / "poza"
        (poza / sesja).mkdir(parents=True)
        (poza / sesja / "wazny.txt").write_text("x", encoding="utf-8")
        cel_pliku = self.katalog / "wazny.jsonl"
        cel_pliku.write_text("x", encoding="utf-8")
        konfiguracja = self.dane() / "konfiguracja"
        (konfiguracja / "projects").mkdir(parents=True, exist_ok=True)
        (konfiguracja / "projects" / "asystent").symlink_to(poza)
        (konfiguracja / "file-history").symlink_to(poza)
        (konfiguracja / "session-env").mkdir()
        (konfiguracja / "session-env" / sesja).symlink_to(cel_pliku)
        self.asystent.usun_rozmowe(rozmowa)
        self.assertTrue((poza / sesja / "wazny.txt").exists())
        self.assertTrue(cel_pliku.exists())
        self.assertFalse(os.path.lexists(konfiguracja / "session-env" / sesja))
        self.assertIn("w ścieżce jest dowiązanie", self.ostrzezenia())

    def test_krotsza_retencja_i_mniejszy_limit_dzialaja_od_razu_z_sesjami(self) -> None:
        rozmowy = [self.zdarzenia(f"pytanie {i}")[0]["rozmowa"] for i in range(4)]
        sesje = {r: self.asystent.rozmowa(r)["sesja"] for r in rozmowy}
        pliki = {r: self.zaloz_sesje_cli(s) for r, s in sesje.items()}
        self.asystent.zmien_ustawienia({"maks_rozmow": 2})
        self.assertEqual([r["id"] for r in self.asystent.lista_rozmow()], rozmowy[:1:-1])
        self.assertFalse(any(p.exists() for r in rozmowy[:2] for p in pliki[r]))
        self.assertTrue(all(p.exists() for r in rozmowy[2:] for p in pliki[r]))
        self.zegar[0] += 2 * 86400
        self.zdarzenia("świeże", rozmowa=rozmowy[3])
        self.asystent.zmien_ustawienia({"retencja_dni": 1})
        self.assertEqual([r["id"] for r in self.asystent.lista_rozmow()], [rozmowy[3]])
        self.assertFalse(any(p.exists() for p in pliki[rozmowy[2]]))
        self.assertIsNone(self.asystent.historia(rozmowy[2]))

    def test_limit_nie_zapomina_rozmowy_w_trakcie_odpowiedzi(self) -> None:
        self.asystent.zmien_ustawienia({"maks_rozmow": 1})
        blokada = threading.Event()
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zaczynam")], blokuj=blokada)]
        przebieg = self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "długie"}))
        strumien = przebieg.zdarzenia()
        for zdarzenie in strumien:
            if zdarzenie["typ"] == "tekst":
                break
        zalacznik = self.asystent.dodaj_zalacznik(None, "a.log", b"x")["rozmowa"]
        self.assertEqual({r["id"] for r in self.asystent.lista_rozmow()}, {przebieg.rozmowa, zalacznik})
        strumien.close()
        self.assertEqual([w["rola"] for w in self.asystent.historia(przebieg.rozmowa) or []], ["uzytkownik", "asystent"])


class TestWalidacjiInstrukcji(PodstawaUstawien):
    def test_poprawna_instrukcja_ma_ujednolicone_konce_wierszy(self) -> None:
        self.assertEqual(sprawdz_instrukcje(POPRAWNA_INSTRUKCJA.replace("\n", "\r\n") + "\r\n\r\n"), POPRAWNA_INSTRUKCJA)

    def test_odmowy_z_lista_brakow(self) -> None:
        przypadki = {
            "pusta": ("  \n", "nie może być pusta"),
            "bez granicy": (POPRAWNA_INSTRUKCJA.replace(ZNACZNIK_GRANICY, ""), "dokładnie jeden znacznik"),
            "dwie granice": (POPRAWNA_INSTRUKCJA + ZNACZNIK_GRANICY, "(jest 2)"),
            "bez części stałej": (POPRAWNA_INSTRUKCJA.replace("Mów krótko.\n", ""), "treść przed znacznikiem"),
            "bez pól": (POPRAWNA_INSTRUKCJA.replace("{konto}", KONTO_ASYSTENTA).replace("{lista_napraw}", ""), "brakuje pól: {konto}, {lista_napraw}"),
            "za długa": (POPRAWNA_INSTRUKCJA + "x" * MAKS_INSTRUKCJI_ZNAKOW, "jest za długa"),
            "znak sterujący": (POPRAWNA_INSTRUKCJA + "\x00", "znaki sterujące"),
        }
        for nazwa, (tekst, fragment) in przypadki.items():
            with self.subTest(nazwa), self.assertRaises(BladAkcji) as blad:
                sprawdz_instrukcje(tekst)
            self.assertEqual(blad.exception.kod, "instrukcja-niepoprawna")
            self.assertIn(fragment, blad.exception.komunikat)
        with self.assertRaises(BladAkcji) as blad:
            sprawdz_instrukcje(5)
        self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_instrukcja_domyslna_przechodzi_walidacje(self) -> None:
        # Walidacja nie zmienia instrukcji z programu: wynik to dokładnie treść `app/asystent/instrukcja.txt` zakończona jednym znakiem nowego wiersza.
        plik = Path(__file__).resolve().parents[1] / "asystent" / "instrukcja.txt"
        wynik = sprawdz_instrukcje(asystent.INSTRUKCJA_DOMYSLNA.read_text(encoding="utf-8"))
        self.assertTrue(wynik.endswith("\n"))
        self.assertFalse(wynik.endswith("\n\n"))
        self.assertEqual(wynik, plik.read_text(encoding="utf-8"))
        self.assertEqual(asystent.INSTRUKCJA_DOMYSLNA, plik)


class TestHistoriiInstrukcji(PodstawaUstawien):
    def instrukcja(self) -> Instrukcja:
        return self.asystent.instrukcja_wlasciciela

    def test_bez_pliku_obowiazuje_domyslna(self) -> None:
        odczyt = self.instrukcja().odczyt()
        self.assertTrue(odczyt["domyslna"])
        self.assertEqual((odczyt["wersje"], odczyt["zmieniona"], odczyt["limit_znakow"]), ([], None, MAKS_INSTRUKCJI_ZNAKOW))
        self.assertEqual(odczyt["pola"], ["{konto}", "{serwery}", "{plik_stanu}", "{lista_napraw}"])

    def test_zapis_dziala_od_nastepnego_pytania_a_poprzednia_trafia_do_historii(self) -> None:
        domyslna = self.instrukcja().obecna()
        odczyt, zmiana = self.instrukcja().zapisz(POPRAWNA_INSTRUKCJA, self.instrukcja().odczyt()["wersja"])
        self.assertEqual((odczyt["tekst"], odczyt["domyslna"], zmiana["znakow"]), (POPRAWNA_INSTRUKCJA, False, len(POPRAWNA_INSTRUKCJA)))
        self.assertNotIn("tekst", zmiana)
        plik = self.dane() / "instrukcja.txt"
        self.assertEqual(plik.stat().st_mode & 0o777, 0o644)
        self.assertEqual(len(odczyt["wersje"]), 1)
        self.assertTrue(odczyt["wersje"][0]["domyslna"])
        self.assertEqual(self.instrukcja().tekst_wersji(odczyt["wersje"][0]["id"]), domyslna)
        self.assertEqual((self.dane() / "instrukcja-wersje").stat().st_mode & 0o777, 0o700)
        self.zdarzenia()
        self.assertTrue((self.katalog / "asystent" / "instrukcja.txt").read_text(encoding="utf-8").startswith("Mów krótko.\n" + ZNACZNIK_GRANICY + "\nKonto " + KONTO_ASYSTENTA + "."))

    def test_zapis_starej_wersji_jest_odrzucony(self) -> None:
        stara = self.instrukcja().odczyt()["wersja"]
        self.instrukcja().zapisz(POPRAWNA_INSTRUKCJA, stara)
        with self.assertRaises(BladAkcji) as blad:
            self.instrukcja().zapisz(POPRAWNA_INSTRUKCJA.replace("krótko", "długo"), stara)
        self.assertEqual(blad.exception.kod, "instrukcja-zmieniona")
        self.assertEqual(self.instrukcja().obecna(), POPRAWNA_INSTRUKCJA)

    def test_niepoprawna_instrukcja_nie_zmienia_pliku_ani_historii(self) -> None:
        with self.assertRaises(BladAkcji):
            self.instrukcja().zapisz("Bez znacznika", self.instrukcja().odczyt()["wersja"])
        self.assertFalse((self.dane() / "instrukcja.txt").exists())
        self.assertEqual(self.instrukcja().odczyt()["wersje"], [])

    def test_najwyzej_20_wersji_i_przywrocenie_dowolnej_oraz_domyslnej(self) -> None:
        for numer in range(MAKS_WERSJI_INSTRUKCJI + 3):
            self.zegar[0] += 60
            self.instrukcja().zapisz(POPRAWNA_INSTRUKCJA.replace("krótko", f"krótko {numer}"), self.instrukcja().odczyt()["wersja"])
            czas = 1_700_000_000 + numer * 60
            os.utime(self.dane() / "instrukcja.txt", (czas, czas))
        wersje = self.instrukcja().odczyt()["wersje"]
        self.assertEqual(len(wersje), MAKS_WERSJI_INSTRUKCJI)
        self.assertEqual(wersje, sorted(wersje, key=lambda w: w["id"], reverse=True))
        najstarsza = self.instrukcja().tekst_wersji(wersje[-1]["id"])
        self.assertIn("krótko 2.", najstarsza)
        self.instrukcja().zapisz(najstarsza, self.instrukcja().odczyt()["wersja"])
        self.assertEqual(self.instrukcja().obecna(), najstarsza)
        domyslna = self.instrukcja().tekst_wersji("domyslna")
        odczyt, _ = self.instrukcja().zapisz(domyslna, self.instrukcja().odczyt()["wersja"])
        self.assertTrue(odczyt["domyslna"])
        self.assertEqual(len(odczyt["wersje"]), MAKS_WERSJI_INSTRUKCJI)

    def test_zly_identyfikator_wersji_i_dowiazanie_w_historii(self) -> None:
        for identyfikator in ("../instrukcja", "20261010T120000000000Z-abc", "", "domyslna/../x"):
            with self.subTest(identyfikator), self.assertRaises(BladAkcji) as blad:
                self.instrukcja().tekst_wersji(identyfikator)
            self.assertEqual(blad.exception.kod, "zle-zadanie")
        katalog = self.dane() / "instrukcja-wersje"
        katalog.mkdir(parents=True)
        cel = self.katalog / "tajne.txt"
        cel.write_text("tajne", encoding="utf-8")
        (katalog / "20261010T120000000000Z-0123456789ab.txt").symlink_to(cel)
        self.assertEqual(self.instrukcja().odczyt()["wersje"], [])
        with self.assertRaises(BladAkcji) as blad:
            self.instrukcja().tekst_wersji("20261010T120000000000Z-0123456789ab")
        self.assertEqual(blad.exception.kod, "wersja-nieznana")

    def test_plik_zmieniony_na_dysku_jest_widoczny_i_pusty_daje_domyslna(self) -> None:
        plik = self.dane() / "instrukcja.txt"
        plik.parent.mkdir(parents=True)
        plik.write_text(POPRAWNA_INSTRUKCJA, encoding="utf-8")
        self.assertEqual(self.instrukcja().odczyt()["tekst"], POPRAWNA_INSTRUKCJA)
        plik.write_text(" \n", encoding="utf-8")
        self.assertTrue(self.instrukcja().odczyt()["domyslna"])

    def zapisz_rownolegle(self, teksty: list[str]) -> list[Any]:
        wersja = self.instrukcja().odczyt()["wersja"]
        wyniki: list[Any] = []

        def zapisz(tekst: str) -> None:
            try:
                wyniki.append(self.instrukcja().zapisz(tekst, wersja)[0]["wersja"])
            except BladAkcji as blad:
                wyniki.append(blad.kod)
        watki = [threading.Thread(target=zapisz, args=(t,)) for t in teksty]
        for watek in watki:
            watek.start()
        for watek in watki:
            watek.join()
        return wyniki

    def test_dwa_rownoczesne_zapisy_tej_samej_wersji_przechodzi_jeden(self) -> None:
        wyniki = self.zapisz_rownolegle([POPRAWNA_INSTRUKCJA, POPRAWNA_INSTRUKCJA.replace("krótko", "inaczej")])
        self.assertEqual(sorted(w == "instrukcja-zmieniona" for w in wyniki), [False, True])
