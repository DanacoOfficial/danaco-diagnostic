# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Trasy API terminala: sesja i źródło żądania, strumień zdarzeń, wejście, rozmiar, zamknięcie, limity i wylogowanie."""

import base64
import dataclasses
import functools
import http.client
import json
import os
import pwd
import re
import time
from typing import Any
from unittest import mock

from danaco_diagnostic import terminal_directory, terminal
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.trash_entries import Korzen
from danaco_diagnostic.terminal import Terminale
from danaco_diagnostic.service import Usluga
from danaco_diagnostic.settings import Sasiad
from danaco_diagnostic.authentication import BladAkcji

from .base import LIMIT_AWARYJNY_S, model_dostepow_probny
from .test_server import PodstawaSerwera

# Dostęp do katalogu sprawdza się kontem, które uruchamia test (próba z tożsamością innego konta wymaga roota).
KONTO_PROCESU = pwd.getpwuid(os.geteuid()).pw_name
TRASY = (
    ("/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 100, "wiersze": 30}),
    ("/api/terminal/wyjscie", {"id": "x", "od": 0}),
    ("/api/terminal/wejscie", {"id": "x", "o": 0, "d": ""}),
    ("/api/terminal/rozmiar", {"id": "x", "kolumny": 100, "wiersze": 30}),
    ("/api/terminal/zamknij", {"id": "x"}),
)


def kod64(tekst: str) -> str:
    return base64.b64encode(tekst.encode("utf-8")).decode("ascii")


class OdbiorStrumienia:
    """Połączenie z `/api/terminal/wyjscie` czytane wiersz po wierszu, tak jak robi to strona."""

    def __init__(self, test: "PodstawaApiTerminala", identyfikator: str, od: int = 0, naglowki: dict[str, str] | None = None) -> None:
        self.polaczenie = http.client.HTTPConnection("127.0.0.1", test.port, timeout=LIMIT_AWARYJNY_S)
        self.polaczenie.request("POST", "/api/terminal/wyjscie", body=json.dumps({"id": identyfikator, "od": od}),
                                headers={"Content-Type": "application/json", **(naglowki or test.naglowki)})
        self.odpowiedz = self.polaczenie.getresponse()
        self.status = self.odpowiedz.status
        self.naglowki = {k.lower(): v for k, v in self.odpowiedz.getheaders()}
        self.zdarzenia: list[dict[str, Any]] = []
        self.dane = bytearray()
        test.addCleanup(self.polaczenie.close)

    def czytaj_do(self, warunek: Any, limit_s: float = LIMIT_AWARYJNY_S) -> bool:
        koniec = time.monotonic() + limit_s
        while time.monotonic() < koniec:
            if warunek(self):
                return True
            wiersz = self.odpowiedz.readline()
            if not wiersz:
                return warunek(self)
            if wiersz.startswith(b"data: "):
                zdarzenie = json.loads(wiersz[6:])
                self.zdarzenia.append(zdarzenie)
                if zdarzenie["typ"] == "dane":
                    self.dane += base64.b64decode(zdarzenie["b"])
        return False

    def czytaj_wynik(self, tekst: bytes, limit_s: float = LIMIT_AWARYJNY_S) -> bool:
        wzorzec = re.compile(rb"(?<!echo )" + re.escape(tekst) + rb"\r\n")
        return self.czytaj_do(lambda o: wzorzec.search(o.dane) is not None, limit_s)


class PodstawaApiTerminala(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.wpisy_terminala: list[tuple[int, str]] = []
        zalozenie = mock.patch.object(terminal, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy_terminala.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.polecenia: list[list[str]] = []
        self.usluga.terminale = Terminale(lambda: self.u, self.uw, self.zegar, polecenie=lambda s, i, k, c=None: (["/bin/sh"], None),
                                          uruchom_polecenie=lambda argv, limit: (self.polecenia.append(argv) or (0, "")))
        self.addCleanup(self.usluga.terminale.zatrzymaj)
        self.sesja = self.zaloguj()
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.sesja}

    def otworz(self, naglowki: dict[str, str] | None = None) -> str:
        status, _, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 100, "wiersze": 30}, naglowki or self.naglowki)
        self.assertEqual((status, dane["ok"]), (200, True), dane)
        return dane["id"]

    def wejscie(self, identyfikator: str, tekst: str, polozenie: int) -> tuple[int, Any]:
        status, _, dane = self.json("POST", "/api/terminal/wejscie", {"id": identyfikator, "o": polozenie, "d": kod64(tekst)}, self.naglowki)
        return status, dane


