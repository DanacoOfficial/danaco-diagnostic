"""Kontrakt podpoleceń `danaco-diagnostic`: nazwy podpoleceń, ich argumenty, flagi, wybory (`choices`) i teksty pomocy są zamrożone
w `kontrakt/podpolecenia.json`.

Podpolecenia wołają instalator, narzędzie wydań, jednostki systemd, hooki sudo i pozostałe serwery (`ssh … sudo -n danaco-diagnostic …`),
także w starszej wersji programu, więc są kontraktem zewnętrznym. Zmiana (nowe podpolecenie, argument albo operacja) wymaga świadomej
zmiany pliku kontraktu w tym samym commicie. Plik odświeża funkcja `opis_parsera()`: `python3 -c "import json; from testy.kontraktowe.test_podpolecenia
import opis_parsera; print(json.dumps(opis_parsera(), ensure_ascii=False, indent=2))"`. Wartości domyślne (np. ścieżka pliku ustawień) nie są
częścią kontraktu podpoleceń.
"""

import argparse
import json
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import polecenia

PLIK_KONTRAKTU = Path(__file__).resolve().parent / "kontrakt" / "podpolecenia.json"


def _opis_argumentu(akcja: argparse.Action) -> dict[str, Any]:
    opis: dict[str, Any] = {"nazwa": akcja.option_strings[0] if akcja.option_strings else akcja.dest}
    if akcja.option_strings:
        opis["opcje"] = list(akcja.option_strings)
        opis["rodzaj"] = "flaga" if akcja.nargs == 0 else "opcja"
    else:
        opis["rodzaj"] = "pozycyjny"
    if akcja.choices is not None:
        opis["wybory"] = sorted(akcja.choices)
    if akcja.help:
        opis["pomoc"] = akcja.help
    return opis


def _argumenty(parser: argparse.ArgumentParser) -> list[dict[str, Any]]:
    return [_opis_argumentu(a) for a in parser._actions if a.option_strings != ["-h", "--help"] and not isinstance(a, argparse._SubParsersAction)]


def _podparsery(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for akcja in parser._actions:
        if isinstance(akcja, argparse._SubParsersAction):
            return dict(akcja.choices)
    raise AssertionError("parser nie ma podpoleceń")


def opis_parsera() -> dict[str, Any]:
    """Podpolecenia i argumenty parsera w postaci porównywanej z plikiem kontraktu."""
    parser = polecenia.zbuduj_parser()
    podparsery = _podparsery(parser)
    pomoc_podpolecen = {}
    for akcja in parser._actions:
        if isinstance(akcja, argparse._SubParsersAction):
            pomoc_podpolecen = {a.dest: a.help for a in akcja._choices_actions}
    return {
        "program": parser.prog,
        "opcje": _argumenty(parser),
        "podpolecenia": {
            nazwa: {"pomoc": pomoc_podpolecen.get(nazwa), "argumenty": _argumenty(podparser)}
            for nazwa, podparser in podparsery.items()
        },
    }


def kontrakt() -> dict[str, Any]:
    return json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"))


class TestPodpolecen(unittest.TestCase):
    def test_podpolecenia_zgodne_z_kontraktem(self) -> None:
        zamrozone = kontrakt()
        z_kodu = opis_parsera()
        self.assertEqual(z_kodu["program"], zamrozone["program"])
        self.assertEqual(z_kodu["opcje"], zamrozone["opcje"], "opcje programu różnią się od kontraktu")
        self.assertEqual(sorted(z_kodu["podpolecenia"]), sorted(zamrozone["podpolecenia"]), "lista podpoleceń różni się od kontraktu")
        for nazwa, opis in z_kodu["podpolecenia"].items():
            with self.subTest(podpolecenie=nazwa):
                self.assertEqual(opis, zamrozone["podpolecenia"][nazwa], f"podpolecenie {nazwa} różni się od kontraktu: zmiana wymaga zmiany `kontrakt/podpolecenia.json`")

    def test_kazde_podpolecenie_ma_modul_z_rejestracja_i_wykonaniem(self) -> None:
        """Podpolecenia parsera i tablica `POLECENIA` (nazwa → moduł z funkcjami `zarejestruj` i `wykonaj`) to ten sam zbiór."""
        self.assertEqual(set(_podparsery(polecenia.zbuduj_parser())), set(polecenia.POLECENIA))
        for nazwa, modul in polecenia.POLECENIA.items():
            with self.subTest(podpolecenie=nazwa):
                self.assertEqual(modul.NAZWA, nazwa)
                self.assertTrue(callable(modul.zarejestruj) and callable(modul.wykonaj))

    def test_parametry_operacji_zawsze_z_wejscia(self) -> None:
        """Operacje z parametrami w JSON czytają je ze standardowego wejścia (argument `-`), nie z argumentów widocznych na liście procesów."""
        for nazwa in ("pliki", "poczta", "zarzadzanie-odczyt", "odwiedziny", "asystent"):
            with self.subTest(podpolecenie=nazwa):
                parametry = next(a for a in kontrakt()["podpolecenia"][nazwa]["argumenty"] if a["nazwa"] == "parametry")
                self.assertEqual(parametry["wybory"], ["-"])


if __name__ == "__main__":
    unittest.main()
