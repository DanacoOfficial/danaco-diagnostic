"""Kontrakt pliku ustawień: zbiory znanych pól każdej sekcji i pola wycofane, zamrożone w `kontrakt/ustawienia-pola.json`.

Odświeżenie po zamierzonej zmianie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_ustawienia_pola --zapisz`."""

import json
import sys
import unittest
from pathlib import Path

from danaco_diagnostic import ustawienia as u

PLIK = Path(__file__).resolve().parent / "kontrakt" / "ustawienia-pola.json"
ODSWIEZENIE = "cd app && /usr/bin/python3 -m testy.kontraktowe.test_ustawienia_pola --zapisz"

# Klucz: ścieżka sekcji w pliku ustawień (`[]` — lista obiektów o tych polach); wartość: zbiór pól w kodzie.
SEKCJE = {
    "siec": u.SIEC_POLA,
    "zapomniane": u.ZAPOMNIANE_POLA,
    "sasiedzi[]": u.SASIAD_POLA,
    "poczta": u.POCZTA_POLA,
    "zarzadzanie_poczta": u.ZARZADZANIE_POCZTA_POLA,
    "konfiguracja_git": u.KONFIGURACJA_GIT_POLA,
    "strony": u.POLA_STRON,
    "strony.nadpisania[]": u.NADPISANIE_CELU_POLA,
    "strony.dodatkowe[]": u.CEL_DODATKOWY_POLA,
    "odwiedziny": u.ODWIEDZINY_POLA,
    "odwiedziny.search_console": u.SEARCH_CONSOLE_POLA,
    "asystent": u.ASYSTENT_POLA,
    "asystent.mowa": u.MOWA_POLA,
    "danaco_config": u.DANACO_CONFIG_POLA,
    "danaco_config.publikacja": u.PUBLIKACJA_POLA,
}


def kontrakt_z_kodu() -> dict:
    return {
        "opis": "Pola pliku ustawien.json znane programowi: najwyższy poziom, sekcje (klucz to ścieżka sekcji; [] oznacza listę obiektów) "
                "i pola wycofane (przyjmowane bez znaczenia, instalator je usuwa). Plik generowany z kodu: " + ODSWIEZENIE,
        "najwyzszy_poziom": sorted(u.POLA_NAJWYZSZEGO_POZIOMU),
        "sekcje": {nazwa: sorted(pola) for nazwa, pola in SEKCJE.items()},
        "wycofane": {"": list(u.POLA_WYCOFANE), "asystent": list(u.POLA_WYCOFANE_ASYSTENTA)},
        "progi": sorted(u.PROGI_DOMYSLNE),
        "co_ile_s": sorted(u.CO_ILE_DOMYSLNE),
    }


def tekst_kontraktu() -> str:
    return json.dumps(kontrakt_z_kodu(), indent=2, ensure_ascii=False) + "\n"


def zapisz() -> None:
    PLIK.write_text(tekst_kontraktu(), encoding="utf-8")


class TestKontraktuPolUstawien(unittest.TestCase):
    def test_pola_w_kodzie_zgadzaja_sie_z_zamrozonym_kontraktem(self) -> None:
        zamrozony = json.loads(PLIK.read_text(encoding="utf-8"))
        z_kodu = kontrakt_z_kodu()
        for klucz in sorted(set(zamrozony) | set(z_kodu)):
            self.assertEqual(zamrozony.get(klucz), z_kodu.get(klucz), f"kontrakt „{klucz}” różni się od kodu; po zamierzonej zmianie: {ODSWIEZENIE}")
        self.assertEqual(PLIK.read_text(encoding="utf-8"), tekst_kontraktu(), f"plik kontraktu ma inny zapis niż generator; odśwież: {ODSWIEZENIE}")

    def test_sekcje_kontraktu_odpowiadaja_polom_najwyzszego_poziomu(self) -> None:
        """Każda sekcja kontraktu wisi pod znanym polem najwyższego poziomu albo pod polem swojej sekcji nadrzędnej."""
        for sciezka, pola in SEKCJE.items():
            czesci = sciezka.replace("[]", "").split(".")
            self.assertIn(czesci[0], u.POLA_NAJWYZSZEGO_POZIOMU, sciezka)
            for nadrzedna, pole in zip(czesci, czesci[1:], strict=False):
                klucz = next(k for k in SEKCJE if k.replace("[]", "") == nadrzedna or k.replace("[]", "").endswith("." + nadrzedna))
                self.assertIn(pole, SEKCJE[klucz], sciezka)
            self.assertTrue(pola, sciezka)

    def test_pola_wycofane_nie_sa_polami_znanymi(self) -> None:
        self.assertEqual(set(u.POLA_WYCOFANE) & u.POLA_NAJWYZSZEGO_POZIOMU, set())
        self.assertEqual(set(u.POLA_WYCOFANE_ASYSTENTA) & u.ASYSTENT_POLA, set())


if __name__ == "__main__":
    if sys.argv[1:] == ["--zapisz"]:
        zapisz()
        print(f"Zapisano {PLIK}")
    else:
        unittest.main()
