# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Terminal w przeglądarce: prawdziwe PTY z powłoką próbną, limity, wznawianie wyjścia, nadzór sesji, bezczynności i rozłączenia."""

import base64
import os
import re
import threading
import time
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import terminal
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.terminal import Terminale
from danaco_diagnostic.authentication import BladAkcji

from .base import LIMIT_AWARYJNY_S, FalszywyZegar, PrzypadekZKatalogiem, czekaj_az, model_dostepow_probny, ustawienia_probne
from .test_authentication import PodstawaUwierzytelniania, zaloguj

POWLOKA = ["/bin/sh"]
# Czekanie za zablokowanym wejściem trwałoby co najmniej `LIMIT_ZAPISU_S`, więc operacje, które nie mogą czekać, muszą się zmieścić
# wyraźnie poniżej niego; wywołania, które czekają do limitu, dostają zapas na opóźnienia planisty przy obciążonym serwerze.
PROG_BEZ_CZEKANIA_S = terminal.LIMIT_ZAPISU_S * 0.7
ZAPAS_OBCIAZENIA_S = 10.0


class Zbieracz:
    """Czyta strumień terminala w osobnym wątku, tak jak robi to połączenie ze stroną."""

    def __init__(self, strumien: Any) -> None:
        self.strumien = strumien
        self.zdarzenia: list[dict[str, Any]] = []
        self.dane = bytearray()
        self.zmiana = threading.Condition()
        self.watek = threading.Thread(target=self._czytaj, daemon=True)
        self.watek.start()

    def _czytaj(self) -> None:
        for zdarzenie in self.strumien:
            if zdarzenie is None:
                continue
            with self.zmiana:
                self.zdarzenia.append(zdarzenie)
                if zdarzenie["typ"] == "dane":
                    self.dane += base64.b64decode(zdarzenie["b"])
                self.zmiana.notify_all()

    def czekaj(self, warunek: Any, limit_s: float = LIMIT_AWARYJNY_S) -> bool:
        koniec = time.monotonic() + limit_s
        with self.zmiana:
            while not warunek(self):
                pozostalo = koniec - time.monotonic()
                if pozostalo <= 0:
                    return False
                self.zmiana.wait(pozostalo)
        return True

    def czekaj_na(self, bajty: bytes, limit_s: float = LIMIT_AWARYJNY_S) -> bool:
        return self.czekaj(lambda z: bajty in z.dane, limit_s)

    def czekaj_na_wynik(self, tekst: bytes, limit_s: float = LIMIT_AWARYJNY_S) -> bool:
        """Wynik polecenia w osobnym wierszu, a nie jego odbicie ze wpisanej linii (`echo <tekst>`)."""
        wzorzec = re.compile(rb"(?<!echo )" + re.escape(tekst) + rb"\r\n")
        return self.czekaj(lambda z: wzorzec.search(z.dane) is not None, limit_s)

    def typy(self) -> list[str]:
        return [z["typ"] for z in self.zdarzenia]


