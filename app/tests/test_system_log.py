# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from datetime import datetime, timezone
from typing import Any

from danaco_diagnostic import system_log as ds
from danaco_diagnostic.context import BladPolecenia
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem

TERAZ = datetime(2026, 10, 7, 12, 0, 0, tzinfo=timezone.utc)
TERAZ_UNIX = TERAZ.timestamp()


def wpis(sekundy_temu: int, tekst: Any, priorytet: str = "6", **pola: str) -> dict[str, Any]:
    return {"__REALTIME_TIMESTAMP": str(int((TERAZ_UNIX - sekundy_temu) * 1e6)), "MESSAGE": tekst, "PRIORITY": priorytet, **pola}


def jako_json(wpisy: list[dict[str, Any]]) -> str:
    return "\n".join(json.dumps(w) for w in wpisy) + "\n"


class PodstawaDziennika(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.wywolania: list[list[str]] = []
        self.odpowiedz: tuple[int, str] | Exception = (0, "")

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.wywolania.append(argv)
        if isinstance(self.odpowiedz, Exception):
            raise self.odpowiedz
        return self.odpowiedz

    def odczyt(self, parametry: dict[str, Any] | None = None) -> dict[str, Any]:
        return ds.odczytaj(self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ), parametry)

    def kod(self, parametry: dict[str, Any]) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            self.odczyt(parametry)
        return kontekst.exception.kod


class TestWalidacji(PodstawaDziennika):
    def test_domyslne_parametry(self) -> None:
        w = ds.waliduj_parametry(None)
        self.assertEqual((w["jednostka"], w["przedzial"], w["poziom"], w["szukaj"], w["strona"], w["kotwica"]), (None, "1h", 7, "", 1, None))

    def test_zle_parametry(self) -> None:
        for parametry in (
            {"jednostka": "x; reboot"}, {"jednostka": "-bład.service"}, {"jednostka": 5}, {"jednostka": "plik.txt"}, {"przedzial": "rok"}, {"przedzial": "dowolny"},
            {"od": "wczoraj"}, {"od": "2026-10-07T10:00:00Z", "do": "2026-10-07T09:00:00Z"}, {"poziom": 8}, {"poziom": True}, {"poziom": "3"},
            {"szukaj": "x" * 101}, {"szukaj": "a\nb"}, {"strona": 0}, {"strona": 21}, {"strona": "1"}, {"kotwica": "jutro"},
        ):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(parametry), "zle-zadanie")

    def test_zakres_dowolny(self) -> None:
        w = ds.waliduj_parametry({"przedzial": "dowolny", "od": "2026-10-06T10:00:00Z", "do": "2026-10-06T11:00:00Z"})
        self.assertEqual((w["od"], w["do"]), (datetime(2026, 10, 6, 10, tzinfo=timezone.utc).timestamp(), datetime(2026, 10, 6, 11, tzinfo=timezone.utc).timestamp()))


class TestPolecenia(PodstawaDziennika):
    def test_caly_system_z_ostatniej_godziny(self) -> None:
        self.odpowiedz = (0, jako_json([wpis(10, "start")]))
        self.odczyt()
        argv = self.wywolania[0]
        self.assertEqual(argv[:6], ["journalctl", "--no-pager", "-o", "json", "-r", "-n"])
        self.assertEqual(argv[6], "101")
        self.assertEqual((argv[argv.index("--since") + 1], argv[argv.index("--until") + 1]), ("2026-10-07 11:00:00 UTC", "2026-10-07 12:00:00 UTC"))
        for opcja in ("-u", "-p", "-g"):
            self.assertNotIn(opcja, argv)

    def test_jednostka_poziom_i_szukanie(self) -> None:
        self.odpowiedz = (0, "")
        self.odczyt({"jednostka": "ssh.service", "poziom": 3, "szukaj": "błąd (x)+", "przedzial": "6h", "strona": 3})
        argv = self.wywolania[0]
        self.assertEqual(argv[argv.index("-u") + 1], "ssh.service")
        self.assertEqual(argv[argv.index("-p") + 1], "3")
        self.assertEqual(argv[6], str(ds.MAKS_PRZESZUKIWANYCH))
        for opcja in ("-g", "--grep", "--case-sensitive=no"):
            self.assertNotIn(opcja, argv)
        self.assertNotIn("błąd (x)+", " ".join(argv))
        self.assertEqual(argv[argv.index("--since") + 1], "2026-10-07 06:00:00 UTC")

    def test_szukany_tekst_nie_trafia_do_powloki(self) -> None:
        self.odczyt({"szukaj": "'; reboot #"})
        self.assertTrue(all(isinstance(a, str) for a in self.wywolania[0]))
        self.assertNotIn("sh", self.wywolania[0][:1])

    def test_zakres_dowolny_i_kotwica(self) -> None:
        self.odczyt({"przedzial": "dowolny", "od": "2026-10-06T10:00:00Z", "do": "2026-10-06T11:30:00Z"})
        argv = self.wywolania[0]
        self.assertEqual((argv[argv.index("--since") + 1], argv[argv.index("--until") + 1]), ("2026-10-06 10:00:00 UTC", "2026-10-06 11:30:00 UTC"))
        wynik = self.odczyt({"przedzial": "15m", "kotwica": "2026-10-07T11:50:00Z"})
        argv = self.wywolania[1]
        self.assertEqual((argv[argv.index("--since") + 1], argv[argv.index("--until") + 1]), ("2026-10-07 11:35:00 UTC", "2026-10-07 11:50:00 UTC"))
        self.assertEqual(wynik["kotwica"], "2026-10-07T11:50:00Z")


