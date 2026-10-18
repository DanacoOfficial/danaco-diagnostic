"""Kontrakt narzędzi: podpolecenia i opcje `danaco-diagnostic-wydanie` (z `zbuduj_parser()`), opcje `danaco-diagnostic-zainstaluj`
(sekcja pomocy `uzycie()` i gałęzie `case`) oraz pola pliku zadania i kody wyjścia `danaco-diagnostic-release-job`, zamrożone
w `kontrakt/narzedzia.json`.

Odświeżenie po zamierzonej zmianie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_narzedzia --zapisz`."""

import argparse
import json
import re
import sys
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import ModuleType

KATALOG_APLIKACJI = Path(__file__).resolve().parents[2]
PLIK = Path(__file__).resolve().parent / "kontrakt" / "narzedzia.json"
ODSWIEZENIE = "cd app && /usr/bin/python3 -m testy.kontraktowe.test_narzedzia --zapisz"


def zaladuj(nazwa_pliku: str) -> ModuleType:
    """Program bez rozszerzenia `.py` wczytany jako moduł (tylko definicje; `main()` nie jest wołane)."""
    loader = SourceFileLoader("kontrakt_" + nazwa_pliku.replace("-", "_"), str(KATALOG_APLIKACJI / nazwa_pliku))
    modul = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(modul)
    return modul


def podpolecenia_wydania() -> dict:
    parser = zaladuj("danaco-diagnostic-wydanie").zbuduj_parser()
    podparsery = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    wynik = {}
    for nazwa, podparser in podparsery.choices.items():
        opcje = sorted(o for a in podparser._actions for o in a.option_strings if o not in ("-h", "--help"))
        argumenty = [a.dest + ("" if a.nargs is None else "?") for a in podparser._actions if not a.option_strings]
        wynik[nazwa] = {"opcje": opcje, "argumenty": argumenty}
    return {"program": parser.prog, "podpolecenia": wynik}


def tekst_instalatora() -> str:
    return (KATALOG_APLIKACJI / "danaco-diagnostic-zainstaluj").read_text(encoding="utf-8")


def opcje_instalatora_z_pomocy(tekst: str) -> dict[str, str | None]:
    pomoc = re.search(r"^uzycie\(\) \{\n\tcat <<'EOF'\n(.*?)\nEOF\n", tekst, re.S | re.M).group(1)
    return {opcja: (wartosc or None) for opcja, wartosc in re.findall(r"^  (--[a-z-]+)(?: <([^>]+)>)?", pomoc, re.M)}


def opcje_instalatora_z_case(tekst: str) -> set[str]:
    return {opcja for galaz in re.findall(r"^\t\t(-[-a-z |]+)\)", tekst, re.M) for opcja in galaz.split(" | ")}


def zadanie_wydania() -> dict:
    modul = zaladuj("danaco-diagnostic-release-job")
    uzycie = next(w.strip() for w in modul.__doc__.splitlines() if w.startswith("Użycie:"))
    return {
        "uzycie": uzycie, "wzor_id": modul.WZOR_ID.pattern, "pola_stanu": list(modul.POLA_STANU),
        "kody_wyjscia": {"blokada_zajeta": modul.KOD_BLOKADY_ZAJETEJ, "zle_uzycie": modul.KOD_ZLEGO_UZYCIA},
    }


def kontrakt_z_kodu() -> dict:
    opcje = opcje_instalatora_z_pomocy(tekst_instalatora())
    return {
        "opis": "Narzędzia programu: podpolecenia i opcje narzędzia wydań, opcje instalatora, plik zadania wydania. Plik generowany z kodu: " + ODSWIEZENIE,
        "wydanie": podpolecenia_wydania(),
        "instalator": {"program": "danaco-diagnostic-zainstaluj", "opcje": [{"opcja": o, "wartosc": w} for o, w in opcje.items()]},
        "zadanie_wydania": zadanie_wydania(),
    }


def tekst_kontraktu() -> str:
    return json.dumps(kontrakt_z_kodu(), indent=2, ensure_ascii=False) + "\n"


def zapisz() -> None:
    PLIK.write_text(tekst_kontraktu(), encoding="utf-8")


class TestKontraktuNarzedzi(unittest.TestCase):
    def test_narzedzia_zgadzaja_sie_z_zamrozonym_kontraktem(self) -> None:
        zamrozony = json.loads(PLIK.read_text(encoding="utf-8"))
        z_kodu = kontrakt_z_kodu()
        for klucz in sorted(set(zamrozony) | set(z_kodu)):
            self.assertEqual(zamrozony.get(klucz), z_kodu.get(klucz), f"kontrakt „{klucz}” różni się od kodu; po zamierzonej zmianie: {ODSWIEZENIE}")
        self.assertEqual(PLIK.read_text(encoding="utf-8"), tekst_kontraktu(), f"plik kontraktu ma inny zapis niż generator; odśwież: {ODSWIEZENIE}")

    def test_pomoc_instalatora_i_galezie_case_wymieniaja_te_same_opcje(self) -> None:
        tekst = tekst_instalatora()
        z_pomocy, z_case = set(opcje_instalatora_z_pomocy(tekst)), opcje_instalatora_z_case(tekst)
        self.assertEqual(z_case - z_pomocy, {"-h", "--help"})
        self.assertEqual(z_pomocy - z_case, set())

    def test_kazde_podpolecenie_wydania_ma_funkcje(self) -> None:
        parser = zaladuj("danaco-diagnostic-wydanie").zbuduj_parser()
        podparsery = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        for nazwa, podparser in podparsery.choices.items():
            self.assertTrue(callable(podparser.get_default("funkcja")), nazwa)

    def test_pola_stanu_zadania_zawieraja_etap_i_procent(self) -> None:
        pola = zadanie_wydania()["pola_stanu"]
        self.assertTrue({"id", "akcja", "stan", "kod", "etap", "procent", "blad"} <= set(pola))


if __name__ == "__main__":
    if sys.argv[1:] == ["--zapisz"]:
        zapisz()
        print(f"Zapisano {PLIK}")
    else:
        unittest.main()
