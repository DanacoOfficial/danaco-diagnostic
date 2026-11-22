# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import argparse
import contextlib
import io
import json
import subprocess
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import __main__ as polecenia
from danaco_diagnostic import management_reads as oz
from danaco_diagnostic.context import BladPolecenia
from danaco_diagnostic.authentication import BladAkcji
from danaco_diagnostic.task_details import KOD_ODMOWY

from .base import PrzypadekZKatalogiem, ustawienia_probne
from .test_task_details import FalszywyProces


class TestOdczytuLokalnego(PrzypadekZKatalogiem):
    def test_nieznany_odczyt_i_zle_parametry(self) -> None:
        k = self.kontekst()
        for nazwa, parametry in (("nie-ma", None), (5, None), (None, {}), ("konta", [1]), ("konta", "x")):
            with self.subTest(nazwa=nazwa, parametry=parametry), self.assertRaises(BladAkcji) as kontekst:
                oz.odczytaj(k, nazwa, parametry)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_wynik_odczytu_i_blad_zrodla(self) -> None:
        k = self.kontekst()
        with mock.patch.dict(oz.ODCZYTY, {"konta": lambda _k, p: {"parametry": p}}):
            self.assertEqual(oz.odczytaj(k, "konta", {"a": 1}), {"parametry": {"a": 1}})
        with mock.patch.dict(oz.ODCZYTY, {"konta": mock.Mock(side_effect=BladPolecenia("Polecenie nie odpowiedziało."))}), self.assertRaises(BladAkcji) as kontekst:
            oz.odczytaj(k, "konta", None)
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("blad-wykonania", "Polecenie nie odpowiedziało."))


class TestOdczytuNaInnymSerwerze(PrzypadekZKatalogiem):
    def odczyt(self, wynik: Any) -> tuple[oz.OdczytySerwerow, list[Any]]:
        wywolania: list[Any] = []

        def uruchom(polecenie: list[str], **nazwane: Any) -> Any:
            wywolania.append((polecenie, nazwane))
            if isinstance(wynik, Exception):
                raise wynik
            return wynik

        ustawienia = ustawienia_probne(self.katalog, sasiedzi=[
            {"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "admin@danaco-server", "ssh_konto": "admin"},
            {"serwer": "danaco-wylaczony", "adresy": [], "ssh": "admin@x", "ssh_konto": "admin", "wylaczony": True}, {"serwer": "bez-ssh", "adresy": ["http://10.77.0.9:8960"]},
        ])
        return oz.OdczytySerwerow(lambda: ustawienia, uruchom), wywolania

    def test_odczyt_przez_ssh_ze_zleceniem_na_standardowym_wejsciu(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, json.dumps({"konta": []}).encode()))
        self.assertEqual(serwisy.odczytaj("danaco-server", "konta", {"szukaj": "x'; reboot #"}), {"konta": []})
        polecenie, nazwane = wywolania[0]
        self.assertEqual(polecenie[:5], ["setpriv", "--reuid", "admin", "--regid", "admin"])
        zdalne = polecenie[-1]
        self.assertEqual(zdalne, "sudo -n /usr/local/sbin/danaco-diagnostic zarzadzanie-odczyt -")
        self.assertEqual(json.loads(nazwane["input"]), {"odczyt": "konta", "parametry": {"szukaj": "x'; reboot #"}})
        self.assertNotIn("reboot", " ".join(polecenie))
        self.assertEqual(nazwane["timeout"], oz.LIMIT_ZDALNY_S)

    def test_odmowa_drugiego_serwera_jest_przekazana(self) -> None:
        blad = json.dumps({"kod": "nie-katalog", "komunikat": "Tej ścieżki nie ma."}).encode()
        serwisy, _ = self.odczyt(FalszywyProces(KOD_ODMOWY, b"", blad))
        with self.assertRaises(BladAkcji) as kontekst:
            serwisy.odczytaj("danaco-server", "konta", {"sciezka": "/x"})
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("nie-katalog", "Tej ścieżki nie ma."))

    def test_brak_polaczenia_czas_i_niepoprawna_odpowiedz(self) -> None:
        for wynik, kod in (
            (FalszywyProces(255, b"", b""), "serwer-niedostepny"), (FalszywyProces(1, b"", b"x"), "blad-wykonania"), (subprocess.TimeoutExpired("ssh", 90), "blad-wykonania"),
            (OSError("brak"), "serwer-niedostepny"), (FalszywyProces(0, b"nie json"), "blad-wykonania"), (FalszywyProces(0, b"[1]"), "blad-wykonania"),
        ):
            with self.subTest(wynik=type(wynik).__name__):
                serwisy, _ = self.odczyt(wynik)
                with self.assertRaises(BladAkcji) as kontekst:
                    serwisy.odczytaj("danaco-server", "konta", None)
                self.assertEqual(kontekst.exception.kod, kod)

    def test_nieznany_wylaczony_i_bez_ssh_serwer(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, b"{}"))
        for serwer in ("nie-ma", "danaco-wylaczony", "bez-ssh", None, 5):
            with self.subTest(serwer=serwer), self.assertRaises(BladAkcji) as kontekst:
                serwisy.odczytaj(serwer, "konta", None)
            self.assertEqual(kontekst.exception.kod, "serwer-nieznany")
        with self.assertRaises(BladAkcji) as kontekst:
            serwisy.odczytaj("danaco-server", "nie-ma", None)
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        self.assertEqual(wywolania, [])

    def test_sprawdzenia_na_zadanie_ida_ta_sama_droga_na_drugi_serwer(self) -> None:
        for nazwa, parametry in (("caddy-sprawdzenie", {}), ("strona-sprawdzenie", {"id": "https:e-kancelaria.app"})):
            with self.subTest(nazwa=nazwa):
                serwisy, wywolania = self.odczyt(FalszywyProces(0, b'{"poprawne": true}'))
                self.assertEqual(serwisy.odczytaj("danaco-server", nazwa, parametry), {"poprawne": True})
                self.assertEqual(json.loads(wywolania[0][1]["input"]), {"odczyt": nazwa, "parametry": parametry})

    def test_ten_serwer_czyta_bez_ssh(self) -> None:
        serwisy, wywolania = self.odczyt(FalszywyProces(0, b"{}"))
        with mock.patch.dict(oz.ODCZYTY, {"konta": lambda _k, _p: {"konta": ["lokalne"]}}):
            self.assertEqual(serwisy.odczytaj("danaco-nexus", "konta", None), {"konta": ["lokalne"]})
        self.assertEqual(wywolania, [])


