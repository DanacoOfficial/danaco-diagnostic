"""Rejestracje blokad przeładowania (A09-02, D-44): komponenty z formularzami zgłaszają niezapisane zmiany do rejestru w `komponenty/nowa-wersja/nowa-wersja.js`, żeby samoczynne
przeładowanie po nowej wersji programu nie gubiło wpisów. Test pilnuje, że żaden z tych komponentów nie traci rejestracji przy porządkach, i że rejestracja nie psuje kolejności
wykonania modułów: moduł programu głównego leży w cyklu importów z `nowa-wersja.js` (przez historię przeglądarki, widoki i repozytorium konfiguracji), więc wywołanie na poziomie
modułu trafiłoby w rejestr przed jego utworzeniem i strona nie uruchomiłaby się (przeglądarka: „Cannot access … before initialization”)."""

import json
import re
import unittest
from pathlib import Path

KATALOG_SZABLONU = Path(__file__).resolve().parents[3] / "szablon"
KOMPONENTY_Z_FORMULARZAMI = (
    "config-edycja", "config-code-cli", "hooki", "konfiguracja-edycja", "dostepy", "konta-modelu", "zlecenia", "config-mcp", "config-polityka", "config-podagenci",
    "config-instrukcja", "config-zmienne-danaco", "config-nowe-miejsce",
)
IMPORT = re.compile(r'^import \{[^}]*\bzarejestrujBlokadePrzeladowania\b[^}]*\} from "\.\./nowa-wersja/nowa-wersja\.js";$', re.MULTILINE)
WYWOLANIE = re.compile(r"^(\s*)zarejestrujBlokadePrzeladowania\(", re.MULTILINE)


def modul(komponent: str) -> str:
    return (KATALOG_SZABLONU / "komponenty" / komponent / f"{komponent}.js").read_text(encoding="utf-8")


def komponenty_pakietow_na_zadanie() -> set[str]:
    manifest = json.loads((KATALOG_SZABLONU / "manifest.json").read_text(encoding="utf-8"))
    return {komponent for skladniki in manifest["pakiety_na_zadanie"].values() for komponent in skladniki}


class TestRejestracjiBlokadPrzeladowania(unittest.TestCase):
    def test_rejestr_istnieje_i_jest_czytany_przed_przeladowaniem(self) -> None:
        zrodlo = modul("nowa-wersja")
        self.assertRegex(zrodlo, r"(?m)^export function zarejestrujBlokadePrzeladowania\(")
        self.assertRegex(zrodlo, r"BLOKADY_PRZELADOWANIA\.some\(\(blokada\) => blokada\(\)\)")

    def test_kazdy_komponent_z_formularzem_importuje_rejestr_i_rejestruje_jedna_blokade(self) -> None:
        for komponent in KOMPONENTY_Z_FORMULARZAMI:
            with self.subTest(komponent=komponent):
                zrodlo = modul(komponent)
                self.assertRegex(zrodlo, IMPORT, f"{komponent}: brak importu zarejestrujBlokadePrzeladowania z ../nowa-wersja/nowa-wersja.js")
                self.assertEqual(len(WYWOLANIE.findall(zrodlo)), 1, f"{komponent}: ma być dokładnie jedna rejestracja blokady przeładowania")

    def test_rejestracja_na_poziomie_modulu_tylko_w_komponentach_pakietow_na_zadanie(self) -> None:
        w_pakietach = komponenty_pakietow_na_zadanie()
        for komponent in KOMPONENTY_Z_FORMULARZAMI:
            with self.subTest(komponent=komponent):
                wciecie = WYWOLANIE.search(modul(komponent)).group(1)
                if not wciecie and komponent not in w_pakietach:
                    self.fail(f"{komponent} jest w programie głównym: rejestracja na poziomie modułu wykonałaby się przed utworzeniem rejestru (cykl importów z nowa-wersja.js); "
                              "wywołaj ją przy pierwszym użyciu stanu formularza, wewnątrz funkcji")

    def test_komponenty_z_formularzami_istnieja_w_manifescie(self) -> None:
        manifest = json.loads((KATALOG_SZABLONU / "manifest.json").read_text(encoding="utf-8"))
        for komponent in KOMPONENTY_Z_FORMULARZAMI:
            with self.subTest(komponent=komponent):
                self.assertIn(komponent, manifest["grupa"])


if __name__ == "__main__":
    unittest.main()