class PodstawaTerminala(PodstawaUwierzytelniania):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy: list[tuple[int, str]] = []
        zalozenie = mock.patch.object(terminal, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul))
        self.uw = self.uwierzytelnianie()
        self.zegar_terminali = FalszywyZegar(5000.0)
        self.polecenia: list[list[str]] = []
        self.terminale = Terminale(lambda: self.u, self.uw, self.zegar_terminali,
                                   polecenie=lambda serwer, identyfikator, katalog, konsola=None: (POWLOKA, "danaco-diagnostic-terminal-" + identyfikator),
                                   uruchom_polecenie=lambda argv, limit: (self.polecenia.append(argv) or (0, "")))
        self.addCleanup(self.terminale.zatrzymaj)
        self.sesja = zaloguj(self.uw)

    def otworz(self, sesja: str | None = None, kolumny: int = 100, wiersze: int = 30) -> str:
        return self.terminale.otworz("danaco-nexus", kolumny, wiersze, sesja or self.sesja, "10.0.0.1")["id"]

    def zbieraj(self, identyfikator: str, od: int = 0) -> Zbieracz:
        zbieracz = Zbieracz(self.terminale.strumien(identyfikator, self.sesja, od))
        self.addCleanup(zbieracz.strumien.close)
        return zbieracz

    def wpisz(self, identyfikator: str, tekst: str, polozenie: int) -> int:
        return self.terminale.wejscie(identyfikator, self.sesja, polozenie, tekst.encode("utf-8"))

    def kod(self, funkcja: Any, *argumenty: Any) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty)
        return kontekst.exception.kod

    def koniec(self, identyfikator: str) -> dict[str, Any]:
        p = self.terminale._przebiegi[identyfikator]
        with p.warunek:
            self.assertTrue(p.warunek.wait_for(lambda: p.koniec is not None, LIMIT_AWARYJNY_S), "terminal nie zakończył się na czas")
            wynik = dict(p.koniec or {})
        czekaj_az(lambda: p.zapisano_zamkniecie)
        return wynik

    def czekaj_na_polecenie(self, identyfikator: str, nazwa: str = "sleep") -> None:
        """Czeka, aż w sesji terminala działa proces `nazwa` (zamiast stałej pauzy po wpisaniu polecenia, która pod obciążeniem bywa za krótka)."""
        sesja_terminala = self.terminale._przebiegi[identyfikator].proces.pid

        def dziala() -> bool:
            for pid in terminal._procesy_sesji(sesja_terminala):
                try:
                    if Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip() == nazwa:
                        return True
                except OSError:
                    continue
            return False
        self.assertTrue(czekaj_az(dziala), f"polecenie {nazwa} nie uruchomiło się w terminalu")

    def proces_zyje(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True


class TestPracyTerminala(PodstawaTerminala):
    def test_polecenie_i_polskie_znaki_przechodza_przez_pty(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        przyjete = self.wpisz(identyfikator, "echo Zażółć gęślą jaźń\n", 0)
        self.assertEqual(przyjete, len("echo Zażółć gęślą jaźń\n".encode("utf-8")))
        self.assertTrue(zbieracz.czekaj_na_wynik("Zażółć gęślą jaźń".encode("utf-8")), bytes(zbieracz.dane))
        self.assertEqual(zbieracz.zdarzenia[0]["typ"], "start")

    def test_powtorzone_wejscie_nie_wpisuje_sie_drugi_raz(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        self.wpisz(identyfikator, "echo jeden-raz-$((40+2))\n", 0)
        self.assertEqual(self.wpisz(identyfikator, "echo jeden-raz-$((40+2))\n", 0), len(b"echo jeden-raz-$((40+2))\n"))
        self.wpisz(identyfikator, "echo koniec-znacznik\n", len(b"echo jeden-raz-$((40+2))\n"))
        self.assertTrue(zbieracz.czekaj_na_wynik(b"koniec-znacznik"))
        self.assertEqual(len(re.findall(rb"(?<!echo )jeden-raz-42\r\n", bytes(zbieracz.dane))), 1, bytes(zbieracz.dane))

    def test_luka_w_wejsciu_jest_odrzucona(self) -> None:
        identyfikator = self.otworz()
        self.assertEqual(self.kod(self.terminale.wejscie, identyfikator, self.sesja, 5, b"x"), "zle-zadanie")
        self.assertEqual(self.kod(self.terminale.wejscie, identyfikator, self.sesja, -1, b"x"), "zle-zadanie")
        self.assertEqual(self.kod(self.terminale.wejscie, identyfikator, self.sesja, 0, b"x" * (terminal.MAKS_WEJSCIE_B + 1)), "zle-zadanie")

    def test_zmiana_rozmiaru_dochodzi_do_powloki(self) -> None:
        identyfikator = self.otworz(kolumny=100, wiersze=30)
        zbieracz = self.zbieraj(identyfikator)
        przyjete = self.wpisz(identyfikator, "stty size\n", 0)
        self.assertTrue(zbieracz.czekaj_na_wynik(b"30 100"), bytes(zbieracz.dane))
        self.terminale.rozmiar(identyfikator, self.sesja, 132, 41)
        self.wpisz(identyfikator, "stty size\n", przyjete)
        self.assertTrue(zbieracz.czekaj_na_wynik(b"41 132"), bytes(zbieracz.dane))
        self.assertEqual(self.kod(self.terminale.rozmiar, identyfikator, self.sesja, 10, 30), "zle-zadanie")
        self.assertEqual(self.kod(self.terminale.rozmiar, identyfikator, self.sesja, 100, 500), "zle-zadanie")
        self.assertEqual(self.kod(self.terminale.rozmiar, identyfikator, self.sesja, "100", 30), "zle-zadanie")

    def test_ctrl_c_przerywa_dzialajace_polecenie(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        przyjete = self.wpisz(identyfikator, "sleep 300\n", 0)
        self.czekaj_na_polecenie(identyfikator)
        przyjete = self.wpisz(identyfikator, "\x03", przyjete)
        self.wpisz(identyfikator, "echo po-przerwaniu\n", przyjete)
        self.assertTrue(zbieracz.czekaj_na_wynik(b"po-przerwaniu"), bytes(zbieracz.dane))

    def test_wyjscie_powloki_konczy_terminal_z_kodem(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        self.wpisz(identyfikator, "exit 3\n", 0)
        self.assertTrue(zbieracz.czekaj(lambda z: "koniec" in z.typy()))
        koniec = zbieracz.zdarzenia[-1]
        self.assertEqual((koniec["powod"], koniec["kod"]), ("zakonczony", 3))
        self.assertIn("kod 3", koniec["komunikat"])
        self.assertEqual(self.kod(self.terminale.wejscie, identyfikator, self.sesja, 0, b"x"), "terminal-zamkniety")


class TestZablokowanegoOdbiorcy(PodstawaTerminala):
    def test_ponowienia_nie_wieszaja_watkow_i_nie_wpisuja_bajtow_drugi_raz(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        polecenie = "stty raw -echo; echo gotowy-1; sleep 8; timeout --foreground 3 cat | wc -c; echo gotowy-2\n"
        przyjete = self.wpisz(identyfikator, polecenie, 0)
        self.assertTrue(zbieracz.czekaj_na(b"gotowy-1\n"))
        dlugosc_polecenia = przyjete
        ladunek = b"x" * terminal.MAKS_WEJSCIE_B
        watki_przed = threading.active_count()
        czasy = []
        polozenie = dlugosc_polecenia
        zablokowano = False
        for _ in range(12):
            poczatek = time.monotonic()
            try:
                przyjete = self.terminale.wejscie(identyfikator, self.sesja, polozenie, ladunek)
            except BladAkcji as blad:
                self.assertEqual(blad.kod, "terminal-zajety")
                przyjete = blad.dodatkowe["przyjete"]
            czasy.append(time.monotonic() - poczatek)
            if przyjete < polozenie + len(ladunek):
                zablokowano = True
                break
            polozenie = przyjete
        self.assertTrue(zablokowano, "PTY bez czytelnika musi w końcu przestać przyjmować bajty")
        for _ in range(3):
            poczatek = time.monotonic()
            try:
                self.assertLessEqual(self.terminale.wejscie(identyfikator, self.sesja, polozenie, ladunek), polozenie + len(ladunek))
            except BladAkcji as blad:
                self.assertEqual(blad.kod, "terminal-zajety")
            czasy.append(time.monotonic() - poczatek)
        p = self.terminale._przebiegi[identyfikator]
        przyjete_razem = p.przyjete_wejscie - dlugosc_polecenia
        self.assertGreater(przyjete_razem, 0)
        self.assertLess(max(czasy), terminal.LIMIT_ZAPISU_S + ZAPAS_OBCIAZENIA_S, czasy)
        self.assertLessEqual(threading.active_count(), watki_przed)
        poczatek = time.monotonic()
        self.terminale.rozmiar(identyfikator, self.sesja, 90, 25)
        self.assertLess(time.monotonic() - poczatek, PROG_BEZ_CZEKANIA_S, "zmiana rozmiaru nie może czekać za zablokowanym wejściem")
        self.assertTrue(zbieracz.czekaj(lambda z: re.search(rb"\n\s*(\d+)\s*\r?\ngotowy-2", z.dane) is not None, LIMIT_AWARYJNY_S), bytes(zbieracz.dane))
        policzone = int(re.search(rb"\n\s*(\d+)\s*\r?\ngotowy-2", zbieracz.dane).group(1))
        self.assertEqual(policzone, przyjete_razem, "każdy przyjęty bajt dokładnie raz")

    def test_ctrl_c_przechodzi_mimo_wielkiego_wklejenia_do_powloki_ktora_nie_czyta(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        polozenie = self.wpisz(identyfikator, "stty -echo; sleep 60; echo przerwany-sleep\n", 0)
        self.czekaj_na_polecenie(identyfikator)
        for _ in range(3):
            polozenie = self.terminale.wejscie(identyfikator, self.sesja, polozenie, b"z" * terminal.MAKS_WEJSCIE_B)
        poczatek = time.monotonic()
        self.terminale.wejscie(identyfikator, self.sesja, polozenie, b"\x03")
        self.assertLess(time.monotonic() - poczatek, PROG_BEZ_CZEKANIA_S, "Ctrl+C nie może czekać za zapchanym wejściem")
        self.assertTrue(zbieracz.czekaj_na(b"przerwany-sleep"), bytes(zbieracz.dane)[-200:])

    def test_ctrl_c_w_zapchanym_trybie_raw_przerywa_polecenie_sygnalem_do_grupy_pierwszoplanowej(self) -> None:
        self.terminale.korzen_cgroup = str(self.katalog / "cgroup")
        identyfikator = self.otworz()
        p = self.terminale._przebiegi[identyfikator]
        katalog_jednostki = self.katalog / "cgroup" / f"{p.jednostka}.service"
        katalog_jednostki.mkdir(parents=True)
        zbieracz = self.zbieraj(identyfikator)
        polozenie = self.wpisz(identyfikator, "stty raw -echo; sleep 60; echo przerwano-sygnalem\n", 0)
        self.czekaj_na_polecenie(identyfikator)
        (katalog_jednostki / "cgroup.procs").write_text("\n".join(str(x) for x in terminal._procesy_sesji(p.proces.pid)), encoding="ascii")
        zablokowano = False
        for _ in range(12):
            try:
                przyjete = self.terminale.wejscie(identyfikator, self.sesja, polozenie, b"z" * terminal.MAKS_WEJSCIE_B)
            except BladAkcji:
                zablokowano = True
                break
            if przyjete < polozenie + terminal.MAKS_WEJSCIE_B:
                zablokowano = True
                break
            polozenie = przyjete
        self.assertTrue(zablokowano)
        poczatek = time.monotonic()
        self.terminale.wejscie(identyfikator, self.sesja, self.terminale._przebiegi[identyfikator].przyjete_wejscie, b"\x03")
        self.assertLess(time.monotonic() - poczatek, terminal.LIMIT_ZAPISU_S + ZAPAS_OBCIAZENIA_S)
        self.assertTrue(zbieracz.czekaj_na(b"przerwano-sygnalem"), bytes(zbieracz.dane)[-200:])

    def test_grupy_pierwszoplanowe_pomijaja_procesy_bez_terminala_i_w_tle(self) -> None:
        import subprocess
        bez_terminala = subprocess.Popen(["sleep", "5"], stdin=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(bez_terminala.kill)
        self.assertEqual(terminal._grupy_pierwszoplanowe([bez_terminala.pid, 999999999]), set())

    def test_wspolbiezne_ponowienia_wygrywa_jedno_a_reszta_dostaje_odmowe_bez_wiszenia(self) -> None:
        identyfikator = self.otworz()
        self.wpisz(identyfikator, "stty raw -echo; sleep 5\n", 0)
        self.czekaj_na_polecenie(identyfikator)
        wyniki: list[str] = []
        def wpisuj() -> None:
            try:
                self.terminale.wejscie(identyfikator, self.sesja, 24, b"y" * terminal.MAKS_WEJSCIE_B)
                wyniki.append("ok")
            except BladAkcji as blad:
                wyniki.append(blad.kod)
        watki = [threading.Thread(target=wpisuj) for _ in range(12)]
        poczatek = time.monotonic()
        for w in watki:
            w.start()
        for w in watki:
            w.join(terminal.LIMIT_ZAPISU_S + ZAPAS_OBCIAZENIA_S)
        self.assertFalse(any(w.is_alive() for w in watki))
        self.assertLess(time.monotonic() - poczatek, terminal.LIMIT_ZAPISU_S + ZAPAS_OBCIAZENIA_S)
        self.assertEqual(len(wyniki), 12)


class TestWznawianiaWyjscia(PodstawaTerminala):
    def test_nowy_strumien_wznawia_od_podanego_bajtu(self) -> None:
        identyfikator = self.otworz()
        pierwszy = self.zbieraj(identyfikator)
        self.wpisz(identyfikator, "echo pierwsza-czesc\n", 0)
        self.assertTrue(pierwszy.czekaj_na_wynik(b"pierwsza-czesc"))
        odebrane = len(pierwszy.dane)
        pierwszy.strumien.close()
        self.wpisz(identyfikator, "echo druga-czesc\n", len(b"echo pierwsza-czesc\n"))
        drugi = self.zbieraj(identyfikator, odebrane)
        self.assertTrue(drugi.czekaj_na_wynik(b"druga-czesc"))
        self.assertNotIn(b"\r\npierwsza-czesc\r\n", bytes(drugi.dane))
        self.assertEqual((drugi.zdarzenia[0]["typ"], drugi.zdarzenia[0]["od"], drugi.zdarzenia[0]["luka"]), ("start", odebrane, False))

    def test_nowy_strumien_zastepuje_poprzedni(self) -> None:
        identyfikator = self.otworz()
        stary = self.zbieraj(identyfikator)
        self.assertTrue(stary.czekaj(lambda z: bool(z.zdarzenia)))
        nowy = self.zbieraj(identyfikator)
        self.assertTrue(nowy.czekaj(lambda z: bool(z.zdarzenia)))
        self.assertTrue(stary.czekaj(lambda z: "zastapiony" in z.typy()))

    def test_odlegly_poczatek_daje_luke_gdy_bufor_przepelniony(self) -> None:
        with mock.patch.object(terminal, "BUFOR_WYJSCIA_B", 2048), mock.patch.object(terminal, "KAWALEK_WYJSCIA_B", 512):
            identyfikator = self.otworz()
            self.wpisz(identyfikator, "head -c 20000 /dev/zero | tr '\\0' 'x'; echo\n", 0)
            p = self.terminale._przebiegi[identyfikator]
            czekaj_az(lambda: p.razem >= 20000)
            self.assertGreaterEqual(p.razem, 20000)
            self.assertGreater(p.poczatek_bufora, 0)
            self.assertLessEqual(len(p.bufor), 2048)
            zbieracz = self.zbieraj(identyfikator, 0)
            self.assertTrue(zbieracz.czekaj(lambda z: len(z.zdarzenia) > 1))
            self.assertEqual((zbieracz.zdarzenia[0]["typ"], zbieracz.zdarzenia[0]["luka"], zbieracz.zdarzenia[0]["od"]), ("start", True, p.poczatek_bufora))
            self.assertTrue(zbieracz.zdarzenia[1].get("luka") or zbieracz.zdarzenia[1]["o"] == p.poczatek_bufora)

    def test_bledne_polozenie_wyjscia(self) -> None:
        identyfikator = self.otworz()
        for od in (-1, "0", None, True):
            self.assertEqual(self.kod(self.terminale.strumien, identyfikator, self.sesja, od), "zle-zadanie", od)


class TestLimitowIDostepu(PodstawaTerminala):
    def test_najwyzej_trzy_terminale_na_sesje(self) -> None:
        for _ in range(terminal.MAKS_NA_SESJE):
            self.otworz()
        self.assertEqual(self.kod(self.otworz), "terminal-limit")
        self.assertEqual(self.terminale.liczba(), terminal.MAKS_NA_SESJE)

    def test_zamkniecie_zwalnia_miejsce(self) -> None:
        identyfikatory = [self.otworz() for _ in range(terminal.MAKS_NA_SESJE)]
        self.terminale.zamknij(identyfikatory[0], self.sesja)
        self.koniec(identyfikatory[0])
        self.otworz()

    def test_najwyzej_szesc_terminali_ogolem(self) -> None:
        sesje = [self.sesja] + [zaloguj(self.uw, f"10.0.0.{n}") for n in range(2, 4)]
        for numer in range(terminal.MAKS_OGOLEM):
            self.otworz(sesje[numer // terminal.MAKS_NA_SESJE])
        self.assertEqual(self.kod(self.otworz, sesje[2]), "terminal-limit")

    def test_cudzy_terminal_jest_nieznany(self) -> None:
        identyfikator = self.otworz()
        inna = zaloguj(self.uw, "10.0.0.2")
        for funkcja, argumenty in ((self.terminale.wejscie, (0, b"x")), (self.terminale.rozmiar, (100, 30)), (self.terminale.strumien, (0,)), (self.terminale.zamknij, ())):
            self.assertEqual(self.kod(funkcja, identyfikator, inna, *argumenty), "terminal-nieznany")
        self.assertEqual(self.kod(self.terminale.zamknij, "nie-ma-takiego", self.sesja), "terminal-nieznany")
        self.assertEqual(self.kod(self.terminale.zamknij, None, self.sesja), "terminal-nieznany")

    def test_zle_dane_otwarcia(self) -> None:
        for serwer, kolumny, wiersze in (("", 100, 30), (None, 100, 30), ("danaco-nexus", "100", 30), ("danaco-nexus", 5, 30), ("danaco-nexus", 100, 1000), ("danaco-nexus", True, 30)):
            with self.subTest(serwer=serwer, kolumny=kolumny, wiersze=wiersze):
                kod = self.kod(self.terminale.otworz, serwer, kolumny, wiersze, self.sesja, "10.0.0.1")
                self.assertIn(kod, ("zle-zadanie", "serwer-nieznany"))
        self.assertEqual(self.kod(self.terminale.otworz, "danaco-nexus", 100, 30, None, "10.0.0.1"), "sesja-wygasla")
        self.assertEqual(self.terminale.liczba(), 0)


class TestNadzoru(PodstawaTerminala):
    def test_wylogowanie_zamyka_terminal_sesji_a_cudzy_zostaje(self) -> None:
        inna = zaloguj(self.uw, "10.0.0.2")
        moj, cudzy = self.otworz(), self.otworz(inna)
        zbieracz = self.zbieraj(moj)
        self.uw.wyloguj(self.sesja)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(moj)["powod"], "wylogowanie")
        self.assertTrue(zbieracz.czekaj(lambda z: "koniec" in z.typy()))
        self.assertIsNone(self.terminale._przebiegi[cudzy].koniec)

    def test_wygasniecie_sesji_zamyka_terminal(self) -> None:
        identyfikator = self.otworz()
        self.zegar.przesun(3601)
        self.zegar_terminali.przesun(3601)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(identyfikator)["powod"], "wylogowanie")

    def test_bezczynnosc_zamyka_terminal_a_wpisywanie_ja_odsuwa(self) -> None:
        identyfikator = self.otworz()
        self.zbieraj(identyfikator)
        przyjete = 0
        for _ in range(3):
            self.zegar_terminali.przesun(terminal.BEZCZYNNOSC_S - 60)
            przyjete = self.wpisz(identyfikator, "\n", przyjete)
            self.uw.sprawdz_sesje(self.sesja, "10.0.0.1", aktywnosc=True)
            self.zegar.przesun(terminal.BEZCZYNNOSC_S - 60)
            self.terminale.nadzoruj()
        self.assertIsNone(self.terminale._przebiegi[identyfikator].koniec)
        self.zegar_terminali.przesun(terminal.BEZCZYNNOSC_S + 1)
        self.zegar.przesun(10)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(identyfikator)["powod"], "bezczynnosc")

    def test_wyjscie_programu_odsuwa_bezczynnosc(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        polozenie = self.wpisz(identyfikator, "echo start-zadania\n", 0)
        self.assertTrue(zbieracz.czekaj_na_wynik(b"start-zadania"))
        for numer in range(3):
            self.zegar_terminali.przesun(terminal.BEZCZYNNOSC_S - 100)
            self.zegar.przesun(terminal.BEZCZYNNOSC_S - 100)
            self.uw.sprawdz_sesje(self.sesja, "10.0.0.1", aktywnosc=True)
            polozenie = self.wpisz(identyfikator, f"echo wyjscie-{numer}\n", polozenie)
            self.assertTrue(zbieracz.czekaj_na_wynik(f"wyjscie-{numer}".encode()))
            self.terminale.nadzoruj()
            self.assertIsNone(self.terminale._przebiegi[identyfikator].koniec)
        self.zegar_terminali.przesun(terminal.BEZCZYNNOSC_S + 1)
        self.zegar.przesun(10)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(identyfikator)["powod"], "bezczynnosc")

    def test_brak_polaczenia_ze_strona_zamyka_terminal_po_czasie_na_wznowienie(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        self.assertTrue(zbieracz.czekaj(lambda z: bool(z.zdarzenia)))
        zbieracz.strumien.close()
        self.zegar_terminali.przesun(terminal.PONOWNE_POLACZENIE_S - 1)
        self.terminale.nadzoruj()
        self.assertIsNone(self.terminale._przebiegi[identyfikator].koniec)
        nowy = self.zbieraj(identyfikator)
        self.assertTrue(nowy.czekaj(lambda z: bool(z.zdarzenia)))
        self.zegar_terminali.przesun(terminal.PONOWNE_POLACZENIE_S + 1)
        self.uw.sprawdz_sesje(self.sesja, "10.0.0.1", aktywnosc=True)
        self.terminale.nadzoruj()
        self.assertIsNone(self.terminale._przebiegi[identyfikator].koniec, "połączony terminal nie może się zamknąć z powodu rozłączenia")
        nowy.strumien.close()
        self.zegar_terminali.przesun(terminal.PONOWNE_POLACZENIE_S + 1)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(identyfikator)["powod"], "rozlaczenie")

    def test_terminal_bez_pierwszego_polaczenia_tez_jest_zamykany(self) -> None:
        identyfikator = self.otworz()
        self.zegar_terminali.przesun(terminal.PONOWNE_POLACZENIE_S + 1)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(identyfikator)["powod"], "rozlaczenie")

    def test_dobowy_limit_czasu(self) -> None:
        identyfikator = self.otworz()
        self.zbieraj(identyfikator)
        self.zegar_terminali.przesun(terminal.MAKS_CZAS_S + 1)
        self.terminale.nadzoruj()
        self.assertEqual(self.koniec(identyfikator)["powod"], "limit-czasu")

    def test_zakonczony_terminal_znika_z_pamieci_po_czasie_zachowania(self) -> None:
        identyfikator = self.otworz()
        self.terminale.zamknij(identyfikator, self.sesja)
        self.koniec(identyfikator)
        self.zegar_terminali.przesun(terminal.ZAKONCZONY_ZACHOWANY_S + 1)
        self.terminale.nadzoruj()
        self.assertEqual(self.kod(self.terminale.strumien, identyfikator, self.sesja, 0), "terminal-nieznany")

    def test_zatrzymanie_uslugi_zamyka_wszystkie_terminale(self) -> None:
        identyfikatory = [self.otworz(), self.otworz()]
        self.terminale.zatrzymaj()
        for identyfikator in identyfikatory:
            self.assertEqual(self.koniec(identyfikator)["powod"], "zatrzymanie-uslugi")


class TestSprzatania(PodstawaTerminala):
    def test_zamkniecie_konczy_powloke_i_procesy_w_tle(self) -> None:
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        self.wpisz(identyfikator, "sleep 301 & echo pid-tla=$!; echo pid-powloki=$$\n", 0)
        self.assertTrue(zbieracz.czekaj(lambda z: re.search(rb"pid-powloki=\d+\r\n", z.dane) is not None), bytes(zbieracz.dane))
        pid_tla = int(re.search(rb"pid-tla=(\d+)", zbieracz.dane).group(1))
        pid_powloki = int(re.search(rb"pid-powloki=(\d+)", zbieracz.dane).group(1))
        self.assertTrue(self.proces_zyje(pid_tla) and self.proces_zyje(pid_powloki))
        self.terminale.zamknij(identyfikator, self.sesja)
        self.koniec(identyfikator)
        czekaj_az(lambda: not (self.proces_zyje(pid_tla) or self.proces_zyje(pid_powloki)))
        self.assertFalse(self.proces_zyje(pid_powloki), "powłoka została")
        self.assertFalse(self.proces_zyje(pid_tla), "proces w tle został")

    def test_zamkniecie_na_tym_serwerze_zatrzymuje_jednostke(self) -> None:
        identyfikator = self.otworz()
        self.terminale.zamknij(identyfikator, self.sesja)
        self.koniec(identyfikator)
        self.assertIn(["systemctl", "stop", "danaco-diagnostic-terminal-" + identyfikator + ".service"], self.polecenia)

    def test_deskryptor_pty_jest_zamykany_po_zakonczeniu(self) -> None:
        identyfikator = self.otworz()
        p = self.terminale._przebiegi[identyfikator]
        self.terminale.zamknij(identyfikator, self.sesja)
        self.koniec(identyfikator)
        czekaj_az(lambda: p.master < 0)
        self.assertEqual(p.master, -1)

    def test_pozostalosci_po_poprzednim_uruchomieniu_sa_zatrzymywane(self) -> None:
        wyjscie = "danaco-diagnostic-terminal-18999-aaa.service loaded active running x\ndanaco-diagnostic-terminal-18999-bbb.service loaded failed failed x\ndanaco-diagnostic-terminal-9180-ccc.service loaded active running x\ninny.service loaded active running y\n"
        terminale = Terminale(lambda: self.u, self.uw, polecenie=lambda s, i, k, c=None: (POWLOKA, None),
                              uruchom_polecenie=lambda argv, limit: (self.polecenia.append(argv) or (0, wyjscie if argv[1] == "list-units" else "")))
        self.assertEqual(terminale.zakoncz_pozostalosci(), 2)
        self.assertEqual([a for a in self.polecenia if a[1] == "stop"], [["systemctl", "stop", "danaco-diagnostic-terminal-18999-aaa.service"], ["systemctl", "stop", "danaco-diagnostic-terminal-18999-bbb.service"]])


class TestDziennikaAkcji(PodstawaTerminala):
    def test_otwarcie_i_zamkniecie_trafiaja_do_dziennika_bez_tresci_sesji(self) -> None:
        self.uw._sesje[self.sesja].opis = "Klucz dostępu: Laptop"
        identyfikator = self.otworz()
        zbieracz = self.zbieraj(identyfikator)
        self.wpisz(identyfikator, "echo tajny-wpis-123\n", 0)
        self.assertTrue(zbieracz.czekaj_na_wynik(b"tajny-wpis-123"))
        self.terminale.zamknij(identyfikator, self.sesja)
        self.koniec(identyfikator)
        wpisy = " | ".join(tekst for _, tekst in self.wpisy)
        self.assertNotIn("tajny-wpis-123", wpisy)
        self.assertEqual(wpisy.count("akcja=terminal-otwarcie"), 1)
        self.assertEqual(wpisy.count("akcja=terminal-zamkniecie"), 1)
        self.assertIn("serwer=danaco-nexus", wpisy)
        self.assertIn("Laptop", wpisy)
        self.assertIn("zdarzenie=wykonanie", wpisy)
        self.assertIn("powod", wpisy)
        self.assertIn("czas_s", wpisy)
        self.assertIn("zrodlo=10.0.0.1", wpisy)

    def test_zamkniecie_jest_zapisane_raz_mimo_powtorzonych_zamkniec(self) -> None:
        identyfikator = self.otworz()
        self.terminale.zamknij(identyfikator, self.sesja)
        self.terminale.zamknij(identyfikator, self.sesja)
        self.koniec(identyfikator)
        time.sleep(0.2)
        self.assertEqual(" ".join(t for _, t in self.wpisy).count("akcja=terminal-zamkniecie"), 1)


class TestPolecenTerminala(PrzypadekZKatalogiem):
    """Polecenie terminala z modelu dostępów: konto i konsole z modelu, drugi serwer przez ssh Danaco Official w jednostce konta właściciela."""

    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, sasiedzi=[
            {"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "admin"},
            {"serwer": "danaco-web", "adresy": [], "ssh": "danaco-web", "ssh_konto": "admin", "wylaczony": True},
            {"serwer": "danaco-bez-ssh", "adresy": ["http://10.77.0.9:9180"]},
        ])
        self.model = model_dostepow_probny()
        self.terminale = Terminale(lambda: self.u, mock.Mock(), model_dostepow=lambda: self.model)

    def test_ten_serwer_dziala_w_jednostce_przejsciowej_konta_z_modelu(self) -> None:
        argv, jednostka = self.terminale.polecenie_terminala("danaco-nexus", "abc123")
        self.assertEqual(jednostka, "danaco-diagnostic-terminal-18999-abc123")
        self.assertEqual(argv[:2], ["systemd-run", "--pty"])
        self.assertIn("--unit=danaco-diagnostic-terminal-18999-abc123", argv)
        self.assertEqual(argv[-2:], ["/bin/bash", "-l"])
        self.assertIn(f"User={self.model.terminal.konto}", argv)
        self.assertNotIn("User=admin", argv)
        self.assertNotIn("runuser", argv)
        self.assertIn("--setenv=LANG=pl_PL.UTF-8", argv)
        self.assertNotIn("sudo", argv)

    def test_konto_terminala_pochodzi_z_modelu(self) -> None:
        self.model = model_dostepow_probny(konto="operator")
        argv, _ = self.terminale.polecenie_terminala("danaco-nexus", "abc")
        self.assertIn("User=operator", argv)
        self.assertEqual(self.terminale.konto_terminala("danaco-nexus"), "operator")
        self.assertEqual(self.terminale.konto_terminala("danaco-server"), "operator", "na drugim serwerze ten sam login")

    def test_wybrana_konsola_i_odmowa_wylaczonej(self) -> None:
        argv, _ = self.terminale.polecenie_terminala("danaco-nexus", "abc", konsola="pwsh")
        self.assertEqual(argv[-4:], ["/usr/bin/env", "pwsh", "-NoLogo", "-Login"])
        argv, _ = self.terminale.polecenie_terminala("danaco-nexus", "abc", konsola="node")
        self.assertEqual(argv[-2:], ["/usr/bin/env", "node"])
        for konsola in ("python", "nie-ma"):
            with self.subTest(konsola=konsola), self.assertRaises(BladAkcji) as kontekst:
                self.terminale.polecenie_terminala("danaco-nexus", "abc", konsola=konsola)
            self.assertEqual(kontekst.exception.kod, "terminal-niedostepny")

    def test_inny_serwer_dziala_przez_ssh_wlasciciela_w_jednostce_jego_konta(self) -> None:
        argv, jednostka = self.terminale.polecenie_terminala("danaco-server", "abc123")
        self.assertEqual(jednostka, "danaco-diagnostic-terminal-18999-abc123")
        self.assertEqual(argv[:2], ["systemd-run", "--pty"])
        self.assertIn(f"User={self.model.wlasciciel.konto}", argv)
        self.assertNotIn("User=root", argv)
        ssh = argv[argv.index("/usr/bin/ssh"):]
        self.assertEqual(ssh[:3], ["/usr/bin/ssh", "-F", self.model.pliki.ssh_config_wlasciciela_wdrozony])
        self.assertIn("-tt", ssh)
        self.assertEqual(ssh[-2:], ["danaco-server", "/bin/bash -l"])
        self.assertNotIn("setpriv", argv)
        self.assertNotIn("admin", " ".join(argv))

    def test_wylaczony_terminal_lokalny_albo_zdalny_jest_odmowa(self) -> None:
        self.model = model_dostepow_probny(lokalny=False)
        with self.assertRaises(BladAkcji) as kontekst:
            self.terminale.polecenie_terminala("danaco-nexus", "abc")
        self.assertEqual(kontekst.exception.kod, "terminal-niedostepny")
        self.model = model_dostepow_probny(zdalny=False)
        self.terminale.polecenie_terminala("danaco-nexus", "abc")
        with self.assertRaises(BladAkcji) as kontekst:
            self.terminale.polecenie_terminala("danaco-server", "abc")
        self.assertEqual(kontekst.exception.kod, "terminal-niedostepny")

    def test_bez_modelu_dostepow_terminal_bierze_wartosci_startowe(self) -> None:
        terminale = Terminale(lambda: self.u, mock.Mock())
        with mock.patch("danaco_diagnostic.accesses.tekst_modelu", return_value=None):
            argv, _ = terminale.polecenie_terminala("danaco-nexus", "abc")
        self.assertIn("User=danaco-official", argv, "konto terminala z diagnostic-config/access.json")
        with mock.patch("danaco_diagnostic.accesses.tekst_modelu", return_value=None), mock.patch("danaco_diagnostic.accesses_actions.KANDYDACI_STARTOWI", ()):
            with self.assertRaises(BladAkcji) as kontekst:
                terminale.polecenie_terminala("danaco-nexus", "abc")
        self.assertEqual(kontekst.exception.kod, "dostepy-niedostepne")

    def test_wylaczony_nieznany_i_bez_ssh_serwer_jest_odrzucony(self) -> None:
        for serwer, kod in (("danaco-web", "serwer-wylaczony"), ("nie-ma-takiego", "serwer-nieznany"), ("danaco-bez-ssh", "serwer-nieznany")):
            with self.assertRaises(BladAkcji) as kontekst:
                self.terminale.polecenie_terminala(serwer, "abc")
            self.assertEqual(kontekst.exception.kod, kod, serwer)
        with self.assertRaises(BladAkcji) as kontekst:
            self.terminale.otworz("danaco-web", 100, 30, "klucz", "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "serwer-wylaczony")

    def test_niepoprawny_identyfikator_konsoli_jest_odrzucony_przed_startem(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.terminale.otworz("danaco-nexus", 100, 30, "klucz", "10.0.0.1", konsola="../bash")
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")


class TestKataloguStartowego(PodstawaTerminala):
    """Katalog startowy z odnośnika „Otwórz w terminalu”: sprawdzenie przez eksplorator przed startem, odmowy i miejsce w poleceniu."""

    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), sasiedzi=[
            {"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "operator"},
        ])
        self.sprawdzenia: list[tuple[str, str, str]] = []
        self.wywolania: list[str | None] = []
        self.odmowa: BladAkcji | None = None

        def sprawdz(serwer: str, sciezka: str, konto: str) -> str:
            self.sprawdzenia.append((serwer, sciezka, konto))
            if self.odmowa is not None:
                raise self.odmowa
            return "/rzeczywista" + sciezka

        def polecenie(serwer: str, identyfikator: str, katalog: str | None, konsola: str | None = None) -> tuple[list[str], str | None]:
            self.wywolania.append(katalog)
            return POWLOKA, None

        self.model = model_dostepow_probny(konto="operator-lokalny")
        self.z_katalogiem = Terminale(lambda: self.u, self.uw, self.zegar_terminali, polecenie=polecenie,
                                      uruchom_polecenie=lambda argv, limit: (0, ""), sprawdz_katalog=sprawdz, model_dostepow=lambda: self.model)
        self.addCleanup(self.z_katalogiem.zatrzymaj)

    def test_katalog_jest_sprawdzany_na_serwerze_terminala_kontem_terminala(self) -> None:
        wynik = self.z_katalogiem.otworz("danaco-nexus", 100, 30, self.sesja, "10.0.0.1", "/srv/dane")
        self.assertEqual(wynik["katalog"], "/rzeczywista/srv/dane")
        # Konto sprawdzenia to konto terminala z modelu dostępów, na obu serwerach to samo.
        self.assertEqual(self.sprawdzenia, [("danaco-nexus", "/srv/dane", "operator-lokalny")])
        self.assertEqual(self.wywolania, ["/rzeczywista/srv/dane"])
        self.z_katalogiem.otworz("danaco-server", 100, 30, self.sesja, "10.0.0.1", "/home/operator")
        self.assertEqual(self.sprawdzenia[-1], ("danaco-server", "/home/operator", "operator-lokalny"))
        wpis = next(tekst for _, tekst in self.wpisy if "akcja=terminal-otwarcie" in tekst)
        self.assertIn('"katalog":"/rzeczywista/srv/dane"', wpis)

    def test_bez_katalogu_terminal_startuje_w_katalogu_domowym_bez_sprawdzania(self) -> None:
        wynik = self.z_katalogiem.otworz("danaco-nexus", 100, 30, self.sesja, "10.0.0.1")
        self.assertIsNone(wynik["katalog"])
        self.assertEqual((self.sprawdzenia, self.wywolania), ([], [None]))

    def test_odmowa_sprawdzenia_nie_uruchamia_terminala(self) -> None:
        self.odmowa = BladAkcji("kosz-tylko-odczyt", "Terminala nie otwiera się w koszu.")
        self.assertEqual(self.kod(self.z_katalogiem.otworz, "danaco-nexus", 100, 30, self.sesja, "10.0.0.1", "/danaco-nexus/danaco-trash"), "kosz-tylko-odczyt")
        self.assertEqual((self.wywolania, self.z_katalogiem.liczba()), ([], 0))

    def test_zla_sciezka_jest_odrzucona_przed_sprawdzeniem(self) -> None:
        for zla in ("wzgledna", "", 7, ["/x"], "/a\nb", "/a\x00b", "/a\x1b[2J", "/" + "a" * 5000):
            with self.subTest(zla=zla):
                self.assertEqual(self.kod(self.z_katalogiem.otworz, "danaco-nexus", 100, 30, self.sesja, "10.0.0.1", zla), "sciezka-niepoprawna")
        self.assertEqual((self.sprawdzenia, self.wywolania), ([], []))

    def test_niepoprawna_odpowiedz_sprawdzenia_jest_bledem(self) -> None:
        terminale = Terminale(lambda: self.u, self.uw, self.zegar_terminali, polecenie=lambda s, i, k, c=None: (POWLOKA, None),
                              sprawdz_katalog=lambda s, p, k: "/a\nrm -rf /", model_dostepow=lambda: self.model)
        self.addCleanup(terminale.zatrzymaj)
        self.assertEqual(self.kod(terminale.otworz, "danaco-nexus", 100, 30, self.sesja, "10.0.0.1", "/srv"), "blad-wykonania")

    def test_terminal_bez_sprawdzania_nie_przyjmuje_katalogu(self) -> None:
        self.assertEqual(self.kod(self.terminale.otworz, "danaco-nexus", 100, 30, self.sesja, "10.0.0.1", "/srv"), "terminal-niedostepny")


class TestPolecenTerminalaZKatalogiem(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": [], "ssh": "danaco-server", "ssh_konto": "admin"}])
        self.model = model_dostepow_probny()
        self.terminale = Terminale(lambda: self.u, mock.Mock(), model_dostepow=lambda: self.model)

    def test_ten_serwer_dostaje_katalog_roboczy_jednostki_doslownie(self) -> None:
        argv, _ = self.terminale.polecenie_terminala("danaco-nexus", "abc", "/srv/dane 100%")
        self.assertIn("WorkingDirectory=/srv/dane 100%", argv)
        self.assertNotIn("WorkingDirectory=~", argv)
        argv, _ = self.terminale.polecenie_terminala("danaco-nexus", "abc")
        self.assertIn("WorkingDirectory=~", argv)

    def test_inny_serwer_dostaje_cd_z_cytowana_sciezka_przed_konsola(self) -> None:
        import shlex
        katalog = "/srv/x'; touch /tmp/zle; echo '$(id)`id`"
        argv, _ = self.terminale.polecenie_terminala("danaco-server", "abc", katalog)
        self.assertEqual(argv[-2], "danaco-server")
        slowa = shlex.split(argv[-1])
        self.assertEqual(slowa[:3], ["cd", "--", katalog])
        self.assertEqual(slowa[3:], ["&&", "exec", "/bin/bash", "-l"])
        self.assertIn("WorkingDirectory=~", argv)

    def test_katalog_ze_znakiem_sterujacym_nie_trafia_do_polecenia(self) -> None:
        for serwer in ("danaco-nexus", "danaco-server"):
            with self.subTest(serwer=serwer), self.assertRaises(BladAkcji) as kontekst:
                self.terminale.polecenie_terminala(serwer, "abc", "/srv\n-p User=root")
            self.assertEqual(kontekst.exception.kod, "sciezka-niepoprawna")