class TestWynikow(PodstawaDziennika):
    def test_wiersze_z_poziomami_zrodlem_i_maskowaniem(self) -> None:
        self.odpowiedz = (0, jako_json([
            wpis(5, "połączenie nieudane", "3", _SYSTEMD_UNIT="ssh.service", _PID="17"),
            wpis(6, "ostrzeżenie", "4", SYSLOG_IDENTIFIER="kernel"),
            wpis(7, "plik zapisany password=tajne123", "6"),
            wpis(8, [0x7A, 0xC5, 0xBC, 0x6F, 0xC5, 0x82, 0xC4, 0x87], "5", UNIT="x.service"),
            {"MESSAGE": "bez czasu"},
        ]))
        wynik = self.odczyt()
        wpisy = wynik["wpisy"]
        self.assertEqual(len(wpisy), 4)
        self.assertEqual((wpisy[0]["poziom"], wpisy[0]["priorytet"], wpisy[0]["zrodlo"], wpisy[0]["pid"], wpisy[0]["czas"]), ("blad", 3, "ssh.service", "17", "2026-10-07T11:59:55Z"))
        self.assertEqual((wpisy[1]["poziom"], wpisy[1]["zrodlo"]), ("uwaga", "kernel"))
        self.assertEqual((wpisy[2]["poziom"], wpisy[2]["zrodlo"]), ("info", "system"))
        self.assertNotIn("tajne123", wpisy[2]["tekst"])
        self.assertIn("•••", wpisy[2]["tekst"])
        self.assertEqual((wpisy[3]["tekst"], wpisy[3]["zrodlo"]), ("zżołć", "x.service"))

    def test_stronicowanie_i_kotwica(self) -> None:
        self.odpowiedz = (0, jako_json([wpis(i, f"wpis {i}") for i in range(1, 102)]))
        pierwsza = self.odczyt()
        self.assertEqual((len(pierwsza["wpisy"]), pierwsza["jest_wiecej"], pierwsza["strona"], pierwsza["kotwica"]), (100, True, 1, "2026-10-07T12:00:00Z"))
        self.assertEqual(pierwsza["zakres"], {"od": "2026-10-07T11:00:00Z", "do": "2026-10-07T12:00:00Z"})
        self.odpowiedz = (0, jako_json([wpis(i, f"wpis {i}") for i in range(1, 152)]))
        druga = self.odczyt({"strona": 2, "kotwica": pierwsza["kotwica"]})
        self.assertEqual((len(druga["wpisy"]), druga["jest_wiecej"], druga["wpisy"][0]["tekst"]), (51, False, "wpis 101"))
        self.assertEqual(self.wywolania[-1][6], "201")

    def test_szukanie_filtruje_zamaskowana_tresc_a_nie_surowa(self) -> None:
        self.odpowiedz = (0, jako_json([
            wpis(1, "logowanie password=tajne123 udane"), wpis(2, "zwykły wpis"), wpis(3, "inny wpis z tajne123 w treści"),
        ]))
        for szukane in ("tajne123", "TAJNE", "tajne1"):
            with self.subTest(szukane=szukane):
                wynik = self.odczyt({"szukaj": szukane})
                self.assertEqual([w["tekst"] for w in wynik["wpisy"]], ["inny wpis z tajne123 w treści"])
        wynik = self.odczyt({"szukaj": "logowanie"})
        self.assertEqual(len(wynik["wpisy"]), 1)
        self.assertNotIn("tajne123", wynik["wpisy"][0]["tekst"])
        self.assertEqual(self.odczyt({"szukaj": "password=tajne123"})["wpisy"], [])

    def test_szukanie_bez_rozrozniania_wielkosci_i_ze_znakami_specjalnymi(self) -> None:
        self.odpowiedz = (0, jako_json([wpis(1, "Błąd (x)+ w module"), wpis(2, "nic")]))
        self.assertEqual([w["tekst"] for w in self.odczyt({"szukaj": "BŁĄD (X)+"})["wpisy"]], ["Błąd (x)+ w module"])

    def test_szukanie_stronicuje_przefiltrowane_wpisy_i_ostrzega_o_limicie(self) -> None:
        self.odpowiedz = (0, jako_json([wpis(i, f"trafienie {i}" if i % 2 else f"pudło {i}") for i in range(1, 402)]))
        druga = self.odczyt({"szukaj": "trafienie", "strona": 2})
        self.assertEqual((len(druga["wpisy"]), druga["jest_wiecej"], druga["przeszukano_do_limitu"]), (100, True, False))
        self.odpowiedz = (0, jako_json([wpis(i, "trafienie") for i in range(1, ds.MAKS_PRZESZUKIWANYCH + 1)]))
        self.assertTrue(self.odczyt({"szukaj": "trafienie"})["przeszukano_do_limitu"])
        self.assertFalse(self.odczyt({})["przeszukano_do_limitu"])

    def test_brak_wpisow_to_pusta_strona(self) -> None:
        self.odpowiedz = (1, "")
        wynik = self.odczyt({"szukaj": "nic"})
        self.assertEqual((wynik["wpisy"], wynik["jest_wiecej"]), ([], False))

    def test_bledy_polecenia(self) -> None:
        for odpowiedz in ((2, ""), (1, "cos"), (127, "x"), BladPolecenia("Polecenie journalctl nie odpowiedziało w ciągu 30 s.")):
            with self.subTest(odpowiedz=str(odpowiedz)):
                self.odpowiedz = odpowiedz
                self.assertEqual(self.kod({}), "blad-wykonania")

    def test_uszkodzone_wiersze_sa_pomijane(self) -> None:
        self.odpowiedz = (0, "to nie json\n[1]\n" + jako_json([wpis(1, "dobry")]))
        self.assertEqual([w["tekst"] for w in self.odczyt()["wpisy"]], ["dobry"])


if __name__ == "__main__":
    unittest.main()