class TestAutoryzacji(PodstawaApiTerminala):
    def test_trasy_wymagaja_sesji_nawet_z_adresu_lokalnego(self) -> None:
        for sciezka, tresc in TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", sciezka, tresc)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
                status, _, dane = self.json("POST", sciezka, tresc, {"Authorization": "Bearer zla-sesja"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
                status, _, dane = self.json("POST", sciezka, tresc, {"Origin": "null", "Authorization": "Bearer zla-sesja"})
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_obce_zrodlo_zadania_jest_odrzucone(self) -> None:
        for sciezka, tresc in TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.json("POST", sciezka, tresc, {"Origin": "http://zly.example", "Authorization": "Bearer " + self.sesja})
                self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))
        self.assertEqual(self.usluga.terminale.liczba(), 0)

    def test_sesja_z_innego_adresu_nie_otwiera_terminala(self) -> None:
        sesja = self.uw._wydaj_sesje("10.0.0.99")
        status, _, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 100, "wiersze": 30},
                                    {"Origin": "null", "Authorization": "Bearer " + sesja})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))

    def test_wejscie_przedluza_sesje_a_strumien_i_otwarcie_odpowiednio(self) -> None:
        wygasa = lambda: self.uw._sesje[self.sesja].wygasa  # noqa: E731
        identyfikator = self.otworz()
        przed = wygasa()
        self.zegar.przesun(600)
        odbior = OdbiorStrumienia(self, identyfikator)
        self.assertTrue(odbior.czytaj_do(lambda o: bool(o.zdarzenia)))
        self.assertEqual(wygasa(), przed, "samo czytanie wyjścia nie przedłuża sesji")
        self.assertEqual(self.wejscie(identyfikator, "\n", 0)[0], 200)
        self.assertGreater(wygasa(), przed)


class TestOtwierania(PodstawaApiTerminala):
    def test_otwarcie_zwraca_identyfikator_i_limity(self) -> None:
        status, naglowki, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 120, "wiersze": 40}, self.naglowki)
        self.assertEqual(status, 200)
        self.assertEqual((dane["serwer"], dane["bezczynnosc_s"], dane["ponowne_polaczenie_s"], dane["maks_czas_s"]), ("danaco-nexus", 3600, 120, 43200))
        self.assertRegex(dane["id"], r"^[0-9a-f]{32}$")
        self.assertEqual(naglowki["cache-control"], "no-store")
        self.assertEqual(naglowki["access-control-allow-origin"], "null")

    def test_zle_zadania_otwarcia(self) -> None:
        for tresc, kod, status in (
            ({"serwer": "danaco-nexus", "kolumny": 5, "wiersze": 30}, "zle-zadanie", 400),
            ({"serwer": "danaco-nexus", "kolumny": "100", "wiersze": 30}, "zle-zadanie", 400),
            ({"serwer": "danaco-nexus", "kolumny": 100}, "zle-zadanie", 400),
            ({"kolumny": 100, "wiersze": 30}, "serwer-nieznany", 404),
            ({"serwer": 7, "kolumny": 100, "wiersze": 30}, "serwer-nieznany", 404),
        ):
            with self.subTest(tresc=tresc):
                s, _, dane = self.json("POST", "/api/terminal/otworz", tresc, self.naglowki)
                self.assertEqual((s, dane["kod"]), (status, kod))
        s, _, dane = self.json("POST", "/api/terminal/otworz", None, {**self.naglowki, "Content-Type": "text/plain"}, surowe=b"x")
        self.assertEqual((s, dane["kod"]), (400, "zle-zadanie"))
        self.assertEqual(self.usluga.terminale.liczba(), 0)

    def test_nieudane_otwarcie_zostawia_slad_w_dzienniku_akcji(self) -> None:
        self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 5, "wiersze": 30}, self.naglowki)
        tekst = " ".join(t for _, t in self.wpisy)
        self.assertIn("akcja=terminal-otwarcie", tekst)
        self.assertIn("wynik=blad:zle-zadanie", tekst)

    def test_czwarty_terminal_sesji_to_429(self) -> None:
        for _ in range(terminal.MAKS_NA_SESJE):
            self.otworz()
        status, _, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 100, "wiersze": 30}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (429, "terminal-limit"))

    def test_wylaczony_serwer_to_409(self) -> None:
        u = dataclasses.replace(self.u, sasiedzi=(Sasiad("danaco-web", (), "danaco-web", "admin", True),))
        self.usluga.terminale = Terminale(lambda: u, self.uw, self.zegar, model_dostepow=model_dostepow_probny)
        status, _, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-web", "kolumny": 100, "wiersze": 30}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (409, "serwer-wylaczony"))

    def test_drugi_serwer_naprawczy_nie_wydaje_terminali(self) -> None:
        self.usluga.ustawienia = dataclasses.replace(self.u, serwer_akcji="danaco-server")
        status, _, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 100, "wiersze": 30}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "zrodlo-niedozwolone"))


