"""Każda akcja, którą usługa zapisuje w dzienniku akcji, ma czytelną nazwę w historii napraw (`NAZWY_AKCJI` w szablonie strony).

Nazwy akcji są zbierane z kodu usługi: zamknięta lista akcji naprawczych, stałe `akcja="…"` w wywołaniach dziennika oraz nazwy
składane z przedrostka i operacji trasy (pliki, kopie, poczta, asystent, kosz). Nowa akcja bez nazwy na stronie pokazałaby się
w historii jako „Inne działanie”, więc ten test wymaga dopisania nazwy razem z akcją.
"""

import re
import unittest
from pathlib import Path

from danaco_diagnostic import akcje, aktualizacje, serwer

KATALOG_PAKIETU = Path(akcje.__file__).resolve().parent
SZABLON = KATALOG_PAKIETU.parent / "szablon" / "index.html"
NAZWA = r"[a-z0-9]+(?:-[a-z0-9]+)+"


def nazwy_na_stronie() -> set[str]:
    tekst = SZABLON.read_text(encoding="utf-8")
    poczatek = tekst.index("const NAZWY_AKCJI = {")
    blok = tekst[poczatek:tekst.index("\n};", poczatek)]
    return set(re.findall(rf'"({NAZWA})":', blok))


def nazwy_w_kodzie() -> set[str]:
    nazwy = set(akcje.AKCJE) | set(aktualizacje.AKCJE_ZADAN.values())
    for plik in KATALOG_PAKIETU.glob("*.py"):
        tekst = plik.read_text(encoding="utf-8")
        nazwy |= set(re.findall(rf'\bakcja="({NAZWA})"', tekst)) | set(re.findall(rf'"akcja": "({NAZWA})"', tekst))
    kod_serwera = Path(serwer.__file__).read_text(encoding="utf-8")
    nazwy |= {"pliki-" + o for o in re.findall(r'_pliki_zmiana\("([a-z-]+)"', kod_serwera)}
    nazwy |= {"pliki-" + o for o in re.findall(r'partial\(self\._pliki_wpis, "([a-z-]+)", [A-Z_]+, True\)', kod_serwera)}
    nazwy |= {"kopie-" + o for o in re.findall(r'partial\(self\._punkt_zmiana, "([a-z-]+)"', kod_serwera)}
    nazwy |= set(re.findall(r'(?:_dziennik_asystenta|_zmiana_asystenta|_kosz_zmiana)\("([a-z-]+)"', kod_serwera))
    nazwy |= set(re.findall(r'_przeslij_pobranie\([^,]+, "([a-z-]+)"\)', kod_serwera))
    nazwy |= {"poczta-" + o for o in (*serwer.OPERACJE_POCZTY_ZMIANY, *serwer.OPERACJE_ODCZYTU_CUDZEJ_POCZTY)}
    nazwy |= {"poczta-cloudflare-" + o for o in serwer.OPERACJE_CLOUDFLARE}
    return nazwy


class TestNazwAkcji(unittest.TestCase):
    def test_kazda_akcja_dziennika_ma_nazwe_na_stronie(self) -> None:
        kod = nazwy_w_kodzie()
        self.assertGreater(len(kod), 60)
        for oczekiwana in ("asystent-polecenie", "sprawdz-dostep", "porzadek-procesow", "uruchom-usluge", "kosz-usun", "pliki-spakuj", "kopie-punkt-montuj"):
            self.assertIn(oczekiwana, kod)
        self.assertEqual(sorted(kod - nazwy_na_stronie()), [])


if __name__ == "__main__":
    unittest.main()