class TestPoleceniaPowloki(PrzypadekZKatalogiem):
    def wywolaj(self, parametry: str, **zastapienie: Any) -> tuple[int, str, str]:
        wyjscie, bledy = io.StringIO(), io.StringIO()
        wejscie = io.TextIOWrapper(io.BytesIO(parametry.encode("utf-8") + b"\n"))
        with mock.patch.object(oz, "odczytaj", **zastapienie), mock.patch("sys.stdin", wejscie), contextlib.redirect_stdout(wyjscie), contextlib.redirect_stderr(bledy):
            kod = polecenia.polecenie_zarzadzanie_odczyt(ustawienia_probne(self.katalog), argparse.Namespace(parametry="-"))
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def test_wynik_json_na_stdout(self) -> None:
        kod, wyjscie, bledy = self.wywolaj('{"odczyt": "konta", "parametry": {"a": 1}}', return_value={"konta": []})
        self.assertEqual((kod, json.loads(wyjscie), bledy), (0, {"konta": []}, ""))

    def test_odmowa_jako_json_na_stderr(self) -> None:
        kod, wyjscie, bledy = self.wywolaj('{"odczyt": "konta"}', side_effect=BladAkcji("nie-ma", "Nie ma."))
        self.assertEqual((kod, wyjscie, json.loads(bledy)), (KOD_ODMOWY, "", {"kod": "nie-ma", "komunikat": "Nie ma."}))

    def test_zle_parametry(self) -> None:
        for parametry in ("nie json", "{}", "[]", "5"):
            with self.subTest(parametry=parametry):
                kod, _, bledy = self.wywolaj(parametry, return_value={})
                self.assertEqual((kod, json.loads(bledy)["kod"]), (KOD_ODMOWY, "zle-zadanie"))

    def test_polecenie_jest_w_parserze(self) -> None:
        argumenty = polecenia.zbuduj_parser().parse_args(["zarzadzanie-odczyt", "-"])
        self.assertEqual(argumenty.polecenie, "zarzadzanie-odczyt")
        self.assertIn("zarzadzanie-odczyt", polecenia.POLECENIA)

    def test_parametry_nie_moga_byc_argumentem_polecenia(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            polecenia.zbuduj_parser().parse_args(["zarzadzanie-odczyt", '{"odczyt": "konta"}'])


if __name__ == "__main__":
    unittest.main()