class TestKataloguStartowegoWApi(PodstawaApiTerminala):
    """Otwarcie w zadanym katalogu: usługa sprawdza katalog operacją eksploratora `katalog-terminala` na serwerze terminala."""

    def setUp(self) -> None:
        super().setUp()
        (self.katalog / "projekt").mkdir()
        (self.katalog / "kosz" / "wpis").mkdir(parents=True)
        korzenie = [Korzen(str(self.katalog / "kosz"), str(self.katalog))]

        def operacja(serwer: str, nazwa: str, parametry: dict[str, Any], *_: Any, **__: Any) -> dict[str, Any]:
            if nazwa != terminal_directory.OPERACJA:
                raise AssertionError(nazwa)
            try:
                return terminal_directory.sprawdz(dict(parametry, konto=KONTO_PROCESU), korzenie)
            except BladPliku as blad:
                raise BladAkcji(blad.kod, blad.komunikat) from blad

        self.usluga.pliki = mock.Mock()
        self.usluga.pliki.json.side_effect = operacja
        self.wybrane: list[str | None] = []
        self.usluga.terminale = Terminale(lambda: self.u, self.uw, self.zegar, polecenie=lambda s, i, k, c=None: (self.wybrane.append(k) or ["/bin/sh"], None),
                                          uruchom_polecenie=lambda argv, limit: (0, ""), sprawdz_katalog=functools.partial(Usluga._katalog_terminala, self.usluga),
                                          model_dostepow=model_dostepow_probny)

    def otworz_w(self, katalog: Any) -> tuple[int, dict[str, Any]]:
        status, _, dane = self.json("POST", "/api/terminal/otworz", {"serwer": "danaco-nexus", "kolumny": 100, "wiersze": 30, "katalog": katalog}, self.naglowki)
        return status, dane

    def test_istniejacy_katalog_otwiera_terminal_w_sciezce_rzeczywistej(self) -> None:
        status, dane = self.otworz_w(str(self.katalog) + "/projekt/../projekt/")
        self.assertEqual((status, dane["katalog"]), (200, str(self.katalog / "projekt")), dane)
        self.assertEqual(self.wybrane, [str(self.katalog / "projekt")])
        self.assertEqual(self.usluga.pliki.json.call_args.args[:2], ("danaco-nexus", terminal_directory.OPERACJA))
        self.assertEqual(self.usluga.pliki.json.call_args.args[2]["konto"], model_dostepow_probny().terminal.konto)

    def test_odmowy_maja_kody_http_nie_otwieraja_terminala_i_trafiaja_do_dziennika(self) -> None:
        (self.katalog / "plik.txt").write_text("x")
        for katalog, kod, status in (
            (str(self.katalog / "nie-ma"), "nie-ma", 404),
            (str(self.katalog / "plik.txt"), "nie-katalog", 409),
            (str(self.katalog / "kosz" / "wpis"), "kosz-tylko-odczyt", 403),
            ("wzgledna", "sciezka-niepoprawna", 400),
            ("/a\nb", "sciezka-niepoprawna", 400),
            (["/"], "sciezka-niepoprawna", 400),
        ):
            with self.subTest(katalog=katalog):
                s, dane = self.otworz_w(katalog)
                self.assertEqual((s, dane["kod"]), (status, kod), dane)
        self.assertEqual((self.wybrane, self.usluga.terminale.liczba()), ([], 0))
        wpisy = [tekst for _, tekst in self.wpisy if "akcja=terminal-otwarcie" in tekst and "wynik=blad:kosz-tylko-odczyt" in tekst]
        self.assertEqual(len(wpisy), 1)
        self.assertIn(str(self.katalog / "kosz" / "wpis"), wpisy[0])

    def test_bez_katalogu_nic_nie_jest_sprawdzane(self) -> None:
        self.otworz()
        self.usluga.pliki.json.assert_not_called()
        self.assertEqual(self.wybrane, [None])


