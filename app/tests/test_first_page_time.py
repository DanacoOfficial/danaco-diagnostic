# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Czas pierwszej strony: składanie interfejsu z wieloma pakietami na żądanie nie rośnie kwadratowo, równoległe żądania nie liczą strony wielokrotnie,
a usługa z prawdziwym szablonem oddaje pierwszą stronę w limicie stagingu (`tests/e2e/run.sh` czeka na nią najwyżej 120 s, a diagnoza stagingu 30 s).

Powód: przy 24 pakietach zimne składanie strony wywoływało `zloz_modul_es` ponad 3000 razy (każdy arkusz pakietu składał od nowa program główny i wszystkie
pakiety), a każde żądanie `/` liczyło to samo we własnym wątku. Wątki wzajemnie się opóźniały i usługa próbna nie oddawała strony przez minuty."""

import http.client
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import interface_assembly, page
from danaco_diagnostic.service import Usluga

from .base import LIMIT_AWARYJNY_S, ustawienia_probne
from .test_service import PodstawaUslugi, wolny_port

KATALOG_APLIKACJI = Path(__file__).resolve().parents[1]
INDEX = KATALOG_APLIKACJI / "template" / "index.html"
# Zapas wobec obecnych ~4 wywołań na pakiet (szablon i arkusze); stara postać liczyła ~78 na pakiet.
MAKS_WYWOLAN_SKLADANIA_NA_PAKIET = 10
# Obecnie ułamek sekundy (stara postać: 5–10 s w spokojnym systemie, minuty przy równoległych żądaniach); zapas na obciążony serwer testów.
MAKS_CZAS_ZIMNEJ_STRONY_S = 10.0
LIMIT_PIERWSZEJ_STRONY_USLUGI_S = 30.0


def wyczysc_pamiec_skladania() -> None:
    for pamiec in (interface_assembly._pamiec, interface_assembly._pamiec_pakietow, interface_assembly._pamiec_arkuszy_pakietow,
                   interface_assembly._pamiec_programu_glownego, interface_assembly._pamiec_podzialu_arkuszy):
        pamiec.clear()


class TestZimnegoSkladaniaStrony(unittest.TestCase):
    # Kontraktem testów jest czas ścienny, więc `tests.parallel` uruchamia klasę po części równoległej, kolejno.
    SEKWENCYJNA = True

    def setUp(self) -> None:
        wyczysc_pamiec_skladania()

    def test_praca_skladania_rosnie_liniowo_z_liczba_pakietow(self) -> None:
        with mock.patch.object(interface_assembly, "zloz_modul_es", wraps=interface_assembly.zloz_modul_es) as zlozenia:
            page.wygeneruj({"adresy_strony": [], "serwery": {}}, INDEX)
        pakietow = len(interface_assembly.PAKIETY_NA_ZADANIE)
        self.assertLessEqual(zlozenia.call_count, MAKS_WYWOLAN_SKLADANIA_NA_PAKIET * pakietow, f"{zlozenia.call_count} składań modułów dla {pakietow} pakietów")

    def test_arkusze_wszystkich_pakietow_nie_sklada_programu_glownego_od_nowa(self) -> None:
        interface_assembly.zloz_szablon(INDEX)
        with mock.patch.object(interface_assembly, "zloz_modul_es", wraps=interface_assembly.zloz_modul_es) as zlozenia:
            page.skroty_arkuszy_pakietow(INDEX)
        self.assertEqual(zlozenia.call_count, 0)

    def test_zimna_strona_jest_gotowa_w_limicie(self) -> None:
        poczatek = time.monotonic()
        tresc = page.wygeneruj({"adresy_strony": [], "serwery": {}}, INDEX)
        czas = time.monotonic() - poczatek
        self.assertIn("Content-Security-Policy", tresc)
        self.assertLess(czas, MAKS_CZAS_ZIMNEJ_STRONY_S, f"zimna strona: {czas:.1f} s")

    def test_rownolegle_zadania_skladaja_strone_raz(self) -> None:
        with mock.patch.object(interface_assembly, "zloz_modul_es", wraps=interface_assembly.zloz_modul_es) as jeden:
            page.wygeneruj({"adresy_strony": [], "serwery": {}}, INDEX)
        wyczysc_pamiec_skladania()
        wyniki: list[str] = []
        bariera = threading.Barrier(12)

        def zadanie() -> None:
            bariera.wait()
            wyniki.append(page.wygeneruj({"adresy_strony": [], "serwery": {}}, INDEX))

        with mock.patch.object(interface_assembly, "zloz_modul_es", wraps=interface_assembly.zloz_modul_es) as wiele:
            poczatek = time.monotonic()
            watki = [threading.Thread(target=zadanie) for _ in range(12)]
            for watek in watki:
                watek.start()
            for watek in watki:
                watek.join(MAKS_CZAS_ZIMNEJ_STRONY_S * 3)
            czas = time.monotonic() - poczatek
        self.assertEqual(len(wyniki), 12)
        self.assertEqual(len(set(wyniki)), 1)
        self.assertEqual(wiele.call_count, jeden.call_count)
        self.assertLess(czas, MAKS_CZAS_ZIMNEJ_STRONY_S * 3, f"12 równoległych żądań zimnej strony: {czas:.1f} s")


class TestPierwszejStronyUslugi(PodstawaUslugi):
    SEKWENCYJNA = True  # patrz TestZimnegoSkladaniaStrony

    def test_rownolegle_zadania_strony_generuja_ja_raz(self) -> None:
        usluga = self.nowa("rownolegle", wolny_port())
        usluga._lokalny = {"serwer": "danaco-nexus"}
        wywolania: list[int] = []

        def powoli(stan) -> str:
            wywolania.append(1)
            time.sleep(0.3)
            return "<!doctype html><p>strona</p>"

        wyniki: list[bytes | None] = []
        bariera = threading.Barrier(8)

        def zadanie() -> None:
            bariera.wait()
            wyniki.append(usluga.strona_html())

        with mock.patch.object(usluga.strona, "renderuj", powoli):
            watki = [threading.Thread(target=zadanie) for _ in range(8)]
            for watek in watki:
                watek.start()
            for watek in watki:
                watek.join(LIMIT_AWARYJNY_S)
        self.assertEqual(len(wywolania), 1)
        self.assertEqual(wyniki, [b"<!doctype html><p>strona</p>"] * 8)

    def test_usluga_z_prawdziwym_szablonem_oddaje_pierwsza_strone_w_limicie(self) -> None:
        wyczysc_pamiec_skladania()
        port = wolny_port()
        katalog = self.katalog / "prawdziwy"
        (katalog / "wyjscie").mkdir(parents=True)
        (katalog / "wyjscie" / "app").symlink_to(KATALOG_APLIKACJI)
        ustawienia = ustawienia_probne(katalog, port=port, adresy_strony=[f"http://127.0.0.1:{port}"], co_ile_s={"probka": 10, "strona": 10, "sasiedzi": 10, "kosz": 900},
                                       klucz_serwerow=str(self.katalog / "klucz"))
        usluga = Usluga(ustawienia)
        self.uslugi.append(usluga)
        poczatek = time.monotonic()
        usluga.start()
        status, rozmiar = 0, 0
        # Tak jak `tests/e2e/run.sh`: żądanie co sekundę z krótkim limitem czasu; niedokończone żądania nie są przerywane po stronie usługi.
        while time.monotonic() - poczatek < LIMIT_PIERWSZEJ_STRONY_USLUGI_S:
            polaczenie = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                polaczenie.request("GET", "/")
                odpowiedz = polaczenie.getresponse()
                status, rozmiar = odpowiedz.status, len(odpowiedz.read())
            except OSError:
                status = 0
            finally:
                polaczenie.close()
            if status == 200:
                break
            time.sleep(0.5)
        czas = time.monotonic() - poczatek
        self.assertEqual(status, 200, f"pierwsza strona nie jest gotowa po {czas:.0f} s")
        self.assertGreater(rozmiar, 100_000)
        self.assertLess(czas, LIMIT_PIERWSZEJ_STRONY_USLUGI_S)


if __name__ == "__main__":
    unittest.main()