class TestPracyPrzezApi(PodstawaApiTerminala):
    def test_strumien_wejscie_wynik_rozmiar_i_zamkniecie(self) -> None:
        identyfikator = self.otworz()
        odbior = OdbiorStrumienia(self, identyfikator)
        self.assertEqual(odbior.status, 200)
        self.assertEqual(odbior.naglowki["content-type"], "text/event-stream; charset=utf-8")
        self.assertEqual(odbior.naglowki["cache-control"], "no-store")
        self.assertEqual(odbior.naglowki["access-control-allow-origin"], "null")
        self.assertTrue(odbior.czytaj_do(lambda o: bool(o.zdarzenia)))
        start = dict(odbior.zdarzenia[0])
        self.assertGreaterEqual(start.pop("do"), 0)
        self.assertEqual(start, {"typ": "start", "id": identyfikator, "od": 0, "luka": False, "wejscie": 0})
        polecenie = "echo Zażółć-$((6*7))\n"
        status, dane = self.wejscie(identyfikator, polecenie, 0)
        self.assertEqual((status, dane), (200, {"ok": True, "przyjete": len(polecenie.encode("utf-8"))}))
        self.assertTrue(odbior.czytaj_wynik("Zażółć-42".encode("utf-8")))
        status, _, dane = self.json("POST", "/api/terminal/rozmiar", {"id": identyfikator, "kolumny": 140, "wiersze": 50}, self.naglowki)
        self.assertEqual((status, dane), (200, {"ok": True}))
        self.wejscie(identyfikator, "stty size\n", len(polecenie.encode("utf-8")))
        self.assertTrue(odbior.czytaj_wynik(b"50 140"))
        status, _, dane = self.json("POST", "/api/terminal/zamknij", {"id": identyfikator}, self.naglowki)
        self.assertEqual((status, dane), (200, {"ok": True}))
        self.assertTrue(odbior.czytaj_do(lambda o: o.zdarzenia[-1]["typ"] == "koniec"))
        self.assertEqual(odbior.zdarzenia[-1]["powod"], "uzytkownik")
        status, _, dane = self.json("POST", "/api/terminal/wejscie", {"id": identyfikator, "o": 0, "d": kod64("x")}, self.naglowki)
        self.assertIn((status, dane["kod"]), ((410, "terminal-zamkniety"), (404, "terminal-nieznany")))

    def test_wznowienie_strumienia_od_odebranego_bajtu(self) -> None:
        identyfikator = self.otworz()
        pierwszy = OdbiorStrumienia(self, identyfikator)
        self.wejscie(identyfikator, "echo wynik-jeden\n", 0)
        self.assertTrue(pierwszy.czytaj_wynik(b"wynik-jeden"))
        odebrane = len(pierwszy.dane)
        pierwszy.polaczenie.close()
        self.wejscie(identyfikator, "echo wynik-dwa\n", len(b"echo wynik-jeden\n"))
        drugi = OdbiorStrumienia(self, identyfikator, odebrane)
        self.assertTrue(drugi.czytaj_wynik(b"wynik-dwa"))
        self.assertNotIn(b"wynik-jeden\r\n$", bytes(drugi.dane).replace(b"echo wynik-jeden", b""))
        self.assertEqual(drugi.zdarzenia[0]["od"], odebrane)

    def test_powtorzone_zadanie_wejscia_nie_wpisuje_drugi_raz(self) -> None:
        identyfikator = self.otworz()
        odbior = OdbiorStrumienia(self, identyfikator)
        polecenie = "echo raz-$((1+1))\n"
        dlugosc = len(polecenie)
        self.assertEqual(self.wejscie(identyfikator, polecenie, 0)[1]["przyjete"], dlugosc)
        self.assertEqual(self.wejscie(identyfikator, polecenie, 0)[1]["przyjete"], dlugosc)
        self.wejscie(identyfikator, "echo stop-znacznik\n", dlugosc)
        self.assertTrue(odbior.czytaj_wynik(b"stop-znacznik"))
        # Wejście wpisane przed znakiem zachęty powłoki daje „$ raz-2” bez nowego wiersza przed wynikiem, więc liczy się sam wynik polecenia.
        self.assertEqual(bytes(odbior.dane).count(b"raz-2\r\n"), 1, bytes(odbior.dane))

    def test_zle_wejscie(self) -> None:
        identyfikator = self.otworz()
        for tresc, kod in (
            ({"id": identyfikator, "o": 0, "d": "to nie jest base64!"}, "zle-zadanie"),
            ({"id": identyfikator, "o": 0}, "zle-zadanie"),
            ({"id": identyfikator, "o": 0, "d": 5}, "zle-zadanie"),
            ({"id": identyfikator, "o": 3, "d": kod64("x")}, "zle-zadanie"),
            ({"id": identyfikator, "d": kod64("x")}, "zle-zadanie"),
            ({"id": "nie-ma", "o": 0, "d": kod64("x")}, "terminal-nieznany"),
            ({"o": 0, "d": kod64("x")}, "terminal-nieznany"),
        ):
            with self.subTest(tresc=tresc):
                status, _, dane = self.json("POST", "/api/terminal/wejscie", tresc, self.naglowki)
                self.assertEqual(dane["kod"], kod)
                self.assertEqual(status, 404 if kod == "terminal-nieznany" else 400)

    def test_za_duze_wejscie_jest_odrzucone(self) -> None:
        identyfikator = self.otworz()
        status, _, dane = self.json("POST", "/api/terminal/wejscie", {"id": identyfikator, "o": 0, "d": base64.b64encode(b"x" * (terminal.MAKS_WEJSCIE_B + 1)).decode()}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        duze = base64.b64encode(b"x" * terminal.MAKS_WEJSCIE_B).decode()
        self.assertLess(len(json.dumps({"id": identyfikator, "o": 0, "d": duze})), 64 * 1024, "pełne wejście musi mieścić się w limicie Caddy")
        status, _, dane = self.json("POST", "/api/terminal/wejscie", {"id": identyfikator, "o": 0, "d": "A" * 61_000}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_cudza_sesja_nie_widzi_terminala(self) -> None:
        identyfikator = self.otworz()
        inna = self.zaloguj()
        naglowki = {"Origin": "null", "Authorization": "Bearer " + inna}
        for sciezka, tresc in (("/api/terminal/wejscie", {"id": identyfikator, "o": 0, "d": kod64("x")}), ("/api/terminal/rozmiar", {"id": identyfikator, "kolumny": 100, "wiersze": 30}),
                               ("/api/terminal/zamknij", {"id": identyfikator}), ("/api/terminal/wyjscie", {"id": identyfikator, "od": 0})):
            status, _, dane = self.json("POST", sciezka, tresc, naglowki)
            self.assertEqual((status, dane["kod"]), (404, "terminal-nieznany"), sciezka)
        self.assertEqual(self.usluga.terminale.liczba(), 1)

    def test_metoda_get_jest_odrzucona(self) -> None:
        status, _, dane = self.json("GET", "/api/terminal/otworz", None, self.naglowki)
        self.assertEqual((status, dane["kod"]), (405, "zla-metoda"))


class TestWylogowania(PodstawaApiTerminala):
    def test_wylogowanie_zamyka_terminale_sesji_i_konczy_strumien(self) -> None:
        identyfikator = self.otworz()
        odbior = OdbiorStrumienia(self, identyfikator)
        self.assertTrue(odbior.czytaj_do(lambda o: bool(o.zdarzenia)))
        status, _, dane = self.json("POST", "/api/sesja/wyloguj", {}, self.naglowki)
        self.assertEqual((status, dane["ok"]), (200, True))
        self.usluga.terminale.nadzoruj()
        self.assertTrue(odbior.czytaj_do(lambda o: o.zdarzenia[-1]["typ"] == "koniec"))
        self.assertEqual(odbior.zdarzenia[-1]["powod"], "wylogowanie")
        self.assertIn("sesja logowania", odbior.zdarzenia[-1]["komunikat"])

    def test_wygasniecie_sesji_zamyka_terminal(self) -> None:
        identyfikator = self.otworz()
        self.zegar.przesun(3601)
        self.usluga.terminale.nadzoruj()
        p = self.usluga.terminale._przebiegi[identyfikator]
        with p.warunek:
            self.assertTrue(p.warunek.wait_for(lambda: p.koniec is not None, LIMIT_AWARYJNY_S))
        self.assertEqual(p.koniec["powod"], "wylogowanie")

